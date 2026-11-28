import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'prototypes/i0'))
import numpy as np
from annotate_shop import validate_numeric_annotation
from operator_library import Gallery, decide_identity, exact_name_candidate, operator_key
from operator_trial import evaluate


class Round3IdentityTests(unittest.TestCase):
    def test_exact_text_index_never_chooses_nearby_or_ambiguous_name(self):
        identities={'AB':operator_key('AB'),'AC':operator_key('AC')}
        self.assertEqual(exact_name_candidate(['Ａ B'],identities),identities['AB'])
        self.assertIsNone(exact_name_candidate(['AD'],identities))
        self.assertIsNone(exact_name_candidate(['AB','AD'],identities))
        self.assertEqual(decide_identity(identities['AB'],identities['AC'],reliable=True),('Conflict',None))
        self.assertEqual(decide_identity(identities['AB'],None,reliable=False),('Unknown',None))

    def test_similarity_tie_fails_closed_with_full_gallery(self):
        patch=np.random.default_rng(11).integers(0,256,(128,128),dtype=np.uint8)
        gallery=Gallery({'A':patch,'B':patch.copy()})
        self.assertIsNone(gallery.identify(patch))
        self.assertIsNone(gallery.identify(np.zeros_like(patch)))

    def test_no_target_positive_uses_null_rate(self):
        result=evaluate([None,'X'],['Y','Z'],{'X'},'X')
        self.assertIsNone(result['target']['false_negative_rate'])
        self.assertEqual(result['target']['false_positive_rate'],.5)

    def test_numeric_truth_must_have_actual_visible_value(self):
        item={'rect':[1,1,8,8],'field':'funds','visible_text':'0','value':0}
        doc={'schema_version':1,'image_size':[40,40],'fields':[item]}
        validate_numeric_annotation(doc)
        item.update(visible_text='?',value=None)
        with self.assertRaises(ValueError):
            validate_numeric_annotation(doc)
