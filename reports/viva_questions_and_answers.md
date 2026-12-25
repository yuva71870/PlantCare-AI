# PlantCare AI – Final-Year / Internship Viva Questions & Answers

**Project Title:** PlantCare AI – Smart Plant Health & Terrace Care System  
**Presenter:** Yuvaraj T (Reg. No: 241DA059, III B.Sc CS with DA)

---

## 1. Project Overview & Motivation

**Q1. What is PlantCare AI, and what problem does it solve?**  
**A:** PlantCare AI is an intelligent web platform for home and terrace gardeners. Beginners often struggle with late disease detection, overwatering, wrong pot sizes/soil mixes, and language barriers. PlantCare AI combines AI leaf-disease screening (offline TFLite + online Gemini Vision), a 30-day Seed-to-Plant Planner, live weather-aware watering alerts, bilingual English/Tamil voice assistance, and curated supplies in GrowMart AI.

**Q2. What is the difference between your project and existing plant apps?**  
**A:** Most apps only do single-photo disease guessing. PlantCare AI integrates **9 end-to-end modules**:
1. **Offline + Online Disease Check** with pre-inference image quality checks
2. **Live Video Check** with real-time HSV foliage telemetry
3. **Seed-to-Plant Planner** with pot size, soil ratio, and 30-day care tasks
4. **Live Weather-Aware Care Planner** (Open-Meteo rain & fungal-risk alerts)
5. **Bilingual English & Tamil AI Friend** with voice input/output
6. **GrowMart AI** connecting crop needs directly to pots, soil mixes, and smart planters

---

## 2. Architecture & Tech Stack

**Q3. Explain the full-stack architecture of PlantCare AI.**  
**A:**  
- **Frontend:** React 19 + Vite, custom botanical SVG icons (`NavIcons.jsx`), responsive Light/Dark Nature Glass UI.  
- **Backend:** Python 3.13 + FastAPI (`main.py`, `features.py`, `nursery.py`, `symbiotic.py`, `chat_assistant.py`), using a shared `ClosingConnection` SQLite helper (`db.py`).  
- **Database:** SQLite (`plantcare.db`) storing plant profiles, disease scan history, care tasks, seed plans, and GrowMart orders.  
- **AI & External APIs:** MobileNetV2 (Keras & TFLite), Google Gemini Vision/Chat (with safe local fallback), and Open-Meteo Geocoding & Forecast API.

**Q4. Why did you use both FastAPI and SQLite?**  
**A:** FastAPI provides fast async REST endpoints, automatic OpenAPI/Swagger docs (`/docs`), and Pydantic request validation. SQLite (`plantcare.db`) is lightweight, zero-configuration, reliable for local/academic demos, and enforces foreign-key integrity (`PRAGMA foreign_keys = ON`) with automatic connection closing (`db.py`).

---

## 3. AI Model, Dataset & Accuracy

**Q5. Which deep learning model is used for leaf disease detection, and what is the input size?**  
**A:** We use a **MobileNetV2** transfer-learning classifier (`plant_disease_model.keras` and `plant_disease_model.tflite`) with an input resolution of **224 × 224 × 3** RGB images. MobileNetV2 uses depthwise separable convolutions, making it lightweight enough for fast CPU and mobile/TFLite inference.

**Q6. Which plant classes does the offline CNN model recognize?**  
**A:** Currently, the bundled dataset (`backend/dataset/`, **7,555 images** after removing 6 exact intra-class duplicates) covers **6 classes**:
- `Potato___Early_blight`, `Potato___Late_blight`, `Potato___healthy`
- `Tomato___Early_blight`, `Tomato___Late_blight`, `Tomato___healthy`  
For crops outside Potato/Tomato (like Chilli, Brinjal, Okra, Spinach, Coriander, or Rose), the backend flags the mismatch and falls back to **Gemini Vision screening** (`vision_screening`) when online, plus bilingual disease guidance (`disease_guidance`).

**Q7. What is your model accuracy, and what dataset limitations did you find?**  
**A:** We never claim 100% accuracy. During dataset auditing (`clean_dataset.py`), we found **1,901 identical SHA-256 images** shared between `Potato___Late_blight` and `Tomato___Late_blight`, plus a **12.559:1 class imbalance** (`152` images in `Potato___healthy` vs `1,909` in `Late_blight`). To prevent data leakage, `train_and_evaluate.py` excludes the 2 colliding classes and evaluates a clean 4-class test split (**563 test samples**), achieving **97.34% 4-class test accuracy** (`macro F1: 0.9678`)—clearly documented as 4-class clean accuracy, not 6-class production accuracy.

**Q8. How does your app handle blurry, dark, or non-plant images?**  
**A:** Before running CNN inference, `inspect_image_quality` in `main.py` checks image dimensions, brightness (low-light & overexposure), Laplacian sharpness (blur), and green-leaf pixel ratio. Blurry, dark, or invalid files are rejected with clear retake guidance (`HTTP 422`), and low-confidence or narrow top-two margin predictions trigger a human-review warning instead of a false diagnosis.

---

## 4. Offline Mode, Weather & Bilingual Support

**Q9. How does "Run offline model" work?**  
**A:** Clicking **Run offline model** runs inference using the local **TensorFlow Lite (`plant_disease_model.tflite`)** interpreter inside the local FastAPI server on port `8000` without making external internet/Gemini API calls.

**Q10. How does the Weather-Aware Care Planner work without hardware sensors?**  
**A:** The `/weather-advice` endpoint queries the free **Open-Meteo** Geocoding and Forecast APIs for the user's city (`temperature_c`, `humidity_pct`, `rain_probability_pct`) to recommend skipping watering on rainy days or checking leaf undersides when humidity ≥ 80% raises fungal blight risk. If offline, it returns an honest `offline-fallback` asking the user to check the top 2–3 cm of soil manually—never fabricating sensor readings.

**Q11. How do English and Tamil voice features work?**  
**A:** Users can toggle `EN` / `தமிழ்` in the topbar. The browser's Web Speech API (`SpeechRecognition` and `speechSynthesis`) handles Tamil/English voice input and spoken responses, while `chat_assistant.py` provides Gemini-powered answers with safe local Tamil/English fallback responses if Gemini is unavailable.

---

## 5. Testing, Security & Future Scope

**Q12. How did you test the application?**  
**A:**  
- **Backend Automated Tests:** `33` unit and API contract tests (`backend/tests/test_contracts.py`) covering image quality rejection, online/offline prediction, Seed Planner persistence, Tamil/English AI Friend fallback, Open-Meteo weather advice, dataset importer deduplication, and SQLite connection closing—all **33 passing**.  
- **Frontend Production Build:** Verified with `vite build`.  
- **Browser QA:** Verified across Dashboard, My Plants, Care Planner, Care History, Disease Check, Live Video Check, Seed Planner, GrowMart AI, and AI Friend in Chrome.

**Q13. What security and reliability measures are implemented?**  
**A:** API keys (`GEMINI_API_KEY`) are kept strictly in backend `.env` (never exposed to the frontend), uploaded images are validated by MIME type/size/integrity, SQLite connections auto-close with `PRAGMA foreign_keys = ON`, and `train_and_evaluate.py --promote` blocks unsafe model promotion unless all classes pass clean evaluation.

**Q14. What are your Future Enhancements?**  
**A:**  
1. **Home-Grown Harvest Online Sales:** Allow users who grow tomatoes, onions, fruits, and vegetables at home to sell surplus organic produce directly online to local buyers.  
2. **Expanded Multi-Crop CNN:** Train offline models on Chilli, Brinjal, Okra, Spinach, Coriander, and Rose using `import_dataset.py`.  
3. **Cloud Backend + Android TFLite APK:** Deploy FastAPI to cloud for universal mobile access and package TFLite in a Capacitor APK for zero-server offline field scanning.  
4. **IoT ESP32 + UPI Checkout:** Connect soil moisture sensors for automated drip irrigation and add UPI/Razorpay checkout with live order tracking in GrowMart AI.

---

## 6. Database, APIs & Engineering Depth (Advanced Viva Q&A)

**Q15. What tables are stored in `plantcare.db` (SQLite)?**  
**A:** Key tables include `plants`, `scan_records`, `care_history`, `recovery_photos`, `care_tasks`, `seed_plans`, `marketplace_items`, `marketplace_orders`, and `users` (with `PRAGMA foreign_keys = ON` so deleting a plant cascades cleanly).

**Q16. What happens if SQLite connections are left open, and how did you prevent it?**  
**A:** In Python, `with sqlite3.connect(...) as con:` commits or rolls back transactions but does **not** close the connection, which can cause `ResourceWarning`s or `database is locked` errors. We created a shared `ClosingConnection(sqlite3.Connection)` class in `backend/db.py` that commits/rolls back and calls `self.close()` inside `__exit__`, with a `15s` timeout.

**Q17. How do you prevent data leakage when training and evaluating the CNN?**  
**A:** In `backend/train_and_evaluate.py`, we group all images by **SHA-256 hash** before splitting (`70%` train, `15%` validation, `15%` test). Duplicate images stay in a single split, and any hash appearing across conflicting classes (`1,901` Potato/Tomato Late Blight collisions) is excluded from clean evaluation so test metrics are never inflated by memorization.

**Q18. Why did you use MobileNetV2 instead of a heavier model like VGG16 or ResNet50?**  
**A:** MobileNetV2 (~9.7 MB Keras, ~8.9 MB TFLite) uses inverted residual blocks and depthwise separable convolutions, giving fast CPU inference on laptops and low-memory devices while maintaining strong feature extraction for leaf textures and spots.

**Q19. How does image preprocessing match model training?**  
**A:** Both training (`train_and_evaluate.py`) and inference (`main.py`) resize images to **224 × 224 × 3** RGB in `[0..255]` `float32`, and the model's internal `Rescaling(1/127.5, -1)` layer normalizes pixel values to `[-1, 1]`. Ensuring identical preprocessing avoids silent accuracy drops.

**Q20. What is the difference between Online Prediction and Offline Prediction in Disease Check?**  
**A:**  
- **Online Prediction (`/analyze-image`):** Uses the Keras model (`plant_disease_model.keras`) and, when the selected plant is outside Potato/Tomato and `GEMINI_API_KEY` is configured, also runs **Gemini Vision** (`generate_vision_second_opinion`) for multi-crop visual screening.  
- **Offline Prediction (`/analyze-image-offline`):** Uses the local **TensorFlow Lite** interpreter (`plant_disease_model.tflite`) with zero internet calls.

**Q21. What is the "top-two prediction margin", and why does it matter?**  
**A:** Even if a CNN outputs 58% for Class A, Class B might be 40% (a narrow margin of 18%). Checking both the confidence threshold (`55%`) and the top-two probability gap prevents showing uncertain guesses as confident predictions and triggers a **Human Review Recommended** warning.

**Q22. How does Live Video Check analyze plant health?**  
**A:** `LiveVideoReport.jsx` captures live camera frames or up to 6 uploaded snapshots, extracts **HSV foliage telemetry** (healthy green %, yellowing/chlorosis %, dry/necrotic brown %), plots interactive SVG trend charts, runs multi-image screening, and exports **CSV/PDF** reports.

**Q23. How does the Seed-to-Plant Planner calculate pot size and soil mix?**  
**A:** `SeedPlanner.jsx` and `/seed-plan` use crop-specific root-depth profiles (e.g., `35 cm` deep pot for Tomato vs `20 cm` for Coriander), climate/sunlight inputs, and transparent soil ratios (such as `40% cocopeat + 30% compost + 30% river sand`) to generate a visual setup blueprint and auto-create editable care reminders (`Germination check`, `Water check`, `Seedling thinning`, `Transplanting`, `First fertilizer`).

**Q24. How does GrowMart AI's Soil Calculator work?**  
**A:** In `PlantationMarket.jsx`, the **Pot Soil Volume & Bag Calculator** uses cylindrical pot geometry ($V = \pi r^2 h$ in liters) multiplied by the user's pot count to estimate total liters of potting mix needed and calculate the exact number of `10 kg` soil bags to add to the cart.

**Q25. How does your project handle Gemini API downtime or rate limits (HTTP 503)?**  
**A:** `chat_assistant.py` catches API/network exceptions cleanly and returns helpful, safe **local fallback responses** in English or Tamil along with a clear fallback indicator—so the app never crashes during a live demo even if internet or Gemini quota fails.

**Q26. How do you protect API keys in a React + FastAPI project?**  
**A:** Secrets like `GEMINI_API_KEY`, `PLANTCARE_API_KEY`, and `ADMIN_API_KEY` live only in `backend/.env` (excluded via `.gitignore` and documented via `.env.example`). The React frontend never imports or embeds `GEMINI_API_KEY`; all AI calls go through FastAPI.

**Q27. What is CORS, and how is it configured in PlantCare AI?**  
**A:** Cross-Origin Resource Sharing (CORS) controls which browser origins can call the FastAPI backend. We restrict `ALLOWED_ORIGINS` via environment variable (defaulting to `http://localhost:5173,http://127.0.0.1:5173`) instead of leaving open wildcards in production.

**Q28. What happens if the backend server is stopped while a user opens the frontend?**  
**A:** The topbar status pill switches from **System ready** to an honest **Offline** state and displays clear user-facing error messages instead of silent failures or fake data.

**Q29. Can PlantCare AI generate a printable plant health report?**  
**A:** Yes. `GET /plants/{plant_id}/dossier.pdf` (in `features.py`) generates a downloadable PDF plant dossier containing the plant profile, scan history, and care timeline.

**Q30. What are the honest known limitations of PlantCare AI right now?**  
**A:**  
1. The offline CNN is trained only on **6 Potato & Tomato classes** (not yet Chilli/Brinjal/Okra/Spinach/Coriander/Rose).  
2. Dataset has **1,901 cross-class Late Blight duplicates** and **12.559:1 class imbalance**.  
3. Severity percentage (`% leaf area infected`) is marked `"Not validated"` because no pixel-level lesion masks exist in the dataset.  
4. Public multi-user cloud hosting requires deploying `backend/` to Render/Hugging Face Spaces, setting `VITE_API_BASE` on Netlify, and upgrading local SQLite + `uploads/` to PostgreSQL + cloud object storage.

