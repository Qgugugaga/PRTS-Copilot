"""Offline local OCR experiment using variable-length human ROI annotations."""
import argparse
import json
import subprocess
import time
import unicodedata
from pathlib import Path
from PIL import Image
from validate_sample import validate_sample


def normalized(text):
    return "".join(unicodedata.normalize("NFKC", text).split())


def run(sample, output, executable, name_band=None):
    validate_sample(sample)
    annotation = json.loads((sample / "annotation.json").read_text(encoding="utf-8"))
    capabilities = json.loads(subprocess.check_output([str(executable), "languages"], timeout=30))
    language = next((x for x in capabilities["languages"] if x.startswith("zh-Hans")), None)
    if language is None:
        raise RuntimeError("Chinese OCR unavailable; no language pack is installed automatically")
    output.mkdir(parents=True, exist_ok=False)
    (output / "capabilities.json").write_text(json.dumps(capabilities), encoding="utf-8")
    summary = {"schema_version": 1, "kind": "single_calibration_image_ocr",
               "language": language, "image_sha256": annotation["image_sha256"],
               "cards": [], "name_band_relative": name_band, "accepted_operator_predictions": 0,
               "independent_test_accuracy": None, "coverage": None}
    with Image.open(sample / "first.bmp") as source:
        source.load()
        jobs = []
        for card in annotation["cards"]:
            picture = source.crop(card["rect"])
            if name_band:
                bounds = [round(name_band[0] * picture.width), round(name_band[1] * picture.height),
                          round(name_band[2] * picture.width), round(name_band[3] * picture.height)]
                picture = picture.crop(bounds)
            jobs.append((f"card-{card['slot']}", picture, card))
        jobs.append(("whole-window", source.copy(), None))
    for name, picture, card in jobs:
        factor = min(1, capabilities["max_dimension"] / max(picture.size))
        if factor < 1:
            picture = picture.resize((int(picture.width * factor), int(picture.height * factor)))
        path = output / f"{name}.png"
        picture.save(path)
        begin = time.perf_counter()
        completed = subprocess.run([str(executable), str(path.resolve()), language],
                                   capture_output=True, timeout=30, check=True)
        wall_ms = (time.perf_counter() - begin) * 1000
        result = json.loads(completed.stdout)
        (output / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        record = {"slot": card["slot"] if card else None, "line_count": len(result["lines"]),
                  "recognize_ms": result["recognize_ms"], "process_and_decode_wall_ms": wall_ms,
                  "image_scale": factor, "confidence": None, "state": "Unverified"}
        if card:
            truth = card.get("display_name")
            record["name_ground_truth_present"] = bool(truth)
            record["exact_normalized_line_match"] = (any(normalized(line["text"]) == normalized(truth)
                for line in result["lines"]) if truth else None)
            summary["cards"].append(record)
        else:
            summary["whole_window"] = record
        picture.close()
    summary["name_evaluated_count"] = sum(c["name_ground_truth_present"] for c in summary["cards"])
    summary["name_exact_line_matches"] = sum(c["exact_normalized_line_match"] is True for c in summary["cards"])
    summary["limits"] = ["One calibration screenshot, manual card boxes; not independent test data",
                         "Variable-length card array, automatic layout detection not implemented",
                         "Raw OCR text remains private; no verified numeric fields or tiers",
                         "Cold process per ROI, no warmup; not real-time latency",
                         "No forced vocabulary matching, no LLM and no game actions"]
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sample", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--name-band", type=float, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    destination = args.output.resolve()
    if not destination.is_relative_to(root / "private/i0"):
        parser.error("OCR text and crops must remain under private/i0")
    if args.name_band:
        x0, y0, x1, y1 = args.name_band
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            parser.error("Name band must be a nonempty normalized rectangle")
    print(json.dumps(run(args.sample.resolve(), destination, root / "build/i0/ocr.exe", args.name_band), ensure_ascii=False, indent=2))
