"""OpenCV comparisons on supplied crops, with explicit unknown decisions."""
import cv2
import numpy as np

TEMPLATE_MIN = .76
TEMPLATE_MARGIN = .07
TARGET_MIN = .84
ORB_MIN_INLIERS = 9


def crop(image, box):
    x0,y0,x1,y1 = box
    return image[y0:y1,x0:x1]


def fraction(image, band):
    h,w = image.shape[:2]
    return crop(image, tuple(round(s*f) for s,f in zip((w,h,w,h),band)))


def portrait(card):
    # Limit portrait contamination from side borders and bottom name/tiers.
    part = fraction(card, (.14,.12,.88,.68))
    return cv2.resize(cv2.cvtColor(part,cv2.COLOR_BGR2GRAY),(128,128),interpolation=cv2.INTER_AREA)


def template_score(probe, reference):
    if probe.std()<2 or reference.std()<2:
        return -1.0
    return float(cv2.matchTemplate(probe,reference,cv2.TM_CCOEFF_NORMED)[0,0])


def template_identify(probe, templates):
    ranked = sorted(((template_score(probe,t),name) for name,t in templates.items()),reverse=True)
    if not ranked:
        return None
    score,name = ranked[0]
    runner_up = ranked[1][0] if len(ranked)>1 else -1.0
    return name if score>=TEMPLATE_MIN and score-runner_up>=TEMPLATE_MARGIN else None


class FeatureMatcher:
    def __init__(self, references):
        self.orb = cv2.ORB_create(nfeatures=350,edgeThreshold=9,fastThreshold=12)
        self.matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
        self.references = {name:self.orb.detectAndCompute(image,None) for name,image in references.items()}

    def identify(self, probe):
        keypoints, desc = self.orb.detectAndCompute(probe,None)
        if desc is None or len(desc)<2:
            return None
        ranks=[]
        for name,(ref_kp,ref_desc) in self.references.items():
            if ref_desc is None:
                continue
            pairs = self.matcher.knnMatch(ref_desc,desc,k=2)
            selected = [a for a,b in pairs if a.distance < .77*b.distance]
            if len(selected)<ORB_MIN_INLIERS:
                continue
            source = np.asarray([ref_kp[m.queryIdx].pt for m in selected],np.float32)
            dest = np.asarray([keypoints[m.trainIdx].pt for m in selected],np.float32)
            affine,inlier_mask = cv2.estimateAffinePartial2D(source,dest,method=cv2.RANSAC,ransacReprojThreshold=3.)
            if affine is None or inlier_mask is None:
                continue
            scale = float(np.hypot(affine[0,0],affine[1,0]))
            n = int(inlier_mask.sum())
            if .72<=scale<=1.38 and n>=ORB_MIN_INLIERS and n/len(selected)>=.60:
                ranks.append((n,name))
        ranks.sort(reverse=True)
        return ranks[0][1] if ranks and (len(ranks)==1 or ranks[0][0]-ranks[1][0]>=3) else None


def digit_glyph(image):
    # Single glyph only. Multi-digit segmentation needs separately annotated fields.
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY) if image.ndim==3 else image
    _, mask=cv2.threshold(gray,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
    border=np.concatenate((mask[0],mask[-1],mask[:,0],mask[:,-1]))
    if border.mean()>127:
        mask=cv2.bitwise_not(mask)
    points=cv2.findNonZero(mask)
    if points is None:
        return None
    x,y,w,h=cv2.boundingRect(points)
    if w<2 or h<4:
        return None
    return cv2.resize(mask[y:y+h,x:x+w],(32,48),interpolation=cv2.INTER_AREA)
