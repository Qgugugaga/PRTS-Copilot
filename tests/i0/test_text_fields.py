import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "prototypes/i0"))
from text_fields import parse_roman, parse_unsigned
from annotate_shop import validate_annotation


class TextFieldTests(unittest.TestCase):
    def test_roman_unicode_and_ambiguous_inputs(self):
        self.assertEqual(parse_roman("Ⅳ"), 4)
        self.assertEqual(parse_roman("III"), 3)
        for bad in ("1", "l", "IIII", "I V", "", "0", "IL"):
            self.assertIsNone(parse_roman(bad))

    def test_numeric_fields_never_merge_or_repair(self):
        self.assertEqual(parse_unsigned("１２"), 12)
        for bad in ("1O", "10/20", "刷新2", "-3", "1 2", ""):
            self.assertIsNone(parse_unsigned(bad))

    def test_variable_card_counts(self):
        for count in (1, 5, 8):
            data = {"schema_version": 1, "image_size": [1000, 100], "content_rect": [0, 0, 1000, 100],
                    "cards": [{"slot": i+1, "rect": [i*100, 0, i*100+90, 100]} for i in range(count)]}
            validate_annotation(data)
