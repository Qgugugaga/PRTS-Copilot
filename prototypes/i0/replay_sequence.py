"""Bounded pixel replay with recorded event time and latest-state scheduling."""
import argparse
import csv
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ocr_runtime_guard import ROOT, BUDGET, budget_bytes, configure_process, local_file, resource_sample
from rapidocr_benchmark import stats

PRIVATE=ROOT/'private/i0'
REAL=PRIVATE/'replay-round3'
EXPERIMENT=PRIVATE/'operator-round3'
MAX_FRAMES=120
MAX_BYTES=256*1024**2


def timeline(folder):
    from frame_views import envelope

    meta=json.loads(local_file(folder/'metadata.json',folder).read_text(encoding='utf-8'))
    if meta['sequence_format']!='i0-bmp-v1' or meta['source'] not in ('WGC','Synthetic'):
        raise ValueError('Unsupported sequence format/source')
    if meta['source']=='WGC' and folder.parent!=REAL.resolve():
        raise ValueError('WGC replay must come from approved local capture directory')
    wgc=meta['source']=='WGC'
    acquired={}
    previous_stamp=None
    previous_wgc=None
    if wgc:
        left,top,source_w,source_h=meta['content_rect']
        source=(source_w,source_h)
        if (left,top)!=(0,0) or not all(0<n<=4096 for n in source) or meta['nominal_interval_ns']!=50_000_000:
            raise ValueError('WGC source dimensions or rate outside capture contract')
    with local_file(folder/'frames.csv',folder).open(newline='',encoding='utf-8') as f:
        for row in csv.DictReader(f):
            key=int(row['frame_id'])
            stamp=int(row['monotonic_ns'])
            device=int(row['wgc_100ns']) if wgc else None
            if key!=len(acquired)+1 or (previous_stamp is not None and stamp<=previous_stamp):
                raise ValueError('Invalid acquisition frame order')
            if wgc and ((int(row['width']),int(row['height']))!=source or device<=0
                        or (previous_wgc is not None and device<previous_wgc) or stamp<meta['capture_epoch']):
                raise ValueError('WGC source shape or clocks changed within epoch')
            acquired[key]=(stamp,device)
            previous_stamp,previous_wgc=stamp,device
    with local_file(folder/'sequence.csv',folder).open(newline='',encoding='utf-8') as f:
        rows=[]; total=0
        for item in csv.DictReader(f):
            key=int(item['frame_id']); stamp=int(item['monotonic_ns'])
            w,h=int(item['width']),int(item['height'])
            if item['path']!=f'frame-{key}.bmp' or not 320<=w<=960 or not 180<=h<=540:
                raise ValueError('Unsupported stored frame path or shape')
            device=int(item['wgc_100ns']) if wgc else None
            if acquired.get(key)!=(stamp,device) or (rows and (key<=rows[-1][0] or stamp<=rows[-1][1])):
                raise ValueError('Saved frame timeline does not match acquisition')
            if wgc and ((int(item['source_width']),int(item['source_height']))!=source or (w,h)!=envelope(source,(960,540))
                        or (rows and stamp-rows[-1][1]<meta['nominal_interval_ns'])):
                raise ValueError('Saved WGC dimensions or cadence outside capture contract')
            path=local_file(folder/item['path'],folder)
            total+=path.stat().st_size
            if len(rows)>=MAX_FRAMES or total>MAX_BYTES:
                raise ValueError('Replay exceeds per-clip bound')
            with path.open('rb') as bmp:
                header=bmp.read(54)
            if (len(header)!=54 or header[:2]!=b'BM' or header[28:34]!=b'\x20\x00\x00\x00\x00\x00'
                    or int.from_bytes(header[18:22],'little',signed=True)!=w
                    or abs(int.from_bytes(header[22:26],'little',signed=True))!=h or path.stat().st_size!=54+w*h*4):
                raise ValueError('Replay frame BMP mismatch')
            rows.append((key,stamp,path,(w,h)))
    if not rows or rows[-1][1]-rows[0][1]>6_000_000_000 or type(meta['capture_epoch']) is not int:
        raise ValueError('Replay clip has missing or out-of-range timeline')
    return meta,rows,len(acquired)


def score_labeled_events(folder, meta, events):
    label=folder/'events.json'
    if not label.exists():
        return None
    data=json.loads(local_file(label,folder).read_text(encoding='utf-8'))
    if (data.get('schema_version')!=1 or data.get('capture_epoch')!=meta['capture_epoch']
            or data.get('annotation_source')!='local_human'):
        raise ValueError('Invalid manual event provenance')
    indexed={r['frame_id']:r for r in events}
    seen=set(); counts={'labeled_positive':0,'labeled_negative':0,'unreliable':0,
                        'false_alerts':0,'misses':0,'display_during_unreliable':0}
    intervals=[]
    start_types={'target_appeared','target_disappeared','stopped_refresh','other'}
    for interval in data['intervals']:
        begin,end=interval['begin_frame'],interval['end_frame']
        expected=interval['target_present']; mark=interval.get('mark','other')
        if begin not in indexed or end not in indexed or begin>end or mark not in start_types or (expected is not None and type(expected) is not bool):
            raise ValueError('Invalid event span or truth value')
        frames=[frame for k,frame in indexed.items() if begin<=k<=end]
        expected_display=True if expected is True else False
        first=next((r for r in frames if r['display_candidate'] is expected_display),None)
        intervals.append({'mark':mark,'start_frame':begin,'end_frame':end,
                          'first_matching_candidate_ms':first['event_ms']-indexed[begin]['event_ms'] if first and expected is not None else None})
        for r in frames:
            key=r['frame_id']
            if key in seen: raise ValueError('Overlapping manual event intervals')
            seen.add(key)
            shown=r['display_candidate'] is True
            if expected is None:
                counts['unreliable']+=1
                counts['display_during_unreliable']+=shown
            elif expected:
                counts['labeled_positive']+=1
                counts['misses']+=not shown
            else:
                counts['labeled_negative']+=1
                counts['false_alerts']+=shown
    pos,neg=counts['labeled_positive'],counts['labeled_negative']
    return {**counts,'target_false_negative_rate':counts['misses']/pos if pos else None,
            'target_false_positive_rate':counts['false_alerts']/neg if neg else None,
            'intervals':intervals,'statistical_unit':'labeled saved frame in this video only'}


def synthetic(folder):
    """Create a labeled synthetic sequence from one local recorded image."""
    import cv2
    import numpy as np
    from PIL import Image
    source=local_file(PRIVATE/'shop-20261126-01/first.bmp',PRIVATE)
    ref=cv2.imread(str(source))
    static=cv2.resize(ref,(960,519),interpolation=cv2.INTER_AREA)
    motion=static.copy(); motion[390:475,260:360]=255-motion[390:475,260:360]
    scene=[static,static,static,motion,static,np.zeros_like(static),static,static,static]
    folder.mkdir(parents=True,exist_ok=False)
    (folder/'metadata.json').write_text(json.dumps({'source':'Synthetic','sequence_format':'i0-bmp-v1','capture_epoch':1,
                 'nominal_interval_ns':50_000_000,'source_kind':'edited repetition of the original calibration still'}),encoding='utf-8')
    with (folder/'frames.csv').open('x',newline='') as frame_file,(folder/'sequence.csv').open('x',newline='') as seq_file:
        frame_writer=csv.writer(frame_file); seq_writer=csv.writer(seq_file)
        frame_writer.writerow(['frame_id','monotonic_ns'])
        seq_writer.writerow(['frame_id','monotonic_ns','wgc_100ns','width','height','source_width','source_height','path'])
        for i,bgr in enumerate(scene,1):
            resource_sample()
            name=f'frame-{i}.bmp'; stamp=1_000_000_000+(i-1)*50_000_000
            # 32-bit BI_RGB matches the C++ sequence container, no WGC timestamps are fabricated.
            Image.fromarray(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGBA)).save(folder/name)
            frame_writer.writerow([i,stamp]); seq_writer.writerow([i,stamp,0,960,519,960,519,name])


def card_signature(image, cards):
    import cv2
    from vision_methods import crop

    return tuple(cv2.resize(cv2.cvtColor(crop(image,box),cv2.COLOR_BGR2GRAY),
                            (192,48),interpolation=cv2.INTER_AREA) for box in cards)


def replay(folder, gallery_dir, target_name, injected_delay_ms, watch_region='shop', locator_version='v2'):
    import cv2
    from operator_library import Gallery, operator_key, load_gallery, sha
    from scheduler import Scheduler
    from shop_roi import ShopLocator, watch_pixels, changed
    from vision_methods import crop, portrait, TARGET_MIN

    cv2.setNumThreads(1)
    meta,rows,acquired=timeline(folder)
    if (gallery_dir is None)!=(target_name is None):
        raise ValueError('Provide both gallery and target name for target replay')
    if gallery_dir:
        _,refs=load_gallery(gallery_dir)
        gallery=Gallery(refs)
        identity=operator_key(target_name)
        if identity not in refs:
            raise ValueError('Target not in gallery')
    reference=cv2.imread(str(local_file(PRIVATE/'shop-20261126-01/first.bmp',PRIVATE)))
    if locator_version=='v3':
        from shop_roi_v3 import ShopLocatorV3
        locator=ShopLocatorV3(reference)
    elif locator_version=='v2':
        locator=ShopLocator(reference,'v2')
    else:
        raise ValueError('Unsupported locator version')
    scheduler=Scheduler(kinds=('target',))
    scheduler.switch('replay',0)
    old_layout=None; previous=None; stable=0; pending=None
    rejected=committed=0
    changes=0; events=[]; jobs=[]; locate_ms=[]; infer_ms=[]; candidate_latencies=[]
    last_change=None

    def complete(until):
        nonlocal pending, rejected, committed
        if pending is None or pending[0]>until:
            return
        ready,token,candidate,job=pending
        if scheduler.commit(token,candidate,ready):
            committed+=1
            candidate_latencies.append(ready-token.observed_ms)
            job['result']='committed'
        else:
            rejected+=1
            job['result']='discarded'
        pending=None

    start=rows[0][1]
    for key,stamp,path,dims in rows:
        resource_sample()
        now=(stamp-start)//1_000_000
        complete(now-1)
        frame=cv2.imread(str(path))
        if frame is None or frame.shape[:2]!=(dims[1],dims[0]):
            raise ValueError('Cannot decode replay frame')
        t=time.perf_counter_ns()
        layout=locator.locate(frame)
        geometry=layout.cards
        signature=card_signature(frame,geometry) if watch_region=='cards' else watch_pixels(frame,layout)
        locate_ms.append((time.perf_counter_ns()-t)/1e6)
        shift=old_layout is not None and (len(geometry)!=len(old_layout) or any(
            max(abs(a-b) for a,b in zip(x,y))>4 for x,y in zip(geometry,old_layout)))
        if watch_region=='cards':
            dirty=shift or not previous or not signature or any(changed(a,b) for a,b in zip(previous,signature))
        else:
            dirty=shift or changed(previous,signature)
        changes+=int(dirty)
        if dirty:
            last_change=now
        stable=0 if dirty or not geometry else stable+1
        scheduler.observe(key,now,changed=dirty,reliable=bool(geometry),stable=stable>=1)
        complete(now)
        previous,old_layout=signature,geometry
        output=scheduler.display('target',now)
        if dirty and output is not None:
            raise AssertionError('A stale candidate survived geometry/pixel change')
        if pending is None and (token:=scheduler.take('target')) is not None:
            # The mailbox only retains the newest unconsumed token. A worker result is event-time delayed.
            t=time.perf_counter_ns()
            candidate=any(gallery.identify(portrait(crop(frame,b)),(identity,),threshold=TARGET_MIN)==identity
                          for b in geometry) if gallery_dir else bool(geometry)
            infer_ms.append((time.perf_counter_ns()-t)/1e6)
            job={'source_frame':key,'submitted_ms':now,'ready_ms':now+injected_delay_ms,
                 'last_change_ms':last_change}
            jobs.append(job)
            pending=(now+injected_delay_ms,token,candidate,job)
        events.append({'frame_id':key,'event_ms':now,'pixel_change':dirty,'roi_count':len(geometry),
                       'algorithm_state':'stable' if stable else 'changing' if geometry else 'unreliable',
                       'roi_reason':layout.reason,'anchor_scores':layout.scores,
                       'cards':geometry,
                       'display_candidate':output,'busy':pending is not None})
    last=(rows[-1][1]-start)//1_000_000
    complete(last+injected_delay_ms)
    gaps=[(b[1]-a[1])/1e6 for a,b in zip(rows,rows[1:])]
    return {'capture_kind':meta['source'],'capture_epoch':meta['capture_epoch'],'acquired_frames':acquired,
            'saved_frames':len(rows),'acquired_but_not_saved':acquired-len(rows),'unobserved_source_drops':None,
            'saved_interval_ms':stats(gaps) if gaps else None,'sha256_frames':{p.name:sha(p) for _,_,p,_ in rows},
            'dimensions':sorted({size for _,_,_,size in rows}),'pixel_changes':changes,'old_results_dropped':rejected,
            'committed_results':committed,'submitted_results':len(jobs),'jobs':jobs,
            'mailbox_capacity':1,'max_in_flight':1,'events':events,
            'roi_and_signature_ms':stats(locate_ms),'target_algorithm_ms':stats(infer_ms) if infer_ms else None,
            'event_time_completion_ms':stats(candidate_latencies) if candidate_latencies else None,
            'injected_delay_ms':injected_delay_ms,'watch_region':watch_region,'feedback_wall_ms':None,
            'target_ground_truth':score_labeled_events(folder,meta,events) if gallery_dir else None,
            'endpoint':'offline execution and simulated worker delay on recorded capture timestamps',
            'resource':resource_sample()}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('clip',type=Path); parser.add_argument('report',type=Path)
    parser.add_argument('--make-synthetic',action='store_true')
    parser.add_argument('--gallery',type=Path); parser.add_argument('--target')
    parser.add_argument('--delay-ms',type=int,default=80)
    parser.add_argument('--watch-region',choices=('shop','cards'),default='shop')
    args=parser.parse_args()
    configure_process()
    resource_sample()
    clip=args.clip.resolve(); output=args.report.resolve()
    if not output.is_relative_to(EXPERIMENT) or output.exists() or not 1<=args.delay_ms<=500:
        parser.error('Use a new private operator trial file and 1–500ms injected delay')
    if args.make_synthetic:
        if not clip.is_relative_to(EXPERIMENT) or clip.exists():
            parser.error('Synthetic clip requires a new local operator trial directory')
        gone=budget_bytes()+sum(p.stat().st_size for p in EXPERIMENT.rglob('*') if p.is_file())
        if gone+20*1024**2>BUDGET:
            parser.error('Insufficient I0 experiment disk budget')
        synthetic(clip)
    else:
        if not clip.is_relative_to(PRIVATE):
            parser.error('Replay must be in private/i0')
    gallery=args.gallery.resolve() if args.gallery else None
    if gallery and not gallery.is_relative_to(EXPERIMENT):
        parser.error('Gallery must be in private operator trial directory')
    result=replay(clip,gallery,args.target,args.delay_ms,args.watch_region)
    result['command']=[sys.executable,*sys.orig_argv[1:]]
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf-8') as out:
        json.dump(result,out,ensure_ascii=False,indent=2)
    print(json.dumps({k:result[k] for k in ('capture_kind','saved_frames','old_results_dropped','committed_results')}))
