"""Summarize measured I1 desktop resource and persistence results."""
import argparse
from hashlib import file_digest
import json
from math import ceil
from pathlib import PureWindowsPath
from statistics import median

from i1_validate_desktop import WORK

ROLES = {'prts-copilot.exe': 'desktop', 'msedgewebview2.exe': 'webview2',
         'python.exe': 'core', 'postgres.exe': 'postgres', 'pg_ctl.exe': 'postgres'}


def summary(values):
    data = sorted(values)
    if not data:
        return None
    return {'n': len(data), 'p50': median(data), 'p95': data[ceil(.95 * len(data)) - 1], 'max': data[-1]}


def report(folder):
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    recording = folder / 'samples.jsonl'
    with recording.open('rb') as stream:
        digest = file_digest(stream, 'sha256').hexdigest()
    rows = [json.loads(line) for line in recording.read_text(encoding='utf-8').splitlines()]
    private_by_role = {role: [] for role in (*dict.fromkeys(ROLES.values()), 'other_owned')}
    seen_names = set()
    for row in rows:
        sums = dict.fromkeys(private_by_role, 0)
        for item in row['processes']:
            name = PureWindowsPath(item['path']).name.lower()
            seen_names.add(name)
            sums[ROLES.get(name, 'other_owned')] += item['private_bytes'] or 0
        for role, private in sums.items():
            private_by_role[role].append(private)
    differences, cpu = [], []
    for previous, current in zip(rows, rows[1:]):
        prior = {(p['pid'], p['created']): p['cpu_100ns'] for p in previous['processes']}
        dt = current['elapsed_s'] - previous['elapsed_s']
        differences.append(dt)
        if dt > 0:
            ticks = sum(max(0, p['cpu_100ns'] - prior[(p['pid'], p['created'])])
                        for p in current['processes'] if (p['pid'], p['created']) in prior)
            cpu.append(ticks / dt / 100_000)
    return {'batch_run': folder.name, 'pass': result['pass'], 'candidate': result['sha256'],
            'ready_delay_ms': result['ready_elapsed_ms'], 'ready_duration_ms': result['actual_ready_duration_ms'],
            'revisions': [result['read_revision'], result['stored_revision']],
            'min_system_available_bytes': min(row['available_bytes'] for row in rows),
            'all_private_bytes': summary([row['private_bytes'] for row in rows]),
            'ready_private_p95_bytes': result['ready_private_p95_bytes'],
            'peak_private_bytes_by_role': {role: max(values) for role, values in private_by_role.items()},
            'owned_image_names': sorted(seen_names),
            'observed_non_loopback_ipv4': sorted({item['address'] for row in rows for item in row['listeners']
                                                   if item['address'] != '127.0.0.1'}),
            'most_processes_in_sample': max(len(row['processes']) for row in rows),
            'samples_with_unreadable_private_bytes': sum(any(p['private_bytes'] is None for p in row['processes'])
                                                         for row in rows),
            'cpu_percent_one_logical_core_shared_identities': summary(cpu), 'sample_interval_s': summary(differences),
            'sample_device_bytes': recording.stat().st_size, 'sample_sha256': digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch')
    args = parser.parse_args()
    if not args.batch.isascii() or not args.batch.replace('-', '').isalnum():
        raise SystemExit('Invalid evidence label')
    target = WORK / args.batch
    print(json.dumps([report(path.parent) for path in sorted(target.glob('run-*/result.json'))], indent=2))


if __name__ == '__main__':
    main()
