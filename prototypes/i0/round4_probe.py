"""Validate native scaling, original crops and local gallery version isolation."""
import argparse
import csv
import json
from pathlib import Path
import sys

from ocr_runtime_guard import configure_process, resource_sample, local_file
from operator_trial import PRIVATE, TRIAL, check_storage


def probe(output, native_files):
    limits=configure_process()
    import cv2
    import numpy as np
    from dataclasses import replace
    from frame_views import FrameKey, FrameViews, pixel_center, project_rect, same_frame
    from numeric_trial import fields
    from operator_library import Gallery, load_gallery, operator_key, save_gallery, sha
    from shop_roi import ShopLocator
    from vision_methods import crop, portrait, TARGET_MIN

    cv2.setNumThreads(1)
    check_storage()
    output.mkdir(exist_ok=False)
    reference=local_file(PRIVATE/'shop-20261126-01/first.bmp',PRIVATE)
    locator=ShopLocator(cv2.imread(str(reference)), 'v2')
    samples=[]
    for i,native_path in enumerate(native_files,1):
        resource_sample()
        folder=PRIVATE/f'shop-20261127-independent-0{i}'
        path=local_file(folder/'first.bmp',PRIVATE)
        native_path=local_file(native_path,TRIAL)
        native=cv2.imread(str(native_path))
        orig=cv2.imread(str(path))
        truth,numbers=fields(folder)
        with (folder/'frames.csv').open(newline='',encoding='utf-8') as rows:
            first=next(csv.DictReader(rows))
        key=FrameKey('WGC',truth['capture_epoch'],int(first['frame_id']),int(first['monotonic_ns']),0)
        views=FrameViews(key,tuple(truth['image_size']),orig,original=True)
        a,b=views.view('A'),views.view('B')
        number_results=[]
        bw,bh=b[1].shape[:2][::-1]
        for field,expected in numbers:
            x,y,right,bottom=field['rect']
            rect=x,y,right-x,bottom-y
            c=views.view('C',rect)
            if not same_frame(key,a,b,c) or not np.array_equal(c[1],expected):
                raise AssertionError('Source key or original ROI changed')
            if any(same_frame(key,a,b,(mutated,c[1])) for mutated in (
                replace(key,source='other'),replace(key,capture_epoch=key.capture_epoch+1),
                replace(key,frame_id=key.frame_id+1),replace(key,monotonic_ns=key.monotonic_ns+1),
                replace(key,revision=1))):
                raise AssertionError('Mixed frame accepted')
            scaled=project_rect(rect,views.source_size,(bw,bh))
            number_results.append({'source_size':rect[2:],'standard_size':scaled[2:]})
        try:
            FrameViews(key,views.source_size,native,original=False).view('C',(0,0,2,2))
        except ValueError:
            pass
        else:
            raise AssertionError('Downscaled frame emitted original-pixel ROI')
        difference=cv2.absdiff(native,b[1])
        predicted=locator.locate(native)
        original_slots=len(locator.locate(orig).cards)
        if difference.max()>1 or len(predicted.cards)!=i+3 or original_slots!=i+3:
            raise AssertionError('Unexpected native resize or frozen-V2 regression')
        samples.append({'source_sha256':sha(path),'native_sha256':sha(native_path),
                        'source_shape':views.source_size,'low_shape':a[1].shape[:2][::-1],'standard_shape':[bw,bh],
                        'native_vs_opencv_max_pixel_difference':int(difference.max()),'mean_difference':float(difference.mean()),
                        'first_pixel_center':[pixel_center(0,p,q) for p,q in zip(views.source_size,(bw,bh))],
                        'original_slots':original_slots,'native_slots':len(predicted.cards),'native_anchor_scores':predicted.scores,
                        'numeric_roi_dimensions':number_results,'key':vars(key)})

    gallery_path=TRIAL/'study-01/gallery'
    manifest,old=load_gallery(gallery_path)
    gallery=Gallery(old)
    config=json.loads((TRIAL/'curated-01.json').read_text(encoding='utf-8'))
    test=config['samples'][-1]
    folder=PRIVATE/test['directory']
    test_frame=local_file(folder/'first.bmp',PRIVATE)
    annotation=json.loads((folder/'annotation.json').read_text(encoding='utf-8'))
    if sha(test_frame)!=annotation['image_sha256']:
        raise ValueError('Unbound identity truth')
    image=cv2.imread(str(test_frame))
    cards=locator.locate(image).cards
    if len(cards)!=len(annotation['cards']):
        raise ValueError('Card layout does not match annotated frame')
    matching=[]
    added=None
    target=operator_key(config['target_name'])
    other=next(identity for identity in old if identity!=target)
    for item in test['operators']:
        identity=operator_key(item['operator_name'])
        box=cards[item['slot']-1]
        pixels=portrait(crop(image,box))
        result=gallery.identify(pixels)
        target_on=gallery.identify(pixels,(target,),threshold=TARGET_MIN)
        target_off=gallery.identify(pixels,(other,),threshold=TARGET_MIN)
        matching.append({'known':identity in old,'correct':result==identity,'accepted':result is not None,
                         'target_truth':target==identity,'dynamic_target_hit':target_on==target,
                         'removed_target_hit':target_off==target})
        if added is None and identity not in old:
            record={'operator_name':item['operator_name'],'source_kind':'A',
                    'source':test_frame.relative_to(PRIVATE.parent.parent).as_posix(),'source_sha256':sha(test_frame),
                    'source_version':None,'source_match':test['match'],'source_epoch':annotation['capture_epoch'],
                    'source_annotation_sha256':sha(folder/'annotation.json'),'slot':item['slot'],'roi':box,
                    'identity_evidence':item['identity_evidence']}
            added=(record,pixels)
    if added is None:
        raise ValueError('Expected a genuinely withheld identity')
    save_gallery(output/'gallery-v2',[(item,old[item['operator_id']]) for item in manifest['records']]+[added])
    newer,new=load_gallery(output/'gallery-v2')
    retained=all(np.array_equal(new[k],v) for k,v in old.items())
    if not retained or len(new)!=len(old)+1 or not all(item['game_id'] is None for item in newer['records']):
        raise AssertionError('Invalid gallery snapshot isolation')
    new_identity=operator_key(added[0]['operator_name'])
    enrolled_self_check=Gallery(new).identify(added[1])==new_identity
    if new_identity in old or not enrolled_self_check:
        raise AssertionError('Incremental enrollment modified the old snapshot or failed self-check')
    report={'input_samples':samples,'controls':limits,'resource':resource_sample(),
            'old_gallery_sha256':sha(gallery_path/'library.json'),'new_gallery_sha256':sha(output/'gallery-v2/library.json'),
            'test_frame_sha256':sha(test_frame),'old_identities':len(old),'new_identities':len(new),
            'matched':matching,'known_records_unchanged':retained,'enrolled_same_image_smoke':enrolled_self_check,
            'command':[sys.executable,*sys.orig_argv[1:]]}
    (output/'probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'native_slots':[s['native_slots'] for s in samples],
                      'native_max_pixel_error':[s['native_vs_opencv_max_pixel_difference'] for s in samples],
                      'gallery_sizes':[len(old),len(new)],'resource':report['resource']}))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('native',type=Path,nargs=2)
    args=parser.parse_args()
    output=args.output.resolve()
    if output.parent!=TRIAL.resolve() or output.exists():
        parser.error('Choose a new private operator probe directory')
    probe(output,args.native)
