"""PRTS Core's authenticated local ASGI entry point."""
import asyncio
from contextlib import asynccontextmanager, closing
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
import secrets
import socket
import sys
from threading import Thread

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.datastructures import MutableHeaders
from uvicorn import Config, Server

PROTOCOL_VERSION = 1
APPLICATION_VERSION = '0.1.0'
TOKEN_BYTES = re.compile(rb'[A-Za-z0-9_-]{43,128}')
MAX_REQUEST_BYTES = 64 * 1024
LOG = logging.getLogger('prts.core')


class Health(BaseModel):
    state: str
    protocol_version: int
    application_version: str
    request_id: str


class EditableSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    compact: bool
    revision: int = Field(ge=0, lt=2**63 - 1)


def runtime_logging(root):
    folder = root / 'logs/i1'
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / 'core.jsonl', maxBytes=5 * 1024**2, backupCount=3, encoding='utf-8')
    handler.setFormatter(logging.Formatter(
        '{"timestamp":"%(asctime)sZ","module":"core","level":"%(levelname)s","event":"%(message)s"}',
        datefmt='%Y-%m-%dT%H:%M:%S'))
    from time import gmtime
    handler.formatter.converter = gmtime
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False


class ManagedStorage:
    def __init__(self, root):
        self.root = root
        self.database = None
        self.ready = False
        self.stop = asyncio.Event()

    async def run(self):
        from postgres_runtime import GIB, Postgres, available_memory
        retry_at = 0
        available_since = None
        attempts = 0
        while not self.stop.is_set():
            now = asyncio.get_running_loop().time()
            try:
                amount = available_memory()
                if amount < GIB:
                    if self.ready:
                        LOG.warning('memory_pressure')
                    self.ready = False
                    available_since = None
                    retry_at = max(retry_at, now + 15)
                elif amount >= 3 * GIB // 2 and available_since is None:
                    available_since = now
                elif amount < 3 * GIB // 2:
                    available_since = None
                recovered = (available_since is not None and now >= retry_at
                             and (retry_at == 0 or now - available_since >= 15))
                if self.database is None and recovered and attempts < 2:
                    attempts += 1
                    database = await asyncio.to_thread(Postgres, self.root)
                    self.database = database
                    await asyncio.to_thread(database.start, APPLICATION_VERSION)
                    self.ready = True
                    LOG.info('postgres_ready')
                elif self.database is not None and (self.ready or recovered):
                    await asyncio.to_thread(self.database.read)
                    if not self.ready:
                        LOG.info('memory_recovered')
                    self.ready = True
            except Exception:
                self.ready = False
                retry_at = now + 15
                available_since = None
                LOG.warning('postgres_unavailable')
                if self.database is not None:
                    try:
                        await asyncio.to_thread(self.database.close)
                    except Exception:
                        LOG.error('postgres_shutdown_unconfirmed')
                        break
                    self.database = None
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=1)
            except TimeoutError:
                pass
        self.ready = False

    async def close(self):
        self.ready = False
        self.stop.set()
        if self.database is not None:
            await asyncio.to_thread(self.database.close)
            LOG.info('postgres_stopped')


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


def create_app(token: bytes, port: int, storage: ManagedStorage | None = None):
    if TOKEN_BYTES.fullmatch(token) is None:
        raise ValueError('Invalid local session token format')
    @asynccontextmanager
    async def lifespan(_app):
        task = asyncio.create_task(storage.run()) if storage else None
        try:
            yield
        finally:
            if task:
                storage.stop.set()
                await task
                await storage.close()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(LocalRequestGate, token=token, port=port)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, _error: RequestValidationError):
        return error(request.state.request_id, 'invalid_request', '请求结构无效', 422)

    @app.get('/api/v1/health', response_model=Health)
    async def health(request: Request):
        return Health(state='READY' if storage and storage.ready else 'DEGRADED', protocol_version=PROTOCOL_VERSION,
                      application_version=APPLICATION_VERSION, request_id=request.state.request_id)

    @app.get('/api/v1/ready')
    async def ready(request: Request):
        if storage and storage.ready:
            return {'state': 'READY', 'request_id': request.state.request_id}
        return unavailable(request)

    @app.get('/api/v1/settings')
    async def settings(request: Request):
        if not storage or not storage.ready:
            return unavailable(request)
        try:
            return await asyncio.to_thread(storage.database.read)
        except Exception:
            return unavailable(request)

    @app.patch('/api/v1/settings')
    async def patch_settings(request: Request, update: EditableSettings):
        if request.headers.getlist('content-type') != ['application/json']:
            return error(request.state.request_id, 'unsupported_media_type', '请求类型无效', 415)
        if not storage or not storage.ready:
            return unavailable(request)
        try:
            revision = await asyncio.to_thread(storage.database.write, update.revision, update.compact)
        except Exception:
            return unavailable(request)
        if revision is None:
            return error(request.state.request_id, 'revision_conflict', '配置版本已变化', 409)
        return {'compact': update.compact, 'revision': revision}

    return app


def unavailable(request):
    return error(request.state.request_id, 'database_unavailable', '持久化尚未就绪', 503)


class CoreServer(Server):
    def __init__(self, config: Config, port: int):
        super().__init__(config)
        self.port = port

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            print(json.dumps({'protocol_version': PROTOCOL_VERSION, 'host': '127.0.0.1',
                              'port': self.port}), flush=True)


async def run(token: bytes, root=None):
    with closing(socket.socket()) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        config = Config(create_app(token, port, ManagedStorage(root) if root else None),
                        proxy_headers=False, ws='none', lifespan='on',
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
    root = None
    if sys.argv[1:] == ['--postgres']:
        project = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        runtime_logging(project)
        root = project
    elif sys.argv[1:]:
        raise SystemExit('Unsupported Core invocation')
    asyncio.run(run(token, root))


if __name__ == '__main__':
    main()
