"""Summarize approved private experiment evidence without copying OCR text."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'prototypes/i0'))
from rapidocr_benchmark import stats
from text_fields import parse_unsigned

REPORTS = ROOT / 'reports/I0'
PRIVATE = ROOT / 'private/i0/ocr-compare-0001'

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))

def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()

def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

def summarize():
    release = read_json(REPORTS / 'dependency-metadata-0002.json')['packages']
    installed = read_json(REPORTS / 'install-step-04.log')
    versions = {p['name'].lower(): p['version'] for p in installed if p['name'].lower() != 'pip'}
    if versions != {name: p['version'] for name, p in release.items()}:
        raise RuntimeError('Installed versions differ from approved wheels')
    audit = read_json(REPORTS / 'wheel-audit-0001.json')
    site = ROOT / '.venv-i0-ocr/Lib/site-packages'
    licenses = [license for package in audit['packages'] for license in package['licenses']]
    for license in licenses:
        if digest(site / license['member']) != license['sha256']:
            raise RuntimeError('Installed license evidence differs from wheel audit')

    initial = read_rows(PRIVATE / 'run-01/process-01/inference.jsonl')
    initial_hot = [r['elapsed_ms'] for r in initial if r['phase'] == 'hot']
    run = PRIVATE / 'run-02'
    launches = read_json(run / 'launch.json')
    primary = read_json(run / 'process-01/result.json')
    raw = read_rows(run / 'process-01/inference.jsonl')
    worker_results = [primary]
    cold_workers = [(launches[0], primary)]
    sources = {name: (raw, primary, run.name) for name in ('shop', 'operator_card', 'numeric')}
    retry = PRIVATE / 'run-03'
    if (retry / 'launch.json').exists():
        for row in read_json(retry / 'launch.json'):
            path = retry / f'process-{row["process"]:02d}'
            if not (path / 'result.json').exists():
                continue
            worker = read_json(path / 'result.json')
            worker_results.append(worker)
            if 'runtime' in worker:
                cold_workers.append((row, worker))
            if row['process'] == 1 and (path / 'inference.jsonl').exists():
                retry_raw = read_rows(path / 'inference.jsonl')
                for name in ('operator_card','numeric'):
                    if sum(r['roi']==name for r in retry_raw) > sum(r['roi']==name for r in raw):
                        sources[name] = (retry_raw, worker, retry.name)
    roi_names = ('shop', 'operator_card', 'numeric')
    timing = {}
    for name in roi_names:
        raw_source, worker, run_name = sources[name]
        rows = [r for r in raw_source if r['roi'] == name]
        phases = {k: [r for r in rows if r['phase'] == k] for k in ('first', 'warmup', 'hot')}
        complete = [len(phase) for phase in phases.values()] == [1, 10, 100]
        if [r['index'] for r in rows] != list(range(len(rows))):
            raise RuntimeError('Timing sequence out of order: ' + name)
        hot = phases['hot']
        if not rows:
            timing[name] = {'status':'Not Run','size':primary['roi_sizes'][name]}
            continue
        stage_timings = {}
        for i, stage in enumerate(('detect', 'classify', 'recognize')):
            seconds = [r['result']['det_cls_rec_seconds'][i] for r in hot
                       if len(r['result']['det_cls_rec_seconds']) > i]
            stage_timings[stage] = stats([s * 1000 for s in seconds if s is not None]) if any(s is not None for s in seconds) else None
        timing[name] = {
            'status': 'Pass' if complete else 'Blocked', 'run':run_name, 'size': primary['roi_sizes'][name],
            'first_ms': phases['first'][0]['elapsed_ms'],
            'warmup': stats([r['elapsed_ms'] for r in phases['warmup']]) if phases['warmup'] else None,
            'hot': stats([r['elapsed_ms'] for r in hot]) if hot else None,
            'hot_stage_timings': stage_timings,
            'timed_cpu_ms': sum(r['cpu_ms'] for r in rows),
            'loop_wall_ms': worker['timings'][name].get('loop_wall_ms'),
            'line_count_range_hot': [min(len(r['result']['texts']) for r in hot), max(len(r['result']['texts']) for r in hot)] if hot else None,
            'unique_hot_text_sequences': len({tuple(r['result']['texts']) for r in hot}),
        }
    runtime = primary['runtime']
    calibration = next((w['calibration'] for w in worker_results if 'calibration' in w), [])
    numeric = next((w['first_results']['numeric'] for w in worker_results if 'numeric' in w.get('first_results',{})), None)
    resource_rows = [row['resource'] for path in PRIVATE.glob('run-*/process-*/inference.jsonl') for row in read_rows(path)]
    rec_only = None
    rec_path = PRIVATE / 'run-04/process-01'
    if (rec_path / 'result.json').exists():
        rec_worker = read_json(rec_path / 'result.json')
        worker_results.append(rec_worker)
        rec_rows = read_rows(rec_path / 'inference.jsonl')
        rec_hot = [r for r in rec_rows if r['phase'] == 'hot']
        rec_only = {
            'worker_status': rec_worker['status'], 'ocr_options': rec_worker['ocr_options'],
            'first_ms': rec_rows[0]['elapsed_ms'],
            'warmup_n': sum(r['phase'] == 'warmup' for r in rec_rows),
            'hot': stats([r['elapsed_ms'] for r in rec_hot]) if rec_hot else None,
            'hot_calls_with_unsigned_candidate': sum(any(parse_unsigned(t) is not None for t in r['result']['texts']) for r in rec_hot),
            'numeric_truth_verified': False,
        }
    evidence = []
    for path in sorted(PRIVATE.rglob('*')):
        if path.is_file():
            evidence.append({'path': path.relative_to(ROOT).as_posix(), 'bytes': path.stat().st_size, 'sha256': digest(path)})
    return {
        'date': '2026-11-27', 'approval': 'DEP-I0-002 APPROVED limited', 'evidence_kind': 'single_calibration_image',
        'installed_versions': installed, 'license_files_identical': len(licenses),
        'initial_timeout': {'cause': '15 minute full process cap', 'completed_calls': len(initial),
                            'first_ms': initial[0]['elapsed_ms'], 'partial_hot': stats(initial_hot)},
        'cold': {'process_startup': stats([row['process_startup_ms'] for row, w in cold_workers]),
                 'native_imports': stats([w['runtime']['imports_ms'] for row, w in cold_workers]),
                 'model_and_native_initialization': stats([w['runtime']['model_and_native_initialization_ms'] for row, w in cold_workers]),
                 'first_by_roi': {name: stats(vals) if (vals := [w['timings'][name]['first_ms']
                      for row, w in cold_workers if name in w.get('timings',{})]) else None for name in roi_names}},
        'hot': timing, 'numeric_recognition_only': rec_only, 'runtime': {k: runtime[k] for k in (
            'numpy', 'opencv', 'onnxruntime', 'opencv_threads', 'openblas', 'models', 'dictionary_lines',
            'dictionary_sha256', 'detection_limit_type', 'detection_limit_side_len', 'global_max_side_len', 'default_text_score')},
        'process_configuration': primary['process_configuration'],
        'sample': {k:primary['sample'][k] for k in ('image_sha256', 'image_size', 'card_count')},
        'roi_coordinates': primary['roi_coordinates'],
        'calibration': {'cards': len(calibration),
                        'whole_card_exact': sum(c['full_card']['exact_line_match'] for c in calibration) if calibration else None,
                        'name_band_exact': sum(c['name_band']['exact_line_match'] for c in calibration) if calibration else None,
                        'numeric_syntax_candidates': sum(parse_unsigned(t) is not None for t in numeric['texts']) if numeric else None,
                        'numeric_truth_verified': False, 'independent_accuracy': None, 'independent_coverage': None},
        'resources': {'peak_working_set_bytes': max(r['peak_working_set_bytes'] for r in resource_rows),
                      'sampled_peak_private_bytes': max(r['private_bytes'] for r in resource_rows),
                      'sampled_min_system_available_bytes': min(r['system_available_bytes'] for r in resource_rows),
                      'disk_bytes_final_observed': max(w.get('disk_bytes_final',w.get('disk_bytes_start',0)) for w in worker_results),
                      'gpu_and_game_fps': 'Not Run'},
        'python_network_attempts_successful_processes': sum(len(w.get('network_attempts',[])) for w in worker_results if w['status']=='Pass'),
        'workers_with_network_audit_summary': sum('network_attempts' in w for w in worker_results),
        'private_evidence': evidence,
    }

if __name__ == '__main__':
    result = summarize()
    (REPORTS / 'ocr-benchmark-0001.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('cold', 'hot', 'calibration', 'resources')}, indent=2))
