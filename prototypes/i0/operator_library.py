"""Small identity gallery for authorized local shop frames and fixed V2 geometry."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import unicodedata
import uuid

import cv2
import numpy as np

from vision_methods import TEMPLATE_MARGIN, TEMPLATE_MIN

NAMESPACE = uuid.UUID('d9117412-1b29-4a82-a103-64a40e377203')
PREPROCESS = {'card_relative_crop':[.14,.12,.88,.68], 'shape':[128,128],
              'color':'BGR to grayscale', 'resize':'INTER_AREA to fixed square'}
SCALES = (.9,1.,1.1)


def normalized(name):
    """Use complete labels supplied by a curator. OCR output uses strict exact matching."""
    return ''.join(unicodedata.normalize('NFKC',name).split())


def operator_key(name):
    name=normalized(name)
    if not name:
        raise ValueError('Empty operator identity')
    return 'i0op:'+str(uuid.uuid5(NAMESPACE,name))


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def exact_name_candidate(texts, name_index):
    names={normalized(t) for t in texts if normalized(t)}
    if len(names)!=1:
        return None
    return name_index.get(next(iter(names)))


def decide_identity(visual, text, *, reliable):
    if not reliable:
        return 'Unknown', None
    if visual and text and visual!=text:
        return 'Conflict', None
    # A single source is retained as an experiment candidate, never a confirmed identity.
    return ('Candidate', visual or text) if visual or text else ('Unknown',None)


@dataclass(frozen=True)
class Template:
    operator_id: str
    samples: tuple[np.ndarray, ...]


def transform_pixels(raw, scale):
    if scale!=1:
        # Reflect the margin when a template is slightly shrunk; crop its center when enlarged.
        center=((raw.shape[1]-1)/2,(raw.shape[0]-1)/2)
        mat=cv2.getRotationMatrix2D(center,0,scale)
        raw=cv2.warpAffine(raw,mat,raw.shape[::-1],flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    v=raw.astype(np.float32).reshape(-1)
    v-=v.mean()
    norm=float(np.linalg.norm(v))
    if norm<2*v.size**.5:
        return None
    return v/norm


class Gallery:
    def __init__(self, portraits, scales=(1.,)):
        self.scales=tuple(scales)
        self.templates={identity:Template(identity,tuple(v for scale in scales if (v:=transform_pixels(image,scale)) is not None))
                        for identity,image in portraits.items()}

    def identify(self, image, restrict=None, threshold=TEMPLATE_MIN, margin=TEMPLATE_MARGIN):
        probe=transform_pixels(image,1.)
        if probe is None:
            return None
        keys=self.templates if restrict is None else restrict
        scores=[]
        for identity in keys:
            template=self.templates.get(identity)
            if template is not None and template.samples:
                scores.append((max(float(np.dot(probe,v)) for v in template.samples),identity))
        scores.sort(reverse=True)
        if not scores:
            return None
        best,identity=scores[0]
        runner=scores[1][0] if len(scores)>1 else -1.
        return identity if best>=threshold and best-runner>=margin else None


def save_gallery(destination, references):
    destination.mkdir(parents=True,exist_ok=False)
    records=[]
    for i,(record,image) in enumerate(references,1):
        template=destination/f'{i:02d}.png'
        if not cv2.imwrite(str(template),image):
            raise OSError('Cannot write local template')
        records.append({**record,'template':template.name,'template_sha256':sha(template),
                        'preprocessing':PREPROCESS, 'operator_id':operator_key(record['operator_name']),
                        'game_id':None,'asset_type':'private_shop_portrait_crop',
                        'license_scope':'user_authorized_local_I0_only','season_status':'Unknown'})
    manifest={'schema_version':1,'identity_scope':'I0 local UUIDv5 from curated labels; not official game IDs',
              'roi_commit':'a30a29a','records':records}
    (destination/'library.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return manifest


def load_gallery(directory):
    directory=Path(directory).resolve(strict=True)
    manifest=json.loads((directory/'library.json').read_text(encoding='utf-8'))
    portraits={}
    for item in manifest['records']:
        path=(directory/item['template']).resolve(strict=True)
        if (path.parent!=directory or sha(path)!=item['template_sha256'] or
                item['operator_id']!=operator_key(item['operator_name']) or item['operator_id'] in portraits):
            raise ValueError('Duplicate identity or invalid template provenance')
        image=cv2.imread(str(path),cv2.IMREAD_GRAYSCALE)
        if image is None or image.shape!=(128,128):
            raise ValueError('Unexpected portrait shape')
        portraits[item['operator_id']]=image
    return manifest,portraits
