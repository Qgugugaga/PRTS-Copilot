"""Summarize local WGC probe data without opening or uploading screenshots."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


def percentile(values, fraction):
    ordered = sorted(values)
    if not ordered:
        return None
    index = (len(ordered) - 1) * fraction
    lo, hi = math.floor(index), math.ceil(index)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (index - lo)


def summarize(directory):
    directory = Path(directory)
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    with (directory / "frames.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    stamps = [int(row["monotonic_ns"]) for row in rows]
    if any(b <= a for a, b in zip(stamps, stamps[1:])):
        raise ValueError("Frame acquisition timestamps must strictly increase")
    if [int(row["frame_id"]) for row in rows] != list(range(1, len(rows) + 1)):
        raise ValueError("Frame IDs must be contiguous within this probe run")
    durations = [float(row["readback_ms"]) for row in rows]
    if any(not math.isfinite(value) or value < 0 for value in durations):
        raise ValueError("Invalid processing duration")
    span = (stamps[-1] - stamps[0]) / 1e9 if len(stamps) > 1 else None
    repeated = sum(a["hash_fnv1a"] == b["hash_fnv1a"] for a, b in zip(rows, rows[1:]))
    image = directory / "first.bmp"
    digest = hashlib.sha256(image.read_bytes()).hexdigest() if image.is_file() else None
    return {
        "schema_version": 1, "kind": "real_wgc_probe", "source": metadata["source"],
        "capture_epoch": metadata["capture_epoch"], "frames": len(rows),
        "first_to_last_acquisition_seconds": span,
        "acquired_fps_over_first_last": (len(rows) - 1) / span if span else None,
        "adjacent_equal_hash_pairs": repeated,
        "changed_frame_transitions_per_second": (len(rows) - 1 - repeated) / span if span else None,
        "fully_near_black_frames": sum(int(r["black_pixels"]) == int(r["width"]) * int(r["height"]) for r in rows),
        "dimensions": sorted({(int(r["width"]), int(r["height"])) for r in rows}),
        "readback_hash_and_optional_save_ms": {
            "n": len(durations), "p50": percentile(durations, .5),
            "p95": percentile(durations, .95), "p99": percentile(durations, .99),
            "maximum": max(durations) if durations else None},
        "first_bmp_sha256": digest,
        "limits": ["No warmup; smoke test only", "Whole-window hash includes emulator chrome",
                   "No game-render latency, callback rate, game FPS or recognition measurement",
                   "Game scene and usable content require local human confirmation",
                   "Hash changes do not prove distinct game states; no image uploaded"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.directory), ensure_ascii=False, indent=2))
