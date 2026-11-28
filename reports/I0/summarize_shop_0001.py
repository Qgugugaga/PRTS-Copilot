"""Recompute only the archived shop experiment metrics; never print OCR or labels."""
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'prototypes/i0'))
from rapidocr_benchmark import stats


def norm(text):
    return ''.join(unicodedata.normalize('NFKC',text).split())


def categorize(results, truth, multi=False):
    accepted=correct=any_exact=0
    for actual, expected in zip(results,truth):
        if not expected:
            continue
        candidates={norm(t) for t in (actual if multi else [actual]) if t and norm(t)}
        if len(candidates)==1:
            accepted+=1
            correct+=norm(expected) in candidates
        any_exact+=norm(expected) in candidates
    count=sum(bool(t) for t in truth)
    return {'labels':count,'accepted':accepted,'correct':correct,'any_exact':any_exact,
            'rejected':count-accepted,'coverage':accepted/count if count else None,
            'rejection_rate':(count-accepted)/count if count else None,
            'accepted_accuracy':correct/accepted if accepted else None}


def timing(record):
    return {'stats':record['stats'],'prewarm':record['prewarm'],
            'cpu_ms':stats(record['process_cpu_ms']),'resource':record['resource']}


def evaluate(key, row):
    method=key.split('/')[0]
    truth=row['expected']
    if method=='D':
        calls=row['calls']
        return {'quality':categorize([c['texts'] for c in calls],truth,True),
                'model_ms':stats([c['model_ms'] for c in calls]) if calls else None,
                'process_wall_ms':stats([c['wall_ms'] for c in calls]) if calls else None,
                'endpoint':'one Windows cold process per crop, crop file already written'}
    results=row['result']
    result={k:timing(row[k]) for k in ('algorithm_ms','crop_preprocessing_and_algorithm_ms','roi_to_output_ms') if k in row}
    if method=='C':
        tp=sum(a and b for a,b in zip(results,truth)); fp=sum(a and not b for a,b in zip(results,truth))
        positives=sum(truth); negatives=len(truth)-positives
        fn=positives-tp
        result['quality']={'positive':positives,'negative':negatives,'true_positive':tp,
                           'false_positive':fp,'false_negative':fn,'false_positive_rate':fp/negatives if negatives else None,
                           'false_negative_rate':fn/positives if positives else None}
    elif method=='H':
        result['quality']={'unsigned_candidates':sum(x is not None for row in results for x in row),'accuracy':None}
    else:
        result['quality']=categorize(results,truth,method in ('E','F'))
        if 'gallery_contains_truth' in row:
            known=row['gallery_contains_truth']
            result['quality']['known_label_count']=sum(known)
            result['quality']['out_of_gallery_count']=len(known)-sum(known)
            result['quality']['out_of_gallery_false_accepts']=sum(not k and a is not None for k,a in zip(known,results))
    return result


def build():
    private=ROOT/'private/i0/shop-roi-0001'
    result={'schema_version':1,'date':'2026-11-27','archive_runs':{},'private_evidence':[]}
    runs=[('roi-cal-01',0),('matrix-01',0),('matrix-02',0)]
    if (private/'matrix-03/raw.json').is_file():
        runs.append(('matrix-03',0))
    for run,exit_code in runs:
        raw=json.loads((private/run/'raw.json').read_text(encoding='utf-8'))
        if 'error' in raw:
            raise RuntimeError('Failed archive run needs explicit review: '+run)
        result['archive_runs'][run]={k:raw[k] for k in ('inputs','build','config','process_configuration','experiment_bytes_observed','runtime','resource_after','opencv_threads') if k in raw}
        result['archive_runs'][run].update(exit_code=exit_code,roi={},methods={},scheduler=raw['scheduler'])
        for key,row in raw['roi'].items():
            item={k:v for k,v in row.items() if k not in ('boxes','timing')}
            item['timing']=timing(row['timing'])
            result['archive_runs'][run]['roi'][key]=item
        for key,row in raw['methods'].items():
            result['archive_runs'][run]['methods'][key]=evaluate(key,row)
    for path in sorted(private.rglob('*')):
        if path.is_file():
            result['private_evidence'].append({'path':path.relative_to(ROOT).as_posix(),'bytes':path.stat().st_size,
                                               'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    return result


if __name__=='__main__':
    data=build()
    output=ROOT/'reports/I0/shop-roi-0001.json'
    output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({name:{'roi_cases':len(r['roi']),'method_cases':len(r['methods'])} for name,r in data['archive_runs'].items()}))
