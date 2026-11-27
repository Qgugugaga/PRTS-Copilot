"""DEP-I0-002 offline calibration and bounded CPU benchmark, not live perception."""
import time
ENTRY_NS = time.perf_counter_ns()
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unicodedata

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ocr_runtime_guard import ROOT, NETWORK_ATTEMPTS, budget_bytes, configure_process, local_file, resource_sample

def stats(values):
    if not values: raise ValueError('Empty timing samples')
    ordered=sorted(values)
    def percentile(q):
        pos=(len(ordered)-1)*q; lo=int(pos); hi=min(lo+1,len(ordered)-1)
        return ordered[lo]+(ordered[hi]-ordered[lo])*(pos-lo)
    return {'n':len(values),'p50_ms':percentile(.5),'p95_ms':percentile(.95),
            'p99_ms':percentile(.99),'max_ms':ordered[-1]}

def normalize(text):
    return ''.join(unicodedata.normalize('NFKC',text).split())

def worker(output, cold_only, remaining_only, numeric_rec_only):
    output.mkdir(parents=True,exist_ok=False)
    report={'status':'Blocked','entry_ns':ENTRY_NS,'clock':'perf_counter_ns', 'errors':[]}
    try:
        if Path(sys.prefix).resolve()!=ROOT/'.venv-i0-ocr' or sys.version_info[:3]!=(3,14,0):
            raise RuntimeError('Must run inside approved Python 3.14.0 venv')
        report['process_configuration']=configure_process()
        report['resource_before_import']=resource_sample()
        report['disk_bytes_start']=budget_bytes()
        from rapidocr_adapter import build_engine, serialize_result
        engine,info=build_engine(output)
        report['runtime']=info
        report['resource_after_initialization']=resource_sample()
        from validate_sample import validate_sample
        from PIL import Image
        import numpy as np
        import cv2
        sample=ROOT/'private/i0/shop-20261126-01'
        report['sample']=validate_sample(sample)
        annotation=json.loads((sample/'annotation.json').read_text(encoding='utf-8'))
        rects=[c['rect'] for c in annotation['cards']]
        shop=[min(r[0] for r in rects),min(r[1] for r in rects),max(r[2] for r in rects),max(r[3] for r in rects)]
        card=next(c for c in annotation['cards'] if c['slot']==2)
        # Existing Windows OCR word box + 10 px padding; not a manually confirmed economy value.
        jobs={'shop':shop,'operator_card':card['rect'],'numeric':[3447,1900,3512,1969]}
        image=Image.open(local_file(sample/'first.bmp',ROOT/'private/i0'))
        image.load()
        report['roi_coordinates']=jobs
        report['numeric_ground_truth']=None
        report['numeric_roi_source']='previous Windows OCR candidate box; semantics unverified'
        arrays={name:cv2.cvtColor(np.array(image.crop(rect)),cv2.COLOR_RGB2BGR) for name,rect in jobs.items()}
        report['roi_sizes']={name:[a.shape[1],a.shape[0]] for name,a in arrays.items()}
        if remaining_only:
            del arrays['shop']
        if numeric_rec_only:
            arrays={'numeric':arrays['numeric']}
        ocr_options={'use_det':False,'use_cls':False,'use_rec':True} if numeric_rec_only else {}
        report['ocr_options']=ocr_options
        report['timings']={}; report['first_results']={}
        raw=output/'inference.jsonl'
        with raw.open('x',encoding='utf-8') as log:
            for name,array in arrays.items():
                warm=[]; hot=[]; cpu_total=0.; wall_start=time.perf_counter()
                count=1 if cold_only else 111
                for index in range(count):
                    resource=resource_sample()
                    if index%10==0: budget_bytes()
                    phase='first' if index==0 else 'warmup' if index<=10 else 'hot'
                    cpu_start=time.process_time_ns(); begin=time.perf_counter_ns()
                    result=engine(array, **ocr_options)
                    elapsed=(time.perf_counter_ns()-begin)/1e6
                    cpu_ms=(time.process_time_ns()-cpu_start)/1e6
                    cpu_total+=cpu_ms
                    resource=resource_sample()
                    record={'roi':name,'index':index,'phase':phase,'elapsed_ms':elapsed,'cpu_ms':cpu_ms,
                            'resource':resource,'result':serialize_result(result)}
                    log.write(json.dumps(record,ensure_ascii=False)+'\n'); log.flush()
                    if index==0:
                        report['first_results'][name]=record['result']
                        report['timings'][name]={'first_ms':elapsed}
                    elif index<=10: warm.append(elapsed)
                    else: hot.append(elapsed)
                    if index%25==0:
                        print(json.dumps({'roi':name,'iteration':index,'elapsed_ms':elapsed}),flush=True)
                    # Yield resources to gameplay; excluded from individual inference timings.
                    time.sleep(.1)
                report['timings'][name].update(warmup=stats(warm) if warm else None,hot=stats(hot) if hot else None,
                    process_cpu_ms=cpu_total,loop_wall_ms=(time.perf_counter()-wall_start)*1000)
        if not cold_only and not numeric_rec_only:
            report['calibration']=[]
            for card in annotation['cards']:
                full=image.crop(card['rect'])
                band=full.crop([round(.24*full.width),round(.74*full.height),round(.95*full.width),round(.90*full.height)])
                entry={'slot':card['slot'],'truth':card['display_name']}
                for name,picture in [('full_card',full),('name_band',band)]:
                    resource_sample()
                    result=serialize_result(engine(cv2.cvtColor(np.array(picture),cv2.COLOR_RGB2BGR)))
                    entry[name]={'result':result,'exact_line_match':any(normalize(t)==normalize(card['display_name']) for t in result['texts'])}
                    time.sleep(.1)
                report['calibration'].append(entry)
        image.close()
        report['resource_final']=resource_sample()
        report['disk_bytes_final']=budget_bytes()
        if NETWORK_ATTEMPTS: raise RuntimeError('Unexpected network attempt blocked')
        report['status']='Pass'
    except Exception as exc:
        report['errors'].append(type(exc).__name__+': '+str(exc))
        raise
    finally:
        report['network_attempts']=NETWORK_ATTEMPTS
        (output/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def launch(output, remaining_only, numeric_rec_only):
    if not output.resolve().is_relative_to(ROOT/'private/i0/ocr-compare-0001'):
        raise ValueError('Output must remain in approved private directory')
    resource_sample()
    output.mkdir(parents=True,exist_ok=False)
    env=os.environ.copy()
    env.update(TEMP=str(ROOT/'.cache/i0-deps/DEP-I0-002-tmp'),TMP=str(ROOT/'.cache/i0-deps/DEP-I0-002-tmp'),
               PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
    for key in ('PYTHONPATH','PYTHONHOME'): env.pop(key,None)
    summary=[]
    for index in range(1 if numeric_rec_only else 3):
        destination=output/f'process-{index+1:02d}'
        cmd=[str(ROOT/'.venv-i0-ocr/Scripts/python.exe'),'-I','-B',str(Path(__file__).resolve()),'--worker',str(destination)]
        if numeric_rec_only: cmd+=['--numeric-rec-only']
        elif index>0: cmd+=['--cold-only']
        elif remaining_only: cmd+=['--remaining-only']
        begin=time.perf_counter_ns()
        log_start=time.time()
        watchdog_error=None
        with (output/f'process-{index+1:02d}.log').open('xb') as log:
            child=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env,cwd=ROOT)
            try:
                while child.poll() is None:
                    budget_bytes()
                    inference_log=destination/'inference.jsonl'
                    updated=inference_log.stat().st_mtime if inference_log.exists() else log_start
                    if time.time()-updated > 120:
                        raise TimeoutError('No worker progress for 120 seconds')
                    time.sleep(.5)
            except (RuntimeError, TimeoutError) as exc:
                watchdog_error=str(exc)
                child.kill(); child.wait()
            except BaseException:
                child.kill(); child.wait(); raise
        row={'process':index+1,'command':cmd,'exit_code':child.returncode,'launch_ns':begin,
             'process_wall_ms':(time.perf_counter_ns()-begin)/1e6}
        if watchdog_error: row['watchdog_error']=watchdog_error
        if (destination/'result.json').exists():
            result=json.loads((destination/'result.json').read_text(encoding='utf-8'))
            row['process_startup_ms']=(result['entry_ns']-begin)/1e6
        summary.append(row)
        (output/'launch.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'process':index+1,'exit_code':child.returncode}),flush=True)
        if child.returncode: raise RuntimeError('OCR worker failed; see private result and log; no extra installation')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--worker',type=Path)
    parser.add_argument('--cold-only',action='store_true')
    parser.add_argument('--remaining-only',action='store_true',help='Measure single-card and numeric ROI after a completed shop run')
    parser.add_argument('--numeric-rec-only',action='store_true',help='Compare recognition without detection on the isolated numeric crop')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.worker:
        dest=args.worker.resolve()
        if not dest.is_relative_to(ROOT/'private/i0/ocr-compare-0001'): parser.error('Unapproved private destination')
        worker(dest,args.cold_only,args.remaining_only,args.numeric_rec_only)
    elif args.output: launch(args.output.resolve(),args.remaining_only,args.numeric_rec_only)
    else: parser.error('--output is required')
