"""PRTS Core's authenticated local ASGI entry point."""
import asyncio
from collections import deque
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime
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
from starlette.exceptions import HTTPException
from uvicorn import Config, Server

PROTOCOL_VERSION = 1
APPLICATION_VERSION = '0.1.0'
TOKEN_BYTES = re.compile(rb'[A-Za-z0-9_-]{43,128}')
MAX_REQUEST_BYTES = 64 * 1024
LOG = logging.getLogger('prts.core')
EVENTS = deque(maxlen=30)
LOG_WRITABLE = False


class Health(BaseModel):
    state: str
    protocol_version: int
    application_version: str
    request_id: str


class EditableSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    compact: bool
    revision: int = Field(ge=0, lt=2**53 - 1)


def record_event(code, level='info', request_id=None):
    item = {'time': datetime.now(UTC).isoformat(), 'module': 'core', 'level': level, 'code': code,
            'request_id': request_id}
    EVENTS.append(item)
    if LOG_WRITABLE:
        LOG.log(getattr(logging, level.upper()), json.dumps(item, separators=(',', ':')))


class CoreLog(RotatingFileHandler):
    def handleError(self, record):
        global LOG_WRITABLE
        LOG_WRITABLE = False
        record_event('log_write_failed', 'warning')


def runtime_logging(root, runtime=None):
    global LOG_WRITABLE
    folder = runtime / 'logs' if runtime else root / 'logs/i1'
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = CoreLog(folder / 'core.jsonl', maxBytes=5 * 1024**2, backupCount=3, encoding='utf-8')
    except OSError:
        record_event('log_open_failed', 'warning')
        return
    handler.setFormatter(logging.Formatter('%(message)s'))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    LOG_WRITABLE = True


class ManagedStorage:
    def __init__(self, root, runtime=None, station=False):
        self.root = root
        self.runtime = runtime
        self.station = station
        self.database = None
        self.ready = False
        self.stop = asyncio.Event()
        self.drained = asyncio.Event()
        self.drained.set()
        self.inflight = set()
        self.clean_close = False

    def request_stop(self):
        if not self.stop.is_set():
            self.ready = False
            self.stop.set()
            record_event('writes_disabled')

    async def operation(self, command, *args):
        if self.stop.is_set() or not self.ready or self.database is None:
            raise RuntimeError('Database operations are temporarily disabled')
        if command == 'data_station' and len(self.inflight) >= 4:
            raise RuntimeError('Data station is busy')
        task = asyncio.create_task(asyncio.to_thread(getattr(self.database, command), *args))
        self.inflight.add(task)
        self.drained.clear()
        task.add_done_callback(self.operation_finished)
        return await asyncio.shield(task)

    def operation_finished(self, task):
        self.inflight.discard(task)
        if not task.cancelled():
            task.exception()
        if not self.inflight:
            self.drained.set()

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
                        record_event('memory_pressure', 'warning')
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
                    options = {'station': True} if self.station else {}
                    database = await asyncio.to_thread(Postgres, self.root, self.runtime, **options)
                    self.database = database
                    await asyncio.to_thread(database.start, APPLICATION_VERSION)
                    self.ready = not self.stop.is_set()
                    record_event('postgres_ready')
                elif self.database is not None and (self.ready or recovered):
                    await asyncio.to_thread(self.database.read)
                    if not self.ready and not self.stop.is_set():
                        record_event('memory_recovered')
                    self.ready = not self.stop.is_set()
            except Exception:
                self.ready = False
                retry_at = now + 15
                available_since = None
                record_event('postgres_unavailable', 'warning')
                if self.database is not None:
                    try:
                        await asyncio.to_thread(self.database.close)
                    except Exception:
                        record_event('postgres_shutdown_unconfirmed', 'error')
                        break
                    self.database = None
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=1)
            except TimeoutError:
                pass
        self.ready = False

    async def close(self):
        self.request_stop()
        try:
            await asyncio.wait_for(self.drained.wait(), timeout=6)
            record_event('transactions_drained')
        except TimeoutError:
            record_event('transaction_drain_timeout', 'warning')
        if self.database is not None:
            try:
                await asyncio.to_thread(self.database.close)
            except Exception:
                record_event('postgres_shutdown_unconfirmed', 'error')
                return
            record_event('postgres_stopped')
        self.clean_close = self.drained.is_set()


def error(request_id, code, message, status):
    return JSONResponse({'code': code, 'message': message, 'request_id': request_id}, status,
                        headers={'Cache-Control': 'no-store'})


class LocalRequestGate:
    def __init__(self, app, token: bytes, port: int, station=False):
        self.app = app
        self.expected = b'Bearer ' + token
        self.host = f'127.0.0.1:{port}'
        self.station = station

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
        data_request = self.station and scope['method'] == 'POST' and scope['path'] == '/api/v1/data'
        if data_request or (scope['method'] == 'PATCH' and scope['path'] == '/api/v1/settings'):
            types = request.headers.getlist('content-type')
            if types != ['application/json']:
                return await reject('unsupported_media_type', '请求类型无效', 415)
        limit = MAX_REQUEST_BYTES
        if data_request:
            from i2_models import MAX_STATION_REQUEST_BYTES
            limit = MAX_STATION_REQUEST_BYTES
        body = bytearray()
        try:
            async with asyncio.timeout(2):
                while True:
                    event = await receive()
                    if event['type'] == 'http.disconnect':
                        return
                    chunk = event.get('body', b'')
                    if len(body) + len(chunk) > limit:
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


def create_app(token: bytes, port: int, storage: ManagedStorage | None = None, station=False):
    if TOKEN_BYTES.fullmatch(token) is None:
        raise ValueError('Invalid local session token format')
    @asynccontextmanager
    async def lifespan(_app):
        task = asyncio.create_task(storage.run()) if storage else None
        try:
            yield
        finally:
            if task:
                storage.request_stop()
                try:
                    await task
                finally:
                    await storage.close()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(LocalRequestGate, token=token, port=port, station=station)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, _error: RequestValidationError):
        return error(request.state.request_id, 'invalid_request', '请求结构无效', 422)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exception: HTTPException):
        return error(request.state.request_id, 'route_rejected', '请求的方法或路径不可用', exception.status_code)

    @app.get('/api/v1/health', response_model=Health)
    async def health(request: Request):
        return Health(state='READY' if storage and storage.ready else 'DEGRADED', protocol_version=PROTOCOL_VERSION,
                      application_version=APPLICATION_VERSION, request_id=request.state.request_id)

    @app.get('/api/v1/ready')
    async def ready(request: Request):
        if storage and storage.ready:
            return {'state': 'READY', 'request_id': request.state.request_id}
        return unavailable(request)

    @app.get('/api/v1/diagnostics')
    async def diagnostics(request: Request):
        ready = bool(storage and storage.ready)
        revision = None
        if ready:
            from storage import I2_REVISION, REVISION
            revision = I2_REVISION if station else REVISION
        return {'application_version': APPLICATION_VERSION, 'protocol_version': PROTOCOL_VERSION,
                'database': 'postgresql', 'database_ready': ready, 'schema_revision': revision,
                'stopping': bool(storage and storage.stop.is_set()), 'events': list(EVENTS),
                'request_id': request.state.request_id}

    @app.get('/api/v1/settings')
    async def settings(request: Request):
        if not storage or not storage.ready:
            return unavailable(request)
        try:
            return await storage.operation('read')
        except Exception:
            return unavailable(request)

    @app.patch('/api/v1/settings')
    async def patch_settings(request: Request, update: EditableSettings):
        if not storage or not storage.ready:
            return unavailable(request)
        try:
            revision = await storage.operation('write', update.revision, update.compact)
        except Exception:
            return unavailable(request)
        if revision is None:
            record_event('settings_revision_conflict', 'warning', request.state.request_id)
            return error(request.state.request_id, 'revision_conflict', '配置版本已变化', 409)
        record_event('settings_saved', request_id=request.state.request_id)
        return {'compact': update.compact, 'revision': revision}

    if station:
        from i2_models import Action
        from i2_station import StationError

        @app.post('/api/v1/data')
        async def data_station(request: Request, operation: Action):
            if not storage or not storage.ready:
                return unavailable(request)
            try:
                return await storage.operation('data_station', operation)
            except StationError as failure:
                return error(request.state.request_id, failure.code, failure.message, failure.status)
            except Exception:
                record_event('data_station_unavailable', 'warning', request.state.request_id)
                return unavailable(request)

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


async def run(token: bytes, root=None, runtime=None, station=False):
    with closing(socket.socket()) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        storage = ManagedStorage(root, runtime, station) if root else None
        config = Config(create_app(token, port, storage, station),
                        proxy_headers=False, ws='none', lifespan='on',
                        access_log=False, log_level='warning', timeout_graceful_shutdown=5)
        server = CoreServer(config, port)

        loop = asyncio.get_running_loop()

        def stop_server():
            if storage:
                storage.request_stop()
            server.should_exit = True

        def shutdown_on_control_close():
            sys.stdin.buffer.read(1)
            try:
                loop.call_soon_threadsafe(stop_server)
            except RuntimeError:
                pass  # The server has already stopped.

        Thread(target=shutdown_on_control_close, daemon=True).start()
        await server.serve(sockets=[listener])
        if storage:
            if not storage.clean_close:
                raise SystemExit(3)
            record_event('core_stopped')
            try:
                print('STOPPED', flush=True)
            except BrokenPipeError:
                raise SystemExit(4) from None


def main():
    line = sys.stdin.buffer.readline(130)
    if not line.endswith(b'\n'):
        raise SystemExit('Expected a local session handshake')
    token = line.removesuffix(b'\n').removesuffix(b'\r')
    if TOKEN_BYTES.fullmatch(token) is None:
        raise SystemExit('Invalid local session handshake')
    root = None
    runtime = None
    args = sys.argv[1:]
    station = args in (['--postgres-i2'], ['--postgres-i2-validation'])
    if station or args in (['--postgres'], ['--postgres-validation']):
        project = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        root = project
        if station:
            from shutil import disk_usage
            from windows_secret import current_user_sid, owner_only
            runtime = project / ('build/i2/validation' if args == ['--postgres-i2-validation'] else 'data/i2')
            exports = runtime / 'exports'
            if (any(path.resolve() != path for path in (runtime, runtime / 'logs', runtime / 'postgresql', exports))
                    or disk_usage(project).free < 20 * 1024**3):
                raise SystemExit('I2 workspace violates path or disk guard')
            exports.mkdir(parents=True, exist_ok=True)
            owner_only(exports, current_user_sid(), directory=True)
        elif args == ['--postgres-validation']:
            runtime = project / '.cache/i1/b4-benchmark-final-01'
            if runtime.resolve(strict=True) != runtime or (runtime / 'validation.txt').read_bytes() != b'REVIEW-I1-0003\n':
                raise SystemExit('Missing fixed I1 validation workspace')
        runtime_logging(project, runtime)
    elif args:
        raise SystemExit('Unsupported Core invocation')
    asyncio.run(run(token, root, runtime, station))


if __name__ == '__main__':
    main()
