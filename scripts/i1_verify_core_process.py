"""Verify the real Core process handshake, restart and loopback authorization."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import http.client
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys

CORE = Path(__file__).resolve().parents[1] / 'services/core/prts_core.py'


def request(port, path, token=None, headers=None, *, chunks=None, method='GET', body=None):
    headers = dict(headers or {})
    if token:
        headers['Authorization'] = f'Bearer {token}'
    with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=3)) as conn:
        conn.request(method, path, headers=headers, body=chunks if chunks is not None else body,
                     encode_chunked=chunks is not None)
        response = conn.getresponse()
        return response.status, json.loads(response.read())


def session(previous=None):
    token = secrets.token_urlsafe(32)
    with subprocess.Popen([sys.executable, '-I', '-B', str(CORE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as child:
        try:
            child.stdin.write((token + '\n').encode())
            child.stdin.flush()
            with ThreadPoolExecutor(max_workers=1) as thread:
                future = thread.submit(child.stdout.readline)
                try:
                    handshake = json.loads(future.result(timeout=6))
                except TimeoutError:
                    child.terminate()
                    raise
            assert handshake['host'] == '127.0.0.1' and handshake['protocol_version'] == 1
            port = handshake['port']
            status, health = request(port, '/api/v1/health', token)
            assert status == 200 and health['state'] == 'DEGRADED' and health['request_id']
            assert request(port, '/api/v1/ready', token)[0] == 503
            assert request(port, '/api/v1/health')[0] == 401
            assert request(port, '/api/v1/health', token, {'Origin': 'http://example.invalid'})[0] == 403
            assert request(port, '/api/v1/health', token, {'Host': 'other.invalid'})[0] == 403
            if previous:
                assert request(port, '/api/v1/health', previous)[0] == 401
                # The HTTP client emits Transfer-Encoding: chunked and no Content-Length.
                exact = [b'x' * 32768, b'y' * 32768]
                assert request(port, '/api/v1/health', token, chunks=exact)[0] == 200
                oversized, payload = request(port, '/api/v1/health', token, chunks=[*exact, b'z'])
                assert oversized == 413 and payload['code'] == 'request_too_large'
                assert request(port, '/api/v1/settings', token, method='GET')[0] == 503
                diagnostics, state = request(port, '/api/v1/diagnostics', token)
                assert diagnostics == 200 and not state['database_ready'] and state['events'] == []
                bad_type, content = request(port, '/api/v1/settings', token, {'Content-Type': 'text/plain'},
                                            method='PATCH', body=b'{}')
                assert bad_type == 415 and content['code'] == 'unsupported_media_type'
                json_type = {'Content-Type': 'application/json'}
                for body in (b'{', b'{"compact":1,"revision":0}', b'{"compact":true,"revision":0,"extra":1}'):
                    invalid, details = request(port, '/api/v1/settings', token, json_type, method='PATCH', body=body)
                    assert invalid == 422 and details['code'] == 'invalid_request' and len(details['request_id']) == 24
                denied, details = request(port, '/api/v1/unknown', token)
                assert denied == 404 and details['code'] == 'route_rejected'
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=6)
            except subprocess.TimeoutExpired:
                child.terminate()
                raise
        assert child.returncode == 0
        assert token.encode() not in child.stdout.read() + child.stderr.read()
    with closing(socket.socket()) as probe:
        assert probe.connect_ex(('127.0.0.1', port)) != 0
    return token, {'port': port, 'shutdown_exit': 0, 'port_released': True, 'rotation_checked': previous is not None}


if __name__ == '__main__':
    last, first = session()
    _, second = session(last)
    print(json.dumps({'sessions': [first, second], 'checks': 20}, indent=2))
