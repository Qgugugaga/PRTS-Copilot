import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[2] / "prototypes/i0/annotate_shop.py"
spec = importlib.util.spec_from_file_location("annotation", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AnnotationTests(unittest.TestCase):
    def test_reverse_drag_and_clamp_to_original_pixels(self):
        self.assertEqual(module.rectangle((60, 40), (-10, 10), .5, 100, 100), [0, 20, 100, 80])

    def test_empty_rectangle_rejected(self):
        with self.assertRaises(ValueError):
            module.rectangle((10, 10), (10, 10), 1, 100, 100)

    def test_card_outside_game_rejected(self):
        data = {"schema_version": 1, "image_size": [100, 100], "content_rect": [10, 10, 90, 90],
                "cards": [{"slot": 1, "rect": [0, 0, 20, 20]}]}
        with self.assertRaises(ValueError):
            module.validate_annotation(data)

    def test_duplicate_slots_rejected(self):
        data = {"schema_version": 1, "image_size": [100, 100], "content_rect": [0, 0, 100, 100],
                "cards": [{"slot": 1, "rect": [10, 10, 20, 20]}, {"slot": 1, "rect": [30, 10, 40, 20]}]}
        with self.assertRaises(ValueError):
            module.validate_annotation(data)

    def test_valid_unknown_card(self):
        data = {"schema_version": 1, "image_size": [100, 100], "content_rect": [0, 0, 100, 100],
                "cards": [{"slot": 1, "rect": [10, 10, 20, 20], "operator_id": None}]}
        module.validate_annotation(data)


if __name__ == "__main__":
    unittest.main()
