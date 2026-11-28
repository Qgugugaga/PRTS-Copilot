"""Score human whole-shop annotations using the existing frozen recognition path."""
import argparse
import json
import sys
from collections import Counter

from identity_review_0013 import KINDS, LABELS, ORIGINS, PRIVATE, REVIEW, SEQUENCES, TASK, image_for, read, sha, write
from ocr_runtime_guard import ROOT, configure_process, resource_sample

BASELINE='24b9621'
CALIBRATION=PRIVATE/'shop-20261126-01/first.bmp'
GALLERY=PRIVATE/'operator-round3/study-01/gallery'


def validate_labels(task, labels):
    if (labels.get('schema_version')!=1 or labels['task_sha256']!=sha(TASK)
            or labels['annotation_source']!='local_human_blinded_relabel'):
        raise ValueError('Labels do not belong to the precommitted review task')
    expected={(f['sequence'],f['frame'],i):f['sha256'] for f in task['frames'] for i in f['slots']}
    seen={}
    for row in labels['slots']:
        key=row['sequence'],row['frame'],row['slot']
        if (key in seen or expected.get(key)!=row['sha256'] or row['kind'] not in KINDS
                or (row['kind']==KINDS[0]) != (row['name'] is None)
                or row['name'] is not None and (not row['name'].strip() or ':' in row['name'] or '：' in row['name'])):
            raise ValueError('Duplicate, mismatched or combined slot label')
        seen[key]=row
    if set(seen)!=set(expected):
        raise ValueError('All slots must be named, typed or explicitly uncertain')
    if (set(labels['sessions'])!={f['sequence'] for f in task['frames']}
            or set(labels['sessions'].values())-set(ORIGINS)):
        raise ValueError('Invalid match-independence annotations')
    return seen


def init_frozen():
    import cv2
    from operator_library import Gallery, load_gallery
    from shop_roi_v3 import ShopLocatorV3

    cv2.setNumThreads(1)
    for line in (ROOT/'reports/I0/freeze-0012.sha256').read_text(encoding='utf-8').splitlines():
        expected,relative=line.split(' ',1)
        if sha(ROOT/relative)!=expected:
            raise ValueError(f'Frozen input changed: {relative}')
    library,templates=load_gallery(GALLERY)
    sources={}
    for item in library['records']:
        raw=(ROOT/item['source']).resolve(strict=True)
        if (not raw.is_relative_to(PRIVATE.resolve()) or sha(raw)!=item['source_sha256']
                or sha(raw.parent/'annotation.json')!=item['source_annotation_sha256']):
            raise ValueError('Gallery provenance mismatch')
        if read(raw.parent/'metadata.json')['capture_epoch']!=item['source_epoch']:
            raise ValueError('Gallery source epoch mismatch')
        sources[item['operator_id']]={k:item[k] for k in ('source_match','source_sha256','source_epoch','template_sha256')}
    if len(templates)!=7:
        raise ValueError('Expected seven frozen identities')
    return ShopLocatorV3(cv2.imread(str(CALIBRATION))),Gallery(templates),sources


def metrics(rows):
    totals=Counter({key:0 for key in ('known','outside','known_correct','operator_wrong_accepts',
                   'item_wrong_accepts','operator_rejected','item_rejected','unverified_accepts',
                   'unverified_rejects','outside_wrong_accepts','outside_rejected','cross_match_known_correct')})
    for row in rows:
        kind=row['kind']
        got=row['candidate']
        if kind==KINDS[0]:
            totals['unverified_accepts' if got else 'unverified_rejects']+=1
        elif kind==KINDS[2]:
            totals['item_wrong_accepts' if got else 'item_rejected']+=1
        else:
            totals['known' if row['in_gallery'] else 'outside']+=1
            if got==row['truth']:
                totals['known_correct']+=1
                totals['cross_match_known_correct']+=row['cross_match_verified']
            elif got:
                totals['operator_wrong_accepts']+=1
                totals['outside_wrong_accepts']+=not row['in_gallery']
            else:
                totals['operator_rejected']+=1
                totals['outside_rejected']+=not row['in_gallery']
    ratio=lambda n,d:n/d if d else None
    correct=totals['known_correct']
    wrong=totals['operator_wrong_accepts']+totals['item_wrong_accepts']
    return dict(totals,assessed_wrong_accepts=wrong,
                assessed_rejections=totals['operator_rejected']+totals['item_rejected'],
                accepted_accuracy=ratio(correct,correct+wrong),
                known_match_coverage=ratio(correct,totals['known']),
                outside_false_accept_rate=ratio(totals['outside_wrong_accepts'],totals['outside']))


def score(with_confirmation=False):
    import cv2
    from operator_library import normalized, operator_key
    from vision_methods import crop, portrait
    task,labels=read(TASK),read(LABELS)
    locked=validate_labels(task,labels)
    locator,gallery,sources=init_frozen()
    sessions=labels['sessions'].copy()
    confirmation_sha=None
    if with_confirmation:
        path=REVIEW/'match-confirmation.json'
        confirmation=read(path)
        sequence=confirmation['sequence']
        markers=[f for f in task['frames'] if f['sequence']==sequence]
        if (confirmation['authority']!='project_owner'
                or confirmation['task_sha256']!=sha(TASK) or confirmation['labels_sha256']!=sha(LABELS)
                or not markers or confirmation['capture_epoch']!=markers[0]['capture_epoch']
                or confirmation['gallery_matches']!=sorted({x['source_match'] for x in sources.values()})
                or confirmation['answer']!='确认是不同对局'):
            raise ValueError('Independent match confirmation is not bound to the locked material')
        sessions[sequence]=ORIGINS[1]
        confirmation_sha=sha(path)
    all_rows=[]
    counted=[]
    frames=[]
    previous_shops=set()
    for frame in task['frames']:
        resource_sample()
        original_label=SEQUENCES/frame['sequence']/'final-human-labels.json'
        if sha(original_label)!=frame['prior_label_sha256']:
            raise ValueError('Historical annotation changed after selection')
        image=cv2.imread(str(image_for(frame)))
        boxes=locator.locate(image).cards
        key=frame['sequence'],frame['frame']
        now=[locked[*key,slot] for slot in frame['slots']]
        signature=tuple((r['kind'],normalized(r['name'] or '')) for r in now)
        duplicate=signature in previous_shops
        previous_shops.add(signature)
        cross_match=sessions[frame['sequence']]==ORIGINS[1]
        part=[]
        for row in now:
            name=row['name']
            identity=operator_key(name) if row['kind']==KINDS[1] else None
            predicted=gallery.identify(portrait(crop(image,boxes[row['slot']-1]))) if len(boxes)==len(now) else None
            source=sources.get(identity)
            if source and (source['source_sha256']==frame['sha256'] or source['source_epoch']==frame['capture_epoch']):
                raise ValueError('Probe cannot reuse its gallery source')
            part.append({**row,'truth':identity,'candidate':predicted,'in_gallery':source is not None,
                         'cross_match_verified':cross_match,'gallery_provenance':source})
        all_rows.extend(part)
        if not duplicate:
            counted.extend(part)
        frames.append({'sequence':key[0],'frame':key[1],'image_sha256':frame['sha256'],
                       'slots':len(now),'v3_slots':len(boxes),'cross_match_verified':cross_match,
                       'same_visible_shop_excluded':duplicate,'identity':metrics(part)})
    result={'frozen_commit':BASELINE,'task_sha256':sha(TASK),'labels_sha256':sha(LABELS),
            'match_confirmation_sha256':confirmation_sha,'match_status':sessions,
            'library_sha256':sha(GALLERY/'library.json'),'gallery_sources':sources,
            'frames':frames,'aggregate':metrics(counted),'all_observations':metrics(all_rows),
            'distinct_verified_known_identities':len({r['truth'] for r in counted if r['cross_match_verified']
                                                       and r['truth'] is not None and r['truth']==r['candidate']}),
            'historical_combined_slot_text':{
                name:any(':' in value or '：' in value for value in read(SEQUENCES/name/'final-human-labels.json')['identity_observations'].values())
                for name in labels['sessions']}}
    output='score-confirmed-private.json' if with_confirmation else 'score-private.json'
    write(REVIEW/output,{'summary':result,'slots':all_rows})
    return result


def historic():
    import cv2
    from operator_library import normalized, operator_key
    from vision_methods import crop, portrait
    locator,gallery,sources=init_frozen()
    trial=read(PRIVATE/'operator-round3/curated-01.json')
    comparison=next(case for case in trial['samples'] if case['purpose']=='test')
    folder=PRIVATE/comparison['directory']
    image=folder/'first.bmp'
    label=folder/'annotation.json'
    truth=read(label)
    if truth['image_sha256']!=sha(image):
        raise ValueError('Historical annotation mismatch')
    pixels=cv2.imread(str(image))
    boxes=locator.locate(pixels).cards
    if len(boxes)!=len(truth['cards']):
        raise ValueError('Historical static shop count changed')
    rows=[]
    for slot in comparison['operators']:
        i=slot['slot']-1
        if normalized(slot['observed_label'])!=normalized(truth['cards'][i]['display_name']):
            raise ValueError('Historical per-card provenance mismatch')
        identity=operator_key(slot['operator_name'])
        rows.append({'kind':KINDS[1],'truth':identity,'candidate':gallery.identify(portrait(crop(pixels,boxes[i]))),
                     'in_gallery':identity in sources,'cross_match_verified':False})
    return {'kind':'historical_compatibility_only','image_sha256':sha(image),'label_sha256':sha(label),'identity':metrics(rows)}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('score','historic'))
    parser.add_argument('--confirmed-match',action='store_true')
    args=parser.parse_args()
    configure_process()
    resource_sample()
    result=score(args.confirmed_match) if args.action=='score' else historic()
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
