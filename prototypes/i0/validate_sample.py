"""Validate local annotation binding; never report human labels as recognition."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image
from annotate_shop import validate_annotation


def validate_sample(directory):
    directory = Path(directory)
    annotation = json.loads((directory / "annotation.json").read_text(encoding="utf-8"))
    validate_annotation(annotation)
    image = directory / "first.bmp"
    if annotation["image"] != "first.bmp":
        raise ValueError("Unexpected sample image name")
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    if annotation["image_sha256"] != digest:
        raise ValueError("Annotation is bound to a different image hash")
    with Image.open(image) as picture:
        picture.load()
        if list(picture.size) != annotation["image_size"]:
            raise ValueError("Annotation image dimensions do not match")
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    if annotation["capture_epoch"] != metadata["capture_epoch"]:
        raise ValueError("Annotation capture epoch does not match")
    return {"schema_version": 1, "validation": "Pass", "image_sha256": digest,
            "image_size": annotation["image_size"], "content_rect": annotation["content_rect"],
            "card_count": len(annotation["cards"]),
            "human_named_count": sum(bool(c.get("display_name")) for c in annotation["cards"]),
            "verified_operator_id_count": sum(c.get("operator_id") is not None for c in annotation["cards"]),
            "evidence_kind": "human_annotation", "algorithm_recognition": "Not Run",
            "independent_test_split": "Not established; one capture is not an independent match"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(validate_sample(args.directory), ensure_ascii=False, indent=2))
