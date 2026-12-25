"""Safe dataset deduplication and cross-label collision audit script.

Runs in dry-run mode by default so no dataset images are deleted unless --apply
is explicitly passed. Cross-class hash collisions are always reported for manual
review rather than auto-deleted.
"""

from pathlib import Path
import argparse
import hashlib
import json

from PIL import Image


BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "dataset"
REPORT_PATH = BASE_DIR.parent / "reports" / "dataset_cleanup_report.json"


def audit_dataset(apply: bool = False):
    groups: dict[str, list[tuple[Path, str]]] = {}
    corrupt: list[str] = []

    for class_dir in sorted(p for p in DATASET_DIR.iterdir() if p.is_dir()):
        for path in sorted(class_dir.iterdir()):
            if not path.is_file():
                continue
            try:
                with Image.open(path) as img:
                    img.verify()
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                groups.setdefault(digest, []).append((path, class_dir.name))
            except Exception:
                corrupt.append(str(path))

    intra_class_duplicates = []
    cross_class_collisions = []
    removed = []

    for digest, items in groups.items():
        labels = {label for _, label in items}
        if len(labels) > 1:
            cross_class_collisions.append({
                "sha256": digest,
                "labels": sorted(labels),
                "files": [str(p) for p, _ in items],
            })
        elif len(items) > 1:
            keep = items[0][0]
            dups = [p for p, _ in items[1:]]
            intra_class_duplicates.append({
                "label": items[0][1],
                "keep": str(keep),
                "duplicates": [str(p) for p in dups],
            })
            if apply:
                for dup in dups:
                    dup.unlink(missing_ok=True)
                    removed.append(str(dup))

    report = {
        "apply": apply,
        "corrupt_files": corrupt,
        "intra_class_duplicate_groups": len(intra_class_duplicates),
        "intra_class_duplicate_files": sum(len(g["duplicates"]) for g in intra_class_duplicates),
        "cross_class_collision_groups": len(cross_class_collisions),
        "removed_files_count": len(removed),
        "cross_class_collisions_sample": cross_class_collisions[:10],
    }
    REPORT_PATH.parent.mkdir(exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Delete intra-class exact duplicate files.")
    audit_dataset(apply=parser.parse_args().apply)
