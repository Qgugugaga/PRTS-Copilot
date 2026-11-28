import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'prototypes/i0'))
from online_probe import status_text
from scheduler import Scheduler
from shop_roi import ShopLocator
from shop_roi_v3 import ShopLocatorV3


class DirectedFixTests(unittest.TestCase):
    def test_title_is_cropped_within_v2_and_keeps_control_and_geometry(self):
        left,top,right,bottom=ShopLocatorV3.ANCHORS[0]
        old_left,old_top,old_right,old_bottom=ShopLocator.ANCHORS[0]
        self.assertTrue(old_left<left<right<old_right)
        self.assertEqual((top,bottom),(old_top,old_bottom))
        self.assertEqual(ShopLocatorV3.ANCHORS[1],ShopLocator.ANCHORS[1])
        self.assertIs(ShopLocatorV3.locate,ShopLocator.locate)

    def test_online_unknown_start_timeout_and_same_portrait_recovery(self):
        candidate=(('identity',None),True)
        s=Scheduler(kinds=('target',),ttl_ms=100)
        self.assertEqual(status_text(s.display('target',0)),'Unknown')
        s.observe(1,5)
        first=s.take('target')
        self.assertTrue(s.commit(first,candidate,8))
        self.assertEqual(status_text(s.display('target',8)),'Matched=1 Unknown=1 Target=Candidate')
        s.observe(2,15,changed=True,stable=False)
        self.assertEqual(status_text(s.display('target',15)),'Unknown')
        self.assertFalse(s.commit(first,candidate,16))
        s.observe(3,25)
        recovered=s.take('target')
        self.assertNotEqual(first.revision,recovered.revision)
        self.assertTrue(s.commit(recovered,candidate,28))
        self.assertEqual(status_text(s.display('target',28)),'Matched=1 Unknown=1 Target=Candidate')
        self.assertEqual(status_text(s.display('target',126)),'Unknown')
