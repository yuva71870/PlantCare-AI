"""Preparation and validation entry point for pest/nutrient model training.

The current repository intentionally has no pest or nutrient-labelled dataset.
This command refuses to fabricate a model and becomes a transfer-learning
training entry point once a class-folder dataset is supplied.
"""

from pathlib import Path
import argparse
import json

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=["pest", "nutrient"], required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    args = parser.parse_args()
    class_dirs = sorted(path for path in args.dataset.glob("*") if path.is_dir())
    if len(class_dirs) < 2:
        raise SystemExit(
            f"No suitable {args.task} dataset found at {args.dataset}. "
            "Provide at least two labelled class folders before training."
        )
    counts = {path.name: len([item for item in path.iterdir() if item.is_file()]) for path in class_dirs}
    report = {"task": args.task, "dataset": str(args.dataset), "classes": counts, "status": "dataset_ready_for_training"}
    output = Path(__file__).resolve().parents[1] / "reports" / f"{args.task}_dataset_report.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("Next step: connect this validated class-folder dataset to train_and_evaluate.py; no model was trained automatically.")


if __name__ == "__main__":
    main()
