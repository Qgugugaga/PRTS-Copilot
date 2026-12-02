"""REVIEW-I2-0002/0003. In-memory, ASGI boundary, CR-I2-001 identity, and separated package checks."""
import asyncio
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
LOCAL_PKG = ROOT / 'data/i2/prts-s1-cc-20261201.json'
sys.path.insert(0, str(ROOT / 'services/core'))
sys.path.insert(0, str(ROOT / 'scripts'))

from pydantic import ValidationError
from i2_build_prts_catalog import (  # noqa: E402
    IdentityRegistry,
    build_package,
    parse_enemies,
    parse_equipment,
    parse_maps,
    parse_operators,
    parse_strategies,
)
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

        # Input with explicit defaults (official_id=null, bonds=[], traits=[], links=[]) near file limit:
        # stored model shrinks via exclude_defaults=True, while request stays bounded within MAX_STATION_REQUEST_BYTES.
        explicit_packet = build_sized_catalog(MAX_CATALOG_BYTES - 512, prefix=escaped_prefix)
        explicit_packet['entries'][0].update({'official_id': None, 'bonds': [], 'traits': [], 'links': []})
        explicit_env = compact({'action': 'catalog_import', 'catalog': explicit_packet})
        self.assertLessEqual(len(explicit_env), MAX_STATION_REQUEST_BYTES)
        status_exp, body_exp = asyncio.run(asgi_post(app, host, token, explicit_env))
        self.assertEqual(status_exp, 200)
        self.assertEqual(body_exp['count'], 1900)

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

    def test_prts_builder_and_identity_registry(self):
        # Verify synthetic HTML parsing (explicit tier, section boundary) and CR-I2-001 stable identity rules.
        op_html = (
            '<table><tr><th>Ⅰ 阶干员</th></tr><tr><td>h</td></tr>'
            '<tr><td><a href="/w/折桠" title="折桠"></a><img src="图标_职业_重装.png" /></td>'
            '<td><img src="卫戍协议_盟约_乌萨斯.png" /></td><td>持续叠加 示例</td></tr></table>'
        )
        eq_html = '<table><tr><th>Ⅰ阶 等阶</th><th>维式重锤 不会合并为进阶品质</th></tr><tr><td>h</td></tr><tr><td>1</td></tr></table>'
        st_html = '<table><tr><th>折桠 发起 【示例策略】</th></tr><tr><td>初始生命值 25</td></tr></table>'
        bf_html = '<h2 id="#01">#01</h2><ul><li>极速模拟 标准模拟</li></ul><h2 id="#02">#02</h2><ul><li>险境模拟</li></ul>'
        en_html = '<table><tr><td><a href="/w/假想敌：鳍" title="假想敌：鳍"></a></td></tr></table>'
        bd_html = '<table><tr><th>乌萨斯 3</th></tr><tr><td>e</td></tr><tr><td>m</td></tr><tr><td><a title="折桠"></a></td></tr></table>'

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / 'cache'
            out = root / 'out'
            cache.mkdir()
            for name, content in (('operators', op_html), ('equipment', eq_html), ('strategies', st_html),
                                  ('battlefields', bf_html), ('enemies', en_html), ('bonds', bd_html), ('main', '')):
                (cache / f'{name}.html').write_text(content, encoding='utf-8')

            _, _, first = build_package(cache, out, 'v1')
            _, _, second = build_package(cache, out, 'v1')
            self.assertEqual(first['sha256'], second['sha256'])
            self.assertEqual(first['notice_sha256'], second['notice_sha256'])

            reg = IdentityRegistry.load(out / 'identity_map.json')
            op_id = reg.resolve('operator', '折桠', 'prts-operators', 'v1')
            self.assertEqual(op_id, 'prts-op-2b73790620')

            # Name change via alias preserves project_id and keeps saved Profile valid across catalog versions.
            target_rec = next(r for r in reg.records if r['project_id'] == op_id)
            target_rec['aliases'].append('折桠-修订名')
            reg_reloaded = IdentityRegistry(reg.records)
            self.assertEqual(reg_reloaded.resolve('operator', '折桠-修订名', 'prts-operators', 'v2'), op_id)

            # Same name in different variant produces distinct non-colliding ID; forced hash collision disambiguates.
            v2_id = reg_reloaded.resolve('operator', '折桠', 'prts-operators', 'v2', variant='standard-series-ii')
            self.assertNotEqual(v2_id, op_id)
            colliding = IdentityRegistry([{
                'project_id': 'prts-op-9e6a8d3c9b',
                'namespace': 'prts-copilot',
                'kind': 'operator',
                'canonical_name': '占位甲',
                'variant': 'standard-series-i',
                'aliases': [],
                'legacy_ids': [],
                'official_id': None,
                'source_id': 'prts-operators',
                'first_version': 'v1',
                'last_version': 'v1',
            }])
            from hashlib import sha256
            target_hash = sha256('艾丝黛尔'.encode('utf-8')).hexdigest()[:10]
            colliding._by_id[f'prts-op-{target_hash}'] = colliding.records[0]
            disambiguated = colliding.resolve('operator', '艾丝黛尔', 'prts-operators', 'v2')
            self.assertTrue(disambiguated.startswith(f'prts-op-{target_hash}-'))

            # Cross-version profile continuity across renamed operator entry.
            cat_v2 = Catalog.model_validate({
                'schema_version': 1, 'season': 'standard-series-i', 'version': 'v2', 'label': 'v2', 'kind': 'curated',
                'sources': [{'id': 'prts-operators', 'title': 'PRTS', 'version': 'v2', 'rights': 'licensed', 'basis': 'CC BY-NC-SA 4.0'}],
                'entries': [{'id': op_id, 'kind': 'operator', 'name': '折桠-修订名', 'source_id': 'prts-operators'}],
            })
            prof = Profile.model_validate({'schema_version': 1, 'profile_id': 'p1', 'catalog_version': 'v2',
                                           'operators': [{'operator_id': op_id, 'ownership': 'owned'}], 'presets': []})
            verify_profile(prof, cat_v2)

    def test_prts_loadouts_keep_archive_and_selectable_links_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reg = IdentityRegistry()
            owner = reg.resolve('operator', '测试甲', 's', 'base')
            other = reg.resolve('operator', '测试乙', 's', 'base')
            base = synthetic([{'id': owner, 'name': '测试甲', 'kind': 'operator', 'source_id': 's'},
                              {'id': other, 'name': '测试乙', 'kind': 'operator', 'source_id': 's'}])
            base.update(version='base', kind='curated')
            base['sources'][0]['rights'] = 'local'
            for kind in ('weapon', 'strategy', 'map', 'enemy'):
                key = reg.resolve(kind, kind, 's', 'base')
                base['entries'].append({'id': key, 'name': kind, 'kind': kind, 'source_id': 's'})
            old_map = root / 'seed.json'
            old_map.write_bytes(reg.encode())
            old_package = root / 'base.json'
            old_package.write_bytes(compact(base))
            facts = root / 'facts.json'
            evidence = {'id': 'selection', 'title': '合成可选证据', 'version': 'v1',
                        'rights': 'local', 'basis': '专用于单元测试'}
            skill = {'kind': 'skill', 'operator_id': owner, 'code': 'S1', 'name': '同名选项', 'source_id': 's'}
            module = {**skill, 'kind': 'module', 'selection_source_id': 'selection',
                      'initial_inapplicable_source_id': 'selection'}
            options = [skill, {**skill, 'operator_id': other}, module]

            def build(target, rows):
                facts.write_bytes(compact({'season': base['season'], 'sources': [evidence], 'options': rows}))
                return build_package(root, root / target, 'v2', old_map, base_package=old_package, loadouts=facts)

            path, notice, first = build('first', options)
            self.assertEqual(build('first', options)[2], first)
            self.assertEqual(build('second', options)[2], first)
            self.assertEqual((root / 'second/identity_map.json').read_bytes(),
                             (root / 'first/identity_map.json').read_bytes())
            self.assertEqual(first['counts'], {'operator': 2, 'skill': 2, 'module': 1, 'weapon': 1,
                                               'strategy': 1, 'map': 1, 'enemy': 1})
            self.assertIn('selection', notice.read_text(encoding='utf-8'))
            catalog = Catalog.model_validate_json(path.read_bytes())
            options_by_kind = [item for item in catalog.entries if item.kind in ('skill', 'module')]
            own_skill, other_skill, own_module = options_by_kind
            self.assertNotEqual(own_skill.id, other_skill.id)
            self.assertEqual(own_skill.links, [owner])
            self.assertEqual(other_skill.links, [other])
            self.assertIn('Unknown', own_skill.description)
            self.assertIn('初始状态不适用', own_module.description)
            query = CatalogDetail(action='catalog_detail', version='v2', entry_id=owner)
            details = detail(catalog, query)
            self.assertEqual(details['options']['skill'], [])
            self.assertEqual([row['id'] for row in details['options']['module']], [own_module.id])
            config = {'operator_id': owner, 'ownership': 'owned', 'actual': {'module_id': own_module.id}}
            profile = {'schema_version': 1, 'profile_id': 'fixture', 'catalog_version': 'v2',
                       'operators': [config], 'presets': []}
            verify_profile(Profile.model_validate(profile), catalog)
            for invalid in ({**config, 'operator_id': other},
                            {**config, 'recommended': {'skill_id': own_skill.id}}):
                with self.assertRaises(StationError):
                    verify_profile(Profile.model_validate({**profile, 'operators': [invalid]}), catalog)
            stored = IdentityRegistry.load(root / 'first/identity_map.json')
            self.assertEqual(stored.resolve('module', '改名', 's', 'v3', operator_id=owner, option_code='s1'),
                             own_module.id)
            self.assertEqual(own_module.id,
                             reg.resolve('module', '从空表重新命名', 's', 'v3', operator_id=owner, option_code='s1'))
            self.assertEqual(json.loads(old_package.read_bytes()), base)
            self.assertEqual(len(json.loads(old_map.read_bytes())['records']), len(base['entries']))
            for invalid, message in (
                    ([{**skill, 'operator_id': 'absent'}], 'Unknown operator'),
                    ([{**skill, 'selection_source_id': 'absent'}], 'separate evidence'),
                    ([{**skill, 'selection_source_id': 's'}], 'separate evidence'),
                    ([{**skill, 'initial_inapplicable_source_id': 'selection'}], 'sourced module'),
                    ([skill, {**skill, 'code': 's1', 'name': '同槽改名'}], 'Duplicate option identity')):
                with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                    build('invalid', invalid)
                self.assertFalse((root / 'invalid').exists())
            with self.assertRaisesRegex(ValueError, 'existing snapshot'):
                build('first', [{**skill, 'name': '不同内容'}])

    @unittest.skipUnless(LOCAL_PKG.is_file(), 'Local PRTS CC BY-NC-SA package not present in this checkout')
    def test_real_prts_local_package_and_asgi_import(self):
        # Strictly separated real local package check (never silently passes when package is absent).
        raw = LOCAL_PKG.read_bytes()
        catalog = Catalog.model_validate_json(raw)
        self.assertEqual(catalog.kind, 'curated')
        self.assertTrue(all(s.rights == 'licensed' and 'creativecommons.org/licenses/by-nc-sa/4.0/' in s.basis
                            for s in catalog.sources))
        self.assertTrue(all(e.official_id is None for e in catalog.entries))
        res = search(catalog, CatalogSearch(action='catalog_search', version=catalog.version, kind='operator'))
        self.assertEqual(res['counts'], {'operator': 143, 'skill': 0, 'module': 0, 'weapon': 70,
                                         'strategy': 61, 'map': 10, 'enemy': 194})

        token = secrets.token_urlsafe(32)
        app = create_app(token.encode('ascii'), 54321, storage=_ReadyStubStorage(), station=True)
        envelope = compact({'action': 'catalog_import', 'catalog': json.loads(raw)})
        status, body = asyncio.run(asgi_post(app, '127.0.0.1:54321', token, envelope))
        self.assertEqual(status, 200)
        self.assertEqual(body, {'version': catalog.version, 'count': 478})
