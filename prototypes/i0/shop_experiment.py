"""Reproduce the local I0 dynamic ROI and per-crop comparison."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ocr_runtime_guard import ROOT, BUDGET, budget_bytes, configure_process, local_file, resource_sample
from rapidocr_benchmark import stats

PRIVATE = ROOT / 'private/i0'
DESTINATION = PRIVATE / 'shop-roi-0001'


def iou(left, right):
    area = lambda b: (b[2]-b[0])*(b[3]-b[1])
    intersect = max(0,min(left[2],right[2])-max(left[0],right[0]))*max(0,min(left[3],right[3])-max(left[1],right[1]))
    return intersect/(area(left)+area(right)-intersect)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def names_only(text):
    return ''.join(unicodedata.normalize('NFKC',text).split())


def run(output, methods, run_windows, held_name, profile, process_configuration):
    import cv2
    import numpy as np
    from scheduler import Scheduler
    from shop_roi import ShopLocator, changed, watch_pixels
    from validate_sample import validate_sample
    from vision_methods import (FeatureMatcher, TARGET_MIN, TEMPLATE_MIN, crop, digit_glyph,
                                fraction, portrait, template_identify, template_score)

    cv2.setNumThreads(1)
    cv2.setRNGSeed(0)
    raw = {'roi': {}, 'methods': {}, 'scheduler': {}, 'inputs': {}, 'process_configuration':process_configuration}
    output.mkdir(exist_ok=False,parents=True)
    results = output/'raw.json'

    def save():
        results.write_text(json.dumps(raw,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        check_storage()

    def check_storage():
        total=budget_bytes()+sum(p.stat().st_size for p in DESTINATION.rglob('*') if p.is_file())
        if total>BUDGET:
            raise RuntimeError('Combined 1GiB experiment disk cap exceeded')
        raw['experiment_bytes_observed']=total

    def bounded():
        resource_sample()
        check_storage()

    def timed(operation, repeats=20, warmup=3):
        bounded()
        for _ in range(warmup):
            resource_sample()
            operation()
        elapsed=[]
        cpu=[]
        result=None
        for _ in range(repeats):
            resource_sample()
            start=time.perf_counter_ns(); begin_cpu=time.process_time_ns()
            result=operation()
            elapsed.append((time.perf_counter_ns()-start)/1e6)
            cpu.append((time.process_time_ns()-begin_cpu)/1e6)
        return result, {'elapsed_ms':elapsed,'process_cpu_ms':cpu,'stats':stats(elapsed),'prewarm':warmup,'resource':resource_sample()}

    def read(sample):
        path=local_file(PRIVATE/sample/'first.bmp',PRIVATE)
        header=path.open('rb')
        with header:
            data=header.read(26)
        width=int.from_bytes(data[18:22],'little',signed=True)
        height=abs(int.from_bytes(data[22:26],'little',signed=True))
        if data[:2]!=b'BM' or not (0<width<=4096 and 0<height<=4096):
            raise ValueError('Unsupported local BMP size')
        image=cv2.imread(str(path),cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError('Local image decode failed')
        raw['inputs'][sample]={'sha256':sha(path),'size':[width,height]}
        return image

    def check(name, image, expected, kind, truth=None):
        layout,timing=timed(lambda: locator.locate(image),20,3)
        slots=len(layout.cards)
        overlaps=[iou(a,b['rect']) for a,b in zip(layout.cards,truth)] if truth else None
        passed=(slots==expected and (overlaps is None or (len(overlaps)==len(truth) and min(overlaps,default=0)>=.70))) if expected is not None else None
        raw['roi'][name]={'kind':kind,'expected_cards':expected,'predicted_cards':slots,'candidate':layout.reason,
                         'anchors':layout.scores,'boxes':layout.cards,'iou':overlaps,'pass':passed,'timing':timing}
        save()
        return layout

    try:
        bounded()
        raw['opencv_threads']=cv2.getNumThreads()
        raw['build']={'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                      'source_sha256':{n:sha(Path(__file__).with_name(n)) for n in
                                       ('shop_roi.py','vision_methods.py','shop_experiment.py','rapidocr_adapter.py')},
                      'command':[sys.executable,*sys.orig_argv[1:]],'python':sys.version.split()[0],
                      'opencv':cv2.__version__}
        raw['config']={'profile':profile,'anchors':ShopLocator.ANCHORS,'anchor_scale_grid':ShopLocator.SCALES,
                       'anchor_threshold':ShopLocator.MIN_SCORE,'edge_persistence':ShopLocator.MIN_EDGE_PERSISTENCE,
                       'weak_title_high_control': [.70,.90] if profile=='v2' else None,
                       'pitch_ratio': [.78,1.22] if profile=='v2' else None,
                       'identity_threshold':TEMPLATE_MIN,'target_threshold':TARGET_MIN,'name_band': [.24,.74,.95,.90]}
        base_name='shop-20261126-01'
        sample=PRIVATE/base_name
        validate_sample(sample)
        base=read(base_name)
        truth=json.loads((sample/'annotation.json').read_text(encoding='utf-8'))['cards']
        raw['inputs'][base_name]['annotation_sha256']=sha(sample/'annotation.json')
        locator=ShopLocator(base,profile)
        calibration=check('calibration',base,len(truth),'real_calibration',truth)
        for negative in ('home-20261126-01','home-20261126-02'):
            check(negative,read(negative),0,'real_home')
        small=cv2.resize(base,(960,519),interpolation=cv2.INTER_AREA)
        check('rescaled',small,len(truth),'derived')
        check('padded',cv2.copyMakeBorder(small,34,28,60,60,cv2.BORDER_CONSTANT,value=(0,0,0)),len(truth),'derived')
        check('black',np.zeros_like(small),0,'synthetic')
        covered=small.copy(); covered[470:500,825:870]=40
        check('covered_anchor',covered,0,'derived')
        modal=small.copy(); modal[185:450,245:720]=90
        check('modal',modal,0,'derived')
        partial=small.copy(); partial[400:462,485:530]=110
        check('inside_card_occlusion',partial,0,'derived')
        fewer=small.copy(); fewer[369:,681:803]=fewer[369:,805:806]
        check('one_card_removed',fewer,len(truth)-1,'derived')
        animation=cv2.GaussianBlur(small,(15,15),4)
        check('blurred_transition',animation,0,'derived')
        holdout=None
        held_truth=None
        held_layout=None
        if held_name is not None:
            if Path(held_name).name!=held_name or held_name==base_name:
                raise ValueError('Holdout must be a different local sample directory name')
            holdout=read(held_name)
            held_ann=PRIVATE/held_name/'annotation.json'
            if held_ann.exists():
                validate_sample(held_ann.parent)
                held_truth=json.loads(held_ann.read_text(encoding='utf-8'))['cards']
                raw['inputs'][held_name]['annotation_sha256']=sha(held_ann)
            previously_seen=held_name=='shop-20261127-independent-01' and profile=='v2'
            cohort='seen_failure_regression' if previously_seen else 'independent'
            held_layout=check(cohort,holdout,len(held_truth) if held_truth else None,
                              'real_regression' if previously_seen else 'real_held_out',held_truth)
        if not calibration.cards or not raw['roi']['calibration']['pass']:
            raw['block']='Calibration geometry failed. Identity scoring not started.'
            return

        lsmall=locator.locate(small)
        probe=small.copy()
        hw=lsmall.watch
        if hw:
            x0,y0,x1,y1=hw
            probe[y0+18:y0+38,x1-28:x1-8]=255-probe[y0+18:y0+38,x1-28:x1-8]
        normal_pixels=watch_pixels(small,lsmall)
        changed_pixels=watch_pixels(probe,lsmall)
        _,change_timing=timed(lambda: changed(normal_pixels,changed_pixels))
        s=Scheduler()
        s.observe(1,0); token=s.take('target'); shown=s.commit(token,'candidate',1)
        s.observe(2,100,changed=changed(normal_pixels,changed_pixels),stable=False)
        hidden=s.display('target',100) is None
        rejected=not s.commit(token,'stale',101)
        s.observe(3,200); restored=s.commit(s.take('target'),'candidate',201)
        raw['scheduler']={'kind':'synthetic_patch_on_real_calibration','before':shown,'withdrew':hidden,
                          'stale_rejected':rejected,'restored':restored,'unchanged_detected':not changed(normal_pixels,normal_pixels),
                          'virtual_times_ms':[0,1,100,101,200,201],'change_timing':change_timing}
        save()
        if not methods:
            return
        # Geometry comes from the locator; human labels assign identities and score outputs.
        names=[c['display_name'] for c in truth]
        tiles=[crop(base,b) for b in calibration.cards]
        references={n:portrait(tile) for n,tile in zip(names,tiles) if n}
        target=names[1]
        orb=FeatureMatcher(references)
        band=(.24,.74,.95,.90)
        samples=[('calibration',base,calibration,truth)]
        if held_layout and held_layout.cards and held_truth and raw['roi'][cohort]['pass']:
            samples.append((cohort,holdout,held_layout,held_truth))

        def compare(key, cohort, inputs, expected, algo, *, repeats=15, preprocess=lambda a:a, frame=None):
            prepared=[preprocess(a) for a in inputs]
            full = lambda: [algo(preprocess(a)) for a in inputs]
            result, duration=timed(lambda:[algo(a) for a in prepared],repeats,2)
            _, total=timed(full,repeats,2)
            raw['methods'][f'{key}/{cohort}']={'algorithm_ms':duration,'crop_preprocessing_and_algorithm_ms':total,
                                              'expected':expected,'result':result}
            if key in ('A','B'):
                raw['methods'][f'{key}/{cohort}']['gallery_contains_truth']=[n in references for n in expected]
            if frame is not None:
                _, end_to_end=timed(lambda:[algo(preprocess(crop(frame,b))) for b in locator.locate(frame).cards],repeats,2)
                raw['methods'][f'{key}/{cohort}']['roi_to_output_ms']=end_to_end
            save()

        for cohort, frame, layout, labels in samples:
            boxes=layout.cards
            source=[crop(frame,b) for b in boxes]
            expected=[c['display_name'] for c in labels]
            compare('A',cohort,source,expected,lambda p:template_identify(p,references),preprocess=portrait,frame=frame)
            compare('B',cohort,source,expected,orb.identify,preprocess=portrait,frame=frame)
            compare('C',cohort,source,[n==target for n in expected],
                    lambda p:template_score(p,references[target])>=TARGET_MIN,preprocess=portrait,frame=frame)
        perturbed=[cv2.resize(cv2.resize(tile,None,fx=.42,fy=.42,interpolation=cv2.INTER_AREA),(tile.shape[1],tile.shape[0])) for tile in tiles]
        compare('A','derived',perturbed,names,lambda p:template_identify(p,references),preprocess=portrait)
        compare('B','derived',perturbed,names,orb.identify,preprocess=portrait)
        compare('C','derived',perturbed,[n==target for n in names],lambda p:template_score(p,references[target])>=TARGET_MIN,preprocess=portrait)

        def target_present(frame, layout):
            return any(template_score(portrait(crop(frame,b)),references[target])>=TARGET_MIN for b in layout.cards)

        absent=base.copy()
        target_box=calibration.cards[1]
        tile=crop(absent,target_box)
        fraction(tile,(.12,.10,.90,.70))[:]=96
        seen=target_present(base,calibration)
        missing=not target_present(absent,calibration)
        s=Scheduler()
        s.observe(1,0); old=s.take('target'); s.commit(old,seen,1)
        s.observe(2,100,changed=changed(watch_pixels(base,calibration),watch_pixels(absent,calibration)),stable=False)
        invalid=s.display('target',100) is None and not s.commit(old,True,101)
        s.observe(3,200,changed=False); s.commit(s.take('target'),not missing,201)
        raw['scheduler']['pixel_target']={'seen_before':seen,'absent_after':missing,'stale_rejected':invalid,
                                           'recovered_to_absent':s.display('target',201) is False}
        save()

        if run_windows:
            out=output/'windows'; out.mkdir()
            exe=ROOT/'build/i0/ocr.exe'
            for cohort, frame, layout, labels in samples:
                rows=[]
                for i,b in enumerate(layout.cards):
                    bounded()
                    png=out/f'{cohort}-{i}.png'
                    if not cv2.imwrite(str(png),fraction(crop(frame,b),band)):
                        raise OSError('Write identical name band for Windows OCR failed')
                    start=time.perf_counter_ns()
                    completed=subprocess.run([str(exe),str(png),'zh-Hans-CN'],capture_output=True,timeout=15,check=False)
                    wall=(time.perf_counter_ns()-start)/1e6
                    if completed.returncode:
                        raw['windows_error']={'exit_code':completed.returncode,'stderr':completed.stderr.decode(errors='replace')}
                        break
                    response=json.loads(completed.stdout)
                    rows.append({'texts':[l['text'] for l in response['lines']],'model_ms':response['recognize_ms'],'wall_ms':wall})
                raw['methods'][f'D/{cohort}']={'calls':rows,'expected':[c['display_name'] for c in labels]}
                save()

        from rapidocr_adapter import build_engine
        engine,info=build_engine(output,dictionary_root=DESTINATION)
        raw['runtime']={k:info[k] for k in ('imports_ms','model_and_native_initialization_ms','models','dictionary_sha256','opencv_threads','openblas')}
        for cohort, frame, layout, labels in samples:
            source=[crop(frame,b) for b in layout.cards]
            expected=[c['display_name'] for c in labels]
            compare('E',cohort,source,expected,lambda p:list(engine(p).txts or []),repeats=5,preprocess=lambda p:fraction(p,band),frame=frame)
            compare('F',cohort,source,expected,lambda p:list(engine(p,use_det=False,use_cls=False).txts or []),repeats=5,preprocess=lambda p:fraction(p,band),frame=frame)
        from text_fields import parse_unsigned
        numeric=crop(base,(3447,1900,3512,1969))
        compare('H','calibration_unverified',[numeric],[None],lambda p:[parse_unsigned(t) for t in engine(p,use_det=False,use_cls=False).txts or []],repeats=10)
        digits={str(i):np.zeros((72,56),np.uint8) for i in range(10)}
        for name,picture in digits.items():
            cv2.putText(picture,name,(6,55),cv2.FONT_HERSHEY_SIMPLEX,1.7,255,3,cv2.LINE_AA)
        glyphs={name:digit_glyph(d) for name,d in digits.items()}
        compare('G','synthetic',[cv2.resize(d,(43,55)) for d in digits.values()],list(digits),
                lambda p:template_identify(p,glyphs),preprocess=digit_glyph)
    except Exception as exc:
        raw['error']=f'{type(exc).__name__}: {exc}'
        raise
    finally:
        raw['resource_after']=resource_sample(enforce=False)
        save()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--methods',action='store_true')
    parser.add_argument('--windows',action='store_true')
    samples=parser.add_mutually_exclusive_group()
    samples.add_argument('--holdout',action='store_true',help='Use the first independent sample (v2 regression)')
    samples.add_argument('--holdout-sample',help='Use a separate local sample by directory name')
    parser.add_argument('--profile',choices=('v1','v2'),default='v1')
    args=parser.parse_args()
    output=args.output.resolve()
    if output==DESTINATION or not output.is_relative_to(DESTINATION) or output.exists():
        parser.error('Choose a new private/i0/shop-roi-0001 child directory')
    if Path(sys.prefix).resolve()!=ROOT/'.venv-i0-ocr':
        parser.error('Use the approved .venv-i0-ocr')
    resource_sample()
    configuration=configure_process()
    print(json.dumps(configuration))
    held_name='shop-20261127-independent-01' if args.holdout else args.holdout_sample
    run(output,args.methods,args.windows,held_name,args.profile,configuration)
