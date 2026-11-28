import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'prototypes/i0'))
import numpy as np
from frame_views import FrameKey, FrameViews, envelope, pixel_center, project_rect, same_frame
from replay_sequence import card_signature
from shop_roi import changed


class FrameViewsTests(unittest.TestCase):
    def test_window_scale_preserves_real_bmp_rounding_and_rectangle_coverage(self):
        self.assertEqual(envelope((2004,1161),(960,540)),(932,540))
        self.assertEqual(project_rect((1,1,2,2),(8,8),(4,4)),(0,0,2,2))
        self.assertEqual(pixel_center(0,8,4),.5)
        with self.assertRaises(ValueError):
            project_rect((7,7,2,2),(8,8),(4,4))

    def test_exact_frame_provenance_is_required_to_merge(self):
        key=FrameKey('WGC',10,1,12,3)
        image=np.zeros((8,8,3),dtype=np.uint8)
        source=FrameViews(key,(8,8),image,original=True)
        a,b,c=source.view('A'),source.view('B'),source.view('C',(1,1,2,2))
        self.assertTrue(same_frame(key,a,b,c))
        for change in ({'source':'other'},{'capture_epoch':11},{'frame_id':2},{'monotonic_ns':13},{'revision':4}):
            with self.subTest(change=change):
                self.assertFalse(same_frame(key,a,b,(replace(key,**change),c[1])))
        c[1][:]=255
        self.assertFalse(image.any())

    def test_replay_cannot_reconstruct_original_pixels(self):
        key=FrameKey('WGC',10,1,12,3)
        image=np.zeros((4,4,3),dtype=np.uint8)
        view=FrameViews(key,(8,8),image,original=False)
        with self.assertRaises(ValueError):
            view.view('C',(1,1,2,2))
        with self.assertRaises(ValueError):
            FrameViews(key,(8,8),image,original=True)

    def test_card_watch_detects_card_change_without_reacting_to_sidebar(self):
        frame=np.zeros((96,256,3),dtype=np.uint8)
        boxes=((0,0,96,96),(96,0,192,96))
        before=card_signature(frame,boxes)
        frame[:,208:]=255
        sidebar=card_signature(frame,boxes)
        self.assertFalse(any(changed(a,b) for a,b in zip(before,sidebar)))
        frame[12:28,100:116]=255
        after=card_signature(frame,boxes)
        self.assertFalse(changed(sidebar[0],after[0]))
        self.assertTrue(changed(sidebar[1],after[1]))
