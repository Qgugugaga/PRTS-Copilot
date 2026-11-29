"""Render the built I1 workbench in the installed browser using a private profile."""
import contextlib
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
from threading import Thread

from audit_i1_python import ROOT, sha, total
from i1_b1_probe import execute
from i1_install_frontend import EVIDENCE, LIMIT, WORK

BROWSER = Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')


class QuietHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript'}

    def log_message(self, *_args):
        pass


def main():
    index = WORK / 'dist/index.html'
    if not BROWSER.is_file() or not index.is_file():
        raise RuntimeError('Expected an installed browser and a Vite build')
    run_name = 'preview-mime' if '--retry' in sys.argv else 'preview'
    dest = EVIDENCE / run_name
    dest.mkdir(exist_ok=False)
    profile = dest / 'browser-profile'
    shot = dest / 'workbench.png'
    env = dict(os.environ, TEMP=str(dest), TMP=str(dest))
    guard = lambda: sum(total(WORK / n) for n in ('node_modules', 'dist')) + total(EVIDENCE) < LIMIT
    flags = ['--headless', '--disable-gpu', '--disable-background-networking', '--disable-default-apps',
             '--disable-component-update', '--disable-extensions', '--disable-sync', '--no-first-run',
             '--no-default-browser-check', '--disable-background-mode', '--proxy-server=http://127.0.0.1:1',
             f'--user-data-dir={profile}', '--window-size=1280,850', '--virtual-time-budget=5000',
             '--enable-logging=stderr', '--log-level=1']
    handler = partial(QuietHandler, directory=str(WORK / 'dist'))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f'http://127.0.0.1:{server.server_port}/'
            views = {'home': '运行总览', 'runtime': '运行状态', 'settings': '显示偏好',
                     'logs': '暂无可读取的服务日志', 'about': 'PRTS Copilot 0.1.0'}
            for page, content in views.items():
                result = execute([BROWSER, *flags, '--dump-dom', f'{url}#{page}'], f'{run_name}-{page}',
                                 dest, env, timeout=22, guard=guard, evidence=EVIDENCE)
                if content not in result or 'Core 未连接' not in result:
                    raise RuntimeError(f'The browser did not render the expected state: {page}')
            execute([BROWSER, *flags, f'--screenshot={shot}', url], f'{run_name}-screenshot', dest, env,
                    timeout=22, guard=guard, evidence=EVIDENCE)
        finally:
            server.shutdown()
            thread.join(timeout=2)
    if shot.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Invalid browser screenshot')
    print(json.dumps({'views': sorted(views), 'screenshot': str(shot), 'sha256': sha(shot),
                      'bytes': shot.stat().st_size, 'build_sha256': sha(index)}, indent=2))


if __name__ == '__main__':
    main()
