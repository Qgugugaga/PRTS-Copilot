"""Run the approved npm installation and two explicit frontend build commands."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from audit_i1_python import CACHE, ORIGINALS, ROOT, sha, total
from i1_b1_probe import execute

WORK = ROOT / 'apps/desktop'
NODE = Path(r'C:\Program Files\nodejs\node.exe')
NPM = NODE.parent / 'node_modules/npm/bin/npm-cli.js'
EVIDENCE = CACHE.parent / 'b3-frontend'
LIMIT = 512 * 1024**2


def verify():
    audited = json.loads((ROOT / 'reports/I1/B3-npm-win-x64-evidence.json').read_text(encoding='utf-8'))
    manifest = json.loads((WORK / 'package.json').read_text(encoding='utf-8'))
    lock = json.loads((WORK / 'package-lock.json').read_text(encoding='utf-8'))
    if (manifest.get('scripts') or manifest['overrides'] != {'rolldown': '1.2.18'}
            or any(manifest[k] != lock['packages'][''][k] for k in ('dependencies', 'devDependencies'))
            or len(audited['entries']) != 27 or sha(WORK / 'package-lock.json') != audited['package_lock_sha256']):
        raise ValueError('Frontend manifest differs from the package audit')
    for item in audited['entries']:
        path = ORIGINALS / item['file']
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha512').hexdigest() != item['digest']:
                raise ValueError(f'Package differs: {item["file"]}')
        if item['integrity'] != lock['packages'][item['declared_in_lock_at']]['integrity']:
            raise ValueError('SRI differs from lock')
        if not any(s['cryptographicValid'] for s in item['signature_verification']):
            raise ValueError('Missing valid registry signature')
    return {'manifest_sha256': sha(WORK / 'package.json'), 'lock_sha256': sha(WORK / 'package-lock.json'),
            'target_archives_verified': 27}


def main(action):
    verify_result = verify()
    EVIDENCE.mkdir(exist_ok=True)
    temp = EVIDENCE / 'tmp'
    temp.mkdir(exist_ok=True)
    cache = CACHE / 'b3-npm-offline-cache-retry'
    env = {'SystemRoot': os.environ['SystemRoot'], 'PATH': str(NODE.parent) + os.pathsep + os.environ['SystemRoot'] + r'\System32',
           'TEMP': str(temp), 'TMP': str(temp), 'NPM_CONFIG_USERCONFIG': str(EVIDENCE / 'user.npmrc'),
           'NPM_CONFIG_GLOBALCONFIG': str(EVIDENCE / 'global.npmrc'), 'NPM_CONFIG_LOGS_MAX': '0',
           'NPM_CONFIG_OFFLINE': 'true', 'NPM_CONFIG_IGNORE_SCRIPTS': 'true', 'NPM_CONFIG_FUND': 'false',
           'NPM_CONFIG_AUDIT': 'false', 'NPM_CONFIG_UPDATE_NOTIFIER': 'false'}
    guard = lambda: sum(total(WORK / name) for name in ('node_modules', 'dist')) + total(EVIDENCE) < LIMIT
    if action == 'install':
        if (WORK / 'node_modules').exists() or not (cache / '_cacache').is_dir():
            raise ValueError('Expected a fresh frontend and verified cache')
        (EVIDENCE / 'preflight.json').write_text(json.dumps(verify_result, indent=2), encoding='utf-8')
        execute([NODE, NPM, 'ci', '--offline', '--ignore-scripts', '--cache', cache], 'npm-ci', WORK, env,
                guard=guard, evidence=EVIDENCE)
    else:
        execute([NODE, WORK / 'node_modules/typescript/bin/tsc', '--noEmit'], f'tsc-{action}', WORK, env,
                guard=guard, evidence=EVIDENCE)
        execute([NODE, WORK / 'node_modules/vite/bin/vite.js', 'build'], f'vite-{action}', WORK, env,
                guard=guard, evidence=EVIDENCE)
    print(json.dumps({**verify_result, 'node_modules': total(WORK / 'node_modules'), 'dist': total(WORK / 'dist')}))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=('install', 'build', 'workbench', 'workbench-retest', 'preview-build',
                                       'desktop-shell', 'desktop-core', 'desktop-postgres', 'desktop-final'))
    main(cli.parse_args().action)
