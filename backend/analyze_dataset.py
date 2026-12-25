"""Create a truthful, reproducible dataset inventory without training a model."""

from collections import Counter
from pathlib import Path
import hashlib
import json
import random

from PIL import Image


BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "dataset"
REPORT_DIR = BASE_DIR.parent / "reports"
REPORT_DIR.mkdir(exist_ok=True)


def analyze():
    random.seed(123)
    counts = Counter()
    corrupt = []
    hashes = {}
    duplicates = []
    for class_dir in sorted(DATASET_DIR.iterdir()):
        if not class_dir.is_dir():
            continue
        for path in sorted(class_dir.iterdir()):
            if not path.is_file():
                continue
            counts[class_dir.name] += 1
            try:
                with Image.open(path) as image:
                    image.verify()
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest in hashes:
                    duplicates.append({"file": str(path), "same_as": hashes[digest]})
                else:
                    hashes[digest] = str(path)
            except Exception as exc:
                corrupt.append({"file": str(path), "error": str(exc)})
    split = {
        name: {
            "train": int(total * 0.70),
            "validation": int(total * 0.15),
            "test": total - int(total * 0.70) - int(total * 0.15),
        }
        for name, total in sorted(counts.items())
    }
    report = {
        "dataset_directory": str(DATASET_DIR),
        "total_images": sum(counts.values()),
        "images_per_class": dict(sorted(counts.items())),
        "class_imbalance": {
            "largest_class": counts.most_common(1)[0][0] if counts else None,
            "smallest_class": counts.most_common()[-1][0] if counts else None,
            "largest_to_smallest_ratio": round(max(counts.values()) / min(counts.values()), 3) if counts else None,
        },
        "corrupt_images": corrupt,
        "duplicate_files_by_sha256": duplicates,
        "reproducible_planned_split": split,
        "split_note": "These are planned class-stratified counts; no model evaluation is claimed by this inventory report.",
        "seed": 123,
    }
    output = REPORT_DIR / "dataset_report.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Saved: {output}")


if __name__ == "__main__":
    analyze()
