"""Recompute round 3 evidence reports from archived local data, without running capture or inference."""
import hashlib
import csv
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
PRIVATE=ROOT/'private/i0/operator-round3'


def read(path):
    return json.loads((PRIVATE/path).read_text(encoding='utf-8'))


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def summary():
    trial=read(Path('study-01/raw.json'))
    if trial['status']!='Pass':
        raise RuntimeError('Original study incomplete')
    identity={k:trial[k] for k in ('kind','roi_commit','base_commit','command','source_sha256','config_sha256',
                                   'baseline_image_sha256','samples','identity_config','sample_counts','library_digest',
                                   'first_read_and_verify_ms','hot_gallery_read_and_verify','results','resource','disk_bytes_before_result')}
    identity['timing']={count:{method:{step:{k:v for k,v in row.items() if k in ('wall','cpu')}
                         for step,row in results.items()} for method,results in methods.items()}
                         for count,methods in trial['timing'].items()}
    identity['ocr']={method:{k:v for k,v in row.items() if k!='text'} for method,row in trial['ocr'].items()}
    replay={}
    for path in sorted(PRIVATE.glob('synthetic*-replay-01.json')):
        value=json.loads(path.read_text(encoding='utf-8'))
        if value['capture_kind']!='Synthetic':
            raise ValueError('Unexpected mixed capture provenance')
        if '--target' in value['command']:
            value['command'][value['command'].index('--target')+1]='<local-curated-target>'
        replay[path.name]=value
    files=[{'path':e.relative_to(ROOT).as_posix(),'bytes':e.stat().st_size,'sha256':sha(e)}
           for e in sorted(PRIVATE.rglob('*')) if e.is_file()]
    clip=ROOT/'private/i0/replay-round3/seq-01'
    raw_capture=read(Path('seq-01-replay-stress.json'))
    metadata=json.loads((clip/'metadata.json').read_text(encoding='utf-8'))
    with (clip/'frames.csv').open(newline='',encoding='utf-8') as stream:
        frames=list(csv.DictReader(stream))
    with (clip/'sequence.csv').open(newline='',encoding='utf-8') as stream:
        saved=list(csv.DictReader(stream))
    save_hashes=raw_capture['sha256_frames']
    for row in saved:
        if sha(clip/row['path'])!=save_hashes[row['path']]: raise RuntimeError('Stored replay frame integrity failure')
    for part in sorted(clip.iterdir()):
        if part.is_file():
            files.append({'path':part.relative_to(ROOT).as_posix(),'bytes':part.stat().st_size,'sha256':sha(part)})
    metrics=lambda rows:(len(rows)-1)*1e9/(int(rows[-1]['monotonic_ns'])-int(rows[0]['monotonic_ns']))
    acquired_duplicates=sum(a['hash_fnv1a']==b['hash_fnv1a'] for a,b in zip(frames,frames[1:]))
    saved_duplicates=sum(save_hashes[a['path']]==save_hashes[b['path']] for a,b in zip(saved,saved[1:]))
    diagnostic=read(Path('seq-01-diagnostics.json'))
    capture={'authorization':'CAP-I0-003 APPROVED; user answered ready for seq-01','command':[
        'build/i0/capture.exe','capture-sequence',str(metadata['hwnd']),'6',str(clip)],
        'capture_exe_sha256':'66e8f46703eaa2726a39897c99ff7c5ed84b2d884a31c0c719f0a0af872fbf65',
        'exit_code':0,'source_dimensions':metadata['content_rect'][2:],
        'stored_dimensions':raw_capture['dimensions'],'acquired':len(frames),'stored':len(saved),
        'acquired_fps':metrics(frames),'stored_fps':metrics(saved),'acquired_but_unsaved':len(frames)-len(saved),
        'acquired_hash_adjacent_duplicates':acquired_duplicates,'stored_exact_adjacent_duplicates':saved_duplicates,
        'source_drops':None,'stored_bytes':sum((clip/r['path']).stat().st_size for r in saved),
        'interval_ms':raw_capture['saved_interval_ms'],'action_annotation':json.loads((clip/'action-note.json').read_text(encoding='utf-8')),
        'diagnostic':{k:diagnostic[k] for k in ('reasons','anchors_ranges','locator_sha256')},
        'reliable_frames':sum(bool(r['roi_count']) for r in raw_capture['events']),
        'roi_and_signature_ms':raw_capture['roi_and_signature_ms'],'invalidation_count':raw_capture['pixel_changes'],
        'committed_results':raw_capture['committed_results'],'stale_drops':raw_capture['old_results_dropped'],
        'truth_frame_count':0,'target_false_reports':None,'target_misses':None,'stop_recovery_ms':None,
        'scope':'real offline pixels; no online feedback; 140ms stress delay only if a valid worker starts'}
    perf=ROOT/'private/i0/perf-round3/smoke-01'
    performance=json.loads((perf/'run.json').read_text(encoding='utf-8-sig'))
    stderr=(perf/'stderr.log').read_bytes()
    performance['stderr']=stderr.decode('utf-16' if stderr.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
    performance['cli_help_log']='reports/I0/perf-i0-001-cli-help.log'
    performance['gate']='Blocked: no target CSV/SwapChain and ETW lost events'
    for part in sorted(perf.iterdir()):
        files.append({'path':part.relative_to(ROOT).as_posix(),'bytes':part.stat().st_size,'sha256':sha(part)})
    number_trials={}
    for name in ('numeric-first-h','numeric-cross-match-01'):
        doc=read(Path(name)/'numeric-result.json')
        out={k:doc[k] for k in ('source_hashes','command','template_count','observations','resource','ocr_only')}
        out['methods']={}
        for method in ('G','H'):
            if doc[method] is None: continue
            fields={}
            for row in doc['per_field']:
                count=fields.setdefault(row['field'],{'total':0,'accepted':0,'correct':0})
                count['total']+=1
                count['accepted']+=row[method] is not None
                count['correct']+=row[method]==row['actual']
            out['methods'][method]={'timing':{k:v for k,v in doc[method].items() if k in ('wall','cpu')},
                                    'fields':fields}
        number_trials[name]=out
    for name in ('shop-20261127-independent-01','shop-20261127-independent-02'):
        label=ROOT/'private/i0'/name/'numeric_annotation.json'
        files.append({'path':label.relative_to(ROOT).as_posix(),'bytes':label.stat().st_size,'sha256':sha(label)})
    return {'date':'2026-11-28','identity':identity,'synthetic_replay':replay,'private_evidence':files,
            'real_wgc_capture':capture,'resize_diagnostic_on_historical_stills':read(Path('resize-diagnostic.json')),
            'bilinear_native_offline_retest':read(Path('bilinear-native-resample-diagnostic.json')),
            'presentmon_smoke':performance,'real_numeric':number_trials,
            'pending':{'standard_portrait':'Blocked: no licensed image obtained',
                       'stronghold_portrait':'Blocked: no licensed image obtained',
                       'live_identity_and_recovery':'Blocked: frozen locator rejected all saved real frames',
                       'game_fps':'Blocked: no validated presentation source'}}


if __name__=='__main__':
    output=ROOT/'reports/I0/operator-round3-0001.json'
    result=summary()
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'identities':result['identity']['sample_counts'],'synthetic_probes':len(result['synthetic_replay'])}))
