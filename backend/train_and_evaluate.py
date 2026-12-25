"""Reproducible candidate training/evaluation pipeline.

This script is intentionally separate from the bundled production model. It
creates deterministic class-stratified train/validation/test lists, trains a
candidate MobileNetV2 classifier with augmentation and class weights, and
writes metrics only after the test split is evaluated.
"""

from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import random

import numpy as np
import tensorflow as tf
from PIL import Image


BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "dataset"
MODEL_DIR = BASE_DIR / "models"
REPORT_DIR = BASE_DIR.parent / "reports"
IMAGE_SIZE = (224, 224)
SEED = 123


def split_files():
    random.seed(SEED)
    result = {"train": [], "validation": [], "test": []}
    groups = {}
    for class_dir in sorted(p for p in DATASET_DIR.iterdir() if p.is_dir()):
        for path in sorted(class_dir.iterdir()):
            if not path.is_file():
                continue
            try:
                with Image.open(path) as image:
                    image.verify()
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                groups.setdefault(digest, []).append((path, class_dir.name))
            except Exception:
                continue
    # Keep duplicate content in one split only. Conflicting duplicate labels
    # are excluded because they cannot provide a trustworthy target.
    unique = []
    for values in groups.values():
        labels = {label for _, label in values}
        if len(labels) == 1:
            unique.append(values[0])
    by_class = {}
    for path, label in unique:
        by_class.setdefault(label, []).append(path)
    for label, files in by_class.items():
        random.shuffle(files)
        n = len(files)
        train_end = int(n * 0.70)
        validation_end = train_end + int(n * 0.15)
        result["train"].extend((str(path), label) for path in files[:train_end])
        result["validation"].extend((str(path), label) for path in files[train_end:validation_end])
        result["test"].extend((str(path), label) for path in files[validation_end:])
    return result


def make_dataset(items, class_to_index, training=False):
    paths = [item[0] for item in items]
    labels = [class_to_index[item[1]] for item in items]

    def load(path, label):
        image = tf.io.read_file(path)
        image = tf.image.decode_image(image, channels=3, expand_animations=False)
        image = tf.image.resize(image, IMAGE_SIZE)
        image = tf.cast(image, tf.float32)
        return image, label

    dataset = tf.data.Dataset.from_tensor_slices((paths, labels)).map(load, num_parallel_calls=tf.data.AUTOTUNE)
    if training:
        dataset = dataset.shuffle(max(len(paths), 1), seed=SEED, reshuffle_each_iteration=False)
        augmentation = tf.keras.Sequential([
            tf.keras.layers.RandomFlip("horizontal"),
            tf.keras.layers.RandomRotation(0.08),
            tf.keras.layers.RandomZoom(0.1),
        ])
        dataset = dataset.map(lambda image, label: (augmentation(image, training=True), label), num_parallel_calls=tf.data.AUTOTUNE)
    return dataset.batch(32).prefetch(tf.data.AUTOTUNE)


def run(epochs, export_tflite=False, promote=False):
    tf.keras.utils.set_random_seed(SEED)
    splits = split_files()
    classes = sorted({label for values in splits.values() for _, label in values})
    expected_classes = sorted(path.name for path in DATASET_DIR.iterdir() if path.is_dir())
    excluded_classes = [name for name in expected_classes if name not in classes]
    class_to_index = {name: index for index, name in enumerate(classes)}
    train_labels = [class_to_index[label] for _, label in splits["train"]]
    counts = Counter(train_labels)
    total = len(train_labels)
    class_weights = {index: total / (len(classes) * count) for index, count in counts.items()}

    train_ds = make_dataset(splits["train"], class_to_index, training=True)
    validation_ds = make_dataset(splits["validation"], class_to_index)
    test_ds = make_dataset(splits["test"], class_to_index)

    base = tf.keras.applications.MobileNetV2(input_shape=(*IMAGE_SIZE, 3), include_top=False, weights="imagenet")
    base.trainable = False
    inputs = tf.keras.Input(shape=(*IMAGE_SIZE, 3))
    x = tf.keras.layers.Rescaling(1 / 127.5, offset=-1)(inputs)
    x = base(x, training=False)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.25)(x)
    outputs = tf.keras.layers.Dense(len(classes), activation="softmax")(x)
    model = tf.keras.Model(inputs, outputs)
    model.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss="sparse_categorical_crossentropy", metrics=["accuracy"])

    MODEL_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)
    candidate = MODEL_DIR / "plant_disease_model_candidate.keras"
    callbacks = [
        tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=3, restore_best_weights=True),
        tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.3, patience=1),
        tf.keras.callbacks.ModelCheckpoint(candidate, monitor="val_loss", save_best_only=True),
    ]
    history = model.fit(train_ds, validation_data=validation_ds, epochs=epochs, class_weight=class_weights, callbacks=callbacks)
    model = tf.keras.models.load_model(candidate, compile=False)
    probabilities = model.predict(test_ds, verbose=0)
    predicted = np.argmax(probabilities, axis=1)
    actual = np.concatenate([labels.numpy() for _, labels in test_ds], axis=0)
    matrix = tf.math.confusion_matrix(actual, predicted, num_classes=len(classes)).numpy()
    true_positive = np.diag(matrix).astype(float)
    predicted_count = matrix.sum(axis=0).astype(float)
    actual_count = matrix.sum(axis=1).astype(float)
    precision = np.divide(true_positive, predicted_count, out=np.zeros_like(true_positive), where=predicted_count != 0)
    recall = np.divide(true_positive, actual_count, out=np.zeros_like(true_positive), where=actual_count != 0)
    f1 = np.divide(2 * precision * recall, precision + recall, out=np.zeros_like(precision), where=(precision + recall) != 0)
    metrics = {
        "accuracy": float(np.mean(predicted == actual)),
        "macro_precision": float(np.mean(precision)),
        "macro_recall": float(np.mean(recall)),
        "macro_f1": float(np.mean(f1)),
        "per_class": {name: {"precision": float(precision[index]), "recall": float(recall[index]), "f1": float(f1[index])} for index, name in enumerate(classes)},
        "classes": classes,
        "test_samples": int(len(actual)),
        "confusion_matrix": matrix.tolist(),
        "history": {key: [float(value) for value in values] for key, values in history.history.items()},
        "excluded_classes_from_clean_split": excluded_classes,
        "evaluation_warning": (
            "This clean duplicate-group split does not cover every dataset class; "
            "the reported metrics must not be presented as six-class performance."
            if excluded_classes else None
        ),
        "promotion_decision": (
            "do_not_replace_production_model_without_further_training"
            if excluded_classes or float(np.mean(predicted == actual)) < 0.70
            else "requires_manual_review"
        ),
    }
    (MODEL_DIR / "class_names_candidate.json").write_text(json.dumps(classes, indent=2), encoding="utf-8")
    tflite_candidate = MODEL_DIR / "plant_disease_model_candidate.tflite"
    if export_tflite or promote:
        converter = tf.lite.TFLiteConverter.from_keras_model(model)
        tflite_bytes = converter.convert()
        tflite_candidate.write_bytes(tflite_bytes)
        metrics["candidate_tflite_path"] = str(tflite_candidate)

    can_promote = (
        not excluded_classes
        and int(len(actual)) >= 50
        and float(np.mean(predicted == actual)) >= 0.70
    )
    if promote and can_promote:
        model.save(MODEL_DIR / "plant_disease_model.keras")
        (MODEL_DIR / "plant_disease_model.tflite").write_bytes(tflite_candidate.read_bytes())
        (MODEL_DIR / "class_names.json").write_text(json.dumps(classes, indent=2), encoding="utf-8")
        metrics["promotion_decision"] = "promoted_to_production"
    elif promote:
        metrics["promotion_decision"] = "promotion_blocked_failed_clean_evaluation_gate"

    (REPORT_DIR / "model_evaluation.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--export-tflite", action="store_true", help="Also export candidate TFLite model.")
    parser.add_argument("--promote", action="store_true", help="Promote candidate to production if all classes pass clean evaluation.")
    args = parser.parse_args()
    run(args.epochs, export_tflite=args.export_tflite, promote=args.promote)
