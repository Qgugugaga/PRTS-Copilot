"""Loopback-only fixtures for the Windows Rust supervisor integration tests."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from runpy import run_path
import socket
import sys
from threading import Thread
from time import sleep


mode = Path("case.txt").read_text(encoding="ascii")
if mode in {"actual-core", "memory-phase", "drain-timeout"}:
    project = Path.cwd().parents[5]
    formal = project / "data/i1/postgresql/cluster/postmaster.pid"
    isolated = project / ".cache/i1/b4-benchmark-final-01"
    if formal.exists() or (isolated / "postgresql/cluster/postmaster.pid").exists():
        raise SystemExit("Require stopped formal and isolated instances")
    if isolated.resolve(strict=True) != isolated or (isolated / "validation.txt").is_symlink():
        raise SystemExit("Unexpected test path")
    sys.path.insert(0, str(project / ".venv-i1-core/Lib/site-packages"))
    if mode in {"memory-phase", "drain-timeout"}:
        sys.path.insert(0, str(project / "services/core"))
        import postgres_runtime

    if mode == "drain-timeout":
        class HeldWrite(postgres_runtime.Postgres):
            def write(self, revision, compact):
                with self.app_engine.begin() as transaction:
                    result = postgres_runtime.update_settings(transaction, self.engine_id, revision, compact)
                    if result is not None:
                        Path("write-pending.txt").write_text("in-flight transaction", encoding="ascii")
                        sleep(15)
                    return result

        postgres_runtime.Postgres = HeldWrite

    if mode == "memory-phase":
        actual_memory = postgres_runtime.available_memory
        thresholds = {"hold": 5 * 1024**3 // 4, "pressure": 1024**3 - 1}
        signal = "hold"
        last = None

        def controlled_memory():
            global signal, last
            current = Path("memory-mode.txt").read_text(encoding="ascii").strip()
            if current in {"hold", "pressure", "clear"}:
                signal = current
            actual = actual_memory()
            if last != signal:
                with Path("memory-observed.log").open("a", encoding="ascii") as evidence:
                    evidence.write(f"{actual}\n")
                last = signal
            return min(actual, thresholds.get(signal, actual))

        postgres_runtime.available_memory = controlled_memory
    sys.argv = [str(project / "services/core/prts_core.py"), "--postgres-validation"]
    run_path(sys.argv[0], run_name="__main__")
    raise SystemExit(0)

Path("attempts.log").open("a", encoding="ascii").write("start\n")
token = sys.stdin.readline().strip()


def handshake(port):
    Path("port.txt").open("a", encoding="ascii").write(f"{port}\n")
    print(json.dumps({"host": "127.0.0.1", "port": port, "protocol_version": 1}), flush=True)


def close_with_confirmation():
    sys.stdin.read()
    print("STOPPED", flush=True)


if mode == "bad-handshake":
    print('{"host":"0.0.0.0","port":31337,"protocol_version":1}', flush=True)
    close_with_confirmation()
elif mode == "silent-start":
    close_with_confirmation()
elif mode == "collision":
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(("127.0.0.1", int(Path("reserved.txt").read_text(encoding="ascii"))))
        except OSError as error:
            if error.winerror != 10048 and error.winerror != 10013:
                raise
            Path("collision.log").open("a", encoding="ascii").write("blocked\n")
            raise SystemExit(12)
        raise SystemExit(13)
elif mode == "silent-health":
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        handshake(sock.getsockname()[1])
        close_with_confirmation()
else:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            accepted = self.headers.get("Authorization") == f"Bearer {token}"
            code = 200 if accepted else 401
            payload = json.dumps({"protocol_version": 1, "application_version": "0.1.0",
                                  "request_id": "0" * 24, "state": "READY"}).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        handshake(server.server_port)
        sys.stdin.read()
        if mode == "slow-close":
            sleep(29)
        server.shutdown()
