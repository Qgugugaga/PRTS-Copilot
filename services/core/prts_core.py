"""PRTS Core's authenticated local ASGI entry point."""
import asyncio
from contextlib import closing
import json
import re
import secrets
import socket
import sys
from threading import Thread

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.datastructures import MutableHeaders
from uvicorn import Config, Server

PROTOCOL_VERSION = 1
APPLICATION_VERSION = '0.1.0'
TOKEN_BYTES = re.compile(rb'[A-Za-z0-9_-]{43,128}')
MAX_REQUEST_BYTES = 64 * 1024


class Health(BaseModel):
    state: str
    protocol_version: int
    application_version: str
    request_id: str


def error(request_id, code, message, status):
    return JSONResponse({'code': code, 'message': message, 'request_id': request_id}, status,
                        headers={'Cache-Control': 'no-store'})


class LocalRequestGate:
    def __init__(self, app, token: bytes, port: int):
        self.app = app
        self.expected = b'Bearer ' + token
        self.host = f'127.0.0.1:{port}'

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        request_id = secrets.token_hex(12)
        request.state.request_id = request_id

        async def send_no_store(event):
            if event['type'] == 'http.response.start':
                headers = MutableHeaders(scope=event)
                headers['Cache-Control'] = 'no-store'
                headers['X-Request-ID'] = request_id
            await send(event)

        async def reject(code, message, status):
            await error(request_id, code, message, status)(scope, receive, send_no_store)

        if request.headers.getlist('host') != [self.host] or request.headers.getlist('origin'):
            return await reject('origin_denied', '来源校验失败', 403)
        tokens = request.headers.getlist('authorization')
        if len(tokens) != 1 or not secrets.compare_digest(tokens[0].encode('latin-1'), self.expected):
            return await reject('unauthorized', '会话凭据无效', 401)
        body = bytearray()
        try:
            async with asyncio.timeout(2):
                while True:
                    event = await receive()
                    if event['type'] == 'http.disconnect':
                        return
                    chunk = event.get('body', b'')
                    if len(body) + len(chunk) > MAX_REQUEST_BYTES:
                        return await reject('request_too_large', '请求正文超过上限', 413)
                    body.extend(chunk)
                    if not event.get('more_body', False):
                        break
        except TimeoutError:
            return await reject('request_timeout', '读取请求超时', 408)

        replayed = False

        async def replay():
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {'type': 'http.request', 'body': bytes(body), 'more_body': False}

        await self.app(scope, replay, send_no_store)


def create_app(token: bytes, port: int):
    if TOKEN_BYTES.fullmatch(token) is None:
        raise ValueError('Invalid local session token format')
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(LocalRequestGate, token=token, port=port)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, _error: RequestValidationError):
        return error(request.state.request_id, 'invalid_request', '请求结构无效', 422)

    @app.get('/api/v1/health', response_model=Health)
    async def health(request: Request):
        return Health(state='DEGRADED', protocol_version=PROTOCOL_VERSION,
                      application_version=APPLICATION_VERSION, request_id=request.state.request_id)

    @app.get('/api/v1/ready')
    async def ready(request: Request):
        return error(request.state.request_id, 'database_unavailable', '持久化尚未就绪', 503)

    return app


class CoreServer(Server):
    def __init__(self, config: Config, port: int):
        super().__init__(config)
        self.port = port

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            print(json.dumps({'protocol_version': PROTOCOL_VERSION, 'host': '127.0.0.1',
                              'port': self.port}), flush=True)


async def run(token: bytes):
    with closing(socket.socket()) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        config = Config(create_app(token, port), proxy_headers=False, ws='none', lifespan='on',
                        access_log=False, log_level='warning', timeout_graceful_shutdown=5)
        server = CoreServer(config, port)

        loop = asyncio.get_running_loop()

        def shutdown_on_control_close():
            sys.stdin.buffer.read(1)
            try:
                loop.call_soon_threadsafe(setattr, server, 'should_exit', True)
            except RuntimeError:
                pass  # The server has already stopped.

        Thread(target=shutdown_on_control_close, daemon=True).start()
        await server.serve(sockets=[listener])


def main():
    line = sys.stdin.buffer.readline(130)
    if not line.endswith(b'\n'):
        raise SystemExit('Expected a local session handshake')
    token = line.removesuffix(b'\n').removesuffix(b'\r')
    if TOKEN_BYTES.fullmatch(token) is None:
        raise SystemExit('Invalid local session handshake')
    asyncio.run(run(token))


if __name__ == '__main__':
    main()
