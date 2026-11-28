"""Retrospective separate-match identity benchmark from a curated private manifest."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ocr_runtime_guard import ROOT, BUDGET, budget_bytes, configure_process, local_file, resource_sample
from rapidocr_benchmark import stats

PRIVATE=ROOT/'private/i0'
TRIAL=PRIVATE/'operator-round3'


def check_storage():
    roots=(TRIAL,PRIVATE/'shop-roi-0001')
    size=budget_bytes()+sum(x.stat().st_size for root in roots for x in root.rglob('*') if x.is_file())
    if size>BUDGET:
        raise RuntimeError('I0 experiment disk budget exceeded')
    return size


def timed(fun, n=20):
    for _ in range(3):
        resource_sample()
        fun()
    result=None
    wall=[]; cpu=[]
    for _ in range(n):
        resource_sample()
        start=time.perf_counter_ns(); cpu_start=time.process_time_ns()
        result=fun()
        wall.append((time.perf_counter_ns()-start)/1e6)
        cpu.append((time.process_time_ns()-cpu_start)/1e6)
    return result, {'wall':stats(wall),'cpu':stats(cpu),'wall_samples_ms':wall,'cpu_samples_ms':cpu}


def evaluate(predictions, actual, known_set, target=None):
    n=len(actual)
    accepted=sum(p is not None for p in predictions)
    correct=sum(p==t for p,t in zip(predictions,actual))
    unknown=sum(t not in known_set for t in actual)
    false_accept=sum(p is not None and t not in known_set for p,t in zip(predictions,actual))
    known=n-unknown
    known_correct=sum(p==t and t in known_set for p,t in zip(predictions,actual))
    ratio=lambda a,b: a/b if b else None
    result={'observations':n,'known_observations':known,'unknown_observations':unknown,'accepted':accepted,
            'correct':correct,'known_correct':known_correct,'rejected':n-accepted,'unknown_false_accepts':false_accept,
            'accepted_accuracy':ratio(correct,accepted),'overall_correct_rate':ratio(correct,n),
            'known_correct_rate':ratio(known_correct,known),'coverage':ratio(accepted,n),
            'rejection_rate':ratio(n-accepted,n),'unknown_false_accept_rate':ratio(false_accept,unknown)}
    if target:
        positives=sum(t==target for t in actual); negatives=n-positives
        fn=sum(t==target and p!=target for p,t in zip(predictions,actual))
        fp=sum(t!=target and p==target for p,t in zip(predictions,actual))
        result['target']={'positives':positives,'negatives':negatives,'misses':fn,'false_alerts':fp,
                          'false_negative_rate':ratio(fn,positives),'false_positive_rate':ratio(fp,negatives)}
    return result


def run(config_path, output, text_experiment, windows):
    import cv2
    from operator_library import (Gallery, SCALES, exact_name_candidate, load_gallery, normalized,
                                  operator_key, save_gallery, sha)
    from shop_roi import ShopLocator
    from validate_sample import validate_sample
    from shop_experiment import iou
    from vision_methods import TARGET_MIN, TEMPLATE_MIN, TEMPLATE_MARGIN, crop, fraction, portrait

    cv2.setNumThreads(1)
    config=json.loads(local_file(config_path,TRIAL).read_text(encoding='utf-8'))
    base_path=local_file(PRIVATE/'shop-20261126-01/first.bmp',PRIVATE)
    locator=ShopLocator(cv2.imread(str(base_path)), 'v2')
    result={'schema_version':1,'kind':'retrospective_cross_match','roi_commit':'a30a29a',
            'base_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'command':[sys.executable,*sys.orig_argv[1:]],'source_sha256':{p:sha(Path(__file__).with_name(p)) for p in
               ('operator_trial.py','operator_library.py','shop_roi.py','vision_methods.py')},
            'config_sha256':sha(config_path),'baseline_image_sha256':sha(base_path),
            'identity_config':{'threshold':TEMPLATE_MIN,'margin':TEMPLATE_MARGIN,'target_threshold':TARGET_MIN,'scales':SCALES},
            'samples':{},'timing':{},'results':{},'status':'Blocked'}
    output.mkdir(parents=True,exist_ok=False)
    source_refs={}; probes=[]; test_names={}; match_groups={}
    try:
        check_storage()
        for source in config['samples']:
            name=source['directory']; group=source['match']; purpose=source['purpose']
            if Path(name).name!=name or name in result['samples'] or purpose not in ('gallery','test'):
                raise ValueError('Invalid or duplicate source mapping')
            if match_groups.setdefault(group,purpose)!=purpose:
                raise ValueError('Match leakage between gallery and test')
            path=local_file(PRIVATE/name/'first.bmp',PRIVATE)
            valid=validate_sample(path.parent)
            annotation_path=local_file(path.parent/'annotation.json',PRIVATE)
            annotations=json.loads(annotation_path.read_text(encoding='utf-8'))
            frame=cv2.imread(str(path))
            layout,latency=timed(lambda:locator.locate(frame),20)
            truth=annotations['cards']
            overlaps=[iou(b,a['rect']) for b,a in zip(layout.cards,truth)]
            passed=len(layout.cards)==len(truth) and bool(overlaps) and min(overlaps)>=.70
            result['samples'][name]={'purpose':purpose,'match':group,'source_image_sha256':valid['image_sha256'],
                'annotation_sha256':sha(annotation_path),'width':frame.shape[1],'height':frame.shape[0],
                'predicted_cards':len(layout.cards),'expected_cards':len(truth),'ious':overlaps,'passed':passed,
                'locate_timing':latency,'curated_operators':len(source['operators'])}
            if not passed:
                continue
            for record in source['operators']:
                z=record['slot']-1
                if z<0 or z>=len(truth) or normalized(record['observed_label'])!=normalized(truth[z]['display_name']):
                    raise ValueError('Curated label disagrees with the existing human observation')
                identity=operator_key(record['operator_name'])
                tile=crop(frame,layout.cards[z]); pixels=portrait(tile)
                if purpose=='gallery':
                    entry={'operator_name':record['operator_name'],'source_kind':'A','source':str(path.relative_to(ROOT).as_posix()),
                           'source_sha256':valid['image_sha256'],'source_version':annotations.get('game_version'),
                           'source_epoch':annotations['capture_epoch'],'source_match':group,
                           'source_annotation_sha256':sha(annotation_path),'slot':z+1,'roi':layout.cards[z],
                           'identity_evidence':record.get('identity_evidence','local curated visible label')}
                    source_refs.setdefault(identity,(entry,pixels))
                else:
                    probes.append((identity,pixels,fraction(tile,(.24,.74,.95,.90)).copy()))
                    test_names[identity]=record['operator_name']
        if not source_refs or not probes:
            raise RuntimeError('No valid gallery/test crops after frozen geometry')
        save_gallery(output/'gallery',source_refs.values())
        # First process disk read after writing, without any OS cache purge.
        t=time.perf_counter_ns()
        manifest,raw=load_gallery(output/'gallery')
        result['first_read_and_verify_ms']=(time.perf_counter_ns()-t)/1e6
        _, result['hot_gallery_read_and_verify']=timed(lambda:load_gallery(output/'gallery'),10)
        known=set(raw)
        ids=list(raw)
        expected=[item[0] for item in probes]
        pixels=[item[1] for item in probes]
        target=operator_key(config['target_name'])
        if target not in known:
            raise ValueError('Target is missing from the approved local gallery')
        result['sample_counts']={'distinct_gallery_ids':len(known),'test_operator_observations':len(expected),
            'unique_test_operator_ids':len(set(expected)),'gallery_match_count':sum(p=='gallery' for p in match_groups.values()),
            'test_match_count':sum(p=='test' for p in match_groups.values()),'total_local_curated_ids':len(known|set(expected))}
        result['library_digest']=sha(output/'gallery/library.json')
        # Put the study target first in all timing scales. Duplicate identities are never added.
        ordered=[target]+[x for x in ids if x!=target]
        for scale_count in sorted({1,min(5,len(ordered)),len(ordered)}):
            subset={key:raw[key] for key in ordered[:scale_count]}
            by_size={}
            for method,scales in [('normalized',(1.,)),('multiscale',SCALES)]:
                gallery,precompute=timed(lambda:Gallery(subset,scales),12)
                _,one=timed(lambda:gallery.identify(pixels[0]))
                predictions,multi=timed(lambda:[gallery.identify(p) for p in pixels])
                target_predictions,target_time=timed(lambda:[gallery.identify(p,(target,),threshold=TARGET_MIN) for p in pixels])
                by_size[method]={'precompute':precompute,'one':one,'batch':multi,'target_subset':target_time}
                if scale_count==len(ordered):
                    result['results'][method]=evaluate(predictions,expected,known)
                    result['results'][method+'_target']=evaluate(target_predictions,expected,{target},target)
            result['timing'][str(scale_count)]=by_size

        if text_experiment:
            from rapidocr_adapter import build_engine
            engine,_=build_engine(output,dictionary_root=TRIAL)
            text_rows={}
            # Exact curated names, used as a validation index; excludes fuzzy and substring matches.
            name_index={normalized(r['operator_name']):r['operator_id'] for r in manifest['records']}
            text_truth=[normalized(test_names[i]) for i in expected]

            def text_quality(rows):
                def unique_text(texts):
                    distinct={normalized(t) for t in texts if normalized(t)}
                    return next(iter(distinct)) if len(distinct)==1 else None
                raw_names=[unique_text(r) for r in rows]
                identity_candidates=[exact_name_candidate(r,name_index) for r in rows]
                return {'raw_exact':evaluate(raw_names,text_truth,set(text_truth)),
                        'gallery_checked':evaluate(identity_candidates,expected,known,target)}
            for scale in (1,2):
                bands=[b if scale==1 else cv2.resize(b,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC) for _,_,b in probes]
                for key,use_det in [('E',True),('F',False)]:
                    rows,latency=timed(lambda:[list(engine(b,use_det=use_det,use_cls=use_det).txts or []) for b in bands],5)
                    text_rows[f'{key}/{scale}x']={'text':rows,'timing':latency,'quality':text_quality(rows)}
                if windows:
                    wall=[]; engine_ms=[]; texts=[]
                    for i,band in enumerate(bands,1):
                        resource_sample()
                        image=output/f'windows-{scale}x-{i}.png'
                        if not cv2.imwrite(str(image),band):
                            raise OSError('Cannot write a local identical OCR band')
                        t=time.perf_counter_ns()
                        proc=subprocess.run([str(ROOT/'build/i0/ocr.exe'),str(image),'zh-Hans-CN'],capture_output=True,timeout=10)
                        wall.append((time.perf_counter_ns()-t)/1e6)
                        if proc.returncode:
                            text_rows[f'D/{scale}x']={'exit_code':proc.returncode,'completed_crops':len(engine_ms)}
                            break
                        payload=json.loads(proc.stdout)
                        r=[row['text'] for row in payload['lines']]
                        texts.append(r); engine_ms.append(payload['recognize_ms'])
                    else:
                        text_rows[f'D/{scale}x']={'model':stats(engine_ms),'process_wall':stats(wall),
                                                 'quality':text_quality(texts),'text':texts}
            result['ocr']=text_rows
        result['status']='Pass'
    except Exception as exc:
        result['error']=str(exc)
        raise
    finally:
        result['resource']=resource_sample(enforce=False)
        result['disk_bytes_before_result']=check_storage()
        (output/'raw.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('config',type=Path); ap.add_argument('output',type=Path)
    ap.add_argument('--ocr',action='store_true'); ap.add_argument('--windows',action='store_true')
    args=ap.parse_args()
    out=args.output.resolve()
    if out==TRIAL or not out.is_relative_to(TRIAL) or out.exists():
        ap.error('Choose a new child directory in private/i0/operator-round3')
    print(json.dumps(configure_process()),flush=True)
    resource_sample()
    run(args.config,out,args.ocr,args.windows)
