"""Live B2 compatibility checks. The HTTP probe uses only synthetic loopback data."""
import asyncio
from contextlib import asynccontextmanager, closing
import http.client
from importlib.metadata import version
import json
from pathlib import Path
import secrets
import socket
import sqlite3
import sys

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import greenlet
import greenlet._greenlet as greenlet_native
from markupsafe import escape
import markupsafe._speedups as markup_native
import pydantic_core._pydantic_core as pydantic_native
from pydantic import BaseModel, ConfigDict, PositiveInt
from sqlalchemy import Column, String, create_engine, text
from uvicorn import Config, Server


class ProbeBody(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    count: PositiveInt


def storage(root):
    live, backup, restored = (root / label for label in ('live.sqlite3', 'backup.sqlite3', 'restored.sqlite3'))
    engine = create_engine(f'sqlite:///{live.as_posix()}')
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE sample (id INTEGER PRIMARY KEY, value INTEGER NOT NULL)'))
        connection.execute(text('INSERT INTO sample VALUES (1, 42)'))
    with engine.connect() as connection:
        with connection.begin() as transaction:
            connection.execute(text('UPDATE sample SET value=0 WHERE id=1'))
            transaction.rollback()
    with engine.begin() as connection:
        operations = Operations(MigrationContext.configure(connection))
        operations.add_column('sample', Column('label', String(16)))
        connection.execute(text("UPDATE sample SET label='migrated' WHERE id=1"))
    engine.dispose()
    with closing(sqlite3.connect(live)) as source, closing(sqlite3.connect(backup)) as snapshot:
        source.backup(snapshot)
    with closing(sqlite3.connect(backup)) as snapshot, closing(sqlite3.connect(restored)) as target:
        snapshot.backup(target)
    with closing(sqlite3.connect(restored)) as check:
        assert check.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        assert check.execute('SELECT * FROM sample').fetchall() == [(1, 42, 'migrated')]
    return {'sqlite': sqlite3.sqlite_version, 'files': {p.name: p.stat().st_size for p in (live, backup, restored)},
            'transaction_rollback': True, 'alembic_add_column': True, 'restored_row': [1, 42, 'migrated']}


async def live_probe():
    phases = []

    @asynccontextmanager
    async def lifespan(_app):
        phases.append('startup')
        try:
            yield
        finally:
            phases.append('shutdown')

    with closing(socket.socket()) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        token = secrets.token_urlsafe(32)
        app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

        @app.middleware('http')
        async def gate(request: Request, call_next):
            if request.headers.get('host') != f'127.0.0.1:{port}' or request.headers.get('origin'):
                return JSONResponse({'code': 'origin_denied'}, 403)
            auth = request.headers.get('authorization', '').encode()
            if not secrets.compare_digest(auth, f'Bearer {token}'.encode()):
                return JSONResponse({'code': 'unauthorized'}, 401)
            response = await call_next(request)
            response.headers['Cache-Control'] = 'no-store'
            return response

        @app.exception_handler(RequestValidationError)
        async def invalid(_request, _error):
            return JSONResponse({'code': 'invalid_body'}, 422)

        @app.get('/api/v1/health', response_model=ProbeBody)
        async def health():
            return {'count': 1}

        @app.post('/api/v1/compat', response_model=ProbeBody)
        async def echo(body: ProbeBody):
            return body

        runner = Server(Config(app, access_log=False, log_level='warning', lifespan='on',
                               proxy_headers=False, ws='none', timeout_graceful_shutdown=2))
        task = asyncio.create_task(runner.serve(sockets=[listener]))

        async def request(method, path, payload=None, authenticated=True, headers=None):
            def send():
                actual = {'Content-Type': 'application/json', **(headers or {})}
                if authenticated:
                    actual['Authorization'] = f'Bearer {token}'
                with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=2)) as client:
                    client.request(method, path, payload, actual)
                    response = client.getresponse()
                    return response.status, json.loads(response.read()), response.getheader('Cache-Control')
            return await asyncio.to_thread(send)

        try:
            async with asyncio.timeout(8):
                while not runner.started:
                    if task.done():
                        await task
                        raise RuntimeError('Service exited before start')
                    await asyncio.sleep(.03)
                assert await request('GET', '/api/v1/health') == (200, {'count': 1}, 'no-store')
                assert (await request('GET', '/api/v1/health', authenticated=False))[:2] == (401, {'code': 'unauthorized'})
                assert (await request('GET', '/api/v1/health', headers={'Origin': 'http://example.invalid'}))[0] == 403
                assert (await request('GET', '/api/v1/health', headers={'Host': 'wrong.invalid'}))[0] == 403
                assert (await request('POST', '/api/v1/compat', '{"count": 2}'))[:2] == (200, {'count': 2})
                for invalid_payload in ('{"count":"2"}', '{"count":0}', '{', '{"count":1,"extra":2}'):
                    assert (await request('POST', '/api/v1/compat', invalid_payload))[:2] == (422, {'code': 'invalid_body'})
        finally:
            runner.should_exit = True
            await asyncio.wait_for(task, 5)
    with closing(socket.socket()) as probe:
        assert probe.connect_ex(('127.0.0.1', port)) != 0
    assert phases == ['startup', 'shutdown']
    return {'listen': '127.0.0.1', 'port': port, 'port_released': True, 'checks': 9, 'lifespan': phases}


def main():
    root, lock = Path(sys.argv[1]), Path(sys.argv[2])
    root.mkdir(exist_ok=False)
    installed = {}
    for pinned in lock.read_text(encoding='utf-8').splitlines():
        name, expected = pinned.split()[0].split('==')
        assert version(name) == expected
        installed[name] = expected
    native = [Path(module.__file__).resolve() for module in (greenlet_native, markup_native, pydantic_native)]
    assert all(path.is_relative_to(sys.prefix) and path.suffix == '.pyd' for path in native)
    assert greenlet.greenlet(lambda: 7).switch() == 7
    assert escape('<') == '&lt;' and markup_native._escape_inner('<') == '&lt;'
    assert ProbeBody.model_validate({'count': 3}).count == 3
    report = {'versions': installed, 'native': [str(path) for path in native], 'storage': storage(root),
              'loopback': asyncio.run(live_probe())}
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
