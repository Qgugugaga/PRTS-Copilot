import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'prototypes/i0'))
from economy_contract import ManualAmount, feedback, visible_amount
from frame_views import FrameKey
from online_probe import last_published_frame


class FinalContractTests(unittest.TestCase):
    def test_unknown_does_not_block_target_or_permit_confirmed_purchase(self):
        result=feedback(True,None,None)
        self.assertEqual(result['funds'],'Unknown')
        self.assertEqual(result['cost'],'Unknown')
        self.assertEqual(result['target'],'TargetCandidate')
        self.assertFalse(result['purchase_prerequisites_known'])
        self.assertFalse(result['purchase_confirmed'])
        self.assertFalse(feedback(True,0,None)['purchase_prerequisites_known'])

    def test_manual_amount_preserves_zero_source_and_time_within_matching_revision(self):
        key=FrameKey('WGC',3,2,10,4)
        value=ManualAmount.enter(0,key,12)
        self.assertEqual((value.source,value.entered_ns),('manual',12))
        self.assertEqual(visible_amount(value,replace(key,frame_id=3,monotonic_ns=13),14,fresh=True),0)
        for change in ({'source':'other'},{'capture_epoch':8},{'revision':5}):
            self.assertIsNone(visible_amount(value,replace(key,**change),14,fresh=True))
        self.assertIsNone(visible_amount(value,key,14,fresh=False))
        self.assertIsNone(visible_amount(value,key,11,fresh=True))
        for invalid in (-1,True,1.0):
            with self.assertRaises(ValueError):
                ManualAmount.enter(invalid,key,12)

    def test_only_complete_frame_rows_are_consumed_and_paths_are_bounded(self):
        first=b'header\r\n1,10,1,960,540,1920,1080,frame-1.bmp\r\n'
        pending=b'2,20,2,960,540,1920,1080,frame-2.bmp'
        self.assertEqual(last_published_frame(first+pending)[0],1)
        self.assertEqual(last_published_frame(first+pending+b'\r\n')[0],2)
        with self.assertRaises(ValueError):
            last_published_frame(first+b'2,20,2,960,540,1920,1080,../frame-2.bmp\n')
