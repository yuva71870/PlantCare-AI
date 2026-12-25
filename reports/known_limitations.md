# PlantCare AI — Known Limitations

1. **Narrow AI Model Scope (6 Classes)**
   - The bundled Keras and TFLite classifiers only recognize 6 Potato and Tomato leaf classes (`Early_blight`, `Late_blight`, `healthy`). Other species (e.g., Brinjal, Chilli, Rose) are out of distribution and receive a screening-only disclaimer.
2. **Dataset Quality & Imbalance**
   - `reports/dataset_report.json` documents 7,561 images containing 1,923 duplicate SHA-256 entries, a `12.559:1` class imbalance (`Potato___healthy`: 152 vs. `Late_blight`: 1,909), and identical images shared between `Potato___Late_blight` and `Tomato___Late_blight`.
   - A clean 4-class evaluation reached 97.34% accuracy on 563 test samples (`reports/model_evaluation.json`), but was not promoted to replace the 6-class model.
3. **Lab-Style Training Images & Heuristic Quality Checks**
   - `inspect_image_quality` checks brightness, Laplacian sharpness, resolution, and green-pixel heuristics rather than a trained leaf/non-leaf detector. Real-world field backgrounds or harsh shadows can reduce accuracy.
4. **Optional Diagnostic Models Not Trained**
   - `/optional-model-status` reports `pest_damage`, `nutrient_deficiency`, and `severity` (lesion mask area %) as unavailable because no labeled datasets/masks are bundled.
5. **Offline Inference Requires Local Backend**
   - `Run offline model` executes TFLite on the local FastAPI backend (`127.0.0.1:8000`) without internet calls; the browser PWA does not run TensorFlow inside the browser itself.
6. **Browser-Dependent Voice Features**
   - Speech-to-text (`SpeechRecognition`) and Tamil text-to-speech (`speechSynthesis`) depend on Chrome/Edge support and locally installed OS Tamil voices.
7. **Single-Node SQLite & Demo Marketplace**
   - Data is stored in a local SQLite file (`backend/plantcare.db`), and `Plant & Pot Market` records demo/coordination orders without a live payment gateway or courier tracking.
8. **Heuristic Health Score & Visual Growth Tracking**
   - The Plant Health Score (`Base 70` + factor adjustments) and Weekly Growth Timeline (HSV green vs. yellow/brown pixel ratios) are tracking aids, not scientific or biological measurements.
