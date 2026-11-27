"""Offline checks using existing pip vendored packaging; no candidate imports."""
import json, platform
from pathlib import Path
from pip._vendor.packaging.markers import default_environment
from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.specifiers import SpecifierSet
from pip._vendor.packaging.tags import sys_tags
from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parents[2]
audit = json.loads((ROOT / 'reports/I0/wheel-audit-0001.json').read_text(encoding='utf-8'))
models = json.loads((ROOT / 'reports/I0/model-download-candidates-0001.json').read_text(encoding='utf-8'))['models']
packages = {canonicalize_name(p['name']): p for p in audit['packages']}
errors = list(audit['errors'])
active = []
tags = set(sys_tags())
env = default_environment()
env['extra'] = ''
if len(packages) != 21:
    errors.append('Expected 21 packages')
for name, p in packages.items():
    if canonicalize_name(p['metadata_name']) != name or p['metadata_version'] != p['version']:
        errors.append('Metadata identity mismatch: ' + name)
    if not (parse_wheel_filename(p['filename'])[3] & tags):
        errors.append('Incompatible wheel: ' + name)
    if p['requires_python'] and platform.python_version() not in SpecifierSet(p['requires_python']):
        errors.append('Requires-Python mismatch: ' + name)
    if p['record_crc_status'] != 'Pass' or p['pth_files']:
        errors.append('RECORD/CRC or unexpected pth: ' + name)
    for raw in p['requires_dist']:
        r = Requirement(raw)
        if r.marker and not r.marker.evaluate(env):
            continue
        dep = packages.get(canonicalize_name(r.name))
        ok = dep is not None and dep['version'] in r.specifier and not r.url and not r.extras
        active.append({'package': name, 'requirement': raw, 'status': 'Pass' if ok else 'Fail'})
        if not ok:
            errors.append('Unresolved requirement: ' + raw)
actual = packages.get('rapidocr', {}).get('models', [])
expected = {m['sha256'] for m in models}
model_ok = len(actual) == 3 and {m['sha256'] for m in actual} == expected
if not model_ok:
    errors.append('Bundled model mismatch')
result = {'date': '2026-11-27', 'kind': 'actual_wheel_static_check',
          'python': platform.python_version(), 'environment': env, 'package_count': len(packages),
          'bytes': sum(p['bytes'] for p in packages.values()), 'requirements': active,
          'bundled_models': actual, 'model_hash_match': model_ok, 'errors': errors,
          'status': 'Fail' if errors else 'Pass', 'imports_and_inference': 'Not Run'}
(ROOT / 'reports/I0/wheel-check-0001.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'packages': len(packages), 'active_requirements': len(active), 'errors': errors}))
raise SystemExit(bool(errors))
