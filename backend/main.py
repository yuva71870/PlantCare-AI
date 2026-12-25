
import asyncio
from collections import defaultdict
from datetime import date, datetime, timedelta
import os
from pathlib import Path
import sqlite3
import time
import uuid
import io
import json
import base64
import tempfile
from typing import Any
from auth import create_access_token, get_optional_user, hash_password, init_auth_table, verify_password
from chat_assistant import API_KEY as GEMINI_KEY, generate_vision_second_opinion, router as chat_router
from crop_library import CROP_LIBRARY, LIFE_CYCLE_STAGES
from db import connect as db_connect, utc_now_naive
from nursery import create_nursery_router, init_nursery_tables
from symbiotic import (
    SYMBIOTIC_PAIRINGS,
    assign_pocket,
    connect as sym_connect,
    create_compost_batch,
    create_pest_record,
    create_water_record,
    evaluate_custom_pairing,
    get_tower_overview,
    init_symbiotic_tables,
    list_compost_batches,
    list_harvests,
    list_pest_records,
    list_water_records,
    record_harvest,
    sustainability_summary,
    update_compost_maturity,
)
from features import (
    UPLOAD_DIR,
    analytics,
    cleanup_old_uploads,
    complete_task,
    compute_leaf_color_metrics,
    connect as feature_connect,
    create_bulk_tasks,
    create_collaborator,
    create_marketplace_order,
    create_recovery_record,
    create_task,
    create_growth_diary,
    delete_seed_plan,
    delete_task,
    edit_task,
    init_feature_tables,
    list_collaborators,
    list_marketplace_items,
    list_marketplace_orders,
    list_scans,
    list_seed_plans,
    list_tasks,
    make_pdf_report,
    make_plant_dossier_pdf,
    recovery_records,
    growth_diary_records,
    save_image,
    save_scan,
    set_task_notification,
    snooze_task,
    save_seed_plan,
)
import numpy as np
from PIL import Image, UnidentifiedImageError
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field


# ==========================================
# PROJECT CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = Path(os.getenv("PLANTCARE_DB_PATH", BASE_DIR / "plantcare.db"))
MODEL_DIR = BASE_DIR / "models"
MODEL_PATH = MODEL_DIR / "plant_disease_model.keras"
CLASSES_PATH = MODEL_DIR / "class_names.json"
TFLITE_PATH = MODEL_DIR / "plant_disease_model.tflite"

MAX_IMAGE_SIZE = 5 * 1024 * 1024

ALLOWED_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp"
}

IMAGE_SIZE = (224, 224)
CONFIDENCE_THRESHOLD = 55.0
MARGIN_THRESHOLD = 8.0
MIN_IMAGE_DIMENSION = 160
MIN_SHARPNESS = 35.0
MIN_BRIGHTNESS = 35.0
MAX_BRIGHTNESS = 245.0


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="PlantCare AI API",
    version="2.1.0",
    description="Plant profiles, care history and AI plant disease prediction."
)

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,https://plantcare-ai-yuva.netlify.app",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Admin-Key"],
)

RATE_LIMIT_MAX_REQUESTS = 180
RATE_LIMIT_WINDOW_SECONDS = 60
_RATE_LIMIT_BUCKETS: dict[str, list[float]] = defaultdict(list)
CALIBRATION_TEMPERATURE = 1.15
APP_API_KEY = os.getenv("PLANTCARE_API_KEY", "").strip()
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "").strip()


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if APP_API_KEY and request.method != "OPTIONS" and request.url.path not in {"/health", "/offline-status", "/optional-model-status", "/ai-status", "/"}:
        provided_key = request.headers.get("X-API-Key", "").strip()
        if provided_key != APP_API_KEY:
            return JSONResponse(status_code=401, content={"detail": "Invalid or missing X-API-Key header."})
    if request.url.path in {"/health", "/"}:
        response = await call_next(request)
    else:
        client_ip = request.client.host if request.client else "local"
        now = time.monotonic()
        bucket = [ts for ts in _RATE_LIMIT_BUCKETS[client_ip] if now - ts < RATE_LIMIT_WINDOW_SECONDS]
        if len(bucket) >= RATE_LIMIT_MAX_REQUESTS:
            _RATE_LIMIT_BUCKETS[client_ip] = bucket
            return JSONResponse(status_code=429, content={"detail": "Too many requests. Please slow down and try again shortly."})
        bucket.append(now)
        _RATE_LIMIT_BUCKETS[client_ip] = bucket
        response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# ==========================================
# AI MODEL LOADING
# ==========================================

model = None
class_names = []
tflite_interpreter = None


def load_ai_model():
    global model, class_names

    if not MODEL_PATH.exists() or not CLASSES_PATH.exists():
        print("AI model not found. Symptom-assisted demo remains available.")
        return

    try:
        import tensorflow as tf

        model = tf.keras.models.load_model(
            MODEL_PATH,
            compile=False
        )

        with open(CLASSES_PATH, "r", encoding="utf-8") as f:
            class_names = json.load(f)

        output_units = model.output_shape[-1] if getattr(model, "output_shape", None) else len(class_names)
        if output_units != len(class_names):
            raise ValueError(
                f"class_names.json length ({len(class_names)}) does not match model output units ({output_units})."
            )

        print(
            f"AI model loaded successfully: {len(class_names)} classes (output units verified: {output_units})"
        )

    except Exception as exc:
        model = None
        class_names = []
        print(f"Could not load AI model: {exc}")


load_ai_model()


def _calibrate_probabilities(raw_probs):
    probs = np.clip(np.asarray(raw_probs, dtype=np.float64), 1e-8, 1.0)
    scaled = np.power(probs, 1.0 / CALIBRATION_TEMPERATURE)
    return scaled / np.sum(scaled)


def _format_top_predictions(predictions) -> list[dict]:
    ranked_indices = np.argsort(predictions)[::-1][:3]
    return [
        {
            "label": class_names[int(idx)],
            "disease": class_names[int(idx)].replace("___", " - ").replace("_", " "),
            "confidence": round(float(predictions[int(idx)]) * 100, 2),
        }
        for idx in ranked_indices
    ]


def predict_from_tflite(content: bytes, language: str = "en-IN"):
    global tflite_interpreter
    if not TFLITE_PATH.exists() or not class_names:
        return None
    import tensorflow as tf
    if tflite_interpreter is None:
        tflite_interpreter = tf.lite.Interpreter(model_path=str(TFLITE_PATH))
        tflite_interpreter.allocate_tensors()
    input_details = tflite_interpreter.get_input_details()[0]
    output_details = tflite_interpreter.get_output_details()[0]
    image = Image.open(io.BytesIO(content)).convert("RGB").resize(IMAGE_SIZE)
    array = np.expand_dims(np.asarray(image, dtype=np.float32), axis=0)
    tflite_interpreter.set_tensor(input_details["index"], array.astype(input_details["dtype"]))
    tflite_interpreter.invoke()
    predictions = _calibrate_probabilities(tflite_interpreter.get_tensor(output_details["index"])[0])
    best_index = int(np.argmax(predictions))
    ranked = np.sort(predictions)[::-1]
    label = class_names[best_index]
    confidence = float(predictions[best_index]) * 100
    margin = float((ranked[0] - ranked[1]) * 100) if len(ranked) > 1 else 100.0
    readable = label.replace("___", " - ").replace("_", " ")
    uncertain = confidence < CONFIDENCE_THRESHOLD or margin < MARGIN_THRESHOLD
    result = {
        "predicted_disease": readable if not uncertain else "Uncertain prediction",
        "model_label": label,
        "confidence": round(confidence, 2),
        "prediction_margin": round(margin, 2),
        "top_predictions": _format_top_predictions(predictions),
        "reliability": "low" if uncertain else "screening-only",
        "status": "Healthy prediction" if "healthy" in label.lower() and not uncertain else "Possible disease detected" if not uncertain else "Uncertain prediction",
        "summary": "Local TensorFlow Lite prediction only; it is not a confirmed diagnosis.",
        "possible_causes": [f"Predicted class: {readable}"],
        "actions": ["Use a clear leaf photo and compare with the plant's history.", "Consult an agricultural expert if symptoms continue."],
        "urgency": "Low" if "healthy" in label.lower() and not uncertain else "Monitor closely",
        "scope_note": "This model only supports the six bundled potato and tomato leaf classes.",
    }
    if uncertain:
        result["summary"] = "The offline model could not separate a supported class reliably. Try a clearer image or use expert review."
        result["actions"] = [
            "Retake a close-up leaf photo in natural, even lighting.",
            "Make sure the leaf fills most of the frame and is in focus.",
            "Do not use this result to choose treatment while it is uncertain.",
        ]
        result["human_review_recommended"] = True
        result["result_category"] = "Unsupported / uncertain result"
        result["monitoring_steps"] = [
            "Observe new leaves over the next 2–3 days before applying any treatment.",
            "Compare against a sharper close-up photo in natural daylight.",
        ]
        result["severity"] = disease_guidance(label, language)["severity"]
    else:
        result["human_review_recommended"] = False
        result["result_category"] = "AI prediction (preliminary)"
        result.update(disease_guidance(label, language))
    return result


# ==========================================
# DATABASE CONNECTION
# ==========================================

def connect():
    return db_connect(DB_PATH)


def init_db():

    with connect() as con:

        con.execute("""
            CREATE TABLE IF NOT EXISTS plants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                name TEXT NOT NULL,
                plant_type TEXT NOT NULL,
                planted_on TEXT NOT NULL,
                location TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                current_stage TEXT DEFAULT 'Seed planted',
                created_at TEXT NOT NULL
            )
        """)
        plant_cols = {row["name"] for row in con.execute("PRAGMA table_info(plants)").fetchall()}
        if "user_id" not in plant_cols:
            con.execute("ALTER TABLE plants ADD COLUMN user_id INTEGER")
        if "current_stage" not in plant_cols:
            con.execute("ALTER TABLE plants ADD COLUMN current_stage TEXT DEFAULT 'Seed planted'")

        con.execute("""
            CREATE TABLE IF NOT EXISTS care_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plant_id INTEGER,
                activity TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(plant_id) REFERENCES plants(id)
            )
        """)


init_db()
init_feature_tables()
init_auth_table()
init_symbiotic_tables()
init_nursery_tables()
cleanup_old_uploads()


class RegisterRequest(BaseModel):
    username: str = Field(min_length=2, max_length=40)
    email: str = Field(min_length=4, max_length=120)
    password: str = Field(min_length=6, max_length=120)


class LoginRequest(BaseModel):
    username_or_email: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=120)


# ==========================================
# PLANT DATA MODEL
# ==========================================

class PlantCreate(BaseModel):

    name: str = Field(
        min_length=1,
        max_length=80
    )

    plant_type: str = Field(
        min_length=1,
        max_length=80
    )

    planted_on: date

    location: str = Field(
        default="",
        max_length=120
    )

    notes: str = Field(
        default="",
        max_length=500
    )


class CareTaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    category: str = Field(default="General care", max_length=40)
    due_on: date
    recurrence: str = Field(default="none", max_length=20)
    plant_id: int | None = None
    reason: str = Field(default="", max_length=300)
    source: str = Field(default="manual", max_length=40)
    notification_opt_in: bool = False


class CareTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, max_length=40)
    due_on: date | None = None
    recurrence: str | None = Field(default=None, max_length=20)


class TaskSnoozeRequest(BaseModel):
    days: int = Field(default=1, ge=1, le=30)


class TaskNotificationRequest(BaseModel):
    enabled: bool


class CareRecommendationRequest(BaseModel):
    plant_id: int | None = None
    soil_moisture: str = Field(default="unknown", max_length=30)
    light_hours: float | None = Field(default=None, ge=0, le=24)
    weather: str = Field(default="unknown", max_length=30)
    notification_opt_in: bool = False
    create_reminders: bool = False


class PlantIdentificationConfirmation(BaseModel):
    plant_id: int | None = None
    suggested_name: str = Field(default="Unknown", min_length=1, max_length=100)
    suggested_type: str = Field(default="Unknown", min_length=1, max_length=100)
    confidence_level: str = Field(default="Unavailable", max_length=20)
    source: str = Field(default="seed-photo-identifier", max_length=40)
    confirmed: bool = False
    corrected_type: str = Field(default="", max_length=100)


class ScanFeedbackRequest(BaseModel):
    scan_id: str = Field(min_length=4, max_length=80)
    feedback: str = Field(min_length=2, max_length=500)
    suggested_label: str = Field(default="", max_length=120)
    share_opt_in: bool = False


class PlantStageUpdate(BaseModel):
    stage: str = Field(min_length=2, max_length=60)


class BulkCareTaskItem(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    category: str = Field(default="General care", max_length=40)
    due_on: date
    recurrence: str = Field(default="none", max_length=20)


class BulkCareTasksCreate(BaseModel):
    plant_id: int | None = None
    tasks: list[BulkCareTaskItem] = Field(min_length=1, max_length=12)


class RecoveryNote(BaseModel):
    note: str = Field(default="", max_length=500)
    scan_id: str | None = None


class NutrientCheckRequest(BaseModel):
    symptoms: list[str] = Field(default_factory=list, max_length=8)
    language: str = Field(default="en-IN", max_length=10)


class SeedPlanRequest(BaseModel):
    seed_name: str = Field(min_length=2, max_length=80)
    plant_type: str = Field(default="", max_length=80)
    container: str = Field(default="pot", max_length=30)
    location_type: str = Field(default="outdoor", max_length=30)
    climate: str = Field(default="warm", max_length=30)
    soil_type: str = Field(default="loamy", max_length=40)
    sunlight: str = Field(default="6+ hours", max_length=40)
    seed_date: date | None = None
    language: str = Field(default="en-IN", max_length=10)


class SaveSeedPlanRequest(SeedPlanRequest):
    plant_id: int | None = None
    create_plant_profile: bool = True
    create_tasks: bool = True


class MarketplaceOrderCreate(BaseModel):
    item_id: str = Field(min_length=2, max_length=60)
    buyer_name: str = Field(min_length=2, max_length=80)
    contact: str = Field(min_length=4, max_length=120)
    quantity: int = Field(default=1, ge=1, le=50)
    notes: str = Field(default="", max_length=300)


class CollaboratorCreate(BaseModel):
    business_name: str = Field(min_length=2, max_length=100)
    specialty: str = Field(min_length=2, max_length=100)
    city: str = Field(min_length=2, max_length=80)
    contact: str = Field(min_length=4, max_length=120)
    notes: str = Field(default="", max_length=400)


def row_to_dict(row):
    return dict(row) if row else None


def require_owned_plant(plant_id: int, current_user: dict | None):
    with connect() as con:
        plant = con.execute("SELECT * FROM plants WHERE id=?", (plant_id,)).fetchone()
    if not plant or (current_user and plant["user_id"] not in (current_user["id"], None)) or (not current_user and plant["user_id"] is not None):
        raise HTTPException(status_code=404, detail="Plant not found")
    return plant


def require_owned_task(task_id: int, current_user: dict | None):
    with connect() as con:
        task = con.execute("SELECT * FROM care_tasks WHERE id=?", (task_id,)).fetchone()
    if not task or (current_user and task["user_id"] not in (current_user["id"], None)) or (not current_user and task["user_id"] is not None):
        raise HTTPException(status_code=404, detail="Care task not found")
    return task


# ==========================================
# ROOT API
# ==========================================

@app.get("/")
def root():

    return {
        "message": "PlantCare AI API is running",
        "docs": "/docs"
    }


# ==========================================
# HEALTH CHECK API
# ==========================================

@app.get("/health")
def health():
    output_units = model.output_shape[-1] if model is not None and getattr(model, "output_shape", None) else 0
    return {
        "status": "ok",
        "ai_model_loaded": model is not None,
        "model_classes": len(class_names),
        "model_output_units": output_units,
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "api_key_protection": bool(APP_API_KEY),
        "preprocessing": "RGB 224x224 float32 [0..255] -> internal Rescaling(1/127.5, -1)",
        "monitoring": {"available": True, "scope": "process health and model availability; no external telemetry configured"},
    }


@app.get("/offline-status")
def offline_status():
    return {
        "available": TFLITE_PATH.exists(),
        "model_file": TFLITE_PATH.name,
        "message": "Local TensorFlow Lite inference is available." if TFLITE_PATH.exists() else "Offline conversion has not been validated yet.",
    }


@app.get("/optional-model-status")
def optional_model_status():
    return {
        "disease_scope": {
            "supported_classes": class_names,
            "field_photo_validation": "not_available",
            "message": "No independent verified field-photo dataset is included; no new disease classes are claimed.",
            "expert_review": {"available": False, "message": "If the result is uncertain, consult a qualified local agricultural expert."},
        },
        "pest_damage": {"available": False, "reason": "No labelled pest dataset is included."},
        "nutrient_deficiency": {"available": False, "reason": "No labelled nutrient-deficiency dataset is included."},
        "severity": {"available": False, "reason": "No annotated lesion masks are included."},
        "training_entry_point": "backend/train_optional_model.py",
    }


# ==========================================
# GET ALL PLANTS
# ==========================================

@app.post("/auth/register")
def register_user(payload: RegisterRequest):
    username = payload.username.strip()
    email = payload.email.strip().lower()
    now = utc_now_naive().isoformat()
    with connect() as con:
        existing = con.execute(
            "SELECT id FROM users WHERE lower(username)=lower(?) OR lower(email)=?",
            (username, email),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Username or email is already registered.")
        cur = con.execute(
            "INSERT INTO users (username, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (username, email, hash_password(payload.password), now),
        )
        user_id = cur.lastrowid
    token = create_access_token(user_id, username)
    return {"access_token": token, "token_type": "bearer", "user": {"id": user_id, "username": username, "email": email}}


@app.post("/auth/login")
def login_user(payload: LoginRequest):
    identifier = payload.username_or_email.strip().lower()
    with connect() as con:
        user = con.execute(
            "SELECT * FROM users WHERE lower(username)=? OR lower(email)=?",
            (identifier, identifier),
        ).fetchone()
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username/email or password.")
    token = create_access_token(user["id"], user["username"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user["id"], "username": user["username"], "email": user["email"]},
    }


@app.get("/auth/me")
def auth_me(current_user: dict | None = Depends(get_optional_user)):
    if not current_user:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": current_user}


@app.get("/uploads/{filename}")
def get_uploaded_file(filename: str):
    safe_name = Path(filename).name
    target = (UPLOAD_DIR / safe_name).resolve()
    if target.parent != UPLOAD_DIR.resolve() or not target.is_file():
        raise HTTPException(status_code=404, detail="Uploaded file not found")
    return FileResponse(target)


@app.get("/crops")
def get_crop_library():
    return {
        "crops": list(CROP_LIBRARY.values()),
        "life_cycle_stages": LIFE_CYCLE_STAGES,
    }


@app.patch("/plants/{plant_id}/stage")
def update_plant_stage(plant_id: int, payload: PlantStageUpdate, current_user: dict | None = Depends(get_optional_user)):
    valid_stages = {s["key"] for s in LIFE_CYCLE_STAGES}
    if payload.stage not in valid_stages:
        raise HTTPException(status_code=400, detail=f"Invalid stage. Choose from: {', '.join(s['key'] for s in LIFE_CYCLE_STAGES)}")
    with connect() as con:
        row = con.execute("SELECT id, user_id FROM plants WHERE id=?", (plant_id,)).fetchone()
        if not row or (current_user and row["user_id"] not in (current_user["id"], None)) or (not current_user and row["user_id"] is not None):
            raise HTTPException(status_code=404, detail="Plant not found")
        con.execute("UPDATE plants SET current_stage=? WHERE id=?", (payload.stage, plant_id))
        con.execute(
            "INSERT INTO care_history (plant_id, activity, details, created_at) VALUES (?, ?, ?, ?)",
            (plant_id, "Growth stage updated", f"Stage set to: {payload.stage}.", utc_now_naive().isoformat()),
        )
        updated = con.execute("SELECT * FROM plants WHERE id=?", (plant_id,)).fetchone()
    return row_to_dict(updated)


@app.get("/plants/{plant_id}/health-score")
def get_plant_health_score(plant_id: int, current_user: dict | None = Depends(get_optional_user)):
    with connect() as con:
        plant = con.execute("SELECT * FROM plants WHERE id=?", (plant_id,)).fetchone()
    if not plant or (current_user and plant["user_id"] not in (current_user["id"], None)) or (not current_user and plant["user_id"] is not None):
        raise HTTPException(status_code=404, detail="Plant not found")

    scans = list_scans(plant_id=plant_id, limit=10, user_id=current_user["id"] if current_user else None)
    tasks = list_tasks(plant_id=plant_id, user_id=current_user["id"] if current_user else None)
    recovery = recovery_records(plant_id)

    score = 72
    factors = []

    if scans:
        latest = scans[0]
        res = latest.get("result", {})
        status_lower = (latest.get("status") or "").lower()
        conf = latest.get("confidence") or 0
        margin = res.get("prediction_margin") or 0
        if "healthy" in status_lower:
            delta = 14 if conf >= 75 and margin >= 15 else 8
            score += delta
            factors.append(f"+{delta}: Latest leaf scan predicted Healthy ({conf}% confidence, {margin}% margin).")
        elif "disease" in status_lower:
            delta = -24 if conf >= 75 else -16
            score += delta
            factors.append(f"{delta}: Latest leaf scan flagged possible disease ({latest.get('predicted_disease')}, {conf}%).")
        else:
            score -= 8
            factors.append("-8: Latest scan was uncertain or low-confidence.")

        quality = res.get("image_quality") or {}
        if quality and not quality.get("passed", True):
            score -= 6
            factors.append("-6: Latest scan image had quality warnings.")
        elif quality.get("passed"):
            score += 3
            factors.append("+3: Latest scan passed image quality checks.")
    else:
        factors.append("0: No leaf scans recorded yet for this plant.")

    if tasks:
        total_t = len(tasks)
        done_t = sum(1 for t in tasks if t.get("completed"))
        overdue_t = sum(1 for t in tasks if not t.get("completed") and not t.get("skipped") and t.get("due_on", "") < date.today().isoformat())
        completion_bonus = round((done_t / total_t) * 10)
        if completion_bonus:
            score += completion_bonus
            factors.append(f"+{completion_bonus}: Completed {done_t}/{total_t} care tasks.")
        if overdue_t:
            penalty = min(15, overdue_t * 4)
            score -= penalty
            factors.append(f"-{penalty}: {overdue_t} overdue care task(s) pending.")
    else:
        factors.append("0: No care tasks scheduled yet.")

    stage = plant["current_stage"] if "current_stage" in plant.keys() and plant["current_stage"] else "Seed planted"
    if stage in {"Flowering", "Fruiting", "Harvest"}:
        score += 4
        factors.append(f"+4: Active mature growth stage ({stage}).")

    if recovery:
        latest_rec = recovery[0]
        green = (latest_rec.get("metrics") or {}).get("green_ratio")
        stressed = (latest_rec.get("metrics") or {}).get("stressed_ratio")
        if green is not None and stressed is not None:
            if stressed > 25:
                score -= 8
                factors.append(f"-8: Latest weekly photo shows {stressed}% yellow/brown tones.")
            elif green >= 45:
                score += 4
                factors.append(f"+4: Latest weekly photo shows {green}% green foliage.")

    score = max(0, min(100, int(round(score))))
    label = "Good screening trend" if score >= 75 else "Monitor closely" if score >= 50 else "Needs attention"
    return {
        "plant_id": plant_id,
        "score": score,
        "label": label,
        "current_stage": stage,
        "factors": factors,
        "disclaimer": "Transparent screening summary based on recorded app activity—not a medical, laboratory, or scientific measurement.",
    }


@app.post("/admin/cleanup-uploads")
def run_upload_cleanup(request: Request):
    if ADMIN_API_KEY and request.headers.get("X-Admin-Key", "").strip() != ADMIN_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Admin-Key header.")
    return cleanup_old_uploads()


@app.get("/plants")
def get_plants(current_user: dict | None = Depends(get_optional_user)):

    with connect() as con:
        if current_user:
            rows = con.execute(
                "SELECT * FROM plants WHERE user_id=? ORDER BY id DESC",
                (current_user["id"],),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM plants WHERE user_id IS NULL ORDER BY id DESC"
            ).fetchall()

    return [row_to_dict(r) for r in rows]


# ==========================================
# REGISTER NEW PLANT
# ==========================================

@app.post("/plants")
def create_plant(payload: PlantCreate, current_user: dict | None = Depends(get_optional_user)):

    now = utc_now_naive().isoformat()
    user_id = current_user["id"] if current_user else None

    with connect() as con:

        cur = con.execute(
            """
            INSERT INTO plants
            (user_id, name, plant_type, planted_on, location, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                payload.name.strip(),
                payload.plant_type.strip(),
                payload.planted_on.isoformat(),
                payload.location.strip(),
                payload.notes.strip(),
                now
            )
        )

        plant_id = cur.lastrowid

        con.execute(
            """
            INSERT INTO care_history
            (plant_id, activity, details, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                plant_id,
                "Plant registered",
                "Plant profile created.",
                now
            )
        )

        row = con.execute(
            "SELECT * FROM plants WHERE id=?",
            (plant_id,)
        ).fetchone()

    return row_to_dict(row)


# ==========================================
# DELETE PLANT
# ==========================================

@app.delete("/plants/{plant_id}")
def delete_plant(plant_id: int, current_user: dict | None = Depends(get_optional_user)):

    with connect() as con:

        exists = con.execute(
            "SELECT id, user_id FROM plants WHERE id=?",
            (plant_id,)
        ).fetchone()

        if not exists or (current_user and exists["user_id"] not in (current_user["id"], None)) or (not current_user and exists["user_id"] is not None):
            raise HTTPException(
                status_code=404,
                detail="Plant not found"
            )

        con.execute(
            "DELETE FROM care_history WHERE plant_id=?",
            (plant_id,)
        )

        con.execute(
            "DELETE FROM plants WHERE id=?",
            (plant_id,)
        )

    return {
        "message": "Plant deleted"
    }


# ==========================================
# GET PLANT CARE HISTORY
# ==========================================

@app.get("/plants/{plant_id}/history")
def get_history(plant_id: int, current_user: dict | None = Depends(get_optional_user)):

    with connect() as con:

        plant = con.execute(
            "SELECT id, user_id FROM plants WHERE id=?",
            (plant_id,)
        ).fetchone()

        if not plant or (current_user and plant["user_id"] not in (current_user["id"], None)) or (not current_user and plant["user_id"] is not None):
            raise HTTPException(
                status_code=404,
                detail="Plant not found"
            )

        rows = con.execute(
            """
            SELECT * FROM care_history
            WHERE plant_id=?
            ORDER BY id DESC
            """,
            (plant_id,)
        ).fetchall()

    return [row_to_dict(r) for r in rows]


# ==========================================
# AI IMAGE PREDICTION
# ==========================================

def inspect_image_quality(content: bytes):
    """Check capture quality before asking the classifier to predict.

    These checks are intentionally conservative heuristics, not a plant
    detector. They prevent obviously poor captures from being presented as
    meaningful disease predictions.
    """
    image = Image.open(io.BytesIO(content)).convert("RGB")
    width, height = image.size
    gray = np.asarray(image.convert("L"), dtype=np.float32)
    brightness = float(gray.mean())
    horizontal_edges = np.diff(gray, axis=1)
    vertical_edges = np.diff(gray, axis=0)
    sharpness = float((horizontal_edges.var() + vertical_edges.var()) / 2.0)
    warnings = []
    if min(width, height) < MIN_IMAGE_DIMENSION:
        warnings.append(f"Use an image at least {MIN_IMAGE_DIMENSION} pixels wide and tall.")
    if brightness < MIN_BRIGHTNESS:
        warnings.append("The image is too dark. Use natural light and avoid heavy shadows.")
    elif brightness > MAX_BRIGHTNESS:
        warnings.append("The image is overexposed. Avoid direct glare on the leaf.")
    if sharpness < MIN_SHARPNESS:
        warnings.append("The image appears blurry. Hold the camera steady and focus on the leaf.")
    hsv = np.asarray(image.resize((96, 96)).convert("HSV"), dtype=np.uint8)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    valid_px = (s >= 25) & (v >= 25)
    green_px = ((h >= 28) & (h <= 115) & valid_px).sum()
    green_ratio = round(float(green_px) / (96 * 96) * 100.0, 2)
    soil_px = ((h >= 8) & (h <= 30) & (s >= 25) & (s <= 185) & (v >= 30) & (v <= 200)).sum()
    soil_ratio = round(float(soil_px) / (96 * 96) * 100.0, 2)
    is_plant_or_soil = (green_ratio >= 4.0) or (soil_ratio >= 18.0)
    non_leaf_warning = (
        "Very little green plant foliage was detected. Make sure the photo is a close-up of a plant leaf."
        if green_ratio < 4.0
        else None
    )
    return {
        "width": width,
        "height": height,
        "brightness": round(brightness, 2),
        "sharpness": round(sharpness, 2),
        "green_ratio": green_ratio,
        "soil_ratio": soil_ratio,
        "is_plant_or_soil": is_plant_or_soil,
        "non_leaf_warning": non_leaf_warning,
        "warnings": warnings,
        "capture_guide": [
            "Use even natural light; avoid glare and deep shadows.",
            "Hold the camera steady and focus on one whole leaf.",
            "Include the full leaf with some surrounding context.",
            "If symptoms are visible, take a second photo of the leaf underside.",
        ],
        "passed": not warnings and is_plant_or_soil,
    }


def ensure_usable_image(content: bytes):
    quality = inspect_image_quality(content)
    # Every warning currently represents a condition that can make a model
    # result misleading. Keep this tied to the returned warning list so a
    # single dark or overexposed image cannot bypass validation because of
    # warning-position assumptions.
    blocking = list(quality["warnings"])
    if blocking:
        raise HTTPException(
            status_code=422,
            detail="Image quality is too low for a reliable screening result. " + " ".join(dict.fromkeys(blocking))
        )
    if not quality.get("is_plant_or_soil", True):
        raise HTTPException(
            status_code=422,
            detail="Incorrect image: Please upload only a leaf, plant, or soil photo."
        )
    return quality

def predict_from_image(content: bytes):

    if model is None or not class_names:
        return None

    image = Image.open(
        io.BytesIO(content)
    ).convert("RGB")

    image = image.resize(IMAGE_SIZE)

    array = np.asarray(
        image,
        dtype=np.float32
    )

    array = np.expand_dims(array, axis=0)

    predictions = _calibrate_probabilities(model.predict(
        array,
        verbose=0
    )[0])

    best_index = int(np.argmax(predictions))
    ranked = np.sort(predictions)[::-1]
    confidence = float(predictions[best_index]) * 100
    margin = float((ranked[0] - ranked[1]) * 100) if len(ranked) > 1 else 100.0

    label = class_names[best_index]

    readable_label = (
        label.replace("___", " - ")
        .replace("_", " ")
    )

    # LOW CONFIDENCE RESULT

    uncertain = confidence < CONFIDENCE_THRESHOLD or margin < MARGIN_THRESHOLD

    if uncertain:

        return {
            "predicted_disease": "Uncertain prediction",
            "confidence": round(confidence, 2),
            "model_label": label,
            "prediction_margin": round(margin, 2),
            "top_predictions": _format_top_predictions(predictions),
            "reliability": "low",
            "human_review_recommended": True,
            "result_category": "Unsupported / uncertain result",
            "status": "Low confidence",
            "summary": (
                "The model could not make a sufficiently "
                "confident prediction. Try a clearer leaf photo."
            ),
            "possible_causes": [
                "The image may be unclear or outside the model's training classes."
            ],
            "actions": [
                "Take a close-up photo of the affected leaf.",
                "Use natural lighting and avoid shadows.",
                "Consult a plant specialist if the symptoms continue."
            ],
            "monitoring_steps": [
                "Inspect the underside of affected leaves for pests or spreading spots.",
                "Retake a clear photo in natural daylight before choosing any treatment."
            ],
            "urgency": "Monitor closely",
            "scope_note": "This model only supports the six bundled potato and tomato leaf classes."
        }

    is_healthy = "healthy" in label.lower()

    return {
        "predicted_disease": readable_label,
        "confidence": round(confidence, 2),
        "model_label": label,
        "prediction_margin": round(margin, 2),
        "top_predictions": _format_top_predictions(predictions),
        "reliability": "screening-only",
        "human_review_recommended": False,
        "result_category": "AI prediction (preliminary)",
        "scope_note": "This model only supports the six bundled potato and tomato leaf classes.",

        "status": (
            "Healthy prediction"
            if is_healthy
            else "Possible disease detected"
        ),

        "summary": (
            "The model predicts that the leaf belongs to a healthy class."
            if is_healthy
            else f"The model predicts: {readable_label}."
        ),

        "possible_causes": (
            ["No disease detected by this model."]
            if is_healthy
            else [f"Predicted class: {readable_label}"]
        ),

        "actions": (
            [
                "Continue regular plant care.",
                "Monitor new leaf growth.",
                "Avoid overwatering."
            ]
            if is_healthy
            else [
                "Keep the affected plant separate from healthy plants if possible.",
                "Remove severely affected leaves using clean tools.",
                "Avoid wetting leaves while watering.",
                "Monitor whether symptoms spread."
            ]
        ),

        "urgency": (
            "Low"
            if is_healthy
            else "Monitor closely"
        )
    }


def generate_gradcam_overlay(content: bytes, target_index: int):
    """Generate a lightweight Grad-CAM overlay for the bundled MobileNetV2.

    The output is intentionally described as model attention, not a disease
    boundary. If a future model has no compatible convolutional layer, the
    caller can safely omit explainability instead of failing prediction.
    """
    if model is None:
        return None
    import tensorflow as tf

    base = next((layer for layer in model.layers if hasattr(layer, "layers") and layer.name.startswith("mobilenetv2")), None)
    if base is None:
        return None
    conv_layers = [layer for layer in base.layers if layer.__class__.__name__ in ("Conv2D", "DepthwiseConv2D")]
    if not conv_layers:
        return None
    last_conv = conv_layers[-1]
    feature_model = tf.keras.Model(base.input, [last_conv.output, base.output])

    image = Image.open(io.BytesIO(content)).convert("RGB")
    original = image.resize(IMAGE_SIZE)
    array = np.asarray(original, dtype=np.float32)
    batched = np.expand_dims(array, axis=0)
    normalized = batched / 127.5 - 1.0
    with tf.GradientTape() as tape:
        conv_output, base_output = feature_model(normalized, training=False)
        pooled = model.get_layer("global_average_pooling2d")(base_output)
        logits = model.get_layer("dense")(pooled)
        target = logits[:, target_index]
    gradients = tape.gradient(target, conv_output)
    if gradients is None:
        return None
    weights = tf.reduce_mean(gradients, axis=(1, 2))
    heatmap = tf.reduce_sum(conv_output * weights[:, None, None, :], axis=-1)
    heatmap = tf.maximum(heatmap, 0)[0]
    maximum = tf.reduce_max(heatmap)
    heatmap = heatmap / tf.maximum(maximum, tf.constant(1e-8))
    heat = np.asarray(tf.image.resize(heatmap[..., None], IMAGE_SIZE)[..., 0])
    heat_rgb = np.zeros((*IMAGE_SIZE, 3), dtype=np.uint8)
    heat_rgb[..., 0] = np.clip(heat * 255, 0, 255).astype(np.uint8)
    heat_rgb[..., 1] = np.clip((1 - heat) * 80, 0, 80).astype(np.uint8)
    overlay = Image.blend(original, Image.fromarray(heat_rgb), 0.42)
    buffer = io.BytesIO()
    overlay.save(buffer, format="JPEG", quality=82)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


# ==========================================
# PLANT TYPE COMPATIBILITY CHECK
# ==========================================

SUPPORTED_PLANT_TYPES = {"potato", "tomato"}


def check_plant_compatibility(
    selected_plant_type: str,
    prediction: dict
):

    selected_normalized = (
        selected_plant_type.lower()
        .replace(" ", "")
    )

    if selected_normalized and selected_normalized not in SUPPORTED_PLANT_TYPES:
        warning = (
            f"{selected_plant_type} is outside the bundled classifier's supported crops "
            "(Potato and Tomato only). Do not rely on this prediction for treatment."
        )
        prediction["status"] = "Unsupported plant type"
        prediction["reliability"] = "low"
        prediction["human_review_recommended"] = True
        prediction["result_category"] = "Unsupported / out-of-scope plant"
        prediction["summary"] = warning
        prediction["actions"] = [
            "Only Potato and Tomato leaves are supported by the disease classifier.",
            "Consult a local agricultural specialist for other plant species.",
        ]
        prediction["urgency"] = "Unsupported crop"
        return False, warning

    # Do not compare uncertain predictions.
    if prediction.get("reliability") == "low" or prediction.get("status") in {"Low confidence", "Uncertain prediction"}:
        return None, None

    model_label = prediction.get("model_label", "")

    # Extract the plant name from the model class.
    # Example: Tomato___healthy -> Tomato

    predicted_plant_type = (
        model_label.split("___", 1)[0]
        .split(" - ", 1)[0]
        .strip()
    )

    selected_normalized = (
        selected_plant_type.lower()
        .replace(" ", "")
    )

    predicted_normalized = (
        predicted_plant_type.lower()
        .replace(" ", "")
    )

    match = (
        selected_normalized == predicted_normalized
    )

    if not match:

        warning = (
            f"You selected {selected_plant_type}, but the AI model "
            f"predicted {predicted_plant_type}. "
            "Please check that you uploaded the correct plant image. "
            "This prediction may not be suitable for the selected plant."
        )

        prediction["status"] = "Plant type mismatch"

        prediction["summary"] = warning

        prediction["actions"] = [
            "Check the selected plant.",
            "Upload a clear photo of the correct plant.",
            "Do not rely on this mismatched prediction for treatment."
        ]

        prediction["urgency"] = "Check plant selection"
        prediction["human_review_recommended"] = True
        prediction["result_category"] = "Unsupported / mismatched plant"

        return False, warning

    return True, None


def disease_guidance(label: str, language: str = "en-IN"):
    """Return conservative, class-specific guidance without claiming diagnosis."""
    key = label.lower().replace("_", " ")
    tamil = language.lower().startswith("ta")
    if tamil:
        guidance = {
            "early blight": {
                "symptoms": ["இலைகளில் அடர் புள்ளிகள், வளைய வடிவ கோடுகள் மற்றும் சுற்றி மஞ்சள் நிறம் தோன்றலாம்."],
                "prevention": [
                    "கடுமையாக பாதிக்கப்பட்ட அல்லது விழுந்த இலைகளை சுத்தமான கருவிகளால் அகற்றவும்.",
                    "காற்றோட்டத்தை அதிகரித்து, இலைகளின் மீது நீர் தெளிப்பதைத் தவிர்க்கவும்.",
                    "உள்ளூர் வேளாண் நிபுணரின் ஆலோசனைக்குப் பிறகே பாதுகாப்பு மருந்துகளைப் பயன்படுத்தவும்.",
                ],
                "monitoring_steps": [
                    "அடுத்த 3–5 நாட்களில் புதிய இலைகளில் புள்ளிகள் பரவுகிறதா எனக் கவனிக்கவும்.",
                    "தாவரத்தின் மீட்புப் புகைப்படத்தை Recovery பகுதியில் சேமிக்கவும்.",
                ],
                "expert_advice": "புள்ளிகள் விரைவாகப் பரவினால் அல்லது புதிய இலைகளைப் பாதித்தால் வேளாண் நிபுணரை அணுகவும்.",
            },
            "late blight": {
                "symptoms": ["குளிர்ந்த, ஈரப்பதமான சூழலில் நீரில் நனைந்தாற்போன்ற அடர் புள்ளிகள் விரைவாகப் பரவலாம்."],
                "prevention": [
                    "பாதிக்கப்பட்ட செடிகளைத் தனிமைப்படுத்தி, ஈரமான இலைகளை மற்ற செடிகளுடன் தொடாமல் பார்த்துக்கொள்ளுங்கள்.",
                    "மேலிருந்து நீர் பாய்ச்சுவதைத் தவிர்த்து பாதிக்கப்பட்ட பகுதிகளை அகற்றவும்.",
                    "விரைவான பரவலுக்கு உடனடி உள்ளூர் வேளாண் ஆலோசனை பெறவும்.",
                ],
                "monitoring_steps": [
                    "தினமும் காலை மற்றும் மாலை தண்டு மற்றும் இலைகளின் அடிப்பகுதியைச் சரிபார்க்கவும்.",
                    "மழை அல்லது அதிக ஈரப்பதத்திற்குப் பிறகு உடனடியாக ஆய்வு செய்யவும்.",
                ],
                "expert_advice": "அறிகுறிகள் விரைவாகப் பரவினால் உடனடியாக வேளாண் நிபுணரை அணுகவும்.",
            },
            "healthy": {
                "symptoms": ["இந்த மாதிரியால் எந்த நோய் அறிகுறியும் கணிக்கப்படவில்லை."],
                "prevention": [
                    "சரியான வெளிச்சம், தண்ணீர் மற்றும் வடிகால் வசதியைத் தொடர்ந்து பராமரிக்கவும்.",
                    "புதிய இலை வளர்ச்சியைத் தொடர்ந்து கண்காணிக்கவும்.",
                ],
                "monitoring_steps": [
                    "வாரத்திற்கு ஒருமுறை இலைகளின் அடிப்பகுதியைச் சரிபார்க்கவும்.",
                ],
                "expert_advice": "புதிய வளர்ச்சியைக் கண்காணிக்கவும்; அறிகுறிகள் தோன்றினால் நிபுணரை அணுகவும்.",
            },
            "leaf curl": {
                "symptoms": ["இலைகள் மேல்நோக்கி அல்லது கீழ்நோக்கி சுருண்டு, சுருக்கமும் மஞ்சள் நிறமும் தோன்றலாம் (மிளகாய் இலைச் சுருட்டு)."],
                "prevention": [
                    "இலைகளின் அடிப்பகுதியில் வெள்ளை ஈக்கள் அல்லது மைட்ஸ் பூச்சிகள் உள்ளதா எனச் சரிபார்க்கவும்.",
                    "கடுமையாக பாதிக்கப்பட்ட செடிகளைத் தனிமைப்படுத்தி, ஆரோக்கியமான செடிகளிலிருந்து விலக்கி வைக்கவும்.",
                ],
                "monitoring_steps": [
                    "2–3 நாட்களுக்கு ஒருமுறை புதிய தளிர் இலைகளின் சுருட்டலைப் பதிவு செய்யவும்.",
                ],
                "expert_advice": "வைரஸ் அல்லது சாறு உறிஞ்சும் பூச்சி தாக்குதலை உறுதிப்படுத்த வேளாண் நிபுணரை அணுகவும்.",
            },
            "anthracnose": {
                "symptoms": ["பழங்கள் மற்றும் இலைகளில் குழிந்த அடர் பழுப்பு/கருப்புப் புள்ளிகள் தோன்றலாம்."],
                "prevention": [
                    "பாதிக்கப்பட்ட பழங்கள் மற்றும் இலைகளை சுத்தமான கருவிகளால் அகற்றவும்.",
                    "இலைகள் மற்றும் பழங்கள் மீது நீர் தெளிப்பதைத் தவிர்த்து வேர் பகுதியில் நீர் பாய்ச்சவும்.",
                ],
                "monitoring_steps": [
                    "மழை அல்லது ஈரப்பதத்திற்குப் பிறகு பழங்கள் மற்றும் இலைகளைச் சரிபார்க்கவும்.",
                ],
                "expert_advice": "புள்ளிகள் வேகமாகப் பரவினால் உள்ளூர் வேளாண் நிபுணரின் ஆலோசனையைப் பெறவும்.",
            },
            "leaf spot": {
                "symptoms": ["இலைகளில் வட்டமான பழுப்பு அல்லது சாம்பல் நிறப் புள்ளிகள் தோன்றி மஞ்சள் ஓரங்களுடன் காணப்படலாம்."],
                "prevention": [
                    "மண்ணுக்கு அருகிலுள்ள கடுமையாக பாதிக்கப்பட்ட கீழ் இலைகளை அகற்றவும்.",
                    "செடிகளுக்கு இடையே போதிய காற்றோட்டம் மற்றும் வடிகால் வசதியை உறுதி செய்யவும்.",
                ],
                "monitoring_steps": [
                    "அடுத்த 3–5 நாட்களில் மேல் இலைகளில் புள்ளிகள் பரவுகிறதா எனக் கவனிக்கவும்.",
                ],
                "expert_advice": "பூஞ்சை அல்லது பாக்டீரியா இலைப்புள்ளியை உறுதிப்படுத்த வேளாண் நிபுணரை அணுகவும்.",
            },
            "yellow vein mosaic": {
                "symptoms": ["இலை நரம்புகள் மஞ்சள் நிறமாக மாறி, இலைகள் சிறியதாகவும் சுருங்கியதாகவும் காணப்படலாம் (வெண்டை மஞ்சள் நரம்பு தேமல்)."],
                "prevention": [
                    "வெள்ளை ஈக்கள் பரவலைக் குறைக்க மஞ்சள் ஒட்டும் அட்டைகள் மற்றும் தனிமைப்படுத்தலைப் பயன்படுத்தவும்.",
                    "தொற்று இல்லாத ஆரோக்கியமான விதைகள் மற்றும் நாற்றுகளைத் தேர்ந்தெடுக்கவும்.",
                ],
                "monitoring_steps": [
                    "புதிய இலை நரம்புகளின் நிற மாற்றத்தை வாரத்திற்கு இரண்டு முறை சரிபார்க்கவும்.",
                ],
                "expert_advice": "வைரஸ் பரவலைத் தடுக்க உள்ளூர் வேளாண் நிபுணரின் வழிகாட்டுதலைப் பெறவும்.",
            },
            "powdery mildew": {
                "symptoms": ["இலைகள் மற்றும் தண்டுகளின் மேல் வெள்ளை மாவு போன்ற பூச்சு தோன்றலாம்."],
                "prevention": [
                    "சூரிய ஒளி மற்றும் காற்றோட்டம் கிடைக்கும் இடத்தில் செடியை வைக்கவும்.",
                    "மாலை நேரத்தில் இலைகளை நனைப்பதைத் தவிர்க்கவும்.",
                ],
                "monitoring_steps": [
                    "இலைகளின் மேல் மற்றும் கீழ் பரப்பில் வெள்ளை பூச்சு பரவுகிறதா எனக் கவனிக்கவும்.",
                ],
                "expert_advice": "பூஞ்சை பூச்சு அதிகரித்தால் உள்ளூர் வேளாண் நிபுணரை அணுகவும்.",
            },
            "black spot": {
                "symptoms": ["ரோஜா இலைகளில் கருப்பு நிறப் புள்ளிகள் தோன்றி சுற்றி மஞ்சள் நிறம் பரவி இலை உதிரலாம்."],
                "prevention": [
                    "புள்ளிகள் உள்ள இலைகள் மற்றும் கீழே விழுந்த இலைகளைச் சேகரித்து அப்புறப்படுத்தவும்.",
                    "வேர் பகுதியில் மட்டும் காலை நேரத்தில் நீர் ஊற்றவும்.",
                ],
                "monitoring_steps": [
                    "புதிய தளிர்களில் கருப்புப் புள்ளிகள் தோன்றுகிறதா என வாரந்தோறும் சரிபார்க்கவும்.",
                ],
                "expert_advice": "அதிக இலை உதிர்வு இருந்தால் தோட்டக்கலை நிபுணரின் ஆலோசனை பெறவும்.",
            },
        }
        severity_text = "சரிபார்க்கப்படவில்லை"
        severity_explain = "சரிபார்க்கப்பட்ட நோய் தீவிர தரவுத்தொகுப்பு இல்லாததால் பாதிப்பு சதவீதம் காட்டப்படவில்லை."
    else:
        guidance = {
            "early blight": {
                "symptoms": ["Dark spots may develop concentric rings and yellowing around affected tissue."],
                "prevention": [
                    "Remove fallen or severely affected leaves with clean tools.",
                    "Improve airflow and avoid overhead watering that keeps foliage wet.",
                    "Use any crop-protection product only after local expert confirmation and according to its label.",
                ],
                "monitoring_steps": [
                    "Check lower and mid-canopy leaves every 2–3 days for expanding concentric spots.",
                    "Log a follow-up photo in Recovery Tracker to compare foliage trends.",
                ],
                "expert_advice": "Seek agricultural advice if spotting spreads rapidly or affects new growth.",
            },
            "late blight": {
                "symptoms": ["Water-soaked or dark lesions may expand quickly under cool, humid conditions."],
                "prevention": [
                    "Isolate visibly affected plants where practical and avoid moving wet foliage between plants.",
                    "Avoid overhead watering and remove severely affected material with clean tools.",
                    "Seek prompt local agricultural advice because rapid spread needs confirmation and timely action.",
                ],
                "monitoring_steps": [
                    "Inspect stems and leaf undersides daily, especially after cool or humid weather.",
                    "Keep nearby Potato/Tomato plants separated and check them for early lesions.",
                ],
                "expert_advice": "Seek prompt agricultural advice when symptoms spread quickly across a crop.",
            },
            "healthy": {
                "symptoms": ["No disease pattern was predicted by this model."],
                "prevention": [
                    "Continue balanced light, watering, and drainage for the plant.",
                    "Inspect new growth regularly and avoid overwatering.",
                ],
                "monitoring_steps": [
                    "Check leaf undersides weekly and keep soil drainage clear.",
                ],
                "expert_advice": "Continue monitoring new growth and consult an expert if visible symptoms appear.",
            },
            "leaf curl": {
                "symptoms": ["Leaves may curl upward or downward with puckering, distortion, or yellowing (common in Chilli)."],
                "prevention": [
                    "Inspect leaf undersides for sap-sucking pests such as whiteflies, thrips, or mites.",
                    "Isolate severely curled plants away from healthy seedlings and improve airflow.",
                ],
                "monitoring_steps": [
                    "Check newly emerging shoot tips every 2–3 days for fresh curling or pest activity.",
                ],
                "expert_advice": "Consult a local agricultural expert to confirm viral vs. mite/thrips leaf curl before treatment.",
            },
            "anthracnose": {
                "symptoms": ["Sunken dark brown or black lesions with concentric rings may appear on leaves or ripening pods."],
                "prevention": [
                    "Remove visibly affected leaves and fruits using clean, sanitized shears.",
                    "Water only at the soil base and avoid splashing water onto foliage or pods.",
                ],
                "monitoring_steps": [
                    "Inspect lower fruits and leaves closely after rain or high humidity.",
                ],
                "expert_advice": "Seek local agricultural advice if pod lesions expand or spread to neighboring plants.",
            },
            "leaf spot": {
                "symptoms": ["Circular brown, tan, or gray spots with yellow halos may appear on leaves (common in Brinjal & Spinach)."],
                "prevention": [
                    "Prune heavily spotted lower leaves near the soil surface.",
                    "Increase spacing and morning sun exposure so foliage dries quickly.",
                ],
                "monitoring_steps": [
                    "Track whether upper canopy leaves stay spot-free over the next 3–5 days.",
                ],
                "expert_advice": "Consult an agricultural expert to distinguish fungal vs. bacterial leaf spot before applying any treatment.",
            },
            "yellow vein mosaic": {
                "symptoms": ["Leaf veins turn bright yellow while leaf blades stay stunted or mottled (common in Okra)."],
                "prevention": [
                    "Use yellow sticky traps and physical isolation to reduce whitefly spread.",
                    "Avoid saving seeds from symptomatic plants; start from healthy certified stock.",
                ],
                "monitoring_steps": [
                    "Check new leaves twice weekly for vein clearing and whiteflies on undersides.",
                ],
                "expert_advice": "Seek local agricultural guidance promptly because mosaic viruses spread rapidly via vectors.",
            },
            "powdery mildew": {
                "symptoms": ["White powdery fungal patches may dust upper leaf surfaces and tender stems (common in Coriander)."],
                "prevention": [
                    "Move pots to brighter sunlight with stronger cross-ventilation.",
                    "Avoid overhead misting or evening watering that leaves foliage damp.",
                ],
                "monitoring_steps": [
                    "Check shaded inner stems every 2–3 days for new white powdery patches.",
                ],
                "expert_advice": "Consult a local horticultural expert if powdery coverage spreads across new shoots.",
            },
            "black spot": {
                "symptoms": ["Feathery black spots surrounded by yellowing tissue may appear on Rose leaves, causing early leaf drop."],
                "prevention": [
                    "Collect and discard fallen spotted leaves so spores do not splash back from soil.",
                    "Water at the root zone in the morning and prune crowded inner canes for airflow.",
                ],
                "monitoring_steps": [
                    "Inspect new rose flushes weekly after watering or rain.",
                ],
                "expert_advice": "Seek horticultural advice if defoliation continues across multiple canes.",
            },
        }
        severity_text = "Unavailable"
        severity_explain = "A validated severity dataset or annotated lesion mask is not included, so no affected-area percentage is shown."

    selected = next((value for name, value in guidance.items() if name in key), guidance["healthy"])
    return {
        **selected,
        "severity": {
            "status": "Not validated",
            "label": severity_text,
            "explanation": severity_explain,
        },
    }


# ==========================================
# ANALYZE PLANT IMAGE API
# ==========================================

@app.post("/analyze-image")
async def analyze_image(

    file: UploadFile = File(...),

    plant_id: int | None = Form(default=None),

    symptoms: str = Form(default=""),

    language: str = Form(default="en-IN"),

    current_user: dict | None = Depends(get_optional_user),

):

    # IMAGE FORMAT VALIDATION

    if file.content_type not in ALLOWED_TYPES:

        raise HTTPException(
            status_code=400,
            detail="Upload a JPG, PNG, or WEBP image."
        )

    # READ IMAGE

    content = await file.read()

    if not content:

        raise HTTPException(
            status_code=400,
            detail="The image is empty."
        )

    # IMAGE SIZE VALIDATION

    if len(content) > MAX_IMAGE_SIZE:

        raise HTTPException(
            status_code=413,
            detail="Image must be smaller than 5 MB."
        )

    # IMAGE FILE VALIDATION

    try:

        image = Image.open(
            io.BytesIO(content)
        )

        image.verify()

    except (UnidentifiedImageError, OSError):

        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid image."
        )

    quality = ensure_usable_image(content)

    # If the image looks like soil without green foliage, do not run the leaf disease CNN.
    if quality["green_ratio"] < 4.0 and quality.get("soil_ratio", 0) >= 18.0:
        return {
            "status": "Soil photo detected",
            "result_category": "Soil sample (Not a leaf)",
            "analysis_type": "soil_image_check",
            "predicted_disease": "Soil sample detected",
            "confidence": None,
            "urgency": "Info",
            "summary": "This looks like soil rather than a plant leaf. Upload a close-up leaf photo for disease detection, or use Seed Planner for soil mix ratios.",
            "possible_causes": ["No green leaf surface detected in the frame."],
            "actions": [
                "Upload a close-up photo of a plant leaf to check for leaf diseases.",
                "Use Seed Planner or Compost & Water for soil mix and moisture guidance.",
            ],
            "image_quality": quality,
            "disclaimer": "Leaf disease classifier only screens Potato and Tomato leaves.",
        }

    # VALIDATE SELECTED PLANT

    selected_plant_type = None

    if plant_id is not None:

        plant = require_owned_plant(plant_id, current_user)
        selected_plant_type = plant["plant_type"]

    # RUN AI PREDICTION

    prediction = predict_from_image(content)

    plant_type_match = None
    plant_type_warning = None

    # CHECK PLANT COMPATIBILITY

    if prediction is not None and selected_plant_type:

        plant_type_match, plant_type_warning = (
            check_plant_compatibility(
                selected_plant_type,
                prediction
            )
        )

    # AI MODEL RESULT

    if prediction is not None:

        result = prediction
        result["image_quality"] = quality
        if quality.get("non_leaf_warning") and result.get("reliability") != "low":
            result["reliability"] = "low"
            result["human_review_recommended"] = True
            result["result_category"] = "Non-plant / low-foliage warning"
            result["status"] = "Low confidence (non-leaf suspected)"
            result["predicted_disease"] = "Uncertain prediction"
            result["summary"] = quality["non_leaf_warning"] + " Retake a close-up photo of a plant leaf."

        try:
            class_index = class_names.index(prediction.get("model_label", ""))
            result["attention_overlay"] = generate_gradcam_overlay(content, class_index)
            result["explainability_note"] = (
                "Highlighted regions show model attention for this prediction; "
                "they are not a confirmed disease boundary."
            )
        except Exception as exc:
            print(f"Grad-CAM unavailable for this model: {exc}")

        analysis_type = "trained_image_classification"

        # Multi-crop AI Vision fallback when the selected plant is outside the 6-class Potato/Tomato CNN
        if GEMINI_KEY and selected_plant_type and plant_type_match is False and "outside" in (plant_type_warning or "").lower():
            try:
                vision_text = await asyncio.to_thread(
                    generate_vision_second_opinion,
                    content,
                    file.content_type,
                    f"Inspect this {selected_plant_type} leaf photo for visible symptoms and give safe preliminary care steps.",
                    language,
                    {"selected_plant_type": selected_plant_type, "note": "Outside 6-class Potato/Tomato CNN"},
                )
                result["vision_screening"] = vision_text
            except Exception as exc:
                print(f"Multi-crop vision screening fallback: {exc}")
                result["vision_screening"] = (
                    f"Visual screening fallback for {selected_plant_type}: "
                    "Green foliage detected. Check leaf undersides for spots or pests, water at the soil base, "
                    "and ask AI Friend for crop-specific care."
                )

        disclaimer = (
            "AI model prediction only. It is not a confirmed diagnosis. "
            "Accuracy depends on the model training data and image quality."
        )

    # SYMPTOM-BASED FALLBACK

    else:

        symptom_list = [
            s.strip().lower()
            for s in symptoms.split(",")
            if s.strip()
        ]

        result = build_demo_advice(symptom_list)
        result["image_quality"] = quality

        analysis_type = "symptom_assisted_demo"

        disclaimer = (
            "The trained AI model is not installed yet. "
            "This result is based only on selected symptoms, "
            "not image recognition."
        )

    result.update(
        disease_guidance(
            result.get("model_label") or result.get("predicted_disease", ""),
            language,
        )
        if analysis_type == "trained_image_classification" and result.get("reliability") != "low"
        else {"severity": disease_guidance("healthy", language)["severity"]}
    )

    # SAVE CARE HISTORY

    if plant_id is not None:

        with connect() as con:

            now = utc_now_naive().isoformat()

            con.execute(
                """
                INSERT INTO care_history
                (plant_id, activity, details, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    plant_id,
                    "Disease check",
                    result["summary"],
                    now
                )
            )

    # Persist a scan record and a safe local copy for history/reporting.
    scan_id = str(uuid.uuid4())
    image_path = None
    try:
        suffix = ".jpg" if file.content_type == "image/jpeg" else ".png" if file.content_type == "image/png" else ".webp"
        image_path = save_image(content, suffix)
        save_scan(
            scan_id=scan_id,
            plant_id=plant_id,
            filename=file.filename,
            image_path=image_path,
            result={**result, "disclaimer": disclaimer},
            analysis_type=analysis_type,
            user_id=current_user["id"] if current_user else None,
        )
    except Exception as exc:
        print(f"Scan persistence warning: {exc}")

    # FINAL API RESPONSE

    return {

        "scan_id": scan_id,

        "filename": file.filename,

        "image_size_bytes": len(content),

        "analysis_type": analysis_type,

        "disclaimer": disclaimer,

        "selected_plant_type": selected_plant_type,

        "plant_type_match": plant_type_match,

        "plant_type_warning": plant_type_warning,

        **result
    }


@app.post("/analyze-multiple")
async def analyze_multiple(
    files: list[UploadFile] = File(...),
    plant_id: int | None = Form(default=None),
    symptoms: str = Form(default=""),
    roles: str = Form(default=""),
    language: str = Form(default="en-IN"),
    current_user: dict | None = Depends(get_optional_user),
):
    """Analyze up to eight leaf/plant photos with role labels, agreement, and voting."""
    if not files or len(files) > 8:
        raise HTTPException(status_code=400, detail="Upload between 1 and 8 images.")
    role_list = [r.strip() for r in roles.split(",") if r.strip()] if roles else []
    results = []
    for idx, item in enumerate(files):
        res = await analyze_image(item, plant_id, symptoms, language, current_user)
        res["image_role"] = role_list[idx] if idx < len(role_list) else f"Image {idx + 1}"
        results.append(res)
    confident = [item for item in results if item.get("confidence") is not None and item.get("reliability") != "low"]
    votes: dict[str, int] = {}
    for item in confident:
        label = item.get("predicted_disease") or item.get("status")
        if label:
            votes[label] = votes.get(label, 0) + 1
    disagreement = len(votes) > 1 or (len(results) > 1 and len(confident) == 0)
    majority_vote = None
    if votes:
        winner, win_count = max(votes.items(), key=lambda kv: kv[1])
        majority_vote = {
            "predicted_disease": winner,
            "votes": win_count,
            "total_confident": len(confident),
            "consensus_ratio": round(win_count / len(confident) * 100, 1),
            "vote_breakdown": votes,
            "note": "Majority vote across confident leaf scans only; still a preliminary screening estimate.",
        }
    combined_summary = (
        "Results are inconsistent. Please upload clearer images or consult an agricultural expert."
        if disagreement
        else (
            f"Combined preliminary screening across {len(confident)} confident image(s): {majority_vote['predicted_disease']}. Never treat this as a confirmed diagnosis."
            if majority_vote
            else "Review each image independently. A batch result does not establish a confirmed diagnosis."
        )
    )
    return {
        "count": len(results),
        "results": results,
        "uncertain_count": sum(item.get("reliability") == "low" for item in results),
        "agreement": not disagreement and bool(majority_vote),
        "disagreement": disagreement,
        "majority_vote": majority_vote,
        "summary": combined_summary,
        "average_confidence": round(sum(item["confidence"] for item in confident) / len(confident), 2) if confident else None,
    }


@app.post("/video-check/report")
async def generate_video_check_report(
    files: list[UploadFile] = File(...),
    timestamps: str = Form(default=""),
    plant_id: int | None = Form(default=None),
    session_duration_sec: int = Form(default=0),
    language: str = Form(default="en-IN"),
):
    if not files:
        raise HTTPException(status_code=400, detail="Capture or upload at least one video frame.")
    if len(files) > 6:
        raise HTTPException(status_code=400, detail="Upload up to 6 video frames per session.")

    selected_plant_name = None
    selected_plant_type = None
    if plant_id is not None:
        with connect() as con:
            plant = con.execute("SELECT name, plant_type FROM plants WHERE id=?", (plant_id,)).fetchone()
        if not plant:
            raise HTTPException(status_code=404, detail="Selected plant was not found.")
        selected_plant_name = plant["name"]
        selected_plant_type = plant["plant_type"]

    ts_list = [t.strip() for t in timestamps.split(",") if t.strip()] if timestamps else []
    frame_rows = []
    class_counts: dict[str, int] = {}

    for idx, upload in enumerate(files):
        ts_label = ts_list[idx] if idx < len(ts_list) else f"{idx * 3}s"
        if upload.content_type not in ALLOWED_TYPES:
            frame_rows.append({
                "frame_index": idx + 1,
                "timestamp": ts_label,
                "quality_status": "Rejected",
                "quality_notes": "Unsupported file type",
                "predicted_disease": "Skipped",
                "confidence": None,
                "prediction_margin": None,
                "reliability": "none",
                "green_ratio": None,
                "stressed_ratio": None,
                "sharpness": None,
                "brightness": None,
            })
            continue
        content = await upload.read(MAX_IMAGE_SIZE + 1)
        if not content or len(content) > MAX_IMAGE_SIZE:
            frame_rows.append({
                "frame_index": idx + 1,
                "timestamp": ts_label,
                "quality_status": "Rejected",
                "quality_notes": "Empty or >5 MB frame",
                "predicted_disease": "Skipped",
                "confidence": None,
                "prediction_margin": None,
                "reliability": "none",
                "green_ratio": None,
                "stressed_ratio": None,
                "sharpness": None,
                "brightness": None,
            })
            continue
        try:
            Image.open(io.BytesIO(content)).verify()
        except (UnidentifiedImageError, OSError):
            frame_rows.append({
                "frame_index": idx + 1,
                "timestamp": ts_label,
                "quality_status": "Rejected",
                "quality_notes": "Corrupted image frame",
                "predicted_disease": "Skipped",
                "confidence": None,
                "prediction_margin": None,
                "reliability": "none",
                "green_ratio": None,
                "stressed_ratio": None,
                "sharpness": None,
                "brightness": None,
            })
            continue

        quality = inspect_image_quality(content)
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(content)
            tmp_path = Path(tmp.name)
        try:
            color_metrics = compute_leaf_color_metrics(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)

        if not quality["passed"]:
            frame_rows.append({
                "frame_index": idx + 1,
                "timestamp": ts_label,
                "quality_status": "Low quality",
                "quality_notes": "; ".join(quality["warnings"]),
                "predicted_disease": "Uncertain (low quality)",
                "confidence": None,
                "prediction_margin": None,
                "reliability": "low",
                "green_ratio": color_metrics.get("green_ratio"),
                "stressed_ratio": color_metrics.get("stressed_ratio"),
                "sharpness": quality.get("sharpness"),
                "brightness": quality.get("brightness"),
            })
            continue

        pred = predict_from_image(content)
        label = pred.get("predicted_disease") or pred.get("status")
        if pred.get("reliability") != "low" and label:
            class_counts[label] = class_counts.get(label, 0) + 1
        frame_rows.append({
            "frame_index": idx + 1,
            "timestamp": ts_label,
            "quality_status": "Pass",
            "quality_notes": "Usable frame",
            "predicted_disease": label,
            "confidence": pred.get("confidence"),
            "prediction_margin": pred.get("prediction_margin"),
            "reliability": pred.get("reliability"),
            "green_ratio": color_metrics.get("green_ratio"),
            "stressed_ratio": color_metrics.get("stressed_ratio"),
            "sharpness": quality.get("sharpness"),
            "brightness": quality.get("brightness"),
        })

    valid_frames = [f for f in frame_rows if f["quality_status"] == "Pass"]
    conf_vals = [f["confidence"] for f in valid_frames if f["confidence"] is not None]
    green_vals = [f["green_ratio"] for f in frame_rows if f["green_ratio"] is not None]
    stress_vals = [f["stressed_ratio"] for f in frame_rows if f["stressed_ratio"] is not None]

    total_classified = sum(class_counts.values())
    dominant_class = max(class_counts.items(), key=lambda kv: kv[1])[0] if class_counts else "Inconclusive"
    dominant_votes = class_counts.get(dominant_class, 0)
    consensus_pct = round((dominant_votes / total_classified) * 100, 1) if total_classified else 0.0
    is_consistent = len(class_counts) == 1 and total_classified > 0

    avg_conf = round(sum(conf_vals) / len(conf_vals), 2) if conf_vals else 0.0
    avg_green = round(sum(green_vals) / len(green_vals), 1) if green_vals else 0.0
    avg_stress = round(sum(stress_vals) / len(stress_vals), 1) if stress_vals else 0.0
    valid_rate = round((len(valid_frames) / len(frame_rows)) * 100, 1) if frame_rows else 0.0

    class_distribution = [
        {"label": k, "count": v, "share_pct": round((v / total_classified) * 100, 1)}
        for k, v in sorted(class_counts.items(), key=lambda kv: kv[1], reverse=True)
    ]

    tamil = language.lower().startswith("ta")
    insights = (
        [
            f"மொத்த {len(frame_rows)} வீடியோ சட்டங்களில் {len(valid_frames)} ({valid_rate}%) தரச் சோதனையில் தேர்ச்சி பெற்றன.",
            f"முதன்மை கணிப்பு: {dominant_class} ({consensus_pct}% ஒருமித்த கருத்து, சராசரி நம்பிக்கை {avg_conf}%).",
            f"இலை நிறப் பகுப்பாய்வு: சராசரி பச்சை {avg_green}% · மஞ்சள்/பழுப்பு அழுத்தம் {avg_stress}%.",
        ]
        if tamil
        else [
            f"{len(valid_frames)} of {len(frame_rows)} captured video frames ({valid_rate}%) passed brightness & sharpness checks.",
            (
                f"Dominant screening finding: {dominant_class} with {consensus_pct}% cross-frame consensus (avg confidence {avg_conf}%)."
                if total_classified
                else "No high-confidence classification across frames; improve lighting and hold the leaf steady."
            ),
            f"Foliage color telemetry averaged {avg_green}% green area and {avg_stress}% yellow/brown stress pixels.",
            (
                "Cross-frame predictions varied—treat this report as inconclusive and capture closer leaf frames."
                if not is_consistent and total_classified
                else "All valid frames agreed on the same preliminary screening class."
                if is_consistent
                else "Re-run with brighter natural lighting for valid frame telemetry."
            ),
        ]
    )

    return {
        "report_id": f"VCR-{uuid.uuid4().hex[:8].upper()}",
        "generated_at": utc_now_naive().isoformat() + "Z",
        "plant": {"id": plant_id, "name": selected_plant_name, "plant_type": selected_plant_type} if plant_id else None,
        "kpis": {
            "frames_captured": len(frame_rows),
            "valid_frames": len(valid_frames),
            "rejected_frames": len(frame_rows) - len(valid_frames),
            "valid_rate_pct": valid_rate,
            "session_duration_sec": max(0, int(session_duration_sec)),
            "avg_confidence_pct": avg_conf,
            "avg_green_ratio_pct": avg_green,
            "avg_stressed_ratio_pct": avg_stress,
            "dominant_prediction": dominant_class,
            "consensus_pct": consensus_pct,
            "stability": "Consistent" if is_consistent else "Inconsistent / Review",
        },
        "class_distribution": class_distribution,
        "frames": frame_rows,
        "analyst_insights": insights,
        "disclaimer": "Live video-frame screening and HSV color telemetry are preliminary visual analytics, not a confirmed botanical or laboratory diagnosis.",
    }


@app.post("/analyze-image-compare")
async def analyze_image_compare(
    file: UploadFile = File(...),
    plant_id: int | None = Form(default=None),
    language: str = Form(default="en-IN"),
):
    """Compare online Keras and offline TFLite predictions on the same image."""
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail="Upload a JPG, PNG, or WEBP image.")
    content = await file.read(MAX_IMAGE_SIZE + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The image is empty.")
    if len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="Image must be smaller than 5 MB.")
    try:
        Image.open(io.BytesIO(content)).verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid image.") from exc
    quality = ensure_usable_image(content)

    # If the image looks like soil without green foliage, do not run the leaf disease CNN.
    if quality["green_ratio"] < 4.0 and quality.get("soil_ratio", 0) >= 18.0:
        return {
            "status": "Soil photo detected",
            "result_category": "Soil sample (Not a leaf)",
            "analysis_type": "soil_image_check",
            "predicted_disease": "Soil sample detected",
            "confidence": None,
            "urgency": "Info",
            "summary": "This looks like soil rather than a plant leaf. Upload a close-up leaf photo for disease detection, or use Seed Planner for soil mix ratios.",
            "possible_causes": ["No green leaf surface detected in the frame."],
            "actions": [
                "Upload a close-up photo of a plant leaf to check for leaf diseases.",
                "Use Seed Planner or Compost & Water for soil mix and moisture guidance.",
            ],
            "image_quality": quality,
            "disclaimer": "Leaf disease classifier only screens Potato and Tomato leaves.",
        }

    online = predict_from_image(content)
    offline = predict_from_tflite(content, language=language)
    if online is None or offline is None:
        raise HTTPException(status_code=503, detail="Both online Keras and offline TFLite models must be loaded to compare.")

    if plant_id is not None:
        with connect() as con:
            plant = con.execute("SELECT plant_type FROM plants WHERE id=?", (plant_id,)).fetchone()
        if not plant:
            raise HTTPException(status_code=404, detail="Selected plant was not found.")
        check_plant_compatibility(plant["plant_type"], online)
        check_plant_compatibility(plant["plant_type"], offline)

    agreement = (online.get("model_label") == offline.get("model_label")) and (online.get("reliability") != "low") and (offline.get("reliability") != "low")
    return {
        "image_quality": quality,
        "agreement": agreement,
        "summary": (
            f"Online and offline models agree on {online.get('predicted_disease')}."
            if agreement
            else "Online and offline models disagree or confidence is low; use human review."
        ),
        "online": {
            "predicted_disease": online.get("predicted_disease"),
            "confidence": online.get("confidence"),
            "prediction_margin": online.get("prediction_margin"),
            "reliability": online.get("reliability"),
        },
        "offline": {
            "predicted_disease": offline.get("predicted_disease"),
            "confidence": offline.get("confidence"),
            "prediction_margin": offline.get("prediction_margin"),
            "reliability": offline.get("reliability"),
        },
    }


@app.post("/analyze-image-offline")
async def analyze_image_offline(
    file: UploadFile = File(...),
    plant_id: int | None = Form(default=None),
    language: str = Form(default="en-IN"),
    current_user: dict | None = Depends(get_optional_user),
):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail="Upload a JPG, PNG, or WEBP image.")
    content = await file.read(MAX_IMAGE_SIZE + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The image is empty.")
    if len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="Image must be smaller than 5 MB.")
    try:
        Image.open(io.BytesIO(content)).verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid image.") from exc
    quality = ensure_usable_image(content)

    # If the image looks like soil without green foliage, do not run the leaf disease CNN.
    if quality["green_ratio"] < 4.0 and quality.get("soil_ratio", 0) >= 18.0:
        return {
            "status": "Soil photo detected",
            "result_category": "Soil sample (Not a leaf)",
            "analysis_type": "soil_image_check",
            "predicted_disease": "Soil sample detected",
            "confidence": None,
            "urgency": "Info",
            "summary": "This looks like soil rather than a plant leaf. Upload a close-up leaf photo for disease detection, or use Seed Planner for soil mix ratios.",
            "possible_causes": ["No green leaf surface detected in the frame."],
            "actions": [
                "Upload a close-up photo of a plant leaf to check for leaf diseases.",
                "Use Seed Planner or Compost & Water for soil mix and moisture guidance.",
            ],
            "image_quality": quality,
            "disclaimer": "Leaf disease classifier only screens Potato and Tomato leaves.",
        }
    selected_type = None
    if plant_id is not None:
        with connect() as con:
            plant = con.execute("SELECT plant_type FROM plants WHERE id=?", (plant_id,)).fetchone()
        if not plant:
            raise HTTPException(status_code=404, detail="Selected plant was not found.")
        selected_type = plant["plant_type"]
    result = predict_from_tflite(content, language=language)
    if result is None:
        raise HTTPException(status_code=503, detail="Offline TensorFlow Lite model is not available.")
    match, warning = (check_plant_compatibility(selected_type, result) if selected_type else (None, None))
    if plant_id is not None:
        with connect() as con:
            con.execute(
                "INSERT INTO care_history (plant_id, activity, details, created_at) VALUES (?, ?, ?, ?)",
                (plant_id, "Disease check (offline)", result["summary"], utc_now_naive().isoformat()),
            )
    scan_id = str(uuid.uuid4())
    try:
        suffix = ".jpg" if file.content_type == "image/jpeg" else ".png" if file.content_type == "image/png" else ".webp"
        image_path = save_image(content, suffix)
        save_scan(
            scan_id=scan_id,
            plant_id=plant_id,
            filename=file.filename,
            image_path=image_path,
            result=result,
            analysis_type="offline_tflite_classification",
            user_id=current_user["id"] if current_user else None,
        )
    except Exception as exc:
        print(f"Offline scan persistence warning: {exc}")
    return {
        "scan_id": scan_id,
        "filename": file.filename,
        "analysis_type": "offline_tflite_classification",
        "disclaimer": "Offline TensorFlow Lite prediction only. It is not a confirmed diagnosis and may differ from the online model.",
        "selected_plant_type": selected_type,
        "plant_type_match": match,
        "plant_type_warning": warning,
        "image_quality": quality,
        **result,
    }


@app.get("/analytics")
def get_analytics(current_user: dict | None = Depends(get_optional_user)):
    data = analytics(user_id=current_user["id"] if current_user else None)
    data.update({
        "model_status": f"Loaded ({len(class_names)} classes)" if model is not None else "Unavailable",
        "offline_model_status": "Available (TFLite)" if TFLITE_PATH.exists() else "Unavailable",
        "backend_health_status": "ok",
    })
    return data


@app.post("/nutrient-check")
def nutrient_check(payload: NutrientCheckRequest):
    symptom_map = {
        "yellowing between veins": "Could be consistent with a nutrient-related pattern, but light, watering, roots, and ageing can look similar.",
        "yellow lower leaves": "Could be related to normal ageing, watering stress, or nutrient availability; inspect the whole plant before acting.",
        "brown leaf edges": "May be associated with moisture stress, salts, heat, or nutrition; a photograph cannot distinguish these reliably.",
        "pale new growth": "May reflect light, root, or nutrient conditions; confirm the growing environment before applying amendments.",
    }
    matched = [symptom_map[item] for item in payload.symptoms if item in symptom_map]
    return {
        "possible_explanations": matched or ["No matching visual pattern selected."],
        "safe_next_steps": ["Check drainage and recent watering changes.", "Inspect new and older leaves separately.", "Use a soil or tissue test before applying a specific nutrient treatment."],
        "disclaimer": "This checker cannot measure soil pH, nitrogen, phosphorus, potassium, salinity, or any exact nutrient level from a photograph.",
    }


def _build_seed_plan(payload: SeedPlanRequest) -> dict:
    """Create a transparent seed-to-setup plan for common home-garden crops."""
    requested = f"{payload.seed_name} {payload.plant_type}".strip().lower()
    aliases = {
        "tomato": "tomato", "tomatoes": "tomato", "தக்காளி": "tomato",
        "chili": "chili", "chilli": "chili", "pepper": "chili", "மிளகாய்": "chili",
        "coriander": "coriander", "cilantro": "coriander", "கொத்தமல்லி": "coriander",
        "spinach": "spinach", "பசலை": "spinach",
        "brinjal": "brinjal", "eggplant": "brinjal", "aubergine": "brinjal", "கத்தரி": "brinjal",
        "okra": "okra", "ladies finger": "okra", "ladyfinger": "okra", "bhindi": "okra", "வெண்டை": "okra",
        "rose": "rose", "ரோஜா": "rose",
        "marigold": "marigold", "சாமந்தி": "marigold",
        "curry leaf": "curry_leaf", "curry": "curry_leaf", "கறிவேப்பிலை": "curry_leaf",
        "jasmine": "jasmine", "மல்லிகை": "jasmine",
    }
    crop = next((value for key, value in aliases.items() if key in requested), "generic")
    plans = {
        **CROP_LIBRARY,
        "tomato": {
            "label": "Tomato",
            "pot": "30–35 cm wide × 35 cm deep pot with drainage holes",
            "pot_diameter_cm": 35,
            "pot_depth_cm": 35,
            "soil_volume_liters": 18,
            "soil_mix_breakdown": {"cocopeat_pct": 40, "compost_pct": 30, "sand_pct": 30},
            "depth": "0.5–1 cm",
            "spacing": "35–45 cm between plants (1 mature plant per 35 cm pot)",
            "mix": "40% cocopeat + 30% vermicompost + 30% washed river sand/perlite (~18 L)",
            "water": "Moisten the top layer when it begins to dry; never leave the pot standing in water.",
            "frequency": "Usually 3–5 checks per week; adapt to heat, wind, and pot drainage.",
            "light": "6–8 hours of bright sun after hardening off",
            "germination": "5–10 days",
            "germination_days": 7,
            "fertilizer_guidance": "Feed only after true leaves appear (week 3+): mild compost tea or 1 handful vermicompost every 2 weeks.",
            "common_mistakes": ["Planting 3–4 tomato plants in one 35 cm pot", "Wetting foliage at night", "Using dense clay soil without sand"],
            "disease_prevention": ["Water at the soil base only", "Stake early to keep lower leaves off wet soil", "Prune crowded bottom suckers for airflow"],
            "first_30_days": [
                "Days 1–7: Keep seed surface lightly moist in bright indirect light until sprouts emerge.",
                "Days 8–14: Move gradually into morning sun; thin to the single strongest seedling.",
                "Days 15–21: Top up with 1 cm compost around the base; check stem strength.",
                "Days 22–30: Add a 60 cm support stake and inspect lower leaves weekly for spots.",
            ],
            "timeline": ["Sow 2–3 seeds 0.5–1 cm deep", "Thin to the strongest seedling", "Move outdoors gradually & add support stake", "Watch yellow blossoms turn into ripe tomatoes"],
            "needed": ["35 cm wide & 35 cm deep pot with drainage holes", "30% washed river sand for root aeration", "Bamboo or wooden support stake at 25 cm height", "6–8 hours of direct sunlight"],
            "not_needed": ["Heavy sticky clay garden soil (suffocates tomato roots)", "Standing water trays under the pot", "Strong chemical fertilizer during the first 14 days"],
        },
        "chili": {
            "label": "Chilli",
            "pot": "25–30 cm wide × 30 cm deep pot with drainage",
            "pot_diameter_cm": 28,
            "pot_depth_cm": 30,
            "soil_volume_liters": 12,
            "soil_mix_breakdown": {"cocopeat_pct": 40, "compost_pct": 30, "sand_pct": 30},
            "depth": "0.5 cm",
            "spacing": "30 cm between plants (1 plant per 28 cm pot)",
            "mix": "40% cocopeat + 30% compost + 30% washed river sand (~12 L)",
            "water": "Keep the seed mix lightly moist, not saturated; water around the base.",
            "frequency": "Check every 1–2 days in warm weather",
            "light": "5–7 hours of sunlight",
            "germination": "7–14 days",
            "germination_days": 10,
            "fertilizer_guidance": "Apply a small top-dressing of vermicompost at week 3–4 once 4–6 true leaves form.",
            "common_mistakes": ["Overwatering (causes leaf curl and flower drop)", "Burying tiny chilli seeds deeper than 1 cm"],
            "disease_prevention": ["Ensure brisk airflow around leaves", "Inspect leaf undersides weekly for aphids or mites"],
            "first_30_days": [
                "Days 1–10: Keep warm (24–30°C) and mist surface lightly until germination.",
                "Days 11–18: Expose to 4–5 hours of gentle morning sun.",
                "Days 19–25: Thin weaker seedlings so one strong stem dominates.",
                "Days 26–30: Add light compost around the root zone and check drainage.",
            ],
            "timeline": ["Sow shallowly at 0.5 cm", "Keep warm and bright", "Thin weak seedlings", "Transplant after strong true leaves appear"],
            "needed": ["28–30 cm pot with bottom drainage", "Well-draining sandy loam mix", "Warm sunny balcony spot"],
            "not_needed": ["Overwatering (causes leaf curl and flower drop)", "Deep burying of tiny seeds"],
        },
        "coriander": {
            "label": "Coriander",
            "pot": "20 cm wide × 18 cm deep tray or pot",
            "pot_diameter_cm": 20,
            "pot_depth_cm": 18,
            "soil_volume_liters": 6,
            "soil_mix_breakdown": {"cocopeat_pct": 50, "compost_pct": 30, "sand_pct": 20},
            "depth": "0.5–1 cm",
            "spacing": "5–8 cm between clusters",
            "mix": "50% cocopeat + 30% compost + 20% clean river sand (~6 L)",
            "water": "Mist or gently water so seeds are not displaced; keep evenly moist.",
            "frequency": "Small checks daily until germination",
            "light": "3–5 hours of gentle sun or bright light",
            "germination": "7–14 days",
            "germination_days": 10,
            "fertilizer_guidance": "Rich compost in the initial mix is usually enough; avoid heavy nitrogen.",
            "common_mistakes": ["Pouring fast water streams that wash away shallow seeds", "Placing in harsh afternoon heat"],
            "disease_prevention": ["Avoid overcrowding so dampness does not trap fungal spots", "Harvest outer stems cleanly"],
            "first_30_days": [
                "Days 1–10: Crush whole seeds gently into halves, sow 1 cm deep, and mist daily.",
                "Days 11–18: Keep in bright morning sun; avoid midday scorch.",
                "Days 19–25: Thin dense patches to 5 cm spacing.",
                "Days 26–30: Begin snipping outer mature leaves without pulling roots.",
            ],
            "timeline": ["Crush split seeds gently", "Sow in shallow rows", "Keep surface lightly moist", "Harvest outer stems first"],
            "needed": ["Wide shallow 20 cm pot or tray", "20% fine river sand for fast drainage", "Gentle morning sunlight"],
            "not_needed": ["Deep narrow pots", "Harsh afternoon heat"],
        },
        "spinach": {
            "label": "Spinach",
            "pot": "25 cm wide × 22 cm deep container",
            "pot_diameter_cm": 25,
            "pot_depth_cm": 22,
            "soil_volume_liters": 9,
            "soil_mix_breakdown": {"cocopeat_pct": 45, "compost_pct": 35, "sand_pct": 20},
            "depth": "1–1.5 cm",
            "spacing": "10–12 cm between plants",
            "mix": "45% cocopeat + 35% compost + 20% clean river sand (~9 L)",
            "water": "Keep the root zone consistently moist with good drainage.",
            "frequency": "Check daily in hot weather",
            "light": "3–6 hours of sun; protect from harsh afternoon heat",
            "germination": "5–12 days",
            "germination_days": 8,
            "fertilizer_guidance": "Top-dress lightly with compost at week 3 to support leafy growth.",
            "common_mistakes": ["Waterlogging the tray", "Crowding seedlings without thinning"],
            "disease_prevention": ["Keep air moving between leaves", "Remove yellowing lower leaves early"],
            "first_30_days": [
                "Days 1–8: Sow 1 cm deep, keep evenly moist.",
                "Days 9–16: Thin crowded sprouts to 10 cm apart.",
                "Days 17–24: Mulch lightly with compost and water at soil level.",
                "Days 25–30: Harvest outer leaves while keeping the center crown intact.",
            ],
            "timeline": ["Sow with small spacing", "Thin crowded seedlings", "Feed lightly with compost", "Harvest outer leaves"],
            "needed": ["25 cm wide pot with good drainage", "Compost-rich loose mix", "Partial shade in peak summer"],
            "not_needed": ["Waterlogged soil", "Crowded un-thinned seedlings"],
        },
        "rose": {
            "label": "Rose",
            "pot": "35–40 cm wide × 40 cm deep pot",
            "pot_diameter_cm": 38,
            "pot_depth_cm": 40,
            "soil_volume_liters": 22,
            "soil_mix_breakdown": {"cocopeat_pct": 40, "compost_pct": 30, "sand_pct": 30},
            "depth": "Follow the seed packet; do not bury deeply",
            "spacing": "1 plant per 38 cm pot",
            "mix": "40% cocopeat + 30% compost + 30% river sand/perlite (~22 L)",
            "water": "Keep evenly moist while establishing; allow drainage between waterings.",
            "frequency": "Check every 1–2 days",
            "light": "5–7 hours of sunlight",
            "germination": "Variable; seed treatment may be required",
            "germination_days": 14,
            "fertilizer_guidance": "Wait until new shoots establish (week 4+), then feed monthly with balanced organic compost.",
            "common_mistakes": ["Wet foliage at night causing black spot", "Shallow pots restricting deep roots"],
            "disease_prevention": ["Water at the base in the morning", "Prune dead twigs with clean shears"],
            "first_30_days": [
                "Days 1–14: Maintain steady warmth and drainage in a starter tray.",
                "Days 15–22: Gradually increase morning sunlight.",
                "Days 23–30: Monitor new leaves for clean growth before transplanting.",
            ],
            "timeline": ["Use viable seed or healthy sapling", "Start in a small tray", "Harden gradually", "Transplant to 38 cm pot"],
            "needed": ["Deep 38–40 cm pot for taproot space", "30% coarse sand for aeration", "5+ hours of direct sun"],
            "not_needed": ["Wet foliage at night (encourages black spot)", "Soggy clay soil"],
        },
        "marigold": {
            "label": "Marigold",
            "pot": "22 cm wide × 22 cm deep pot with drainage",
            "pot_diameter_cm": 22,
            "pot_depth_cm": 22,
            "soil_volume_liters": 7,
            "soil_mix_breakdown": {"cocopeat_pct": 40, "compost_pct": 30, "sand_pct": 30},
            "depth": "0.5 cm",
            "spacing": "15–20 cm between plants",
            "mix": "40% cocopeat + 30% compost + 30% clean river sand (~7 L)",
            "water": "Lightly moisten the surface until seedlings emerge, then water at the base.",
            "frequency": "Check every 1–2 days",
            "light": "5–7 hours of sun",
            "germination": "5–10 days",
            "germination_days": 7,
            "fertilizer_guidance": "Minimal feeding needed; too much nitrogen produces leaves instead of flowers.",
            "common_mistakes": ["Growing in deep shade", "Over-fertilizing with nitrogen"],
            "disease_prevention": ["Keep foliage dry when watering", "Deadhead spent blooms promptly"],
            "first_30_days": [
                "Days 1–7: Sow 0.5 cm deep; mist gently.",
                "Days 8–15: Move to bright sun as cotyledons open.",
                "Days 16–24: Thin to 15 cm spacing.",
                "Days 25–30: Pinch the top tip lightly if leggy to encourage branching.",
            ],
            "timeline": ["Sow shallowly at 0.5 cm", "Thin seedlings", "Pinch growing tip for bushier blooms", "Deadhead spent flowers"],
            "needed": ["22 cm drained pot", "30% river sand for light mix", "Bright sun"],
            "not_needed": ["Excess nitrogen fertilizer (reduces flowers)", "Shade"],
        },
        "generic": {
            "label": (payload.plant_type or payload.seed_name).strip().title() or "Your seed",
            "pot": "25 cm wide × 25 cm deep pot with drainage (start in a small tray first)",
            "pot_diameter_cm": 25,
            "pot_depth_cm": 25,
            "soil_volume_liters": 10,
            "soil_mix_breakdown": {"cocopeat_pct": 40, "compost_pct": 30, "sand_pct": 30},
            "depth": "0.5–1 cm (or follow the seed packet)",
            "spacing": "15–25 cm between plants",
            "mix": "40% cocopeat + 30% mature compost + 30% washed river sand (~10 L)",
            "water": "Keep evenly moist, never waterlogged; observe the surface and pot weight.",
            "frequency": "Check daily, then adapt to heat, wind, and drainage",
            "light": "Bright light; increase direct sun gradually after germination",
            "germination": "Varies by species (typically 5–14 days)",
            "germination_days": 10,
            "fertilizer_guidance": "Rely on compost in the mix for the first 3 weeks; feed lightly only after true leaves appear.",
            "common_mistakes": ["Compact clay soil", "Standing water at the root base", "Heavy fertilizer before germination"],
            "disease_prevention": ["Ensure bottom drainage holes are unobstructed", "Water at soil level and keep leaves dry"],
            "first_30_days": [
                "Days 1–10: Keep seed surface lightly moist and check daily.",
                "Days 11–20: Thin crowded sprouts and increase morning light.",
                "Days 21–30: Monitor stem sturdiness and inspect leaves weekly.",
            ],
            "timeline": ["Confirm seed identity & packet depth", "Prepare 40/30/30 cocopeat-compost-sand mix", "Water gently and keep bright", "Thin and transplant after true leaves appear"],
            "needed": ["Drainage holes at the pot base", "Loose sandy-cocopeat mix", "Consistent morning light"],
            "not_needed": ["Compact clay soil", "Standing water at the root base", "Heavy fertilizer before germination"],
        },
    }
    plan = plans[crop].copy()
    seed_dt = payload.seed_date or date.today()
    germ_dt = seed_dt + timedelta(days=plan.pop("germination_days", 7))
    tamil = payload.language.lower().startswith("ta")
    if tamil:
        plan["headline"] = f"{plan['label']} விதை வளர்ப்பு திட்டம்"
        plan["labels"] = {"pot": "பானை அளவு (cm)", "mix": "மண் & மணல் கலவை", "water": "தண்ணீர்", "light": "சூரிய ஒளி", "depth": "விதை ஆழம்", "timeline": "வளர்ச்சிப் படிகள்"}
        plan["growth_stages"] = [
            {"stage": 1, "title": "விதை நடவு (Seed)", "detail": f"{plan['depth']} ஆழத்தில் {plan['pot_diameter_cm']} cm பானையில் நடவும்."},
            {"stage": 2, "title": "முளைப்பு (Sprout)", "detail": f"{plan['germination']} நாட்களில் இளம் தளிர் வெளிவரும்."},
            {"stage": 3, "title": "இலை வளர்ச்சி (Sapling)", "detail": "வலுவான தண்டு மற்றும் பசுமை இலைகள் வளரும்."},
            {"stage": 4, "title": "பூக்கும் நிலை (Flowering)", "detail": "போதுமான சூரிய ஒளியில் மஞ்சள் பூக்கள் மலரும்."},
            {"stage": 5, "title": "காய் / அறுவடை (Fruiting)", "detail": "ஆரோக்கியமான பழங்கள் மற்றும் அறுவடை தயாராகும்."},
        ]
    else:
        plan["headline"] = f"{plan['label']} seed-to-harvest blueprint"
        plan["labels"] = {"pot": "Pot size (cm)", "mix": "Soil & sand mix", "water": "Water guidance", "light": "Sunlight", "depth": "Sowing depth", "timeline": "Growth steps"}
        plan["growth_stages"] = [
            {"stage": 1, "title": "Seed in Soil", "detail": f"Sow {plan['depth']} deep in a {plan['pot_diameter_cm']} cm × {plan['pot_depth_cm']} cm pot."},
            {"stage": 2, "title": "Tiny Sprout", "detail": f"First cotyledons emerge in {plan['germination']}."},
            {"stage": 3, "title": "Leafy Sapling", "detail": "True leaves expand; add a support stake if tall."},
            {"stage": 4, "title": "Flowering", "detail": "Bright sunlight triggers healthy blossoms."},
            {"stage": 5, "title": "Fruiting & Harvest", "detail": f"Healthy {plan['label'].lower()} fruit develops on strong branches."},
        ]
    plan.update({
        "crop_key": crop,
        "requested_seed": payload.seed_name.strip(),
        "plant_type": (payload.plant_type or plan["label"]).strip(),
        "container": payload.container,
        "location_type": payload.location_type,
        "climate": payload.climate,
        "soil_type": payload.soil_type,
        "sunlight": payload.sunlight,
        "seed_date": seed_dt.isoformat(),
        "expected_germination_date": germ_dt.isoformat(),
        "growth_stage": "Seed / Germination",
        "confidence": "Planning guidance",
        "recommended_kits": list_marketplace_items(crop=crop)[:3],
        "visual_blueprint": {
            "pot_width": 260 if crop in {"tomato", "rose"} else 200,
            "pot_diameter_cm": plan["pot_diameter_cm"],
            "soil_layers": ["drainage pebbles", "40% cocopeat + 30% compost + 30% sand", "seed sowing zone"],
            "seed_depth": plan["depth"],
            "water_indicator": plan["frequency"],
            "sunlight_indicator": plan["light"],
            "plant_stage": "seedling",
        },
        "assumption": "This is a starting plan based on the named crop and your stated setup. Soil texture, temperature, season, seed age, and local conditions can change the result.",
        "disclaimer": "AI-assisted growing guidance, not an exact watering or guaranteed germination prescription. Check the seed packet and adapt to the plant's actual condition.",
    })
    return plan


@app.post("/seed-plan")
def seed_plan(payload: SeedPlanRequest):
    return _build_seed_plan(payload)


@app.get("/seed-plans")
def get_saved_seed_plans(current_user: dict | None = Depends(get_optional_user)):
    return list_seed_plans(user_id=current_user["id"] if current_user else None)


@app.get("/plants/{plant_id}/seed-plans")
def get_plant_seed_plans(plant_id: int, current_user: dict | None = Depends(get_optional_user)):
    with connect() as con:
        plant = con.execute("SELECT id, user_id FROM plants WHERE id=?", (plant_id,)).fetchone()
    if not plant or (current_user and plant["user_id"] not in (current_user["id"], None)) or (not current_user and plant["user_id"] is not None):
        raise HTTPException(status_code=404, detail="Plant not found")
    return list_seed_plans(user_id=current_user["id"] if current_user else None, plant_id=plant_id)


@app.delete("/seed-plans/{plan_id}")
def remove_seed_plan(plan_id: str, current_user: dict | None = Depends(get_optional_user)):
    deleted = delete_seed_plan(plan_id, user_id=current_user["id"] if current_user else None)
    if not deleted:
        raise HTTPException(status_code=404, detail="Seed plan not found")
    return {"message": "Seed plan deleted"}


@app.post("/seed-plans")
def create_saved_seed_plan(payload: SaveSeedPlanRequest, current_user: dict | None = Depends(get_optional_user)):
    plan = _build_seed_plan(payload)
    user_id = current_user["id"] if current_user else None
    plant_id = payload.plant_id
    now = utc_now_naive().isoformat()
    if plant_id is not None:
        with connect() as con:
            existing = con.execute("SELECT id, user_id FROM plants WHERE id=?", (plant_id,)).fetchone()
        if not existing or (current_user and existing["user_id"] not in (current_user["id"], None)) or (not current_user and existing["user_id"] is not None):
            raise HTTPException(status_code=404, detail="Selected plant was not found.")
    elif payload.create_plant_profile:
        with connect() as con:
            cur = con.execute(
                """
                INSERT INTO plants (user_id, name, plant_type, planted_on, location, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    f"{payload.seed_name.strip().title()} ({payload.container} · {plan['seed_date'][5:]})",
                    payload.seed_name.strip().title(),
                    plan["seed_date"],
                    f"{payload.location_type} · {payload.sunlight}",
                    f"Pot: {plan['pot_diameter_cm']}x{plan['pot_depth_cm']} cm. Mix: {plan['mix']}. Expected germination: {plan['expected_germination_date']}.",
                    now,
                ),
            )
            plant_id = cur.lastrowid
            con.execute(
                "INSERT INTO care_history (plant_id, activity, details, created_at) VALUES (?, ?, ?, ?)",
                (plant_id, "Seed plan started", f"Sowed {payload.seed_name.strip()} in {plan['container']}.", now),
            )
    created_tasks = []
    if payload.create_tasks:
        seed_dt = date.fromisoformat(plan["seed_date"])
        tamil = payload.language.lower().startswith("ta")
        milestones = (
            [
                (2, "Watering", f"{plan['label']}: தண்ணீர் சரிபார்ப்பு (Water check)"),
                (7, "General care", f"{plan['label']}: முளைப்பு சரிபார்ப்பு (Germination check)"),
                (12, "Pruning", f"{plan['label']}: இளம் நாற்றுகளைப் பிரித்தல் (Seedling thinning)"),
                (18, "General care", f"{plan['label']}: பெரிய பானைக்கு மாற்றுதல் (Transplanting)"),
                (21, "Fertilizing", f"{plan['label']}: உர சரிபார்ப்பு (Fertilizer check)"),
                (28, "Pruning", f"{plan['label']}: கவாத்து (Pruning)"),
                (30, "General care", f"{plan['label']}: நோய் ஆய்வு (Disease inspection)"),
                (65, "General care", f"{plan['label']}: அறுவடை சரிபார்ப்பு (Harvest)"),
            ]
            if tamil
            else [
                (2, "Watering", f"{plan['label']}: Water check"),
                (7, "General care", f"{plan['label']}: Germination check"),
                (12, "Pruning", f"{plan['label']}: Seedling thinning"),
                (18, "General care", f"{plan['label']}: Transplanting"),
                (21, "Fertilizing", f"{plan['label']}: Fertilizer check"),
                (28, "Pruning", f"{plan['label']}: Pruning"),
                (30, "General care", f"{plan['label']}: Disease inspection"),
                (65, "General care", f"{plan['label']}: Harvest"),
            ]
        )
        tasks = [
            {
                "plant_id": plant_id,
                "user_id": user_id,
                "title": title[:115],
                "category": category,
                "due_on": (seed_dt + timedelta(days=offset)).isoformat(),
                "recurrence": "none",
            }
            for offset, category, title in milestones
        ]
        created_tasks = create_bulk_tasks(tasks)
    saved = save_seed_plan(payload=payload.model_dump(mode="json"), plan=plan, user_id=user_id, plant_id=plant_id)
    saved["created_tasks"] = created_tasks
    return saved


@app.get("/marketplace/items")
def get_marketplace_items(category: str | None = None, crop: str | None = None):
    return list_marketplace_items(category=category, crop=crop)


@app.post("/marketplace/orders")
def place_marketplace_order(payload: MarketplaceOrderCreate):
    order = create_marketplace_order(payload.model_dump())
    if not order:
        raise HTTPException(status_code=404, detail="Marketplace item not found.")
    return order


@app.get("/marketplace/orders")
def get_marketplace_orders():
    return list_marketplace_orders()


@app.get("/marketplace/collaborators")
def get_collaborators():
    return list_collaborators()


@app.post("/marketplace/collaborate")
def register_collaborator(payload: CollaboratorCreate):
    return create_collaborator(payload.model_dump())


@app.get("/plants/{plant_id}/scans")
def get_scans(plant_id: int, current_user: dict | None = Depends(get_optional_user)):
    require_owned_plant(plant_id, current_user)
    return list_scans(plant_id=plant_id, user_id=current_user["id"] if current_user else None)


@app.get("/care-tasks")
def get_care_tasks(plant_id: int | None = None, current_user: dict | None = Depends(get_optional_user)):
    return list_tasks(plant_id, user_id=current_user["id"] if current_user else None)


@app.post("/care-tasks")
def add_care_task(payload: CareTaskCreate, current_user: dict | None = Depends(get_optional_user)):
    if payload.plant_id is not None:
        require_owned_plant(payload.plant_id, current_user)
    data = payload.model_dump()
    if current_user:
        data["user_id"] = current_user["id"]
    return create_task(data)


@app.post("/care-recommendations")
def care_recommendations(payload: CareRecommendationRequest, current_user: dict | None = Depends(get_optional_user)):
    profile = None
    if payload.plant_id is not None:
        with connect() as con:
            row = con.execute("SELECT id, user_id, name, plant_type, current_stage, location FROM plants WHERE id=?", (payload.plant_id,)).fetchone()
        if not row or (current_user and row["user_id"] not in (current_user["id"], None)) or (not current_user and row["user_id"] is not None):
            raise HTTPException(status_code=404, detail="Plant not found")
        profile = dict(row); profile.pop("user_id", None)
    recommendations = []
    moisture = payload.soil_moisture.lower()
    weather = payload.weather.lower()
    if moisture in {"dry", "low"}:
        recommendations.append({"title": "Check soil and water at the base", "category": "Watering", "reason": "Your soil input is dry/low; confirm with a finger test before watering."})
    elif moisture in {"wet", "high"}:
        recommendations.append({"title": "Pause watering and check drainage", "category": "Drainage", "reason": "Your soil input is wet/high; extra water can reduce root oxygen."})
    else:
        recommendations.append({"title": "Check soil moisture before watering", "category": "Watering", "reason": "Soil moisture was not measured, so the safe action is to inspect first."})
    if payload.light_hours is not None and payload.light_hours < 4:
        recommendations.append({"title": "Move plant toward brighter indirect light", "category": "Light", "reason": f"Reported light is {payload.light_hours:g} hours; confirm the plant's species needs before moving it."})
    if any(word in weather for word in ("rain", "humid", "wet")):
        recommendations.append({"title": "Keep leaves dry and inspect for fungal symptoms", "category": "Prevention", "reason": "Rain/humidity was reported; avoid wet foliage and monitor closely."})
    created = []
    if payload.create_reminders and payload.plant_id is not None:
        for item in recommendations:
            created.append(create_task({
                "plant_id": payload.plant_id,
                "user_id": current_user["id"] if current_user else None,
                "title": item["title"],
                "category": item["category"],
                "due_on": date.today().isoformat(),
                "recurrence": "none",
                "reason": item["reason"],
                "source": "smart-care",
                "notification_opt_in": payload.notification_opt_in,
            }))
    return {"plant": profile, "recommendations": recommendations, "created_reminders": created, "method": "transparent rule-based guidance", "inputs": payload.model_dump(), "disclaimer": "Suggestions use the inputs provided and do not replace observing the plant."}


@app.get("/plant-identification/status")
def plant_identification_status():
    return {
        "available": False,
        "service": "general plant species recognition",
        "message": "No independently verified general plant-ID service is connected; the service is not connected for production recognition. Seed-photo suggestions, when available, remain uncertain and require user confirmation.",
        "species_specific_advice": "blocked until confirmation or manual plant type entry",
    }


@app.post("/plant-identification/confirm")
def confirm_plant_identification(payload: PlantIdentificationConfirmation, current_user: dict | None = Depends(get_optional_user)):
    final_type = payload.corrected_type.strip() or (payload.suggested_type.strip() if payload.confirmed else "")
    if not payload.confirmed and not payload.corrected_type.strip():
        final_type = ""
    if payload.plant_id is not None:
        with connect() as con:
            plant = con.execute("SELECT id, user_id FROM plants WHERE id=?", (payload.plant_id,)).fetchone()
        if not plant or (current_user and plant["user_id"] not in (current_user["id"], None)) or (not current_user and plant["user_id"] is not None):
            raise HTTPException(status_code=404, detail="Plant not found")
        if final_type:
            with connect() as con:
                con.execute("UPDATE plants SET plant_type=? WHERE id=?", (final_type, payload.plant_id))
    identification_id = uuid.uuid4().hex
    with connect() as con:
        con.execute(
            "INSERT INTO plant_identifications (id, user_id, plant_id, suggested_name, suggested_type, confidence_level, source, confirmed, corrected_type, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (identification_id, current_user["id"] if current_user else None, payload.plant_id, payload.suggested_name.strip(), payload.suggested_type.strip(), payload.confidence_level.strip(), payload.source.strip(), 1 if final_type else 0, final_type, utc_now_naive().isoformat()),
        )
    return {
        "identification_id": identification_id,
        "confirmed": bool(final_type),
        "final_plant_type": final_type or None,
        "care_advice_allowed": bool(final_type),
        "manual_correction_used": bool(payload.corrected_type.strip()),
        "message": "Species-specific care may now use the confirmed/manual plant type." if final_type else "No species-specific care was applied. Enter or confirm a plant type first.",
    }


@app.get("/treatment-library/{label}")
def treatment_library_entry(label: str, language: str = "en-IN"):
    guidance = disease_guidance(label, language)
    return {
        "label": label,
        "guidance": guidance,
        "evidence_status": "internal guidance — expert/source review pending",
        "source": None,
        "updated_at": None,
        "disclaimer": "This is screening guidance, not a confirmed diagnosis or a substitute for locally verified treatment advice.",
    }


@app.post("/scan-feedback")
def submit_scan_feedback(payload: ScanFeedbackRequest, current_user: dict | None = Depends(get_optional_user)):
    if not current_user:
        raise HTTPException(status_code=401, detail="Sign in before submitting scan feedback.")
    with connect() as con:
        scan = con.execute("SELECT id, user_id FROM scan_records WHERE id=?", (payload.scan_id,)).fetchone()
    if not scan or scan["user_id"] != current_user["id"]:
        raise HTTPException(status_code=404, detail="Scan not found")
    feedback_id = uuid.uuid4().hex
    with connect() as con:
        con.execute(
            "INSERT INTO scan_feedback (id, scan_id, user_id, feedback, suggested_label, share_opt_in, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (feedback_id, payload.scan_id, current_user["id"], payload.feedback.strip(), payload.suggested_label.strip(), 1 if payload.share_opt_in else 0, utc_now_naive().isoformat()),
        )
    return {
        "id": feedback_id,
        "saved": True,
        "share_opt_in": payload.share_opt_in,
        "training_use": "not connected" if not payload.share_opt_in else "not enabled; review is required before any training use",
        "message": "Feedback saved to your account. It will not be shared for model improvement without explicit opt-in and a review process.",
    }


@app.get("/monitoring/summary")
def monitoring_summary():
    return {
        "status": "ok",
        "checks": {"api": "ok", "database": "configured", "model": "loaded" if model is not None else "unavailable"},
        "telemetry": "not configured",
        "message": "No user content or external telemetry is transmitted by this endpoint.",
    }


@app.get("/account/export")
def export_account(current_user: dict | None = Depends(get_optional_user)):
    if not current_user:
        raise HTTPException(status_code=401, detail="Sign in to export your account data.")
    user_id = current_user["id"]
    with connect() as con:
        plants = [dict(r) for r in con.execute("SELECT * FROM plants WHERE user_id=? ORDER BY id", (user_id,)).fetchall()]
        plant_ids = [p["id"] for p in plants]
        tasks = [dict(r) for r in con.execute("SELECT * FROM care_tasks WHERE user_id=? ORDER BY id", (user_id,)).fetchall()]
        scans = [dict(r) for r in con.execute("SELECT * FROM scan_records WHERE user_id=? ORDER BY created_at", (user_id,)).fetchall()]
        diary = []
        if plant_ids:
            marks = ",".join("?" for _ in plant_ids)
            diary = [dict(r) for r in con.execute(f"SELECT * FROM growth_diary WHERE plant_id IN ({marks}) ORDER BY created_at", plant_ids).fetchall()]
    for scan in scans:
        if "result_json" in scan:
            try: scan["result"] = json.loads(scan.pop("result_json"))
            except json.JSONDecodeError: scan["result"] = {}
    return {"export_version": 1, "exported_at": utc_now_naive().isoformat(), "user": {"id": user_id, "username": current_user.get("username"), "email": current_user.get("email")}, "plants": plants, "care_tasks": tasks, "scans": scans, "growth_diary": diary}


@app.post("/care-tasks/bulk")
def add_bulk_care_tasks(payload: BulkCareTasksCreate, current_user: dict | None = Depends(get_optional_user)):
    if payload.plant_id is not None:
        require_owned_plant(payload.plant_id, current_user)
    user_id = current_user["id"] if current_user else None
    items = [{**item.model_dump(), "plant_id": payload.plant_id, "user_id": user_id} for item in payload.tasks]
    return {"created": create_bulk_tasks(items)}


@app.patch("/care-tasks/{task_id}")
def update_care_task(task_id: int, completed: bool = True, skipped: bool = False, current_user: dict | None = Depends(get_optional_user)):
    require_owned_task(task_id, current_user)
    item = complete_task(task_id, completed=completed, skipped=skipped)
    if item is None:
        raise HTTPException(status_code=404, detail="Care task not found")
    return item


@app.post("/care-tasks/{task_id}/snooze")
def snooze_care_task(task_id: int, payload: TaskSnoozeRequest, current_user: dict | None = Depends(get_optional_user)):
    require_owned_task(task_id, current_user)
    item = snooze_task(task_id, payload.days)
    if item is None:
        raise HTTPException(status_code=404, detail="Care task not found")
    return item


@app.post("/care-tasks/{task_id}/notification")
def set_care_task_notification(task_id: int, payload: TaskNotificationRequest, current_user: dict | None = Depends(get_optional_user)):
    require_owned_task(task_id, current_user)
    item = set_task_notification(task_id, payload.enabled)
    if item is None:
        raise HTTPException(status_code=404, detail="Care task not found")
    return item


@app.put("/care-tasks/{task_id}")
def modify_care_task(task_id: int, payload: CareTaskUpdate, current_user: dict | None = Depends(get_optional_user)):
    require_owned_task(task_id, current_user)
    updates = payload.model_dump(exclude_none=True)
    if "due_on" in updates:
        updates["due_on"] = updates["due_on"].isoformat()
    item = edit_task(task_id, updates)
    if item is None:
        raise HTTPException(status_code=404, detail="Care task not found")
    return item


@app.delete("/care-tasks/{task_id}")
def remove_care_task(task_id: int, current_user: dict | None = Depends(get_optional_user)):
    require_owned_task(task_id, current_user)
    delete_task(task_id)
    return {"message": "Care task deleted"}


@app.get("/plants/{plant_id}/recovery")
def get_recovery(plant_id: int, current_user: dict | None = Depends(get_optional_user)):
    with connect() as con:
        plant = con.execute("SELECT id, user_id FROM plants WHERE id=?", (plant_id,)).fetchone()
        if not plant or (current_user and plant["user_id"] not in (current_user["id"], None)) or (not current_user and plant["user_id"] is not None):
            raise HTTPException(status_code=404, detail="Plant not found")
    return recovery_records(plant_id)


@app.post("/plants/{plant_id}/recovery")
async def add_recovery_photo(
    plant_id: int,
    file: UploadFile = File(...),
    note: str = Form(default=""),
    scan_id: str | None = Form(default=None),
    current_user: dict | None = Depends(get_optional_user),
):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail="Upload a JPG, PNG, or WEBP image.")
    content = await file.read(MAX_IMAGE_SIZE + 1)
    if len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="Image must be smaller than 5 MB.")
    require_owned_plant(plant_id, current_user)
    suffix = ".jpg" if file.content_type == "image/jpeg" else ".png" if file.content_type == "image/png" else ".webp"
    try:
        image_path = save_image(content, suffix)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    previous = recovery_records(plant_id)
    previous_path = previous[0].get("image_path") if previous else None
    previous_metrics = previous[0].get("metrics") if previous else None
    return create_recovery_record(plant_id, image_path, note, scan_id, previous_path, previous_metrics)


@app.get("/plants/{plant_id}/growth-diary")
def get_growth_diary(plant_id: int, current_user: dict | None = Depends(get_optional_user)):
    with connect() as con:
        plant = con.execute("SELECT id, user_id FROM plants WHERE id=?", (plant_id,)).fetchone()
        if not plant or (current_user and plant["user_id"] not in (current_user["id"], None)) or (not current_user and plant["user_id"] is not None):
            raise HTTPException(status_code=404, detail="Plant not found")
    return growth_diary_records(plant_id)


@app.post("/plants/{plant_id}/growth-diary")
async def add_growth_diary_entry(plant_id: int, file: UploadFile = File(...), note: str = Form(default=""), care_actions: str = Form(default=""), current_user: dict | None = Depends(get_optional_user)):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail="Upload a JPG, PNG, or WEBP image.")
    content = await file.read(MAX_IMAGE_SIZE + 1)
    if len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="Image must be smaller than 5 MB.")
    require_owned_plant(plant_id, current_user)
    suffix = ".jpg" if file.content_type == "image/jpeg" else ".png" if file.content_type == "image/png" else ".webp"
    try:
        image_path = save_image(content, suffix)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return create_growth_diary(plant_id, image_path, note, care_actions)


@app.get("/plants/{plant_id}/dossier")
def download_plant_dossier(plant_id: int, current_user: dict | None = Depends(get_optional_user)):
    require_owned_plant(plant_id, current_user)
    with feature_connect() as con:
        plant_row = con.execute("SELECT * FROM plants WHERE id=?", (plant_id,)).fetchone()
    if not plant_row:
        raise HTTPException(status_code=404, detail="Plant not found")
    scans = list_scans(plant_id=plant_id)
    recovery = recovery_records(plant_id)
    tasks = list_tasks(plant_id=plant_id)
    report_dir = UPLOAD_DIR / "reports"
    report_dir.mkdir(exist_ok=True)
    output_path = report_dir / f"plant-{plant_id}-dossier.pdf"
    try:
        make_plant_dossier_pdf(dict(plant_row), scans, recovery, tasks, output_path)
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="PDF reporting dependency is not installed") from exc
    return FileResponse(output_path, media_type="application/pdf", filename=output_path.name)


@app.get("/plants/{plant_id}/report/{scan_id}")
def download_scan_report(plant_id: int, scan_id: str, current_user: dict | None = Depends(get_optional_user)):
    require_owned_plant(plant_id, current_user)
    with feature_connect() as con:
        plant_row = con.execute("SELECT * FROM plants WHERE id=?", (plant_id,)).fetchone()
        scan_row = con.execute("SELECT * FROM scan_records WHERE id=? AND plant_id=?", (scan_id, plant_id)).fetchone()
    if not plant_row or not scan_row:
        raise HTTPException(status_code=404, detail="Plant scan not found")
    scan = dict(scan_row)
    scan["result"] = json.loads(scan.pop("result_json"))
    recovery = recovery_records(plant_id)
    report_dir = UPLOAD_DIR / "reports"
    report_dir.mkdir(exist_ok=True)
    output_path = report_dir / f"plant-{plant_id}-scan-{scan_id}.pdf"
    try:
        make_pdf_report(dict(plant_row), scan, output_path, recovery=recovery)
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="PDF reporting dependency is not installed") from exc
    return FileResponse(output_path, media_type="application/pdf", filename=output_path.name)


# ==========================================
# SYMPTOM-BASED DEMO ADVICE
# ==========================================

def build_demo_advice(symptoms: list[str]):

    mapping = {

        "yellow leaves": (
            "Yellowing can be related to watering stress, nutrient issues, ageing leaves, or root problems.",
            [
                "Check soil moisture 2–3 cm below the surface.",
                "Ensure the pot has drainage holes.",
                "Monitor new growth."
            ]
        ),

        "brown spots": (
            "Brown spots may be related to fungal or bacterial problems, sun scorch, or physical damage.",
            [
                "Avoid wetting leaves while watering.",
                "Improve airflow.",
                "Monitor whether spots spread."
            ]
        ),

        "white powder": (
            "White powder may be consistent with powdery mildew.",
            [
                "Keep foliage dry.",
                "Improve airflow.",
                "Remove badly affected leaves with clean tools."
            ]
        ),

        "wilting": (
            "Wilting may result from dry soil, waterlogged roots, heat stress, or root damage.",
            [
                "Check soil moisture before watering.",
                "Check drainage.",
                "Avoid harsh afternoon sunlight."
            ]
        ),

        "holes in leaves": (
            "Holes may be caused by chewing insects or physical damage.",
            [
                "Inspect leaf undersides for insects.",
                "Check nearby plants.",
                "Remove visible pests safely."
            ]
        ),

        "black leaves": (
            "Blackening can be associated with cold injury, overwatering, rot, or disease.",
            [
                "Check soil drainage.",
                "Remove dead tissue using clean tools.",
                "Monitor the plant."
            ]
        )
    }

    matched = [
        s for s in symptoms
        if s in mapping
    ]

    if not matched:

        return {

            "status": "Needs more information",

            "summary": "No matching symptoms were selected.",

            "possible_causes": [
                "Insufficient information"
            ],

            "actions": [
                "Select the visible symptoms.",
                "Take a clear close-up photo.",
                "Check soil moisture."
            ],

            "urgency": "Low"
        }

    causes = [
        mapping[s][0]
        for s in matched
    ]

    actions = list(dict.fromkeys(

        action

        for symptom in matched

        for action in mapping[symptom][1]

    ))

    return {

        "status": "Preliminary guidance",

        "summary": (
            "The selected symptoms may have more than one possible cause."
        ),

        "possible_causes": causes,

        "actions": actions,

        "urgency": "Monitor closely"
    }


class VerticalPlanRequest(BaseModel):
    wall_width_cm: int = Field(default=120, ge=40, le=600)
    wall_height_cm: int = Field(default=160, ge=60, le=400)
    structure_type: str = Field(default="tiered_a_frame", max_length=40)
    sunlight: str = Field(default="6+ hours", max_length=40)
    language: str = Field(default="en-IN", max_length=10)


@app.post("/vertical-plan")
def generate_vertical_plan(payload: VerticalPlanRequest):
    cols = max(1, min(8, payload.wall_width_cm // 30))
    rows = max(2, min(5, payload.wall_height_cm // 38))
    total_slots = cols * rows
    floor_equivalent = max(1, payload.wall_width_cm // 35)
    multiplier = round(total_slots / floor_equivalent, 1)
    tamil = payload.language.lower().startswith("ta")

    light = payload.sunlight.lower()
    if "indoor" in light or "low" in light or "shade" in light:
        top_crops = ["Coriander", "Spinach", "Mint"]
        mid_crops = ["Money Plant", "Snake Plant", "Spinach"]
        low_crops = ["ZZ Plant", "Peace Lily", "Mint"]
        light_note = "Bright indirect / shaded setup: focus on leafy herbs and indoor foliage." if not tamil else "மறைமுக ஒளி: கீரை, புதினா மற்றும் வீட்டுச் செடிகள் சிறந்தது."
    elif "3" in light or "partial" in light:
        top_crops = ["Chilli", "Marigold", "Coriander"]
        mid_crops = ["Spinach", "Coriander", "Mint"]
        low_crops = ["Mint", "Curry leaf", "Spinach"]
        light_note = "Partial sun (3–5 hrs): place fruiting herbs on top tier and leafy greens below." if not tamil else "பகுதி வெயில் (3–5 மணி): மேல் அடுக்கில் மிளகாய்/சாமந்தி, கீழ் அடுக்குகளில் கீரை/கொத்தமல்லி வைக்கவும்."
    else:
        top_crops = ["Tomato", "Chilli", "Okra"]
        mid_crops = ["Brinjal", "Marigold", "Coriander"]
        low_crops = ["Spinach", "Mint", "Jasmine"]
        light_note = "Full sun (6+ hrs): maximize vertical height with fruiting crops on top and leafy greens underneath." if not tamil else "நல்ல வெயில் (6+ மணி): மேல் அடுக்கில் தக்காளி/மிளகாய், கீழே கீரை/புதினா வளர்க்கலாம்."

    structure_labels = {
        "wall_pockets": "Wall Pocket Grid" if not tamil else "சுவர் பாக்கெட் அமைப்பு",
        "tiered_a_frame": "Tiered A-Frame Rack" if not tamil else "அடுக்கு A-Frame ஸ்டாண்ட்",
        "pvc_tower": "Vertical Tower Column" if not tamil else "செங்குத்து கோபுர பானை (Tower)",
        "railing_planters": "Balcony Railing Planters" if not tamil else "பால்கனி கைப்பிடி பானைகள்",
    }

    tiers = [
        {
            "tier": "Top Tier (Highest Light)",
            "slots": cols,
            "pot_size_cm": "22–28 cm lightweight pot" if payload.structure_type != "wall_pockets" else "20 cm deep felt pocket",
            "recommended_crops": top_crops,
            "watering_tip": "Water gently at the base; excess drains cleanly toward lower catch trays." if not tamil else "வேர் அருகே மெதுவாக தண்ணீர் ஊற்றவும்; அதிகப்படியான நீர் கீழ் தட்டில் சேகரிக்கப்படும்.",
        },
        {
            "tier": "Middle Tier (Balanced Light)",
            "slots": cols * max(1, rows - 2),
            "pot_size_cm": "18–22 cm wide pot",
            "recommended_crops": mid_crops,
            "watering_tip": "Check moisture every 1–2 days; middle tiers stay shaded slightly longer." if not tamil else "1–2 நாட்களுக்கு ஒருமுறை ஈரப்பதம் சரிபார்க்கவும்.",
        },
        {
            "tier": "Bottom Tier (Cool & Shaded)",
            "slots": cols,
            "pot_size_cm": "20–25 cm trough or saucer pot",
            "recommended_crops": low_crops,
            "watering_tip": "Use drip saucers to protect balcony/wall surfaces from runoff." if not tamil else "தரை/சுவர் ஈரமாகாமல் இருக்க கீழ் தட்டு (saucer) பயன்படுத்தவும்.",
        },
    ]

    return {
        "structure_label": structure_labels.get(payload.structure_type, "Vertical Rack"),
        "wall_width_cm": payload.wall_width_cm,
        "wall_height_cm": payload.wall_height_cm,
        "columns": cols,
        "rows": rows,
        "total_slots": total_slots,
        "floor_pots_without_vertical": floor_equivalent,
        "space_multiplier": multiplier,
        "lightweight_mix": "50% cocopeat + 30% perlite/vermiculite + 20% vermicompost (40% lighter than garden soil)",
        "light_note": light_note,
        "tiers": tiers,
        "safety_tips": [
            "Use lightweight cocopeat-perlite mix instead of heavy red soil on wall mounts and railings.",
            "Anchor wall grids into masonry/studs and keep heavy fruiting pots on lower/supported shelves.",
            "Leave 15–20 cm vertical airflow gap between tiers to reduce fungal leaf spots.",
        ],
    }


app.include_router(chat_router)


# ==========================================
# SMART SYMBIOTIC VERTICAL TERRACE FARMING V2
# ==========================================

class PocketAssignRequest(BaseModel):
    plant_id: int | None = None
    crop_name: str = Field(default="", max_length=60)
    crop_family: str = Field(default="", max_length=60)
    growth_stage: str = Field(default="Seed planted", max_length=40)
    planted_on: str = Field(default="", max_length=20)
    health_status: str = Field(default="Healthy", max_length=40)
    notes: str = Field(default="", max_length=300)


class PairingEvaluateRequest(BaseModel):
    crop_a: str = Field(min_length=2, max_length=60)
    crop_b: str = Field(min_length=2, max_length=60)


class CompostCreateRequest(BaseModel):
    waste_category: str = Field(min_length=2, max_length=80)
    quantity_kg: float = Field(gt=0, le=500)
    start_date: str = Field(default="", max_length=20)
    vermicompost_status: str = Field(default="Active Vermicomposting", max_length=60)
    moisture_status: str = Field(default="Moist (45-60% target)", max_length=60)
    aeration_status: str = Field(default="Turned", max_length=40)
    maturity_stage: str = Field(default="Fresh Waste", max_length=40)
    applied_to_plant_id: int | None = None
    applied_kg: float = Field(default=0.0, ge=0, le=500)
    notes: str = Field(default="", max_length=300)


class CompostPatchRequest(BaseModel):
    maturity_stage: str = Field(min_length=2, max_length=40)
    applied_kg: float = Field(default=0.0, ge=0, le=500)
    applied_to_plant_id: int | None = None


class WaterCreateRequest(BaseModel):
    record_type: str = Field(default="Irrigation", max_length=40)
    reservoir_liters: float = Field(default=120.0, ge=0, le=5000)
    water_used_liters: float = Field(default=0.0, ge=0, le=500)
    water_recovered_liters: float = Field(default=0.0, ge=0, le=500)
    rainwater_collected_liters: float = Field(default=0.0, ge=0, le=5000)
    storage_capacity_liters: float = Field(default=200.0, ge=10, le=10000)
    filter_status: str = Field(default="Clean", max_length=40)
    salinity_note: str = Field(default="Normal", max_length=80)
    irrigation_mode: str = Field(default="Manual", max_length=30)
    notes: str = Field(default="", max_length=300)


class PestCreateRequest(BaseModel):
    plant_id: int | None = None
    pocket_id: int | None = None
    pest_name: str = Field(min_length=2, max_length=80)
    severity: str = Field(default="Low", max_length=20)
    symptoms: str = Field(min_length=2, max_length=300)
    ipm_action: str = Field(default="", max_length=300)
    companion_flower: str = Field(default="French Marigold", max_length=80)


class HarvestCreateRequest(BaseModel):
    plant_id: int | None = None
    pocket_id: int | None = None
    crop_name: str = Field(min_length=2, max_length=80)
    weight_kg: float = Field(gt=0, le=200)
    quality_notes: str = Field(default="", max_length=250)
    harvested_on: str = Field(default="", max_length=20)


@app.get("/symbiotic/tower")
def get_symbiotic_tower():
    return get_tower_overview()


@app.put("/symbiotic/pockets/{pocket_id}")
def update_symbiotic_pocket(pocket_id: int, payload: PocketAssignRequest):
    updated, warning = assign_pocket(pocket_id, payload.model_dump())
    if not updated:
        raise HTTPException(status_code=404, detail="Tower pocket not found.")
    return {"pocket": updated, "rotation_warning": warning}


@app.get("/symbiotic/pockets/{pocket_id}/rotation")
def get_pocket_rotation_history(pocket_id: int):
    with sym_connect() as con:
        rows = con.execute(
            "SELECT * FROM pocket_rotation_history WHERE pocket_id=? ORDER BY id DESC",
            (pocket_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/symbiotic/pairings")
def get_symbiotic_pairings():
    return {"pairings": SYMBIOTIC_PAIRINGS}


@app.post("/symbiotic/evaluate-pairing")
def evaluate_symbiotic_pairing(payload: PairingEvaluateRequest):
    return evaluate_custom_pairing(payload.crop_a, payload.crop_b)


@app.get("/symbiotic/compost")
def get_compost():
    return list_compost_batches()


@app.post("/symbiotic/compost")
def add_compost(payload: CompostCreateRequest):
    return create_compost_batch(payload.model_dump())


@app.patch("/symbiotic/compost/{batch_id}")
def patch_compost(batch_id: str, payload: CompostPatchRequest):
    updated = update_compost_maturity(batch_id, payload.maturity_stage, payload.applied_kg, payload.applied_to_plant_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Compost batch not found.")
    return updated


@app.get("/symbiotic/water")
def get_water():
    return list_water_records()


@app.post("/symbiotic/water")
def add_water(payload: WaterCreateRequest):
    return create_water_record(payload.model_dump())


@app.get("/symbiotic/pests")
def get_pests():
    return list_pest_records()


@app.post("/symbiotic/pests")
def add_pest(payload: PestCreateRequest):
    return create_pest_record(payload.model_dump())


@app.get("/symbiotic/harvests")
def get_harvests():
    return list_harvests()


@app.post("/symbiotic/harvests")
def add_harvest(payload: HarvestCreateRequest):
    return record_harvest(payload.model_dump())


@app.get("/symbiotic/sustainability")
def get_sustainability():
    return sustainability_summary()


@app.get("/plants/{plant_id}/digital-twin")
def get_plant_digital_twin(plant_id: int, current_user: dict | None = Depends(get_optional_user)):
    require_owned_plant(plant_id, current_user)
    with connect() as con:
        plant = con.execute("SELECT * FROM plants WHERE id=?", (plant_id,)).fetchone()
        if not plant:
            raise HTTPException(status_code=404, detail="Plant not found.")
        history = [dict(r) for r in con.execute("SELECT * FROM care_history WHERE plant_id=? ORDER BY id DESC LIMIT 20", (plant_id,)).fetchall()]
    with sym_connect() as scon:
        pocket = scon.execute("SELECT * FROM tower_pockets WHERE plant_id=? LIMIT 1", (plant_id,)).fetchone()
        harvests = [dict(r) for r in scon.execute("SELECT * FROM harvest_records WHERE plant_id=? ORDER BY id DESC", (plant_id,)).fetchall()]
        compost = [dict(r) for r in scon.execute("SELECT * FROM compost_batches WHERE applied_to_plant_id=? ORDER BY created_at DESC", (plant_id,)).fetchall()]
        pests = [dict(r) for r in scon.execute("SELECT * FROM pest_records WHERE plant_id=? ORDER BY created_at DESC", (plant_id,)).fetchall()]
    scans = list_scans(plant_id)
    recovery = recovery_records(plant_id)
    return {
        "plant": dict(plant),
        "pocket": dict(pocket) if pocket else None,
        "scans": scans,
        "recovery_photos": recovery,
        "care_history": history,
        "harvests": harvests,
        "compost_applications": compost,
        "pests": pests,
        "measurement_note": "Visual growth comparisons do not measure exact plant height or biomass without calibrated rulers.",
    }


def _fetch_open_meteo(city: str) -> dict:
    import urllib.parse
    import urllib.request

    q = urllib.parse.urlencode({"name": city, "count": 1, "language": "en", "format": "json"})
    geo_url = f"https://geocoding-api.open-meteo.com/v1/search?{q}"
    with urllib.request.urlopen(geo_url, timeout=6) as resp:
        geo = json.loads(resp.read().decode("utf-8"))
    results = geo.get("results") or []
    if not results:
        raise ValueError(f"City not found: {city}")
    loc = results[0]
    lat, lon = loc["latitude"], loc["longitude"]
    fq = urllib.parse.urlencode({
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,precipitation",
        "daily": "precipitation_probability_max,temperature_2m_max",
        "forecast_days": 1,
        "timezone": "auto",
    })
    fc_url = f"https://api.open-meteo.com/v1/forecast?{fq}"
    with urllib.request.urlopen(fc_url, timeout=6) as resp:
        fc = json.loads(resp.read().decode("utf-8"))
    current = fc.get("current") or {}
    daily = fc.get("daily") or {}
    return {
        "resolved_city": f"{loc.get('name', city)}, {loc.get('country', '')}".strip(", "),
        "temperature_c": current.get("temperature_2m"),
        "humidity_pct": current.get("relative_humidity_2m"),
        "precipitation_mm": current.get("precipitation", 0.0),
        "rain_probability_pct": (daily.get("precipitation_probability_max") or [None])[0],
        "max_temp_c": (daily.get("temperature_2m_max") or [None])[0],
    }


@app.get("/weather-advice")
def get_weather_advice(city: str = "Chennai", language: str = "en-IN"):
    clean_city = (city or "Chennai").strip()[:60] or "Chennai"
    tamil = language.lower().startswith("ta")
    try:
        w = _fetch_open_meteo(clean_city)
        temp = float(w["temperature_c"]) if w["temperature_c"] is not None else None
        hum = float(w["humidity_pct"]) if w["humidity_pct"] is not None else None
        rain_prob = float(w["rain_probability_pct"]) if w["rain_probability_pct"] is not None else 0.0

        if rain_prob >= 60 or (w.get("precipitation_mm") or 0) > 0.5:
            watering = (
                "மழை வாய்ப்பு அதிகம் — மாலை நீர் ஊற்றுவதைத் தவிர்த்து, தொட்டி வடிகால் துளைகளைச் சரிபார்க்கவும்."
                if tamil else
                "High rain probability today — skip scheduled watering and ensure pot drainage trays do not overflow."
            )
        elif temp is not None and temp >= 34:
            watering = (
                "அதிக வெப்பம் — காலை நேரத்தில் மேல் 2–3 செ.மீ மண்ணைச் சரிபார்த்து வேர் பகுதியில் மட்டும் நீர் ஊற்றவும்."
                if tamil else
                "Hot weather — check top 2–3 cm soil in the morning and water at the root zone if dry; add light mulch."
            )
        else:
            watering = (
                "மிதமான வானிலை — மேல் 2–3 செ.மீ மண் காய்ந்திருந்தால் மட்டுமே வேர் பகுதியில் நீர் ஊற்றவும்."
                if tamil else
                "Moderate conditions — water at the soil base only if the top 2–3 cm feels dry."
            )

        if hum is not None and hum >= 80 and temp is not None and 15 <= temp <= 28:
            fungal_risk = "Elevated"
            fungal_note = (
                "அதிக ஈரப்பதம் — Late Blight மற்றும் பூஞ்சை அறிகுறிகளுக்கு இலைகளின் அடிப்பகுதியைச் சரிபார்க்கவும்."
                if tamil else
                "Elevated fungal risk (humid & mild) — inspect tomato/potato leaf undersides for Late Blight and avoid wet foliage."
            )
        elif hum is not None and hum >= 70:
            fungal_risk = "Moderate"
            fungal_note = (
                "மிதமான ஈரப்பதம் — செடிகளுக்கு இடையே நல்ல காற்றோட்டத்தை பராமரிக்கவும்."
                if tamil else
                "Moderate humidity — keep good airflow between pots and water at the base rather than overhead."
            )
        else:
            fungal_risk = "Low"
            fungal_note = (
                "குறைந்த பூஞ்சை அபாயம் — வழக்கமான வாராந்திர இலை சோதனையைத் தொடரவும்."
                if tamil else
                "Low fungal risk — continue routine weekly leaf-underside checks."
            )

        return {
            "source": "open-meteo-live",
            "city": w["resolved_city"],
            "temperature_c": w["temperature_c"],
            "humidity_pct": w["humidity_pct"],
            "rain_probability_pct": w["rain_probability_pct"],
            "watering_advice": watering,
            "fungal_risk": fungal_risk,
            "fungal_advice": fungal_note,
        }
    except Exception:
        return {
            "source": "offline-fallback",
            "city": clean_city,
            "temperature_c": None,
            "humidity_pct": None,
            "rain_probability_pct": None,
            "watering_advice": (
                "நேரடி வானிலை சேவை கிடைக்கவில்லை — நீர் ஊற்றும் முன் மேல் 2–3 செ.மீ மண்ணை கையால் சரிபார்க்கவும்."
                if tamil else
                "Live weather unavailable — check the top 2–3 cm of soil by hand before watering."
            ),
            "fungal_risk": "Unknown",
            "fungal_advice": (
                "மழை அல்லது அதிக ஈரப்பதம் இருந்தால் இலைகளின் மீது நீர் தெளிப்பதைத் தவிர்க்கவும்."
                if tamil else
                "Avoid overhead watering during humid or rainy weather and inspect lower leaves regularly."
            ),
        }


app.include_router(
    create_nursery_router(
        inspect_image_quality_fn=inspect_image_quality,
        predict_from_image_fn=predict_from_image,
        sym_connect_fn=sym_connect,
        main_connect_fn=connect,
    )
)
