"""REVIEW-I2-0002. In-memory checks using the production catalog and profile models."""
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'services/core'))
sys.path.insert(0, str(ROOT / 'scripts'))

from pydantic import ValidationError
from i2_build_prts_catalog import parse_enemies, parse_equipment, parse_maps, parse_operators, parse_strategies  # noqa: E402
from i2_models import (Catalog, CatalogDetail, CatalogImport, CatalogSearch, MAX_CATALOG_BYTES,
                       MAX_PROFILE_BYTES, MAX_STATION_ENVELOPE_BYTES, MAX_STATION_REQUEST_BYTES, Profile)
from i2_station import StationError, detail, search, verify_profile
from prts_core import create_app


def compact(packet):
    return json.dumps(packet, ensure_ascii=False, separators=(',', ':')).encode()


def synthetic(entries):
    return {'schema_version': 1, 'season': 'standard-series-i', 'version': 'size-synthetic',
            'label': '合成规模核查', 'kind': 'synthetic',
            'sources': [{'id': 's', 'title': '合成', 'version': 'v1', 'rights': 'synthetic',
                         'basis': '独立生成的尺寸与关系测试'}], 'entries': entries}


def entry(kind, index, **fields):
    key = f'{kind}-{index:03}'
    return {'id': key, 'kind': kind, 'name': key, 'source_id': 's', **fields}


def build_sized_catalog(target_bytes: int, prefix: str = '') -> dict:
    entries = [entry('enemy', i, description='x') for i in range(1900)]
    packet = synthetic(entries)
    if prefix:
        entries[0]['description'] = prefix
    # Compute remaining UTF-8 byte budget using the exact same compact JSON serializer.
    delta = target_bytes - len(compact(packet))
    if delta < 0:
        raise ValueError(f'Prefix too large by {-delta} bytes')
    # Add space across entries[1:] so entry[0] keeps its exact prefix intact.
    span = len(entries) - 1
    per_entry, extra = divmod(delta + span, span)
    for idx, item in enumerate(entries[1:]):
        chinese, ascii_tail = divmod(per_entry + (idx < extra), 3)
        item['description'] = '测' * chinese + 'x' * ascii_tail
    assert len(compact(packet)) == target_bytes
    return packet


async def asgi_post(app, host: str, token: str, body: bytes):
    sent = []
    chunks = [body[i:i + 65536] for i in range(0, len(body), 65536)] or [b'']
    pos = 0

    async def receive():
        nonlocal pos
        if pos < len(chunks):
            chunk = chunks[pos]
            pos += 1
            return {'type': 'http.request', 'body': chunk, 'more_body': pos < len(chunks)}
        return {'type': 'http.disconnect'}

    async def send(event):
        sent.append(event)

    scope = {
        'type': 'http',
        'asgi': {'version': '3.0'},
        'http_version': '1.1',
        'method': 'POST',
        'path': '/api/v1/data',
        'raw_path': b'/api/v1/data',
        'query_string': b'',
        'headers': [
            (b'host', host.encode('ascii')),
            (b'authorization', b'Bearer ' + token.encode('ascii')),
            (b'content-type', b'application/json'),
            (b'content-length', str(len(body)).encode('ascii')),
        ],
    }
    await app(scope, receive, send)
    status = next(ev['status'] for ev in sent if ev['type'] == 'http.response.start')
    payload = b''.join(ev.get('body', b'') for ev in sent if ev['type'] == 'http.response.body')
    return status, json.loads(payload)


class _ReadyStubStorage:
    ready = True

    class stop:
        @staticmethod
        def is_set():
            return False

    async def operation(self, command, operation):
        if command == 'data_station' and isinstance(operation, CatalogImport):
            return {'version': operation.catalog.version, 'count': len(operation.catalog.entries)}
        raise RuntimeError('Unexpected operation')


class CatalogLimits(unittest.TestCase):
    def test_notice_sample(self):
        # T03-S01. Only source references are exercised here.
        catalog = Catalog.model_validate_json((ROOT / 'reports/I2/notice_sample_0002.json').read_bytes())
        self.assertEqual(catalog.kind, 'reference')
        for item in catalog.entries:
            row = detail(catalog, CatalogDetail(action='catalog_detail', version=catalog.version, entry_id=item.id))
            self.assertEqual(row['source']['rights'], 'citation')
            self.assertIsNone(row['entry']['official_id'])
        self.assertEqual({(e.kind, e.name) for e in catalog.entries}, {('operator', '温蒂'), ('enemy', '假想敌：鳍')})

    def test_representative_catalog(self):
        # T03-S02. Synthetic dimensions, no community records or asset files.
        weapons = [entry('weapon', i) for i in range(70)]
        options = [entry('skill', 0), entry('module', 0)]
        links = [item['id'] for item in options + weapons[:22]]
        operators = [entry('operator', i, bonds=[f'bond-{i % 10}']) for i in range(143)]
        operators[0]['links'] = links
        packet = synthetic(operators + weapons + options)
        catalog = Catalog.model_validate(packet)
        kwargs = {'action': 'catalog_search', 'version': catalog.version, 'kind': 'operator'}
        first = search(catalog, CatalogSearch(**kwargs))
        self.assertEqual((first['total'], len(first['facets']['bonds'])), (143, 10))
        self.assertEqual(len(search(catalog, CatalogSearch(**kwargs, page=5))['entries']), 23)
        self.assertEqual(search(catalog, CatalogSearch(**kwargs, bond='bond-0'))['total'], 15)

        def lookup(key):
            return detail(catalog, CatalogDetail(action='catalog_detail', version=catalog.version, entry_id=key))

        op = lookup('operator-000')
        self.assertEqual(op['related_count'], 24)
        self.assertEqual([e['id'] for e in op['options']['skill']], ['skill-000'])
        self.assertEqual([e['id'] for e in lookup('skill-000')['related']], ['operator-000'])
        self.assertEqual(lookup('weapon-000')['options'], {})
        operators[0]['links'] = links + ['weapon-022']
        with self.assertRaises(ValidationError):
            Catalog.model_validate(packet)

    def test_profile_limits(self):
        # T04-S01. Exercise owned/actual and an incoming-only skill relationship.
        operators = [entry('operator', i, links=['skill-000']) for i in range(400)]
        skills = [entry('skill', 0), entry('skill', 1, links=['operator-000'])]
        catalog = Catalog.model_validate(synthetic(operators + skills))
        rows = [{'operator_id': item['id'], 'ownership': 'owned', 'actual': {'skill_id': 'skill-000'}}
                for item in operators]
        packet = {'schema_version': 1, 'profile_id': 's', 'catalog_version': catalog.version, 'operators': rows, 'presets': []}
        profile = Profile.model_validate(packet)
        verify_profile(profile, catalog)
        self.assertLessEqual(len(compact(packet)), MAX_PROFILE_BYTES)
        rows[0]['actual']['skill_id'] = 'skill-001'
        with self.assertRaises(StationError) as ctx:
            verify_profile(Profile.model_validate(packet), catalog)
        self.assertEqual(ctx.exception.code, 'invalid_loadout')
        rows[0]['actual']['skill_id'] = 'skill-000'
        with self.assertRaises(ValidationError):
            Profile.model_validate({**packet, 'operators': [{'operator_id': str(i)} for i in range(401)]})
        for row in rows:
            row['recommended'] = {'skill_id': 'skill-000'}
        representative = Profile.model_validate({**packet, 'operators': rows[:143]})
        verify_profile(representative, catalog)
        self.assertGreater(len(compact(packet)), MAX_PROFILE_BYTES)
        with self.assertRaisesRegex(ValidationError, 'Profile exceeds export limit'):
            Profile.model_validate(packet)

    def test_catalog_transport_boundary(self):
        # T03-S03. Verify exact 2 MiB boundary across ASCII, Chinese, escaped chars, frontend, Rust, and ASGI gate.
        import asyncio
        self.assertEqual(MAX_STATION_ENVELOPE_BYTES, 64)
        self.assertEqual(MAX_STATION_REQUEST_BYTES, MAX_CATALOG_BYTES + 64)

        core_rs = (ROOT / 'apps/desktop/src-tauri/src/core.rs').read_text(encoding='utf-8')
        station_tsx = (ROOT / 'apps/desktop/src/station.tsx').read_text(encoding='utf-8')
        self.assertRegex(core_rs, r'const MAX_CATALOG_BYTES:\s*usize\s*=\s*2 \* 1024 \* 1024;')
        self.assertRegex(core_rs, r'const MAX_STATION_ENVELOPE_BYTES:\s*usize\s*=\s*64;')
        self.assertRegex(station_tsx, r'const MAX_CATALOG_BYTES = 2 \* 1024 \* 1024;')
        self.assertRegex(station_tsx, r'const MAX_STATION_ENVELOPE_BYTES = 64;')

        token = secrets.token_urlsafe(32)
        app = create_app(token.encode('ascii'), 54321, storage=_ReadyStubStorage(), station=True)
        host = '127.0.0.1:54321'

        # Exact 2 MiB catalog containing Chinese UTF-8 + quotes, backslashes, newlines, tabs, control chars.
        escaped_prefix = '中文"\\\n\t\x1f测试'
        packet = build_sized_catalog(MAX_CATALOG_BYTES, prefix=escaped_prefix)
        Catalog.model_validate(packet)
        envelope = compact({'action': 'catalog_import', 'catalog': packet})
        self.assertEqual(len(envelope) - MAX_CATALOG_BYTES, 38)
        self.assertLessEqual(len(envelope), MAX_STATION_REQUEST_BYTES)

        status, body = asyncio.run(asgi_post(app, host, token, envelope))
        self.assertEqual(status, 200)
        self.assertEqual(body, {'version': 'size-synthetic', 'count': 1900})

        # Cross-check JS JSON.stringify byte length when Node is installed.
        if shutil.which('node'):
            js = ('const chunks=[];process.stdin.on("data",d=>chunks.push(d));'
                  'process.stdin.on("end",()=>{const c=JSON.parse(Buffer.concat(chunks).toString("utf8"));'
                  'const p=JSON.stringify({action:"catalog_import",catalog:c});'
                  'process.stdout.write(String(Buffer.byteLength(p)));});')
            out = subprocess.check_output(['node', '-e', js], input=compact(packet))
            self.assertEqual(int(out), len(envelope))

        # 1 byte over MAX_CATALOG_BYTES: passes HTTP body envelope limit, rejected by Catalog model (422).
        over_catalog = build_sized_catalog(MAX_CATALOG_BYTES + 1, prefix=escaped_prefix)
        with self.assertRaisesRegex(ValidationError, 'Catalog exceeds storage limit'):
            Catalog.model_validate(over_catalog)
        over_catalog_env = compact({'action': 'catalog_import', 'catalog': over_catalog})
        self.assertLessEqual(len(over_catalog_env), MAX_STATION_REQUEST_BYTES)
        status, body = asyncio.run(asgi_post(app, host, token, over_catalog_env))
        self.assertEqual(status, 422)
        self.assertEqual(body['code'], 'invalid_request')

        # Exact MAX_STATION_REQUEST_BYTES raw body passes 413 gate (fails 422 schema), +1 byte gets 413.
        status_exact, _ = asyncio.run(asgi_post(app, host, token, b' ' * (MAX_STATION_REQUEST_BYTES - 2) + b'{}'))
        self.assertEqual(status_exact, 422)
        status_over, body_over = asyncio.run(asgi_post(app, host, token, b' ' * (MAX_STATION_REQUEST_BYTES + 1)))
        self.assertEqual(status_over, 413)
        self.assertEqual(body_over['code'], 'request_too_large')

    def test_prts_builder_and_local_package(self):
        # Verify the PRTS S1 builder handles synthetic HTML cleanly and separates CC data from official IDs.
        op_html = (
            '<table><tr><th>Ⅰ阶</th></tr><tr><td>h</td></tr>'
            '<tr><td><a href="/w/折桠" title="折桠"></a><img src="图标_职业_重装.png" /></td>'
            '<td><img src="卫戍协议_盟约_乌萨斯.png" /></td><td>持续叠加 示例</td></tr></table>'
        )
        eq_html = '<table><tr><th>Ⅰ阶 等阶</th><th>维式重锤</th></tr><tr><td>h</td></tr><tr><td>1</td></tr></table>'
        st_html = '<table><tr><th>阿米娅 发起 【众志合一】</th></tr><tr><td>初始生命值 25</td></tr></table>'
        bf_html = '<h2 id="#01"></h2><ul><li>极速模拟 标准模拟</li></ul>'
        en_html = '<table><tr><td><a href="/w/假想敌：鳍" title="假想敌：鳍"></a></td></tr></table>'
        ops = parse_operators(op_html)
        self.assertEqual(len(ops), 1)
        self.assertEqual(ops[0]['profession'], '重装')
        self.assertEqual(ops[0]['bonds'], ['乌萨斯'])
        self.assertEqual(ops[0]['traits'], ['持续叠加'])
        self.assertEqual(len(parse_equipment(eq_html)), 1)
        strats = parse_strategies(st_html, {ops[0]['name']: ops[0]['id']})
        self.assertEqual(strats[0]['name'], '众志合一')
        self.assertEqual(len(parse_maps(bf_html)), 1)
        self.assertEqual(len(parse_enemies(en_html, '')), 1)

        local_pkg = ROOT / 'data/i2/prts-s1-cc-20261201.json'
        if local_pkg.is_file():
            catalog = Catalog.model_validate_json(local_pkg.read_bytes())
            self.assertEqual(catalog.kind, 'curated')
            self.assertTrue(all(s.rights == 'licensed' and 'creativecommons.org/licenses/by-nc-sa/4.0/' in s.basis
                                for s in catalog.sources))
            self.assertTrue(all(e.official_id is None for e in catalog.entries))
            res = search(catalog, CatalogSearch(action='catalog_search', version=catalog.version, kind='operator'))
            self.assertEqual(res['counts']['operator'], 143)
            self.assertEqual(res['counts']['weapon'], 70)
            self.assertEqual(res['counts']['strategy'], 61)
            self.assertEqual(res['counts']['map'], 10)
            self.assertEqual(res['counts']['enemy'], 194)
