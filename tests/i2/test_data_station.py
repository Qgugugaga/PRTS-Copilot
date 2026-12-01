"""T03 and T04: real local Core and isolated PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'services/core'))
from i1_verify_core_process import request  # noqa: E402
from i2_models import MAX_STATION_REQUEST_BYTES  # noqa: E402

CATALOG = json.loads(Path(__file__).with_name('fixtures').joinpath('catalog.json').read_bytes())


@contextmanager
def studio():
    token = secrets.token_urlsafe(32)
    with subprocess.Popen([sys.executable, '-I', '-B', str(ROOT / 'services/core/prts_core.py'),
                           '--postgres-i2-validation'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as core:
        try:
            core.stdin.write((token + '\n').encode())
            core.stdin.flush()
            with ThreadPoolExecutor(max_workers=1) as pool:
                line = pool.submit(core.stdout.readline)
                try:
                    address = json.loads(line.result(timeout=8))
                except TimeoutError:
                    core.stdin.close()
                    try:
                        core.wait(timeout=6)
                    except subprocess.TimeoutExpired:
                        core.terminate()
                    raise
            port = address['port']
            until = time.monotonic() + 18
            while request(port, '/api/v1/ready', token)[0] != 200:
                if time.monotonic() >= until:
                    raise RuntimeError('Isolated PostgreSQL did not reach ready')
                time.sleep(.1)
            yield port, token
        finally:
            if not core.stdin.closed:
                core.stdin.close()
            core.wait(timeout=22)
            if core.returncode != 0:
                raise RuntimeError(f'Core exit {core.returncode}: {core.stderr.read().decode(errors="replace")}')
            if core.stdout.read().strip() != b'STOPPED':
                raise RuntimeError('Core did not confirm a clean shutdown')


def call(endpoint, action, **payload):
    port, token = endpoint
    return request(port, '/api/v1/data', token, {'Content-Type': 'application/json'}, method='POST',
                   body=json.dumps({'action': action, **payload}, ensure_ascii=False).encode())


class StationTests(unittest.TestCase):
    def test_live_catalog_profile_and_restart(self):
        catalog = deepcopy(CATALOG)
        version = 'test-' + secrets.token_hex(4)
        catalog['version'] = version
        profile = {'schema_version': 1, 'profile_id': version, 'catalog_version': version,
                   'operators': [{'operator_id': 'op-river', 'ownership': 'owned', 'actual': {'skill_id': 'skill-river'},
                                  'recommended': {'module_id': 'module-river'}},
                                 {'operator_id': 'op-hill', 'ownership': 'unknown'}],
                   'presets': [{'name': '合成预设', 'operators': {'op-river': {'module_id': 'module-river'}}}]}
        with studio() as endpoint:
            port, token = endpoint
            self.assertEqual(request(port, '/api/v1/data', method='POST', body=b'{}')[0], 401)
            self.assertEqual(request(port, '/api/v1/data', token, {'Content-Type': 'text/plain'},
                                     method='POST', body=b'{}')[0], 415)
            self.assertEqual(request(port, '/api/v1/data', token, {'Origin': 'http://example.invalid'},
                                     method='POST', body=b'{}')[0], 403)
            over = MAX_STATION_REQUEST_BYTES + 1
            full, tail = divmod(over, 65536)
            self.assertEqual(request(port, '/api/v1/data', token, {'Content-Type': 'application/json'}, method='POST',
                                     chunks=[b' ' * 65536] * full + ([b' ' * tail] if tail else []))[0], 413)
            status, listing = call(endpoint, 'catalog_list')
            self.assertEqual(status, 200)
            active = listing['active']
            reference = 'cn-s1-notice-index-20261130'
            official = call(endpoint, 'catalog_search', version=reference, kind='operator', query='凛御')
            self.assertEqual(official[1]['entries'][0]['name'], '凛御银灰')
            detail = call(endpoint, 'catalog_detail', version=reference, entry_id='notice-op-01')[1]
            self.assertEqual(detail['source']['url'], 'https://ak.hypergryph.com/news/6239')
            self.assertIsNone(detail['entry']['official_id'])

            for key in ('name', 'links', 'source_id'):
                invalid = deepcopy(catalog)
                if key == 'name':
                    del invalid['entries'][0][key]
                else:
                    invalid['entries'][0][key] = ['missing'] if key == 'links' else 'missing'
                self.assertEqual(call(endpoint, 'catalog_import', catalog=invalid)[0], 422)
            self.assertEqual(call(endpoint, 'catalog_list')[1]['versions'], listing['versions'])
            self.assertEqual(call(endpoint, 'catalog_import', catalog=catalog)[0], 200)
            self.assertEqual(call(endpoint, 'catalog_import', catalog=catalog)[0], 200)
            changed = deepcopy(catalog)
            changed['label'] = '冲突内容'
            self.assertEqual(call(endpoint, 'catalog_import', catalog=changed)[0], 409)
            self.assertEqual(call(endpoint, 'catalog_switch', version=version, expected='not-active')[0], 409)
            self.assertEqual(call(endpoint, 'catalog_switch', version=version, expected=active)[1]['active'], version)
            found = call(endpoint, 'catalog_search', version=version, kind='operator', query='验收', tier=2,
                         profession='测试先锋', bond='测试盟约', trait='测试特质')[1]
            self.assertEqual([item['id'] for item in found['entries']], ['op-river'])
            self.assertEqual(sum(found['counts'].values()), 9)
            self.assertEqual(call(endpoint, 'catalog_search', version=version, kind='operator', tier=9)[1]['total'], 0)
            owned = call(endpoint, 'catalog_search', version=version, kind='operator', ownership='unknown',
                         ownership_by_id={'op-hill': 'not_owned'})[1]
            self.assertEqual([entry['id'] for entry in owned['entries']], ['op-river'])
            related = call(endpoint, 'catalog_detail', version=version, entry_id='weapon-test')[1]
            self.assertEqual({v['id'] for v in related['related']}, {'op-river', 'strategy-test'})
            self.assertEqual(call(endpoint, 'catalog_switch', version=active, expected=version)[1]['active'], active)

            missing = call(endpoint, 'profile_read', profile_id=version, catalog_version=version)[1]
            self.assertEqual(missing['profile']['operators'], [])
            self.assertEqual(missing['revision'], 0)
            preview = call(endpoint, 'profile_preview', profile=profile)[1]
            self.assertEqual(preview['operators']['added']['count'], 2)
            self.assertEqual(call(endpoint, 'profile_preview', profile={**profile, 'schema_version': True})[0], 422)
            self.assertEqual(call(endpoint, 'profile_save', profile=profile, revision=0)[1]['revision'], 1)
            self.assertEqual(call(endpoint, 'profile_save', profile=profile, revision=0)[0], 409)
            self.assertEqual(call(endpoint, 'profile_read', profile_id=version, catalog_version=active)[0], 409)

            edited = deepcopy(profile)
            edited['operators'][1]['ownership'] = 'not_owned'
            self.assertEqual(call(endpoint, 'profile_preview', profile=edited)[1]['operators']['changed']['items'],
                             ['op-hill'])
            for bad_option in ('skill-hill', 'module-river', 'missing'):
                invalid = deepcopy(edited)
                invalid['operators'][0]['actual']['skill_id'] = bad_option
                self.assertEqual(call(endpoint, 'profile_save', profile=invalid, revision=1)[0], 422)
            saved = call(endpoint, 'profile_read', profile_id=version, catalog_version=version)[1]
            self.assertEqual(saved['profile']['operators'][1], {'operator_id': 'op-hill'})
            self.assertEqual(saved['revision'], 1)
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: call(endpoint, 'profile_save', profile=edited, revision=1), range(2)))
            self.assertEqual(sorted(code for code, _ in results), [200, 409])
        with studio() as endpoint:
            restored = call(endpoint, 'profile_read', profile_id=version, catalog_version=version)[1]
            self.assertEqual(restored['revision'], 2)
            self.assertEqual(restored['profile']['operators'][1]['ownership'], 'not_owned')
            self.assertEqual(restored['profile']['operators'][0]['actual'], {'skill_id': 'skill-river'})
            self.assertEqual(restored['profile']['operators'][0]['recommended'], {'module_id': 'module-river'})
            self.assertEqual(restored['profile']['presets'], profile['presets'])


if __name__ == '__main__':
    unittest.main()
