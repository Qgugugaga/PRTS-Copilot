"""Install only the approved, freshly audited B2 wheel closure."""
import json
import os
from pathlib import Path

from audit_i1_python import CACHE, ORIGINALS, ROOT, sha, total
from i1_b1_probe import execute

BASE = Path(r'D:\Program Files\Python3.14.0\python.exe')
VENV = ROOT / '.venv-i1-core'
EVIDENCE = CACHE.parent / 'b2-install'


def main():
    report = json.loads((ROOT / 'reports/I1/B2-fix-wheel-evidence.json').read_text(encoding='utf-8'))
    lock = ROOT / 'reports/I1/B2-execution-lock.txt'
    wheels = report['archives']
    expected = {f'{r["name"]}=={r["version"]} --hash=sha256:{r["sha256"]}' for r in wheels}
    actual = lock.read_text(encoding='utf-8').splitlines()
    if (len(expected) != 19 or len(actual) != 19 or set(actual) != expected or VENV.exists()
            or report['deployment_conservative_bytes'] >= 256 * 1024**2
            or any(r['advisories'] or sha(ORIGINALS / r['file']) != r['sha256'] for r in wheels)):
        raise ValueError('B2 wheel admissibility or empty environment gate failed')
    EVIDENCE.mkdir(exist_ok=False)
    temp = EVIDENCE / 'tmp'
    temp.mkdir()
    env = {'SystemRoot': os.environ['SystemRoot'], 'PATH': str(BASE.parent) + os.pathsep + os.environ['SystemRoot'] + r'\System32',
           'TEMP': str(temp), 'TMP': str(temp)}
    guard = lambda: total(VENV) + total(EVIDENCE) < 256 * 1024**2
    execute([BASE, '-I', '-B', '-m', 'venv', VENV], 'venv', ROOT, env, guard=guard, evidence=EVIDENCE)
    python = VENV / 'Scripts/python.exe'
    if 'include-system-site-packages = false' not in (VENV / 'pyvenv.cfg').read_text(encoding='utf-8'):
        raise ValueError('System site-packages inherited by B2')
    execute([python, '-I', '-B', '-m', 'pip', '--isolated', 'install', '--disable-pip-version-check', '--no-index',
             '--find-links', ORIGINALS, '--require-hashes', '--only-binary=:all:', '--require-virtualenv', '--no-cache-dir',
             '--no-compile', '-r', lock], 'pip-install', ROOT, env, guard=guard, evidence=EVIDENCE)
    execute([python, '-I', '-B', '-m', 'pip', '--isolated', 'check'], 'pip-check', ROOT, env,
            guard=guard, evidence=EVIDENCE)
    print(f'B2 offline installation and pip check passed; environment bytes {total(VENV)}')


if __name__ == '__main__':
    main()
