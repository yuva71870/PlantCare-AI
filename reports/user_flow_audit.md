# PlantCare AI — User-Flow Audit

**Target URL:** `http://localhost:5173/`  
**Viewports Tested:** Desktop (`1280×800`) and Mobile (`390×844`)

| # | User Flow | Status | Observed Behavior & Notes |
| :---: | :--- | :---: | :--- |
| 1 | **Dashboard Loading** | **PASS** | Loads with `200 OK`, shows `Specimen Telemetry`, stat cards, Voice Assistant, and recent scans. |
| 2 | **Backend Status Indicator** | **PASS** | Topbar displays `System ready` with green dot when `/health` succeeds; shows offline state when stopped. |
| 3 | **Plant Registration** | **PASS** | Registering `"QA Tomato"` adds the plant immediately to `My Plants` and updates counts. |
| 4 | **My Plants Page** | **PASS** | Lists plants with `"1 day old"` grammar, synced `current_stage`, linked seed plan info, and quick actions. |
| 5 | **Seed Planner** | **PASS** | Generates pot dimensions (cm/L), soil mix ratios, sowing depth, spacing, sunlight, and 30-day care plan. |
| 6 | **Save Seed Plan** | **PASS** | Saves plan to SQLite, updates `Plan History`, creates plant profile, and generates 8 Care Planner tasks. |
| 7 | **Disease Check** | **PASS** | Shows photo-required hint when empty and crop-scope notice for non-Tomato/Potato plants. |
| 8 | **Valid Image Upload** | **PASS** | `tomato-leaf.jpg` returns `Tomato - healthy` (`99.97%` confidence, screening-only disclaimer). |
| 9 | **Dark Image Upload** | **PASS** | `dark-leaf.png` rejected cleanly with HTTP 422: *"Image quality is too low... The image is too dark..."* |
| 10 | **Blurry Image Upload** | **PASS** | `blurry-leaf.png` rejected cleanly with HTTP 422: *"Image quality is too low... The image appears blurry..."* |
| 11 | **Unsupported File Upload** | **PASS** | `bad-file.txt` blocked client-side with *"Please choose a JPG, PNG, or WEBP image."* |
| 12 | **Online Analysis** | **PASS** | Keras model evaluates RGB 224×224 input and logs scan to SQLite. |
| 13 | **Offline Analysis** | **PASS** | `Run offline model` invokes local TFLite interpreter (`plant_disease_model.tflite`). |
| 14 | **Low-Confidence / Disagreement** | **PASS** | Multi-image Batch Check flags conflicting leaf scans with *"Results are inconsistent..."*. |
| 15 | **AI Friend (English)** | **PASS** | Returns structured, Markdown-formatted plant-care advice using active plant context. |
| 16 | **AI Friend (Tamil)** | **PASS** | Returns formatted Tamil guidance when `தமிழ் (Tamil)` is selected. |
| 17 | **Tamil Voice Selection** | **PASS** | Tamil `Speak response` triggers Web Speech API synthesis; Voice Assistant shows `"குரல் பதில் முடிந்தது."`. |
| 18 | **Care History** | **PASS** | Filters timeline & scans per selected plant; `Download Full Dossier (PDF)` uses active plant ID. |
| 19 | **Care Planner** | **PASS** | Supports Add, Edit (`PUT`), Complete (`PATCH`), Skip, Delete + Undo, and `All`/`Pending`/`Overdue`/`Skipped`/`Completed` filters. |
| 20 | **Recovery Page** | **PASS** | Shows empty state for 0-photo plants; renders Before/After comparison + HSV % chart + disclaimer for 2+ photos. |
| 21 | **Insights Page** | **REMOVED** | Intentionally removed per prior user request; confirmed absent from sidebar & Dashboard. |
| 22 | **Compare Diseases** | **REMOVED** | Intentionally removed per prior user request; confirmed absent from navigation. |
| 23 | **Nutrient Checker** | **PASS** | Maps visible symptom pills to cautious explanations, safe next steps, and measurement disclaimer. |
| 24 | **Plant Deletion Confirmation** | **PASS** | Prompts `confirm("Delete this plant profile and its care history?")` and removes profile upon confirmation. |
| 25 | **Dark / Light Theme** | **PASS** | Theme toggle updates `<html data-theme>` (`light` ↔ `dark`) across desktop and mobile. |
| 26 | **Mobile Navigation (`390×844`)** | **PASS** | Topbar wraps cleanly with no clipping; 5-tab bottom nav + `More` (`All Sections`) covers all 13 pages. |
