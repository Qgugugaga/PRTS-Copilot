"""Build one locked offline desktop dev binary after its I1 admission review."""
import argparse
import json
from pathlib import Path
import shutil
import stat
import subprocess
import time

from audit_i1_python import ROOT, sha, total
from i1_b1_probe import execute
from i1_bootstrap_rust import GIB, LINK, PREFIX, SDK, SDK_VERSION, TARGET, available, child_environment
from i1_desktop_inputs import LOCK, REPORTS, pe
from i1_resolve_cargo import CARGO_HOME, PROJECT

OUTPUT = ROOT / 'build/i1/desktop-dev'
LIMIT = 4 * GIB


def live_bytes(directory):
    size = 0
    for path in directory.rglob('*'):
        try:
            file = path.stat()
        except FileNotFoundError:
            # Cargo and rustc can remove a transient linker file during sampling.
            continue
        if stat.S_ISREG(file.st_mode):
            size += file.st_size
    return size


def main(run, clean_target=False):
    report = json.loads((REPORTS / 'B3-desktop-inputs.json').read_text(encoding='utf-8'))
    if not (REPORTS / 'B3-execution-review.md').is_file() or sha(PROJECT / 'Cargo.lock') != LOCK:
        raise ValueError('The fixed desktop execution review and Cargo lock are required')
    for item in report['tool_fingerprints']:
        if sha(Path(item['path'])) != item['sha256']:
            raise ValueError('A previously audited tool changed')
    for folder in (PROJECT, *PROJECT.parents, CARGO_HOME):
        config = folder if folder == CARGO_HOME else folder / '.cargo'
        if any((config / name).exists() for name in ('config', 'config.toml')):
            raise ValueError(f'Unexpected Cargo configuration: {config}')
    for folder in (PROJECT, PROJECT.parent / 'dist'):
        if folder.is_symlink() or folder.is_junction():
            raise ValueError(f'Unexpected link in app inputs: {folder}')
    static = [PROJECT.parent / 'dist/index.html', *(PROJECT.parent / 'dist/assets').glob('*')]
    local = [PROJECT / name for name in ('Cargo.toml', 'tauri.conf.json', 'build.rs',
                                         'capabilities/workbench.json', 'icons/icon.ico')]
    local.extend((PROJECT / 'src').glob('*.rs'))
    if len(static) < 3 or any(not p.is_file() or p.is_junction() or p.is_symlink() for p in static + local):
        raise ValueError('App or Vite inputs incomplete')
    if available() < GIB * 3 // 2 or shutil.disk_usage(ROOT).free < LIMIT:
        raise RuntimeError('Insufficient free space or physical memory for a desktop build')
    OUTPUT.mkdir(parents=True, exist_ok=True)
    tmp = OUTPUT / 'tmp'
    tmp.mkdir(exist_ok=True)
    target_dir = OUTPUT / ('clean-target' if clean_target else 'target')
    if clean_target and target_dir.exists():
        raise ValueError('The independent target must not already exist')
    env = child_environment()
    env.update(CARGO_HOME=str(CARGO_HOME), CARGO_TARGET_DIR=str(target_dir),
               TEMP=str(tmp), TMP=str(tmp), CARGO_REGISTRIES_CRATES_IO_PROTOCOL='sparse',
               CARGO_NET_OFFLINE='true', CARGO_BUILD_JOBS='1', CARGO_INCREMENTAL='0',
               CARGO_PROFILE_DEV_DEBUG='0', RUSTC=str(PREFIX / 'bin/rustc.exe'),
               CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER=str(LINK), CC=str(LINK.with_name('cl.exe')),
               CXX=str(LINK.with_name('cl.exe')), AR=str(LINK.with_name('lib.exe')),
               RC=str(SDK / 'bin' / SDK_VERSION / 'x64/rc.exe'))
    cargo = PREFIX / 'bin/cargo.exe'
    args = [cargo, 'build', '--locked', '--offline', '--target', TARGET, '--features', 'custom-protocol']
    label = f'cargo-debug-{run}'
    generated = PROJECT / 'gen'
    initial_bytes = total(OUTPUT) + total(generated)
    next_measurement = time.monotonic()

    def guard():
        nonlocal next_measurement
        now = time.monotonic()
        if now < next_measurement:
            return True
        next_measurement = now + 0.25
        return live_bytes(OUTPUT) + live_bytes(generated) < LIMIT

    if initial_bytes >= LIMIT:
        raise RuntimeError('No budget remains in the existing desktop build directory')
    if clean_target and initial_bytes + total(OUTPUT / 'target') + 256 * 1024**2 >= LIMIT:
        raise RuntimeError('The measured first target plus transient reserve exceeds the build budget')
    config = {'input_sha256': {str(p.relative_to(ROOT)): sha(p) for p in static + local}, 'env': env,
              'source_commit': subprocess.check_output(
                  ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'disk_budget_bytes': LIMIT, 'initial_build_bytes': initial_bytes,
              'started_unix': time.time()}
    with (OUTPUT / f'{label}-config.json').open('x', encoding='utf-8') as out:
        json.dump(config, out, indent=2)
    try:
        execute(args, label, PROJECT, env, timeout=900, guard=guard, evidence=OUTPUT,
                job_commit_limit=5 * GIB // 2)
    finally:
        (OUTPUT / f'{label}-size.txt').write_text(str(total(OUTPUT) + total(generated)), encoding='ascii')
    exe = target_dir / TARGET / 'debug/prts-copilot.exe'
    result = pe(exe)
    (OUTPUT / f'{label}-exe.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('run', type=int, choices=range(1, 100), metavar='RUN_NUMBER')
    cli.add_argument('--clean-target', action='store_true')
    options = cli.parse_args()
    main(options.run, options.clean_target)
