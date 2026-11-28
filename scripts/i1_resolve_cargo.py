"""Resolve the desktop Cargo graph without building any desktop dependency."""
import sys
import tomllib

from audit_i1_python import METADATA, ROOT, total
from i1_b1_probe import execute
from i1_bootstrap_rust import PREFIX, PROBE, child_environment

CARGO_HOME = METADATA / 'b3-cargo-home'
PROJECT = ROOT / 'apps/desktop/src-tauri'
INDEX_BUDGET = 128 * 1024**2


def main():
    if not (PROBE / 'probe.json').is_file():
        raise RuntimeError('B1 toolchain probe must succeed before desktop resolution')
    for directory in (PROJECT, *PROJECT.parents, CARGO_HOME):
        for leaf in ('config', 'config.toml'):
            candidate = directory / leaf if directory == CARGO_HOME else directory / '.cargo' / leaf
            if candidate.exists():
                raise RuntimeError(f'Unreviewed Cargo configuration: {candidate}')
    environment = child_environment()
    environment.update(CARGO_HOME=str(CARGO_HOME), CARGO_REGISTRIES_CRATES_IO_PROTOCOL='sparse',
                       CARGO_HTTP_SSL_VERIFY='true', CARGO_NET_RETRY='1', CARGO_HTTP_TIMEOUT='20',
                       CARGO_HTTP_MULTIPLEXING='false', CARGO_LOG='cargo::sources::registry::http_remote=debug',
                       CARGO_NET_OFFLINE='false')
    cargo = PREFIX / 'bin/cargo.exe'
    offline = sys.argv[1:] == ['--offline']
    args = [cargo, 'generate-lockfile']
    if offline:
        args.append('--offline')
    execute(args, 'desktop-lock-offline' if offline else 'desktop-lock-http1', PROJECT, environment,
            timeout=220, guard=lambda: total(METADATA) < INDEX_BUDGET - 4 * 1024**2)
    lock = tomllib.loads((PROJECT / 'Cargo.lock').read_text(encoding='utf-8'))
    for row in lock['package']:
        if row.get('source') is None and row['name'] == 'prts-copilot-desktop':
            continue
        if row.get('source') != 'registry+https://github.com/rust-lang/crates.io-index' or not row.get('checksum'):
            raise RuntimeError(f'Unapproved Cargo source: {row}')
    print(f'Desktop lock verified: {len(lock["package"])} package rows; official registry only')


if __name__ == '__main__':
    main()
