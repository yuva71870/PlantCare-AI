"""Safe multi-crop leaf dataset importer and validator.

Imports labeled leaf images from a local folder (one subfolder per class) or
a .zip archive into backend/dataset/, verifying image integrity, minimum
dimensions, and SHA-256 uniqueness so duplicates and cross-class collisions
are never introduced.
"""

from pathlib import Path
import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile

from PIL import Image


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_TARGET_DIR = BASE_DIR / "dataset"
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def index_existing_hashes(target_dir: Path) -> dict[str, set[str]]:
    """Map SHA-256 digest -> set of class folder names already in target_dir."""
    hashes: dict[str, set[str]] = {}
    if not target_dir.exists():
        return hashes
    for class_dir in sorted(p for p in target_dir.iterdir() if p.is_dir()):
        for file_path in sorted(class_dir.iterdir()):
            if not file_path.is_file() or file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            try:
                digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
                hashes.setdefault(digest, set()).add(class_dir.name)
            except OSError:
                continue
    return hashes


def normalize_class_name(raw_name: str) -> str:
    cleaned = "_".join(raw_name.strip().split())
    return cleaned.replace("/", "_").replace("\\", "_")


def import_from_directory(
    source_dir: Path,
    target_dir: Path = DEFAULT_TARGET_DIR,
    min_size: int = 64,
    dry_run: bool = False,
) -> dict:
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")

    target_dir.mkdir(parents=True, exist_ok=True)
    existing_hashes = index_existing_hashes(target_dir)

    imported_per_class: dict[str, int] = {}
    skipped_corrupt: list[str] = []
    skipped_small: list[str] = []
    skipped_duplicates: list[str] = []
    skipped_cross_class: list[str] = []

    class_dirs = [p for p in sorted(source_dir.iterdir()) if p.is_dir()]
    if not class_dirs:
        raise ValueError("Source directory must contain one subfolder per disease class.")

    for class_dir in class_dirs:
        class_name = normalize_class_name(class_dir.name)
        if not class_name:
            continue
        dest_class_dir = target_dir / class_name
        count = 0

        for file_path in sorted(class_dir.rglob("*")):
            if not file_path.is_file() or file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue

            try:
                with Image.open(file_path) as img:
                    img.verify()
                with Image.open(file_path) as img:
                    w, h = img.size
            except Exception:
                skipped_corrupt.append(str(file_path))
                continue

            if min(w, h) < min_size:
                skipped_small.append(str(file_path))
                continue

            raw_bytes = file_path.read_bytes()
            digest = hashlib.sha256(raw_bytes).hexdigest()
            known_labels = existing_hashes.get(digest, set())
            if known_labels:
                if class_name in known_labels:
                    skipped_duplicates.append(str(file_path))
                else:
                    skipped_cross_class.append(str(file_path))
                continue

            if not dry_run:
                dest_class_dir.mkdir(parents=True, exist_ok=True)
                dest_name = f"{digest[:12]}_{file_path.name}"
                shutil.copy2(file_path, dest_class_dir / dest_name)

            existing_hashes.setdefault(digest, set()).add(class_name)
            count += 1

        if count > 0:
            imported_per_class[class_name] = count

    return {
        "dry_run": dry_run,
        "source": str(source_dir),
        "target": str(target_dir),
        "imported_total": sum(imported_per_class.values()),
        "imported_per_class": imported_per_class,
        "skipped_corrupt_count": len(skipped_corrupt),
        "skipped_small_count": len(skipped_small),
        "skipped_duplicates_count": len(skipped_duplicates),
        "skipped_cross_class_count": len(skipped_cross_class),
    }


def import_dataset(
    source_path: Path,
    target_dir: Path = DEFAULT_TARGET_DIR,
    min_size: int = 64,
    dry_run: bool = False,
) -> dict:
    if source_path.is_file() and source_path.suffix.lower() == ".zip":
        with tempfile.TemporaryDirectory() as tmpdir:
            with zipfile.ZipFile(source_path, "r") as zf:
                zf.extractall(tmpdir)
            root = Path(tmpdir)
            subdirs = [p for p in root.iterdir() if p.is_dir()]
            # Unwrap single top-level folder inside zip if present
            if len(subdirs) == 1 and any(c.is_dir() for c in subdirs[0].iterdir()):
                root = subdirs[0]
            return import_from_directory(root, target_dir=target_dir, min_size=min_size, dry_run=dry_run)
    return import_from_directory(source_path, target_dir=target_dir, min_size=min_size, dry_run=dry_run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import and validate labeled crop leaf images into backend/dataset.")
    parser.add_argument("--source", required=True, help="Path to a folder of class subfolders or a .zip archive.")
    parser.add_argument("--min-size", type=int, default=64, help="Minimum width/height in pixels (default: 64).")
    parser.add_argument("--dry-run", action="store_true", help="Validate without copying files.")
    args = parser.parse_args()
    summary = import_dataset(Path(args.source), min_size=args.min_size, dry_run=args.dry_run)
    print(json.dumps(summary, indent=2))
