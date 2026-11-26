"""Synthetic metric fixtures only; not game capture evidence."""
import importlib.util
from pathlib import Path
import tempfile
import json
import unittest

module_path = Path(__file__).resolve().parents[2] / "prototypes/i0/summarize_capture.py"
spec = importlib.util.spec_from_file_location("capture_summary", module_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SummaryTests(unittest.TestCase):
    def create_run(self, directory, records):
        path = Path(directory)
        (path / "metadata.json").write_text(json.dumps({"source": "synthetic", "capture_epoch": 1}))
        (path / "frames.csv").write_text(
            "frame_id,monotonic_ns,wgc_100ns,width,height,hash_fnv1a,black_pixels,readback_ms\n" + records)

    def test_metrics_distinguish_acquisition_and_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            self.create_run(directory, "1,1000000000,0,2,2,10,0,1\n2,1100000000,0,2,2,10,0,2\n3,1200000000,0,2,2,11,4,3\n")
            result = module.summarize(directory)
            self.assertEqual(result["acquired_fps_over_first_last"], 10)
            self.assertEqual(result["changed_frame_transitions_per_second"], 5)
            self.assertEqual(result["fully_near_black_frames"], 1)
            self.assertEqual(result["readback_hash_and_optional_save_ms"]["p50"], 2)

    def test_no_frames_is_not_zero_latency(self):
        with tempfile.TemporaryDirectory() as directory:
            self.create_run(directory, "")
            result = module.summarize(directory)
            self.assertIsNone(result["acquired_fps_over_first_last"])
            self.assertIsNone(result["readback_hash_and_optional_save_ms"]["p95"])

    def test_out_of_order_timestamps_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            self.create_run(directory, "1,2,0,2,2,10,0,1\n2,1,0,2,2,11,0,2\n")
            with self.assertRaises(ValueError):
                module.summarize(directory)


if __name__ == "__main__":
    unittest.main()
