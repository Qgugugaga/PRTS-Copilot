"""Recheck and install only the two B4-approved fixed pure Python wheels."""
import json
import os

from audit_i1_python import METADATA, ORIGINALS, ROOT, Requirement, active_graph, inspect_wheel, sha, total
from i1_b1_probe import execute
from i1_b2_fix import review
from i1_install_core import EVIDENCE as CORE_EVIDENCE, VENV
from i1_b4_signature_inputs import DIR


def main():
    if json.loads((CORE_EVIDENCE / 'core-compat-retest.json').read_text(encoding='utf-8'))['exit'] != 0:
        raise ValueError('B2 real compatibility gate not passed')
    signatures = [json.loads(s) for s in (DIR / 'authenticode-embedded.jsonl').read_text(encoding='utf-8-sig').splitlines()]
    if len(signatures) != 44 or any(s['status'] != 'Valid' or not s['signerChain']['validAtAudit']
                                    or not s['timestampChain']['validAtAudit'] for s in signatures):
        raise ValueError('B4 Authenticode and independent embedded chain gate not passed')
    audit = json.loads((METADATA / 'pypi-lock.json').read_text(encoding='utf-8'))['selected']
    records = []
    for name in ('psycopg', 'tzdata'):
        fixed = audit[name]
        pin = review(name, fixed['version'])
        if pin['advisories'] or any(pin[k] != fixed[k] for k in ('sha256', 'bytes', 'file')):
            raise ValueError(f'Driver audit or security mismatch: {name}: {pin["advisories"]}')
        wheel = ORIGINALS / pin['file']
        if sha(wheel) != pin['sha256']:
            raise ValueError(f'Wheel digest mismatch: {name}')
        inspection = inspect_wheel(wheel, pin)
        if not inspection['notice_sha256'] or inspection['natives']:
            raise ValueError('Missing notice or unexpected native component in pure wheel')
        records.append({**pin, 'inspection': inspection})
    candidates = {r['name']: r for r in records}
    graph = active_graph(candidates, [Requirement('psycopg==3.3.4')], {k: r['version'] for k, r in candidates.items()})
    if graph.keys() != candidates.keys():
        raise ValueError('Driver installation does not match the exact approved closure')
    lock = ROOT / 'reports/I1/B4-driver-lock.txt'
    with lock.open('x', encoding='utf-8', newline='\n') as out:
        for row in records:
            out.write(f'{row["name"]}=={row["version"]} --hash=sha256:{row["sha256"]}\n')
    (DIR / 'driver-audit.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
    self_path = VENV / 'Scripts/python.exe'
    temp = DIR / 'tmp'
    temp.mkdir(exist_ok=False)
    env = dict(os.environ, TEMP=str(temp), TMP=str(temp))
    guard = lambda: total(DIR) + total(VENV) < 512 * 1024**2
    execute([self_path, '-I', '-B', '-m', 'pip', '--isolated', 'install', '--disable-pip-version-check', '--no-index',
             '--find-links', ORIGINALS, '--require-hashes', '--only-binary=:all:', '--require-virtualenv', '--no-cache-dir',
             '--no-compile', '-r', lock], 'driver-install', ROOT, env, guard=guard, evidence=DIR)
    print(execute([self_path, '-I', '-B', '-m', 'pip', '--isolated', 'check'], 'driver-check', ROOT, env,
                  guard=guard, evidence=DIR))


if __name__ == '__main__':
    main()
