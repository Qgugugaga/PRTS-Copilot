"""Frame identity and coordinate transforms for local I0 image experiments."""
from dataclasses import dataclass

import cv2


@dataclass(frozen=True)
class FrameKey:
    source: str
    capture_epoch: int
    frame_id: int
    monotonic_ns: int
    revision: int


def envelope(size, bound):
    width, height = size
    if min(width, height, *bound) <= 0:
        raise ValueError('Positive source dimensions and bounds required')
    scale = min(1., bound[0] / width, bound[1] / height)
    return max(1, int(width * scale)), max(1, int(height * scale))


def pixel_center(index, source_extent, view_extent):
    return (index + .5) * source_extent / view_extent - .5


def project_rect(rect, source, view):
    x, y, width, height = rect
    sw, sh = source
    vw, vh = view
    if min(sw, sh, vw, vh, width, height) <= 0 or x < 0 or y < 0 or x + width > sw or y + height > sh:
        raise ValueError('Rectangle outside its input coordinates')
    left, top = x * vw // sw, y * vh // sh
    right = ((x + width) * vw + sw - 1) // sw
    bottom = ((y + height) * vh + sh - 1) // sh
    return left, top, right - left, bottom - top


class FrameViews:
    def __init__(self, key, source_size, pixels, *, original):
        self.key = key
        self.source_size = source_size
        self.pixels = pixels
        self.size = pixels.shape[1], pixels.shape[0]
        if original and self.size != source_size:
            raise ValueError('Pixel dimensions do not match original source')
        self.original = original

    def view(self, channel, rect=None):
        if channel == 'C':
            if not self.original or rect is None:
                raise ValueError('C requires a verified original-pixel rectangle')
            x, y, w, h = project_rect(rect, self.source_size, self.source_size)
            return self.key, self.pixels[y:y+h, x:x+w].copy()
        if channel not in ('A', 'B') or rect is not None:
            raise ValueError('A and B consume a whole frame')
        bound = (320, 180) if channel == 'A' else (960, 540)
        size = envelope(self.size, bound)
        return self.key, cv2.resize(self.pixels, size, interpolation=cv2.INTER_LINEAR)


def same_frame(expected, *results):
    return all(result_key == expected for result_key, _ in results)
