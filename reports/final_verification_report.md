# PlantCare AI — Final Verification Report

**Project Path:** `C:\Users\ELCOT\Downloads\PlantCare_AI_Full_Project\PlantCare_AI_Full_Project`  
**Verification Date:** 2026-12-13  
**Runtime Stack:** React + Vite (`http://localhost:5173`), FastAPI (`http://127.0.0.1:8000`), TensorFlow / TensorFlow Lite, SQLite (`backend/plantcare.db`), Gemini AI (`backend/chat_assistant.py`)

---

## 1. Automated Verification Summary

| Check | Command / Target | Result |
| :--- | :--- | :--- |
| **Python Compilation** | `.\backend\.venv\Scripts\python.exe -m py_compile ...` | **Passed** (0 syntax errors) |
| **Backend Unit & API Contract Tests** | `.\backend\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v` | **24 / 24 Passed** (`41.773s`, `OK`) |
| **Frontend Production Build** | `npm run build` (`vite build`) | **Passed** (`dist/assets/index-Csp63i4H.js` 352.11 kB, `dist/assets/index-C6pG3YWC.css` 34.55 kB in `3.21s`) |
| **Core Health Endpoints** | `GET /health`, `GET /offline-status`, `GET /optional-model-status`, `GET /` (5173) | **All HTTP 200** |

### Live Health Endpoint Outputs
- `GET /health`: `{"status":"ok","ai_model_loaded":true,"model_classes":6,"model_output_units":6,"preprocessing":"RGB 224x224 float32 [0..255] -> internal Rescaling(1/127.5, -1)"}`
- `GET /offline-status`: `{"available":true,"model_file":"plant_disease_model.tflite","message":"Local TensorFlow Lite inference is available."}`
- `GET /optional-model-status`: `pest_damage: false`, `nutrient_deficiency: false`, `severity: false` (truthfully reported as not trained)

---

## 2. Features Tested & Passed in Chrome (`http://localhost:5173/`)

- **Dashboard & Backend Status Indicator**: Loaded with `System ready` green pill, `SPECIMEN TELEMETRY · ONLINE`, and working Light/Dark theme toggle (`data-theme` flips cleanly).
- **Plant Registration, My Plants & Deletion Confirmation**: Registered `"QA Tomato"`, verified list update (`5 -> 6`), verified native `confirm` prompt on Delete, and confirmed removal (`6 -> 5`).
- **Seed Planner & Save Plan**: Generated Tomato blueprint (`35 cm × 35 cm · ~18 L`, `40% cocopeat + 30% vermicompost + 30% washed river sand/perlite`), clicked `Save plan to My Plants`, verified `Plan History` updated (`6 -> 7`) and linked plant profile created with 8 automatic milestone care tasks.
- **Life-Cycle Coach & Crop Library**: Verified 7-stage progression (`Seed planted` → `Harvest`), Health Score breakdown (`Base score: 70` + factor deltas + disclaimer), and 10-crop library with `"No crops found"` empty-search state.
- **Disease Check (Online, Offline & Quality Gates)**:
  - Valid leaf (`tomato-leaf.jpg`): Online Keras predicted `Tomato - healthy` (`99.97%`); Offline TFLite predicted `Tomato - healthy`.
  - Dark image (`dark-leaf.png`): Rejected with HTTP 422 quality message (*"Image quality is too low for a reliable screening result. The image is too dark..."*).
  - Blurry image (`blurry-leaf.png`): Rejected with HTTP 422 quality message (*"Image quality is too low for a reliable screening result. The image appears blurry..."*).
  - Unsupported file (`bad-file.txt`): Rejected client-side with *"Please choose a JPG, PNG, or WEBP image."*
  - Multi-image Batch Check: Verified independent role predictions (`Top leaf`, `Bottom leaf`) and disagreement banner when scans conflict.
- **AI Friend (English & Tamil)**: Structured English and Tamil responses rendered cleanly (Markdown formatted without raw `**` / `###`), plus Tamil speech trigger (`"குரல் பதில் முடிந்தது."` on Voice Assistant).
- **Care History, Care Planner, Recovery & Nutrient Checker**: Verified per-plant history filtering & dynamic PDF dossier links, Care Planner `All`/`Pending`/`Overdue`/`Skipped`/`Completed` filters + `PUT /care-tasks/{id}` edit, Recovery empty state & Before/After photo comparison, and Nutrient Checker cautious guidance + disclaimer.
- **Plant & Pot Market**: Order modal opens centered in viewport (`createPortal`), includes Delivery address, and deduplicates partner listings.
- **Mobile Responsiveness (`390×844`)**: Clean topbar wrapping with zero horizontal clipping and 5-tab labeled bottom navigation (`Home`, `Plants`, `Coach`, `Scan`, `More` → `All Sections` drawer).
- **Removed Features (Intentional)**: `Insights` and `Compare Diseases` were intentionally removed per earlier user requests and are confirmed absent from navigation.

---

## 3. Defects Reproduced & Fixed During Verification

1. **CORS `PUT` Preflight Failure on Care Planner Edit**
   - *Cause*: `CORSMiddleware` in `backend/main.py` omitted `"PUT"` from `allow_methods`.
   - *Fix*: Added `"PUT"` to `allow_methods` in `backend/main.py`.
2. **Marketplace Order Modal Offscreen Positioning**
   - *Cause*: `.auth-modal-backdrop` (`position: fixed`) was rendered inside `.page-content` which uses `animation: pageIn` (`transform`), trapping the fixed modal.
   - *Fix*: Rendered the Order modal with `createPortal(..., document.body)` in `frontend/src/Marketplace.jsx`, added `Delivery address` and `aria-label`.
3. **Crop Library `ReferenceError: search is not defined`**
   - *Cause*: Empty-state message referenced `search` instead of `query`.
   - *Fix*: Updated `frontend/src/CropLibrary.jsx` to `{query}`.
4. **Misleading `"Make sure the backend is running on port 8000."` on 422 Image Rejections**
   - *Cause*: `runScan` catch block in `frontend/src/App.jsx` appended the port-8000 hint to every error.
   - *Fix*: Restricted the hint to network errors (`TypeError` / `Failed to fetch`), re-verified in Chrome with `dark-leaf.png`.
5. **Mobile Topbar Clipping, Hidden Bottom Nav Pages & Tamil Gaps**
   - *Fix*: Updated `frontend/src/style.css`, `frontend/src/App.jsx`, and `frontend/src/i18n.js` for responsive topbar wrapping, 5-tab mobile bar + `All Sections` drawer, Markdown formatting in `AI Friend`, `Skipped` tab in `Care Planner`, and Tamil translations for topbar/Dashboard/Sign-in modal.

---

## 4. Actual Model & Dataset Metrics (`reports/dataset_report.json` & `reports/model_evaluation.json`)

- **Bundled Model**: 6-class Potato & Tomato leaf classifier (`Early_blight`, `Late_blight`, `healthy`).
- **Dataset Findings**: 7,561 images total; 1,923 duplicate SHA-256 entries; `12.559:1` class imbalance (`Potato___healthy` 152 images vs. `Late_blight` 1,909 images); identical images shared across `Potato___Late_blight` and `Tomato___Late_blight`.
- **Clean Candidate Evaluation**: 4-class candidate evaluation achieved **97.34% accuracy** (`0.9678` macro-F1) across **563 test samples**; not promoted to replace the 6-class model because `Late_blight` cross-class duplicates prevented clean 6-class evaluation.

---

## 5. Security & Production Safety Checks

- `.gitignore` excludes `.env`, `backend/.env`, `backend/APL.env`, `backend/.venv/`, `backend/plantcare.db`, `backend/uploads/`, and `frontend/dist/`.
- Zero API keys (`GEMINI_API_KEY`, `AIza...`, `SECRET_KEY`) found in `frontend/src/`.
- `ALLOWED_ORIGINS` restricts CORS to configured origins (default `http://localhost:5173,http://127.0.0.1:5173`).
- `MAX_IMAGE_SIZE` enforces a **5 MB** upload limit across scan, compare, batch, chat-vision, and recovery endpoints.
- Invalid payloads, blurry/dark images, and unsupported MIME types return clean 400/415/422 errors without leaking stack traces; AI chat falls back safely when Gemini is unavailable.

---

## 6. Deployment & Final-Year Project Demonstration Steps

### Run Locally
```powershell
# 1. Start FastAPI Backend (port 8000)
cd PlantCare_AI_Full_Project\backend
.\.venv\Scripts\python.exe -m uvicorn main:app --port 8000

# 2. Start React/Vite Frontend (port 5173)
cd ..\frontend
npm run dev
```

### Final-Year Project Demo Flow
1. Show **Dashboard** (`System ready` pill, Light/Dark mode, English/Tamil toggle).
2. Open **Crop Library** → select **Brinjal** → **Plan in Seed Planner** → **Save plan to My Plants** (creates plant profile + 8 milestone tasks).
3. Open **Life-Cycle Coach** → update growth stage and walk through the **Transparent Health Score** (`Base 70` + factor breakdown).
4. Open **Disease Check** → demonstrate valid prediction (Online Keras + Offline TFLite), then demonstrate **dark/blurry/non-image safety rejections**.
5. Open **AI Friend** → ask a question in **English** and **Tamil** with plant context attached.
6. Show **Care Planner** (`Edit`, `Skip`, `Complete`, `Overdue`) and **Care History** (**Download Full Dossier PDF**).
