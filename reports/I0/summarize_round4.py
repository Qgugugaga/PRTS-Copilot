"""Read the round-four archives and emit only aggregate metrics and file hashes."""
from collections import Counter
import csv
from hashlib import file_digest
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
PRIVATE=ROOT/'private/i0'
STUDY=PRIVATE/'operator-round3'
CODE='5d629f92f55ed7c55e4ea9045daa5bf3251618a3'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def evidence(path):
    with path.open('rb') as stream:
        digest=file_digest(stream,'sha256').hexdigest()
    return {'path':path.relative_to(ROOT).as_posix(),'bytes':path.stat().st_size,'sha256':digest}


def replay_summary(path):
    data=read(path)
    events=data['events']
    jobs=data['jobs']
    recovery={}
    for job in jobs:
        if job['result']=='committed':
            anchor=job['last_change_ms']
            recovery.setdefault(anchor,job['ready_ms']-anchor)
    return {'archive':evidence(path),'command':data['command'],'exit_code':0,
            'source':data['capture_kind'],'epoch':data['capture_epoch'],'watch_region':data['watch_region'],
            'saved_frames':data['saved_frames'],'roi_outcomes':Counter(event['roi_reason'] for event in events),
            'algorithm_states':Counter(event['algorithm_state'] for event in events),
            'anchor_ranges':[[min(x['anchor_scores'][i] for x in events),max(x['anchor_scores'][i] for x in events)]
                             for i in range(2)],
            'saved_interval_ms':data['saved_interval_ms'],'roi_and_signature_ms':data['roi_and_signature_ms'],
            'target_algorithm_ms':data['target_algorithm_ms'],'resource':data['resource'],
            'submitted':len(jobs),'committed':data['committed_results'],'discarded':data['old_results_dropped'],
            'delay_ms':data['injected_delay_ms'],'simulated_first_result_after_change_ms':recovery,
            'unverified_target_candidate_frames':sum(x['display_candidate'] is True for x in events),
            'onsite_feedback_ms':None}


def summarize():
    clip=PRIVATE/'replay-round3/seq-02'
    saved=list(csv.DictReader((clip/'sequence.csv').read_text(encoding='utf-8').splitlines()))
    acquired=list(csv.DictReader((clip/'frames.csv').read_text(encoding='utf-8').splitlines()))
    duration=lambda rows:(int(rows[-1]['monotonic_ns'])-int(rows[0]['monotonic_ns']))/1e9
    pixels=[evidence(clip/row['path']) for row in saved]
    numeric_path=STUDY/'round4-numeric-verified/diagnosis.json'
    numeric=read(numeric_path)
    fields=numeric['field_results']
    methods={}
    for group in ('variants','ocr'):
        for method in fields[0][group]:
            candidates=[row[group][method]['candidate'] if group=='variants' else row[group][method] for row in fields]
            methods[method if group=='variants' else 'ocr_'+method]={
                'correct':sum(candidate==row['truth'] for row,candidate in zip(fields,candidates)),
                'candidates':sum(candidate is not None for candidate in candidates),'observations':len(fields)}
    probe_path=STUDY/'round4-probe-verified/probe.json'
    probe=read(probe_path)
    return {'schema_version':1,'test_commit':CODE,'capture_source_commit':'7472cea','v2_locator_commit':'a30a29a',
            'capture':{'meta':read(clip/'metadata.json'),'command':['build/i0/capture.exe','capture-sequence','918168','6',str(clip)],
                       'exit_code':0,'frames':len(acquired),'saved':len(saved),
                       'stored_shape':[int(saved[0][name]) for name in ('width','height')],
                       'skipped_save':len(acquired)-len(saved),'pixels_bytes':sum(p['bytes'] for p in pixels),
                       'readback_fps':(len(acquired)-1)/duration(acquired),'saved_fps':(len(saved)-1)/duration(saved),
                       'adjacent_duplicate_pixels':sum(a['sha256']==b['sha256'] for a,b in zip(pixels,pixels[1:])),
                       'unobserved_source_drops':None,'frames_sha256':pixels,
                       'records':[evidence(clip/name) for name in ('metadata.json','frames.csv','sequence.csv','user-observation.json')]},
            'replays':{name:replay_summary(STUDY/f'round4-{name}-verified.json')
                       for name in ('seq01','seq02-shop','seq02-cards','synth')},
            'numeric':{'archive':evidence(numeric_path),'command':numeric['command'],'exit_code':0,
                       'configuration':numeric['config'],'source_hashes':numeric['source_sha256'],'methods':methods,
                       'timings_ms':numeric['timing_ms'],'enrolled_digits':numeric['enrolled_digits'],'resources':numeric['resources']},
            'static_probe':{'archive':evidence(probe_path),'command':probe['command'],'exit_code':0,'samples':probe['input_samples'],
                            'matching':probe['matched'],'gallery_sizes':[probe['old_identities'],probe['new_identities']],
                            'resources':probe['resource']},
            'files':[evidence(ROOT/path) for path in ('build/i0/capture.exe','reports/I0/test_report_0007.md',
                     'reports/I0/test_report_0008.md','reports/I0/test_report_0009.md','reports/I0/evidence_manifest_0009.json',
                     'reports/I0/tests-0010.log','reports/I0/perf-preflight-0010.log','reports/I0/capture-seq02-0010.log',
                     'prototypes/i0/capture.cpp','prototypes/i0/shop_roi.py','prototypes/i0/frame_views.py',
                     'prototypes/i0/numeric_diagnosis.py','prototypes/i0/replay_sequence.py','prototypes/i0/round4_probe.py')]}


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(summarize(),indent=2,ensure_ascii=False))
