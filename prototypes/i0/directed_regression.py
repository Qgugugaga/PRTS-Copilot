"""Run the bounded offline F01 regression without video annotation leakage."""
import json
import sys
from collections import Counter

from online_probe import CALIBRATION, FINAL, GALLERY, PRIVATE, TARGET
from ocr_runtime_guard import configure_process, resource_sample


def run():
    import cv2
    from operator_library import sha
    from replay_sequence import replay
    from shop_experiment import iou
    from shop_roi import ShopLocator
    from shop_roi_v3 import ShopLocatorV3
    cv2.setNumThreads(1)
    reference=cv2.imread(str(CALIBRATION))
    old,new=ShopLocator(reference,'v2'),ShopLocatorV3(reference)
    report={'static':{},'negatives':{},'sequences':{},'thresholds':{
        'anchor_geometry_scale_tolerance':.17,'anchor_min':new.MIN_SCORE,'card_edge_persistence':new.MIN_EDGE_PERSISTENCE}}
    for name in ('shop-20261127-independent-01','shop-20261127-independent-02'):
        path=PRIVATE/name/'first.bmp'
        truth=json.loads((path.parent/'annotation.json').read_text(encoding='utf-8'))
        if sha(path)!=truth['image_sha256']:
            raise ValueError('Static annotation SHA mismatch')
        expected=[item['rect'] for item in truth['cards']]
        picture=cv2.imread(str(path))
        detected=new.locate(picture)
        if len(detected.cards)!=len(expected):
            raise AssertionError(f'{name}: wrong card count')
        min_iou=min(iou(a,b) for a,b in zip(detected.cards,expected))
        if min_iou<.85:
            raise AssertionError(f'{name}: card IoU below .85')
        report['static'][name]={'sha256':sha(path),'cards':len(detected.cards),'min_card_iou':min_iou}
    for name in ('home-20261126-01','home-20261126-02'):
        path=PRIVATE/name/'first.bmp'
        image=cv2.imread(str(path))
        if new.locate(image).cards:
            raise AssertionError('Home false acceptance')
        report['negatives'][name]={'type':'real_home','v2':old.locate(image).reason,'v3':new.locate(image).reason,'sha256':sha(path)}
    # Preserve both anchors in the last two cases. These are explicit derived images.
    stable=cv2.imread(str(FINAL/'frame-1.bmp'))
    from numpy import zeros_like
    black=zeros_like(stable)
    variants={'black':black,'title_occluded':stable.copy(),'center_dialog':stable.copy(),'row_edges_lost':stable.copy()}
    variants['title_occluded'][40:85,65:175]=0
    variants['center_dialog'][175:525,210:800]=(104,112,118)
    variants['row_edges_lost'][370:485,180:800]=cv2.blur(stable[370:485,180:800],(51,51))
    for key,image in variants.items():
        case=new.locate(image)
        if case.cards:
            raise AssertionError(f'Derived negative accepted: {key}')
        report['negatives'][key]={'type':'derived','v2':old.locate(image).reason,'v3':case.reason}
    for slot in ('seq-01','seq-02','seq-03'):
        part=FINAL.parent/slot
        summary=replay(part,GALLERY,TARGET,140,'cards','v3')
        events=summary['events']
        stats={'annotation':'historical_diagnostic_only','source_sha256':sha(part/'sequence.csv'),
               'roi_counts':dict(Counter(e['roi_count'] for e in events)),
               'reasons':dict(Counter(e['roi_reason'] for e in events)),
               'submitted':summary['submitted_results'],'committed':summary['committed_results'],
               'old_results_dropped':summary['old_results_dropped'],'roi_ms':summary['roi_and_signature_ms']}
        if slot=='seq-03':
            labels=json.loads((part/'final-human-labels.json').read_text(encoding='utf-8'))
            if labels['sequence_sha256']!=sha(part/'sequence.csv'):
                raise ValueError('Historical annotation SHA mismatch')
            points={key:label['frame'] for key,label in labels['marks'].items()}
            stable=[e for e in events if points['stable_first']<=e['frame_id']<points['change_first'] or
                    points['stable_restored']<=e['frame_id']]
            stats['human_stable_frames']=len(stable)
            stats['located_in_human_stable']=sum(e['roi_count']>0 for e in stable)
            stats['human_slot_errors']=None  # Historical labels record phase boundaries only.
            if not all(any(e['frame_id']==points[phase] and e['roi_count']>0 for e in stable)
                       for phase in ('stable_first','stable_restored')):
                raise AssertionError('Candidate failed to locate the annotated stable boundaries')
        report['sequences'][slot]=stats
    return report


if __name__=='__main__':
    configure_process()
    resource_sample()
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(run(),ensure_ascii=False,indent=2))
