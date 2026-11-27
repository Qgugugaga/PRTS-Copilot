"""I0 pixel-only shop geometry. Reference patches come from a local calibration frame."""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Layout:
    cards: tuple[tuple[int, int, int, int], ...] = ()
    watch: tuple[int, int, int, int] | None = None
    scores: tuple[float, ...] = ()
    reason: str = 'unknown'


class ShopLocator:
    WIDTH = 960
    HEIGHT = 519
    # Local calibration locations for title and shop control. No card labels or bounds.
    ANCHORS = ((119, 32, 167, 47), (830, 475, 861, 492))
    SEARCH = ((.03, .02, .34, .31), (.65, .72, .99, .995))
    SCALES = (1.0, .90, .80, .70, 1.1)
    MIN_SCORE = .75
    MIN_EDGE_PERSISTENCE = .55

    def __init__(self, reference, profile='v1'):
        if profile not in ('v1','v2'):
            raise ValueError('Unsupported locator profile')
        self.profile=profile
        ref = cv2.resize(self._gray(reference), (self.WIDTH, self.HEIGHT), interpolation=cv2.INTER_AREA)
        self.templates = tuple(ref[y0:y1, x0:x1].copy() for x0,y0,x1,y1 in self.ANCHORS)

    @staticmethod
    def _gray(image):
        return image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    def _find(self, image, template, search):
        h,w = image.shape
        x0,y0,x1,y1 = (int(v*s) for v,s in zip(search,(w,h,w,h)))
        patch = image[y0:y1,x0:x1]
        best = (-1.0, (0.,0.), 0.)
        for scale in self.SCALES:
            target = cv2.resize(template, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
            if min(target.shape) < 3 or any(a>b for a,b in zip(target.shape,patch.shape)):
                continue
            _,score,_,(x,y) = cv2.minMaxLoc(cv2.matchTemplate(patch,target,cv2.TM_CCOEFF_NORMED))
            if score > best[0]:
                best = (score,(x0+x+target.shape[1]/2,y0+y+target.shape[0]/2),scale)
            if score > .97:
                break
        return best

    def locate(self, image):
        height,width = image.shape[:2]
        if width<320 or height<180 or width>4096 or height>4096:
            return Layout(reason='unsupported_size')
        factor = self.WIDTH/width
        work = cv2.resize(self._gray(image), (self.WIDTH,round(height*factor)), interpolation=cv2.INTER_AREA)
        hits = [self._find(work,t,r) for t,r in zip(self.templates,self.SEARCH)]
        scores = tuple(round(h[0],5) for h in hits)
        # If a compact viewport blurs the title, require stronger corroboration from the shop control.
        weak_title_supported = self.profile=='v2' and scores[0]>=.70 and scores[1]>=.90
        if min(scores) < self.MIN_SCORE and not weak_title_supported:
            return Layout(scores=scores, reason='anchor_missing')
        centers = np.asarray([(x+w)/2 for x,_,w,_ in self.ANCHORS]), np.asarray([(y+h)/2 for _,y,_,h in self.ANCHORS])
        p0,p1 = (np.asarray(item[1]) for item in hits)
        ref0 = np.asarray([v[0] for v in centers]); ref1 = np.asarray([v[1] for v in centers])
        sx,sy = (p1-p0)/(ref1-ref0)
        if not (.64<=sx<=1.17 and .64<=sy<=1.17 and abs(sx-sy)<.12
                and all(abs(item[2]-sx)<.17 for item in hits)):
            return Layout(scores=scores, reason='anchor_geometry')
        dx,dy = p0-ref0*(sx,sy)
        # Normalize into a reference image for the edge search, then transform detections back.
        matrix = np.asarray([[sx,0,dx],[0,sy,dy]])
        aligned = cv2.warpAffine(work,matrix,(self.WIDTH,self.HEIGHT),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
        card_row = aligned[378:505,180:830].astype(np.int16)
        edge = (np.abs(np.diff(card_row,axis=1)) > 14).mean(axis=0)
        peaks = np.flatnonzero(edge >= self.MIN_EDGE_PERSISTENCE)
        separators=[]
        if len(peaks):
            for island in np.split(peaks,np.flatnonzero(np.diff(peaks)>9)+1):
                if 1 <= len(island) <= 14:
                    separators.append(int(round(np.average(island,weights=edge[island])))+181)
        if self.profile=='v2':
            separators=coherent_separators(separators)
        if len(separators) < 3 or not all(77 <= b-a <= 151 for a,b in zip(separators,separators[1:])):
            return Layout(scores=scores, reason='card_edges_unreliable')
        # Locate the upper edge across the inferred row. The low boundary is constrained by the shop control.
        x0,x1=separators[0],separators[-1]
        top_strength = np.abs(np.diff(aligned[353:390,x0:x1].astype(np.int16),axis=0)).mean(axis=1)
        if not len(top_strength) or float(top_strength.max()) < 15:
            return Layout(scores=scores, reason='row_edge_unreliable')
        top=int(top_strength.argmax())+354

        def project(rect):
            x0,y0,x1,y1=rect
            return (max(0,round((sx*x0+dx)/factor)),max(0,round((sy*y0+dy)/factor)),
                    min(width,round((sx*x1+dx)/factor)),min(height,round((sy*y1+dy)/factor)))

        boxes=tuple(project((a+2,top,b-2,515)) for a,b in zip(separators,separators[1:]))
        watch=project((x0,top,906,518))
        if any(a>=c or b>=d for a,b,c,d in (*boxes,watch)):
            return Layout(scores=scores,reason='out_of_frame')
        return Layout(boxes,watch,scores,'shop_candidate')


def coherent_separators(edges):
    """An extra outer edge can bracket a short gap, but multiple conflicts remain ambiguous."""
    widths=np.diff(edges)
    if len(widths)<3:
        return edges
    pitch=float(np.median(widths))
    suspect=[i for i,width in enumerate(widths) if not .78*pitch<=width<=1.22*pitch]
    if not suspect:
        return edges
    if suspect==[0] and widths[0]<.78*pitch:
        return edges[1:]
    if suspect==[len(widths)-1] and widths[-1]<.78*pitch:
        return edges[:-1]
    return []


def watch_pixels(image, layout):
    if layout.watch is None:
        return None
    x0,y0,x1,y1 = layout.watch
    return cv2.resize(ShopLocator._gray(image[y0:y1,x0:x1]),(192,48),interpolation=cv2.INTER_AREA)


def changed(previous, current):
    """A small changed tile is enough to invalidate, even if the card row stays the same."""
    if previous is None or current is None:
        return True
    delta = cv2.absdiff(previous,current)
    worst = delta.reshape(6,8,24,8).mean(axis=(1,3)).max()
    return bool(worst>=5.0)
