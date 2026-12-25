"""Check and optionally create a local TensorFlow Lite inference artifact."""

from pathlib import Path
import argparse
import json

import tensorflow as tf


BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "plant_disease_model.keras"
TFLITE_PATH = BASE_DIR / "models" / "plant_disease_model.tflite"


def run(convert=False):
    result = {
        "keras_model": str(MODEL_PATH),
        "keras_model_bytes": MODEL_PATH.stat().st_size if MODEL_PATH.exists() else 0,
        "tflite_model": str(TFLITE_PATH),
        "offline_available": TFLITE_PATH.exists(),
        "conversion_attempted": bool(convert),
    }
    if convert and MODEL_PATH.exists() and not TFLITE_PATH.exists():
        try:
            model = tf.keras.models.load_model(MODEL_PATH, compile=False)
            converter = tf.lite.TFLiteConverter.from_keras_model(model)
            converted = converter.convert()
            TFLITE_PATH.write_bytes(converted)
            result["offline_available"] = True
            result["tflite_model_bytes"] = len(converted)
        except Exception as exc:
            result["conversion_error"] = str(exc)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--convert", action="store_true")
    run(parser.parse_args().convert)
