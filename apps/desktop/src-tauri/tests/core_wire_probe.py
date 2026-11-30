"""Bounded negative tests for a Core owned by the Rust integration supervisor."""
from contextlib import closing
from http.client import HTTPConnection, HTTPResponse
import json
import socket
import sys


def result(response, expected, code=None):
    assert response.status == expected and response.getheader("Cache-Control") == "no-store"
    payload = json.loads(response.read(8192))
    assert current not in str(payload) and old not in str(payload)
    assert len(payload["request_id"]) == 24
    if code:
        assert payload["code"] == code and set(payload) == {"code", "message", "request_id"}


def request(expect, code=None, *, token=None, method="GET", path="/api/v1/health", body=None, headers=None, chunked=False):
    observed = dict(headers or {})
    if token:
        observed["Authorization"] = f"Bearer {token}"
    with closing(HTTPConnection("127.0.0.1", port, timeout=3)) as conn:
        conn.request(method, path, body=body, headers=observed, encode_chunked=chunked)
        result(conn.getresponse(), expect, code)


port = int(sys.stdin.readline(12))
current, old = (sys.stdin.readline(130).strip() for _ in range(2))
assert 0 < port < 65536 and len(current) == len(old) == 64 and current != old
request(401, "unauthorized")
request(401, "unauthorized", token=old)
request(403, "origin_denied", token=current, headers={"Origin": "https://fixture.invalid"})
request(403, "origin_denied", token=current, headers={"Host": "fixture.invalid"})
settings = {"token": current, "method": "PATCH", "path": "/api/v1/settings"}
request(415, "unsupported_media_type", **settings, body=b"{}", headers={"Content-Type": "text/plain"})
request(422, "invalid_request", **settings, body=b"{", headers={"Content-Type": "application/json"})
request(413, "request_too_large", token=current, body=[b"x" * 32768, b"x" * 32768, b"x"], chunked=True)

header = (f"PATCH /api/v1/settings HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
          f"Authorization: Bearer {current}\r\nConnection: close\r\n"
          "Content-Type: application/json\r\nContent-Length: 512\r\n\r\n{").encode()
with closing(socket.create_connection(("127.0.0.1", port), timeout=4)) as slow:
    slow.sendall(header)
    with closing(HTTPResponse(slow)) as response:
        response.begin()
        result(response, 408, "request_timeout")
with closing(socket.create_connection(("127.0.0.1", port), timeout=3)) as cancelled:
    cancelled.sendall(header)
request(200, token=current)
print("owned-process requests=9 token_rotation=true old_token_rejected=true post_cancellation_health=200")
