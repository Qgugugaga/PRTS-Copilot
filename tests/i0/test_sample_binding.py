import importlib.util
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image

directory = Path(__file__).resolve().parents[2] / "prototypes/i0"
sys.path.insert(0, str(directory))
from validate_sample import validate_sample


class BindingTests(unittest.TestCase):
    def fixture(self, path):
        Image.new("RGB", (10, 10), "red").save(path / "first.bmp")
        data = {"schema_version": 1, "image": "first.bmp", "image_size": [10, 10],
                "image_sha256": hashlib.sha256((path / "first.bmp").read_bytes()).hexdigest(),
                "capture_epoch": 10, "content_rect": [0, 0, 10, 10],
                "cards": [{"slot": 1, "rect": [1, 1, 5, 5], "display_name": None, "operator_id": None}]}
        (path / "annotation.json").write_text(json.dumps(data), encoding="utf-8")
        (path / "metadata.json").write_text(json.dumps({"capture_epoch": 10}), encoding="utf-8")

    def test_changed_image_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            self.fixture(path)
            Image.new("RGB", (10, 10), "blue").save(path / "first.bmp")
            with self.assertRaisesRegex(ValueError, "hash"):
                validate_sample(path)

    def test_wrong_epoch_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            self.fixture(path)
            (path / "metadata.json").write_text('{"capture_epoch":11}')
            with self.assertRaisesRegex(ValueError, "epoch"):
                validate_sample(path)

    def test_unknown_remains_unknown(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            self.fixture(path)
            result = validate_sample(path)
            self.assertEqual(result["verified_operator_id_count"], 0)
            self.assertEqual(result["algorithm_recognition"], "Not Run")


if __name__ == "__main__":
    unittest.main()
