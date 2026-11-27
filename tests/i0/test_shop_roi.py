import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'prototypes/i0'))
import numpy as np
from shop_roi import changed, coherent_separators


class ShopGeometryTests(unittest.TestCase):
    def test_short_outer_false_slot_dropped(self):
        self.assertEqual(coherent_separators([0,76,186,296,406]),[76,186,296,406])
        self.assertEqual(coherent_separators([0,110,220,330,407]),[0,110,220,330])

    def test_stable_four_and_five_slot_geometry(self):
        for edges in ([0,110,220,330,440],[0,110,220,330,440,550]):
            self.assertEqual(coherent_separators(edges),edges)

    def test_internal_pitch_conflict_refused(self):
        self.assertEqual(coherent_separators([0,110,152,262,372]),[])

    def test_small_local_change_and_loss_of_visibility(self):
        before=np.zeros((48,192),np.uint8)
        after=before.copy()
        after[10:16,160:169]=160
        self.assertFalse(changed(before,before))
        self.assertTrue(changed(before,after))
        self.assertTrue(changed(after,None))
