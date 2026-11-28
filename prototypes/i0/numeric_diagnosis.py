"""Bounded diagnostic on the twenty previously seen real numeric annotations."""
import argparse
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np

from numeric_trial import fields
from ocr_runtime_guard import configure_process, resource_sample
from operator_trial import PRIVATE, TRIAL, check_storage
from rapidocr_adapter import build_engine
from rapidocr_benchmark import stats
from text_fields import parse_unsigned
from vision_methods import template_identify

CONFIG = {
    'template': 'white205 or gray Otsu; use cross-match single-character references',
    'ocr_candidate': 'gray Otsu; exact retained-component bounding box plus 2 native pixels; 2x cubic',
    'min_component_height_fraction': .42,
    'min_component_pixels': 3,
    'allowed_digits': 'ASCII whole nonnegative value',
    'runtime_length_truth': False,
}


def split(image, variant):
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    if variant=='bright':
        channel=image.max(axis=2)
        mask=cv2.inRange(channel,205,255)
    elif variant=='adaptive':
        mask=cv2.adaptiveThreshold(gray,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY,11,3)
    else:
        _,mask=cv2.threshold(gray,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
    if np.concatenate((mask[0],mask[-1],mask[:,0],mask[:,-1])).mean()>127:
        mask=cv2.bitwise_not(mask)
    _,labels,components,_=cv2.connectedComponentsWithStats(mask)
    used=[i for i,(_,_,_,h,area) in enumerate(components[1:],1)
          if h>=max(4,CONFIG['min_component_height_fraction']*gray.shape[0]) and area>=CONFIG['min_component_pixels']]
    selected=np.isin(labels,used).astype(np.uint8)*255
    columns=selected.any(axis=0).astype(np.int8)
    edges=np.flatnonzero(np.diff(np.r_[0,columns,0]))
    glyphs=[]
    for left,right in edges.reshape(-1,2):
        part=selected[:,left:right]
        _,top,w,h=cv2.boundingRect(part)
        if w<2 or h<4 or w/h>1.15:
            return [],None,components[1:].tolist(),mask
        glyphs.append(cv2.resize(part[top:top+h],(32,48),interpolation=cv2.INTER_AREA))
    bounds=cv2.boundingRect(selected) if glyphs else None
    return glyphs,bounds,components[1:].tolist(),mask


def recognize(engine,image):
    result=engine(image,use_det=False,use_cls=False)
    return parse_unsigned(result.txts[0]) if result.txts and len(result.txts)==1 else None


def measure(output):
    limits=configure_process()
    cv2.setNumThreads(1)
    check_storage()
    resource_sample()
    samples=[fields(PRIVATE/f'shop-20261127-independent-0{i}') for i in (1,2)]
    output.mkdir(parents=False,exist_ok=False)
    engine,engine_config=build_engine(output,dictionary_root=TRIAL)
    variants=('otsu','bright','adaptive')
    banks={}
    for name in variants:
        for sample,(_,rows) in enumerate(samples):
            bank=banks[name,sample]={}
            for row,image in rows:
                glyphs,_,_,_=split(image,name)
                if len(row['visible_text'])==1 and len(glyphs)==1:
                    bank.setdefault(str(row['value']),glyphs[0])
    timings={}
    results=[]
    for sample,(_,rows) in enumerate(samples):
        for row,image in rows:
            resource_sample()
            result={'sample':sample+1,'field':row['field'],'rect':row['rect'],'truth':row['value'],
                    'size':image.shape[:2][::-1],'bgr_min':image.min(axis=(0,1)).tolist(),
                    'bgr_max':image.max(axis=(0,1)).tolist(),'variants':{}}
            precise=None
            for name in variants:
                start=time.perf_counter_ns()
                glyphs,bounds,components,mask=split(image,name)
                predictions=[template_identify(g,banks[name,1-sample]) for g in glyphs]
                value=int(''.join(predictions)) if predictions and all(p is not None for p in predictions) else None
                timings.setdefault('template_'+name,[]).append((time.perf_counter_ns()-start)/1e6)
                result['variants'][name]={'components':components,'glyphs':len(glyphs),'bounds':bounds,
                                          'foreground_fraction':float(np.count_nonzero(mask)/mask.size),'candidate':value}
                if name=='otsu' and bounds:
                    x,y,w,h=bounds
                    precise=image[max(0,y-2):y+h+2,max(0,x-2):x+w+2]
            native2=cv2.resize(image,None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC)
            native2linear=cv2.resize(image,None,fx=2,fy=2,interpolation=cv2.INTER_LINEAR)
            precise2=cv2.resize(precise,None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC) if precise is not None else None
            result['ocr']={}
            for name,crop in [('native',image),('native2cubic',native2),('native2linear',native2linear),('precise2cubic',precise2)]:
                start=time.perf_counter_ns()
                result['ocr'][name]=recognize(engine,crop) if crop is not None else None
                timings.setdefault('ocr_'+name,[]).append((time.perf_counter_ns()-start)/1e6)
            results.append(result)
    report={'config':CONFIG,'source_sha256':[data['image_sha256'] for data,_ in samples],
            'enrolled_digits':{f'{name}-{sample+1}':sorted(bank) for (name,sample),bank in banks.items()},
            'command':[sys.executable,*sys.orig_argv[1:]], 'field_results':results,
            'timing_ms':{k:stats(v) for k,v in timings.items()},'controls':limits,'engine':engine_config,
            'resources':resource_sample()}
    (output/'diagnosis.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    check_storage()
    print(json.dumps({k:len(v) for k,v in timings.items()}))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    output=parser.parse_args().output.resolve()
    if output.parent!=TRIAL.resolve() or output.exists():
        parser.error('Choose a new private operator diagnostic directory')
    measure(output)
