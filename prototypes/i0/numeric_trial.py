"""Compare real, human-labeled numeric crops from separate local capture sessions."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ocr_runtime_guard import configure_process, local_file, resource_sample
from operator_trial import PRIVATE, TRIAL, check_storage, timed


def fields(directory):
    import cv2
    from annotate_shop import validate_numeric_annotation
    from operator_library import sha
    from vision_methods import crop

    image=local_file(directory/'first.bmp',PRIVATE)
    annotation=local_file(directory/'numeric_annotation.json',PRIVATE)
    payload=json.loads(annotation.read_text(encoding='utf-8'))
    validate_numeric_annotation(payload)
    decoded=cv2.imread(str(image))
    meta=json.loads(local_file(directory/'metadata.json',PRIVATE).read_text(encoding='utf-8'))
    if (payload['image_sha256']!=sha(image) or payload['annotation_source']!='local_human'
            or payload['capture_epoch']!=meta['capture_epoch'] or decoded is None
            or payload['image_size']!=list(decoded.shape[:2][::-1])):
        raise ValueError('Numeric ROI truth must be bound to actual source pixels and epoch')
    return payload, [(row, crop(decoded,row['rect']).copy()) for row in payload['fields']]


def compare(gallery_source,test_source,output,ocr_only):
    import cv2
    import numpy as np
    from rapidocr_adapter import build_engine
    from text_fields import parse_unsigned
    from vision_methods import digit_glyph, template_identify

    cv2.setNumThreads(1)
    enrolled,references=fields(gallery_source) if not ocr_only else (None,[])
    evaluated,probes=fields(test_source)
    if enrolled and (enrolled['image_sha256']==evaluated['image_sha256'] or enrolled['capture_epoch']==evaluated['capture_epoch']):
        raise ValueError('Separate confirmed match and different source image required')
    templates={}
    for row,image in references:
        if len(row['visible_text'])==1 and (glyph:=digit_glyph(image)) is not None:
            templates.setdefault(str(row['value']),glyph)
    output.mkdir(parents=True,exist_ok=False)
    engine,_=build_engine(output,dictionary_root=TRIAL)

    def single_foreground_component(image):
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        _,mask=cv2.threshold(gray,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
        edge=np.concatenate((mask[0],mask[-1],mask[:,0],mask[:,-1]))
        if edge.mean()>127:
            mask=cv2.bitwise_not(mask)
        _,_,components,_=cv2.connectedComponentsWithStats(mask)
        return sum(int(a)>=max(3,mask.size*.015) for a in components[1:,cv2.CC_STAT_AREA])==1

    def templates_only():
        results=[]
        for _,image in probes:
            glyph=digit_glyph(image) if single_foreground_component(image) else None
            prediction=template_identify(glyph,templates) if glyph is not None and templates else None
            results.append(int(prediction) if prediction is not None else None)
        return results

    def recognize():
        results=[]
        for _,image in probes:
            texts=engine(image,use_det=False,use_cls=False).txts or []
            results.append(parse_unsigned(texts[0]) if len(texts)==1 else None)
        return results

    g,g_ms=timed(templates_only,15) if not ocr_only else ([None]*len(probes),None)
    h,h_ms=timed(recognize,10)
    rows=[{'field':row['field'],'actual':row['value'],'rect':row['rect'],'G':a,'H':b}
          for (row,_),a,b in zip(probes,g,h)]
    report={'source_hashes':([enrolled['image_sha256']] if enrolled else [])+[evaluated['image_sha256']],
            'gallery':str(gallery_source) if enrolled else None,'test_sample':str(test_source),
            'command':[sys.executable,*sys.orig_argv[1:]],'ocr_only':ocr_only,'template_count':len(templates),
            'glyph_scope':'single-digit references; G gates by observed foreground components without using truth',
            'observations':len(rows),'per_field':rows,'G':g_ms,'H':h_ms,'resource':resource_sample()}
    with (output/'numeric-result.json').open('x',encoding='utf-8') as destination:
        json.dump(report,destination,ensure_ascii=False,indent=2)
    check_storage()
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('gallery_sample',type=Path); parser.add_argument('test_sample',type=Path); parser.add_argument('output',type=Path)
    parser.add_argument('--ocr-only',action='store_true',help='Validate a labeled snapshot without enrollment or template scores')
    args=parser.parse_args()
    folder=args.output.resolve()
    if not folder.is_relative_to(TRIAL) or folder.exists():
        parser.error('Use a new local operator trial directory')
    configure_process()
    resource_sample()
    check_storage()
    result=compare(args.gallery_sample.resolve(),args.test_sample.resolve(),folder,args.ocr_only)
    print(json.dumps({k:result[k] for k in ('template_count','observations')}))
