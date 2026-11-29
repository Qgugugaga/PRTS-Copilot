"""Deploy only the approved B4 whitelist after signature and driver gates."""
import json
from pathlib import PurePosixPath
from zipfile import ZipFile

from audit_i1_python import CACHE, ORIGINALS, ROOT, sha, total
from i1_b4_signature_inputs import DIR
from i1_bootstrap_rust import GIB, available
from i1_plan_postgres import BASE, ZIP

INSTALL = CACHE.parent / 'pg-17.12-2'


def main():
    config = json.loads((ROOT / 'reports/I1/B4-postgres-whitelist.json').read_text(encoding='utf-8'))
    results = [json.loads(row) for row in (DIR / 'authenticode-embedded.jsonl').read_text(encoding='utf-8-sig').splitlines()]
    driver = json.loads((DIR / 'driver-check.json').read_text(encoding='utf-8'))
    pe_expected = {row['path']: row['sha256'] for row in config['files'] if row['path'] in config['pe']}
    if (len(results) != 44 or {x['path']: x['sha256'] for x in results} != pe_expected or driver['exit'] != 0
            or not all(x['status'] == 'Valid' and x['signerChain']['validAtAudit']
                       and x['timestampChain']['validAtAudit'] for x in results)):
        raise ValueError('B4 signature or driver gate failed before deployment')
    if INSTALL.exists() or available() < 3 * GIB // 2 or total(DIR) + config['expanded_bytes'] > 512 * 1024**2:
        raise RuntimeError('B4 destination or resource boundary')
    original = ORIGINALS / ZIP
    if sha(original) != config['archive_sha256']:
        raise ValueError('B4 ZIP SHA256 mismatch')
    INSTALL.mkdir()
    with ZipFile(original) as archive:
        for row in config['files']:
            if available() < GIB:
                raise RuntimeError('Memory protection interrupted the isolated deployment')
            name = row['path']
            leaf = INSTALL.joinpath(*PurePosixPath(name).parts)
            if not leaf.resolve().is_relative_to(INSTALL.resolve()):
                raise ValueError('Path escaped B4 installation root')
            leaf.parent.mkdir(parents=True, exist_ok=True)
            with leaf.open('xb') as out, archive.open(BASE + name) as source:
                while data := source.read(128 * 1024):
                    out.write(data)
            if leaf.stat().st_size != row['bytes'] or sha(leaf) != row['sha256']:
                raise ValueError(f'Deployed file differs: {name}')
    if total(INSTALL) != config['expanded_bytes']:
        raise ValueError('Deployment size differs from the approved whitelist')
    print(f'{len(config["files"])} verified files, {total(INSTALL)} bytes; no executables run by deploy')


if __name__ == '__main__':
    main()
