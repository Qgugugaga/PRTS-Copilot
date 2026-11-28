"""Six-second local online consumer of the existing WGC sequence format."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from ocr_runtime_guard import ROOT, configure_process, resource_sample, budget_bytes
from scheduler import Scheduler

PRIVATE=ROOT/'private/i0'
FINAL=PRIVATE/'replay-round3/seq-03'
CALIBRATION=PRIVATE/'shop-20261126-01/first.bmp'
GALLERY=PRIVATE/'operator-round3/study-01/gallery'
TARGET='霜叶'
INPUT_LIMIT=32*1024


def last_published_frame(data):
    if len(data)>INPUT_LIMIT:
        raise ValueError('Sequence index exceeded expected size')
    rows=data.split(b'\n')[:-1]
    if len(rows)<2:
        return None
    row=next(csv.reader([rows[-1].decode('ascii')]))
    key,ns,wgc,w,h,source_w,source_h=map(int,row[:7])
    if (key<1 or ns<1 or wgc<1 or not 320<=w<=960 or not 180<=h<=540
            or not w<=source_w<=4096 or not h<=source_h<=4096 or row[7:]!=[f'frame-{key}.bmp']):
        raise ValueError('Invalid WGC index row')
    return key,ns,wgc,w,h,row[7]


def run(handle, binary_hash):
    controls=configure_process()
    budget_bytes()
    resource_sample()
    import cv2
    from operator_library import Gallery, operator_key, load_gallery, sha
    from replay_sequence import card_signature
    from shop_roi import ShopLocator, changed
    from vision_methods import crop, portrait, TARGET_MIN
    cv2.setNumThreads(1)
    exe=ROOT/'build/i0-final/capture.exe'
    if sha(exe)!=binary_hash or FINAL.exists() or FINAL.resolve()!=FINAL:
        raise ValueError('Capture binary SHA or final sequence path mismatch')
    _,refs=load_gallery(GALLERY)
    gallery=Gallery(refs)
    target=operator_key(TARGET)
    if target not in refs:
        raise ValueError('Frozen target absent')
    locator=ShopLocator(cv2.imread(str(CALIBRATION)),'v2')
    scheduler=Scheduler(kinds=('target',))
    scheduler.switch('user-selected',0)
    index=FINAL/'sequence.csv'
    epoch=None
    last_key=0
    previous_boxes=()
    previous=None
    pending=None
    displayed=None
    next_sample=0
    begin=time.perf_counter_ns()
    cpu_begin=time.process_time_ns()
    samples=[]
    journal=[]

    def match(image,boxes):
        start=time.perf_counter_ns()
        result=any(gallery.identify(portrait(crop(image,box)),(target,),threshold=TARGET_MIN)==target for box in boxes)
        return result,start,time.perf_counter_ns()

    def publish(value,now_ns):
        text='Candidate' if value is True else 'NoCandidate' if value is False else 'Unknown'
        print(text,flush=True)
        return {'kind':'feedback','value':text,'publish_ns':time.perf_counter_ns(),'decision_ns':now_ns}

    args=[str(exe),'capture-sequence',str(handle),'6',str(FINAL)]
    child=subprocess.Popen(args,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    with ThreadPoolExecutor(max_workers=1) as worker:
        try:
            while time.perf_counter_ns()-begin<9_000_000_000:
                now_ns=time.perf_counter_ns()
                if now_ns>=next_sample:
                    samples.append(resource_sample())
                    next_sample=now_ns+100_000_000
                row=last_published_frame(index.read_bytes()) if index.is_file() else None
                image=None
                if row and row[0]>last_key:
                    now_ns=time.perf_counter_ns()
                    key,observed_ns,wgc_ns100,w,h,name=row
                    if epoch is None:
                        meta=json.loads((FINAL/'metadata.json').read_text(encoding='utf-8'))
                        if meta['hwnd']!=handle or meta['source']!='WGC' or meta['resample']!='bilinear':
                            raise ValueError('Unexpected capture source')
                        epoch=meta['capture_epoch']
                    if not epoch<=observed_ns<=now_ns or not 0<=now_ns-observed_ns<9_000_000_000:
                        raise ValueError('Capture QPC and Python clock disagree')
                    start=time.perf_counter_ns()
                    image=cv2.imread(str(FINAL/name))
                    if image is None or image.shape[:2]!=(h,w):
                        raise ValueError('Invalid published frame pixels')
                    decoded=time.perf_counter_ns()
                    boxes=locator.locate(image).cards
                    signature=card_signature(image,boxes)
                    shifted=len(boxes)!=len(previous_boxes) or any(
                        max(abs(a-b) for a,b in zip(x,y))>4 for x,y in zip(boxes,previous_boxes))
                    dirty=shifted or not previous or not signature or any(changed(a,b) for a,b in zip(previous,signature))
                    complete=time.perf_counter_ns()
                    observed_ms=observed_ns//1_000_000
                    # The scheduler records frame age from the capture clock. A wall-time
                    # tick may already have reached a newer millisecond during a polling gap.
                    recent=complete-observed_ns<=scheduler.ttl_ms*1_000_000
                    scheduler.observe(key,max(scheduler.clock_ms,observed_ms),changed=dirty,
                                      reliable=bool(boxes) and recent,stable=not dirty)
                    previous,previous_boxes,last_key=signature,boxes,key
                    journal.append({'kind':'observation','frame':key,'epoch':epoch,'capture_ns':observed_ns,
                                    'wgc_100ns':wgc_ns100,'consumed_ns':now_ns,'decode_start_ns':start,
                                    'decoded_ns':decoded,'processed_ns':complete,'roi_count':len(boxes),
                                    'changed':dirty,'revision':scheduler.revision})
                now_ns=time.perf_counter_ns()
                if pending is not None and pending[0].done():
                    task,token,observed_ns=pending
                    value,match_start,match_end=task.result()
                    fresh=now_ns-observed_ns<=scheduler.ttl_ms*1_000_000
                    committed=fresh and scheduler.commit(token,value,now_ns//1_000_000)
                    journal.append({'kind':'result','frame':token.frame,'epoch':epoch,'revision':token.revision,
                                    'submitted_frame_capture_ns':observed_ns,'match_start_ns':match_start,
                                    'match_end_ns':match_end,'commit_ns':now_ns,'committed':committed})
                    pending=None
                value=scheduler.display('target',now_ns//1_000_000)
                if value is not displayed:
                    publish_event=publish(value,now_ns)
                    token=scheduler.displayed.get('target')
                    journal.append({**publish_event,'frame':token[0].frame if token else last_key,
                                    'epoch':epoch,'revision':scheduler.revision})
                    displayed=value
                if pending is None and image is not None:
                    token=scheduler.take('target')
                    if token is not None:
                        submitted=time.perf_counter_ns()
                        pending=worker.submit(match,image,boxes),token,row[1]
                        journal.append({'kind':'submission','frame':token.frame,'epoch':epoch,'revision':token.revision,
                                        'submitted_ns':submitted})
                if child.poll() is not None and image is None and pending is None:
                    break
                time.sleep(.004)
            else:
                raise TimeoutError('I0 final online time limit exceeded')
        finally:
            if child.poll() is None:
                child.kill()
            native_log=child.communicate()[0]
            if FINAL.is_dir():
                if displayed is not None:
                    journal.append({**publish(None,time.perf_counter_ns()),'reason':'source_exit','epoch':epoch})
                report={'command':args,'capture_exit':child.returncode,'native_log':native_log,'controls':controls,
                        'reader_wall_ns':time.perf_counter_ns()-begin,'reader_cpu_ns':time.process_time_ns()-cpu_begin,
                        'resource_samples':samples,'events':journal,'capture_epoch':epoch}
                with (FINAL/'online-sealed.json').open('x',encoding='utf-8') as out:
                    json.dump(report,out,indent=2)
    if child.returncode!=0 or last_key<1:
        raise RuntimeError('Online WGC did not complete correctly')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('hwnd',type=int)
    parser.add_argument('--binary-sha256',required=True)
    args=parser.parse_args()
    run(args.hwnd,args.binary_sha256)
