# PlantCare AI — Full Starter Project

A software-only plant care and disease-check application built with:
- React + Vite frontend
- Python FastAPI backend
- SQLite database for plant profiles and care history
- Image upload with a 5 MB validation limit
- Trained Potato/Tomato image classification with symptom-assisted fallback
- Gemini AI Friend chat assistant
- Optional English/Tamil browser voice assistant
- Seed-to-Plant AI Planner with pot, soil, water, light, and visual blueprint guidance

## Important
The bundled classifier supports six Potato and Tomato classes. Predictions are preliminary AI estimates, not confirmed diagnoses. The UI rejects obviously dark, blurry, overexposed, or undersized images and marks low-margin predictions as uncertain, but these safeguards are not a true out-of-distribution detector.

## 1. Requirements
- Node.js 18+ (20+ recommended)
- Python 3.10–3.12 recommended
- Internet connection for installing packages
- A Gemini API key for AI Friend chat

## 2. Start the backend (Windows PowerShell)
```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY before using AI Friend chat.
uvicorn main:app --reload --port 8000
```
If `py -3.12` is unavailable, use `python -m venv .venv` with an installed supported Python version.

Backend API: http://127.0.0.1:8000  
API docs: http://127.0.0.1:8000/docs

## 3. Start the frontend (open a second terminal)
```powershell
cd frontend
npm install
npm run dev
```
Open the local URL printed by Vite (normally http://localhost:5173).

## 4. Features included
- Dashboard overview
- Register plants and save plant profiles
- My Plants list
- Plant age and growth-stage display
- Disease Check image preview and upload
- Symptom selection
- Backend image validation (JPG, PNG, WEBP; max 5 MB)
- Image-quality checks with actionable capture guidance
- Uncertainty handling using confidence and top-two prediction margin
- Disease-specific symptoms, prevention notes, model-scope messaging, and disclaimers
- Demo care suggestions
- Care history stored in SQLite
- Multi-leaf disease checking
- Recovery photo timeline
- User-configured care reminders and calendar-style task planning
- Database-backed health analytics
- Downloadable PDF scan reports
- English/Tamil AI Friend chat and browser voice interaction
- Seed Planner: create a crop-aware growing setup (pot cm, sand/soil mix, spacing, 30-day care, scroll-to-grow blueprint) and save plans directly to My Plants + Care Planner
- Collaborator Plant & Pot Marketplace: browse starter kits, pots (cm), sand/soil mixes, place orders, and apply as a nursery/substrate collaborator
- Optional user authentication (`/auth/register`, `/auth/login`, `/auth/me`) with per-account data separation and per-IP rate limiting
- Full Plant Dossier PDF export (`/plants/{plant_id}/dossier`) and Multimodal Gemini Vision second opinion (`/chat-vision`)

The legacy Location Intelligence module remains in the repository for
backward compatibility but is intentionally not exposed in the main
navigation because the final project scope excludes location-based monitoring.

## 5. Project structure
```text
PlantCare_AI_Full_Project/
  backend/
    main.py
    features.py
    analyze_dataset.py
    chat_assistant.py
    location_intelligence.py
    requirements.txt
    .env.example
  frontend/
    index.html
    package.json
    vite.config.js
    src/
      main.jsx
      App.jsx
      style.css
```

## 6. Troubleshooting
- `No module named uvicorn`: activate the backend virtual environment and run `pip install -r requirements.txt`.
- Frontend cannot connect: make sure backend is running on port 8000.
- Port 8000 busy: run `uvicorn main:app --reload --port 8001` and change `API_BASE` in `frontend/src/App.jsx`.
- The disease classifier supports Potato and Tomato images. Other plant types are reported as mismatches.
- Run backend tests with `..\\backend\\.venv\\Scripts\\python.exe -m unittest discover -s backend\\tests -v` from the project root.
- Generate the dataset inventory with `python backend/analyze_dataset.py`.
- PowerShell blocks activation: run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal, then activate again.

## 7. Evaluation evidence and known limitations

The dataset inventory contains 7,561 images across six folder labels, with no corrupt files detected, a largest/smallest class ratio of 12.559:1, and 1,923 duplicate-file entries. The reproducible duplicate-group split produced 2,615 training, 559 validation, and 563 test images, but conflicting duplicate labels removed both Late-blight classes from the clean test split. Therefore the current 2-epoch report's 0.9734 accuracy, 0.9796 macro-precision, 0.9575 macro-recall, and 0.9678 macro-F1 are four-class diagnostic metrics only—not six-class production accuracy—and the candidate model was not promoted.

The model still supports only the bundled Potato/Tomato leaf classes; it has no independently collected field test set, calibrated probabilities, pest model, nutrient measurement, or validated severity estimator. The AI Friend has a local fallback when Gemini is unavailable, while Tamil voice output depends on a Tamil voice being installed in the browser/OS.


## 8. Production Readiness, Security & Database Backup

- **Environment Protection**: `.env`, `backend/plantcare.db`, and `backend/uploads/` are excluded via `.gitignore`. Never commit `GEMINI_API_KEY` or `PLANTCARE_AUTH_SECRET`.
- **Strict Production CORS**: Set `ALLOWED_ORIGINS` in `backend/.env` to your exact production frontend domain(s) (comma-separated).
- **Rate Limiting**: Built-in sliding-window middleware limits each IP to `180` requests per `60` seconds (returning HTTP `429`). For multi-worker cloud deployments, place FastAPI behind Nginx, Cloudflare, or a Redis-backed limiter.
- **SQLite Backup Instructions**:
  ```powershell
  # Safe online SQLite backup while the app is stopped or idle
  Copy-Item backend\plantcare.db "backend\plantcare-backup-$(Get-Date -Format 'yyyyMMdd-HHmm').db"
  ```
- **HTTPS**: Terminate TLS/HTTPS at your reverse proxy (Nginx/Caddy/Cloudflare) in front of Uvicorn (`--proxy-headers`).

## 9. Quick User Manual

1. **Register or Sign In** (optional): Click **Sign in** in the top bar to isolate your plants, seed plans, and scans per account.
2. **Plan a Seed**: Open **Seed Planner**, enter your seed (e.g., `Tomato` or `Chilli`), pot/grow bag, location, climate, soil, and sunlight, then click **Save plan to My Plants** to create the plant profile and 5 automatic care tasks.
3. **Screen a Leaf**: Open **Disease Check**, upload a clear leaf photo (or use live camera), and run **Analyse plant image**, **Run offline model**, or **Compare Online vs. Offline**.
4. **Track Care & Recovery**: Use **Care Planner** for reminders (with Delete confirmation & Undo), **Recovery** for HSV foliage trends, and **Care History** to download a **Full Dossier (PDF)**.
5. **Ask AI Friend**: Use English or Tamil (`ta-IN`) text or voice, with optional leaf photo attachment.
