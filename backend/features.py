"""Advanced PlantCare features backed by the existing SQLite database.

The module deliberately keeps model-specific logic in main.py and provides
safe persistence/reporting primitives for scans, recovery photos, reminders,
and dashboard analytics.
"""

from datetime import date, datetime, timedelta
import io
import json
import os
import uuid
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image, UnidentifiedImageError

from db import connect as db_connect, utc_now_naive


BACKEND_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("PLANTCARE_DB_PATH", BACKEND_DIR / "plantcare.db"))
UPLOAD_DIR = BACKEND_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


def connect():
    return db_connect(DB_PATH)


def init_feature_tables():
    with connect() as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_records (
                id TEXT PRIMARY KEY,
                plant_id INTEGER,
                filename TEXT NOT NULL,
                image_path TEXT,
                analysis_type TEXT NOT NULL,
                predicted_disease TEXT,
                confidence REAL,
                status TEXT,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(plant_id) REFERENCES plants(id) ON DELETE SET NULL
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS recovery_records (
                id TEXT PRIMARY KEY,
                plant_id INTEGER NOT NULL,
                scan_id TEXT,
                image_path TEXT,
                note TEXT DEFAULT '',
                comparison TEXT NOT NULL,
                metrics_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY(plant_id) REFERENCES plants(id) ON DELETE CASCADE,
                FOREIGN KEY(scan_id) REFERENCES scan_records(id) ON DELETE SET NULL
            )
            """
        )
        cols = {row["name"] for row in con.execute("PRAGMA table_info(recovery_records)").fetchall()}
        if "metrics_json" not in cols:
            con.execute("ALTER TABLE recovery_records ADD COLUMN metrics_json TEXT DEFAULT '{}'")
        scan_cols = {row["name"] for row in con.execute("PRAGMA table_info(scan_records)").fetchall()}
        if "user_id" not in scan_cols:
            con.execute("ALTER TABLE scan_records ADD COLUMN user_id INTEGER")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS care_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plant_id INTEGER,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'General care',
                due_on TEXT NOT NULL,
                recurrence TEXT NOT NULL DEFAULT 'none',
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY(plant_id) REFERENCES plants(id) ON DELETE CASCADE
            )
            """
        )
        task_cols = {row["name"] for row in con.execute("PRAGMA table_info(care_tasks)").fetchall()}
        if "user_id" not in task_cols:
            con.execute("ALTER TABLE care_tasks ADD COLUMN user_id INTEGER")
        if "skipped" not in task_cols:
            con.execute("ALTER TABLE care_tasks ADD COLUMN skipped INTEGER NOT NULL DEFAULT 0")
        for name, definition in {
            "reason": "TEXT DEFAULT ''",
            "source": "TEXT DEFAULT 'manual'",
            "notification_opt_in": "INTEGER NOT NULL DEFAULT 0",
            "snoozed_until": "TEXT",
        }.items():
            if name not in task_cols:
                con.execute(f"ALTER TABLE care_tasks ADD COLUMN {name} {definition}")

        con.execute(
            """
            CREATE TABLE IF NOT EXISTS growth_diary (
                id TEXT PRIMARY KEY,
                plant_id INTEGER NOT NULL,
                image_path TEXT,
                note TEXT DEFAULT '',
                care_actions TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(plant_id) REFERENCES plants(id) ON DELETE CASCADE
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS plant_identifications (
                id TEXT PRIMARY KEY,
                user_id INTEGER,
                plant_id INTEGER,
                suggested_name TEXT NOT NULL,
                suggested_type TEXT NOT NULL,
                confidence_level TEXT DEFAULT 'Unavailable',
                source TEXT DEFAULT 'manual',
                confirmed INTEGER NOT NULL DEFAULT 0,
                corrected_type TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(plant_id) REFERENCES plants(id) ON DELETE CASCADE
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_feedback (
                id TEXT PRIMARY KEY,
                scan_id TEXT NOT NULL,
                user_id INTEGER,
                feedback TEXT NOT NULL,
                suggested_label TEXT DEFAULT '',
                share_opt_in INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(scan_id) REFERENCES scan_records(id) ON DELETE CASCADE
            )
            """
        )

        con.execute(
            """
            CREATE TABLE IF NOT EXISTS marketplace_items (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                crop_tag TEXT DEFAULT 'general',
                pot_cm TEXT DEFAULT '',
                soil_spec TEXT DEFAULT '',
                price_inr INTEGER NOT NULL,
                partner_name TEXT NOT NULL,
                description TEXT NOT NULL,
                image_url TEXT NOT NULL
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS marketplace_orders (
                id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL,
                buyer_name TEXT NOT NULL,
                contact TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                notes TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Confirmed',
                created_at TEXT NOT NULL
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS collaborators (
                id TEXT PRIMARY KEY,
                business_name TEXT NOT NULL,
                specialty TEXT NOT NULL,
                city TEXT NOT NULL,
                contact TEXT NOT NULL,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS seed_plans (
                id TEXT PRIMARY KEY,
                user_id INTEGER,
                plant_id INTEGER,
                seed_name TEXT NOT NULL,
                plant_type TEXT NOT NULL,
                container TEXT NOT NULL,
                pot_type TEXT DEFAULT '',
                location_type TEXT NOT NULL,
                climate TEXT NOT NULL,
                soil_type TEXT NOT NULL,
                soil_mix TEXT DEFAULT '',
                water_guidance TEXT DEFAULT '',
                sunlight TEXT NOT NULL,
                germination_period TEXT DEFAULT '',
                growth_stages_json TEXT DEFAULT '[]',
                language TEXT NOT NULL,
                seed_date TEXT NOT NULL,
                expected_germination_date TEXT NOT NULL,
                plan_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(plant_id) REFERENCES plants(id) ON DELETE SET NULL
            )
            """
        )
        seed_cols = {row["name"] for row in con.execute("PRAGMA table_info(seed_plans)").fetchall()}
        for col_name, col_def in [
            ("pot_type", "TEXT DEFAULT ''"),
            ("pot_size", "TEXT DEFAULT ''"),
            ("soil_mix", "TEXT DEFAULT ''"),
            ("soil_ratio", "TEXT DEFAULT ''"),
            ("seed_depth", "TEXT DEFAULT ''"),
            ("spacing", "TEXT DEFAULT ''"),
            ("water_guidance", "TEXT DEFAULT ''"),
            ("germination_period", "TEXT DEFAULT ''"),
            ("current_growth_stage", "TEXT DEFAULT 'Seed planted'"),
            ("growth_stages_json", "TEXT DEFAULT '[]'"),
        ]:
            if col_name not in seed_cols:
                con.execute(f"ALTER TABLE seed_plans ADD COLUMN {col_name} {col_def}")
        seed_items = [
            ("kit-tomato-35", "Tomato Complete Grow Kit (35 cm Pot + Mix)", "Starter Kits", "tomato", "35 cm wide × 35 cm deep", "40% cocopeat + 30% compost + 30% river sand (18 L)", 649, "GreenRoot Nursery Co.", "Includes breathable 35 cm terracotta pot, pre-blended sandy loam mix, and heirloom tomato seeds.", "/images/marketplace-kit.jpg"),
            ("pot-terracotta-35", "Deep Terracotta Pot (35 cm × 35 cm)", "Pots (cm)", "tomato", "35 cm × 35 cm (with 3 drainage holes)", "Recommended 18–20 L volume", 340, "Kumbakonam Clay Works", "Porous clay pot that cools roots in warm weather and prevents waterlogging.", "/images/stage-fruiting.jpg"),
            ("pot-terracotta-20", "Herb & Sprout Pot (20 cm × 20 cm)", "Pots (cm)", "coriander", "20 cm × 20 cm", "Recommended 5–6 L volume", 190, "Kumbakonam Clay Works", "Compact pot ideal for coriander, marigold, and early seedling germination.", "/images/stage-sprout.jpg"),
            ("mix-sandy-loam-10", "Washed River Sand + Cocopeat + Compost (10 kg)", "Soil & Sand", "general", "Fits 1–2 medium pots", "30% washed river sand, 40% cocopeat, 30% vermicompost", 260, "Cauvery Organic Substrates", "Balanced drainage mix that keeps roots aerated and prevents fungal damping-off.", "/images/mix-sandy-loam-10.jpg"),
            ("seed-tomato-pack", "Heirloom Tomato & Chilli Seed Duo", "Seeds & Plants", "tomato", "Start in 10 cm tray, move to 30–35 cm pot", "Sow 0.5–1 cm deep", 120, "Namma Seed Collective", "High-germination open-pollinated seeds tested for balcony and terrace gardens.", "/images/seed-tomato-pack.jpg"),
            ("kit-chili-28", "Chilli Balcony Grow Kit (28 cm Pot + Sand Mix)", "Starter Kits", "chili", "28 cm wide × 30 cm deep", "40% cocopeat + 30% compost + 30% river sand (12 L)", 520, "GreenRoot Nursery Co.", "Complete beginner-friendly kit for spicy home chillies with drainage pebbles.", "/images/kit-chili-28.jpg"),
            ("vertical-wall-6", "Vertical 6-Pocket Wall Planter + Lightweight Mix", "Starter Kits", "coriander", "60 cm × 90 cm wall grid (6 pockets)", "50% cocopeat + 30% perlite + 20% compost (lightweight)", 790, "GreenRoot Nursery Co.", "Space-saving breathable felt wall pockets for herbs, spinach, coriander, and trailing plants.", "/images/vertical-wall-6.jpg"),
            ("vertical-tower-4", "4-Tier Vertical Balcony Tower Stand", "Pots (cm)", "spinach", "45 cm base × 135 cm tall (12 slots)", "Lightweight cocopeat-perlite mix recommended", 1290, "Kumbakonam Clay Works", "Grows up to 4× more herbs and greens in a single 45 cm floor footprint with drip catchers.", "/images/vertical-tower-4.jpg"),
            ("nursery-tray-16", "16-Cell Reusable Seed Nursery Tray + Mist Bottle", "Starter Kits", "tomato", "16-cell tray (25 cm × 25 cm) + humidity dome", "Use light cocopeat + vermicompost plug mix", 290, "GreenRoot Nursery Co.", "Reusable 16-cell germination tray with mist spray bottle and dome for high-sprout seedling starts.", "/images/ecoseed-seed-tray.jpg"),
            ("ecoseed-carton-kit", "EcoSeed Egg-Carton Starter + Cocopeat Plugs", "Starter Kits", "marigold", "12 biodegradable pulp cups + seed mix", "Cocopeat + fine compost (crush eggshell base before transplant)", 180, "Namma Seed Collective", "Zero-waste biodegradable paper-pulp starter kit with cocopeat plugs and beginner herb/flower seeds.", "/images/ecoseed-egg-carton.jpg"),
            ("sand-pot-bed", "PlantCare AI Sand Pot Bed (Lightweight & Drainage)", "Pots (cm)", "tomato", "120 cm × 60 cm raised terrace bed", "40% cocopeat + 30% compost + 30% river sand", 1490, "GreenRoot Nursery Co.", "Lightweight raised terrace bed engineered for fast drainage and companion Tomato + Lettuce growing.", "/images/sand-pot-bed.jpg"),
            ("stacked-pot-rack", "PlantCare AI 3-Tier Stacked Pot Rack (Multi-Plant)", "Pots (cm)", "general", "3-tier metal rack + 9 terracotta pots", "Lightweight cocopeat-sand mix", 1150, "Kumbakonam Clay Works", "Multi-tier stacked pot stand for growing Basil, Marigold, and herbs in a compact terrace corner.", "/images/stacked-pot-rack.jpg"),
            ("drip-irrigation-kit", "Water-Saving Drip Irrigation Kit (16 Drippers)", "Starter Kits", "general", "Fits Vertical Pot, Sand Pot & Stacked Rack", "Micro-drip tubes + flow valves", 390, "Cauvery Organic Substrates", "Targeted root-zone drip irrigation kit that saves water and prevents wet-leaf fungal spread.", "/images/drip-irrigation-kit.jpg"),
            ("sun-seeker-robot-base", "PlantCare AI Sun-Seeker Robotic Pot Base", "Pots (cm)", "general", "22 cm compact robotic base (fits 18–26 cm pots)", "360° light sensors + cliff-detection + moisture rim LED", 2490, "PlantCare Smart Labs", "A compact robotic base that turns any indoor plant into a self-caring companion. Using 360° light sensors, cliff-detection sensors (so it never rolls off a table or windowsill), and quiet wheels, the pot glides into sunny patches as daylight shifts, rotates itself for even leaf growth, and shifts its rim LED from green to amber when soil moisture drops—easy to pair with PlantCare AI.", "/images/sun-seeker-robot-base.jpg"),
            ("mist-dome-terrarium", "Smart Hydro-Mist Glass Dome Terrarium", "Starter Kits", "general", "28 cm × 34 cm glass dome + LED grow ring", "Aeroponic root-mist chamber + digital humidity display", 3290, "PlantCare Smart Labs", "Desktop glass-dome micro-garden with overhead ring grow light, visible misted root chamber, and live humidity readout for herbs and ornamentals.", "/images/mist-dome-terrarium.jpg"),
            ("hex-self-watering-pots", "Modular Hex Self-Watering LECA Pot Set (5-Pack)", "Pots (cm)", "general", "5 × 12 cm interlocking hex pots + water tube", "Expanded clay LECA pebbles + capillary reservoir", 890, "GreenRoot Nursery Co.", "Five magnetic-look interlocking hexagonal desk pots with LECA clay pebbles and a clear water-level indicator tube.", "/images/hex-self-watering-pots.jpg"),
            ("indoor-led-plant-tower", "Smart 4-Pod Indoor LED Plant Tower", "Pots (cm)", "general", "35 cm base × 140 cm tall (4 angled pods)", "LECA / cocopeat pod mix + 4 ring grow lights", 3990, "PlantCare Smart Labs", "Freestanding indoor vertical tower with four angled self-watering pods, dedicated full-spectrum ring LEDs, and a glowing moisture-status base.", "/images/indoor-led-plant-tower.jpg"),
        ]
        con.executemany(
            """
            INSERT OR IGNORE INTO marketplace_items
            (id, title, category, crop_tag, pot_cm, soil_spec, price_inr, partner_name, description, image_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            seed_items,
        )
        con.executemany(
            "UPDATE marketplace_items SET image_url = ? WHERE id = ?",
            [(row[9], row[0]) for row in seed_items],
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS care_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plant_id INTEGER,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'General care',
                due_on TEXT NOT NULL,
                recurrence TEXT NOT NULL DEFAULT 'none',
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY(plant_id) REFERENCES plants(id) ON DELETE CASCADE
            )
            """
        )


def save_image(content: bytes, suffix: str = ".jpg") -> str:
    """Validate and store an image with a generated safe filename."""
    try:
        image = Image.open(io.BytesIO(content))
        image.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Uploaded content is not a valid image") from exc
    filename = f"{uuid.uuid4().hex}{suffix.lower()}"
    path = UPLOAD_DIR / filename
    path.write_bytes(content)
    return str(path)


def cleanup_old_uploads(max_files: int = 500, max_age_days: int = 30) -> dict:
    """Remove stale uploaded images/reports beyond retention limits."""
    cutoff = (utc_now_naive() - timedelta(days=max_age_days)).timestamp()
    removed = 0
    files = [p for p in UPLOAD_DIR.iterdir() if p.is_file()]
    for path in files:
        if path.stat().st_mtime < cutoff:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    remaining = sorted((p for p in UPLOAD_DIR.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime)
    if len(remaining) > max_files:
        for path in remaining[: len(remaining) - max_files]:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return {"removed": removed, "remaining": len([p for p in UPLOAD_DIR.iterdir() if p.is_file()])}


def save_scan(*, scan_id, plant_id, filename, image_path, result, analysis_type, user_id=None):
    now = utc_now_naive().isoformat()
    with connect() as con:
        con.execute(
            """
            INSERT OR REPLACE INTO scan_records
            (id, plant_id, user_id, filename, image_path, analysis_type,
             predicted_disease, confidence, status, result_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scan_id,
                plant_id,
                user_id,
                filename or "uploaded-image",
                image_path,
                analysis_type,
                result.get("predicted_disease"),
                result.get("confidence"),
                result.get("status"),
                json.dumps(result, ensure_ascii=False),
                now,
            ),
        )


def list_scans(plant_id=None, limit=100, user_id=None):
    query = "SELECT * FROM scan_records"
    clauses = []
    params = []
    if plant_id is not None:
        clauses.append("plant_id=?")
        params.append(plant_id)
    if user_id is not None:
        clauses.append("user_id=?")
        params.append(user_id)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    with connect() as con:
        rows = con.execute(query, params).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        try:
            item["result"] = json.loads(item.pop("result_json"))
        except json.JSONDecodeError:
            item["result"] = {}
        result.append(item)
    return result


def analytics(user_id=None):
    plant_filter = " WHERE user_id=?" if user_id is not None else ""
    scan_filter = " WHERE user_id=?" if user_id is not None else ""
    scan_and = " AND user_id=?" if user_id is not None else ""
    args = (user_id,) if user_id is not None else ()
    today_iso = date.today().isoformat()
    window_start_iso = (date.today() - timedelta(days=30)).isoformat()
    with connect() as con:
        plants = con.execute(f"SELECT COUNT(*) AS n FROM plants{plant_filter}", args).fetchone()["n"]
        seed_plans = con.execute(f"SELECT COUNT(*) AS n FROM seed_plans{plant_filter}", args).fetchone()["n"]
        scans = con.execute(f"SELECT COUNT(*) AS n FROM scan_records{scan_filter}", args).fetchone()["n"]
        healthy = con.execute(
            f"SELECT COUNT(*) AS n FROM scan_records WHERE lower(COALESCE(status,'')) LIKE '%healthy%'{scan_and}",
            args,
        ).fetchone()["n"]
        disease = con.execute(
            f"SELECT COUNT(*) AS n FROM scan_records WHERE lower(COALESCE(status,'')) LIKE '%disease%'{scan_and}",
            args,
        ).fetchone()["n"]
        uncertain = con.execute(
            f"SELECT COUNT(*) AS n FROM scan_records WHERE (lower(COALESCE(status,'')) LIKE '%uncertain%' OR lower(COALESCE(status,'')) LIKE '%low%' OR lower(COALESCE(status,'')) LIKE '%unsupported%'){scan_and}",
            args,
        ).fetchone()["n"]
        completed_tasks = con.execute(
            f"SELECT COUNT(*) AS n FROM care_tasks WHERE completed=1 AND completed_at>=?{scan_and}",
            (window_start_iso, *args),
        ).fetchone()["n"]
        overdue_tasks = con.execute(
            f"SELECT COUNT(*) AS n FROM care_tasks WHERE completed=0 AND skipped=0 AND due_on<?{scan_and}",
            (today_iso, *args),
        ).fetchone()["n"]
        tasks = con.execute(
            f"SELECT COUNT(*) AS n FROM care_tasks WHERE completed=0 AND skipped=0 AND due_on<=?{scan_and}",
            (today_iso, *args),
        ).fetchone()["n"]
        snoozed_tasks = con.execute(
            f"SELECT COUNT(*) AS n FROM care_tasks WHERE snoozed_until IS NOT NULL{scan_and}", args
        ).fetchone()["n"]
        frequent = con.execute(
            f"""
            SELECT predicted_disease AS disease, COUNT(*) AS count
            FROM scan_records
            WHERE predicted_disease IS NOT NULL{scan_and}
            GROUP BY predicted_disease ORDER BY count DESC LIMIT 5
            """,
            args,
        ).fetchall()
    return {
        "total_plants": plants,
        "total_seed_plans": seed_plans,
        "total_scans": scans,
        "healthy_predictions": healthy,
        "possible_disease_predictions": disease,
        "uncertain_predictions": uncertain,
        "completed_tasks": completed_tasks,
        "overdue_tasks": overdue_tasks,
        "pending_due_tasks": tasks,
        "snoozed_tasks": snoozed_tasks,
        "care_completion_rate": round((completed_tasks / (completed_tasks + tasks)) * 100, 1) if completed_tasks + tasks else None,
        "care_completion": {
            "status": "available" if completed_tasks + tasks else "no_data",
            "numerator_completed": completed_tasks,
            "denominator_eligible": completed_tasks + tasks,
            "window_start": window_start_iso,
            "window_end": today_iso,
            "definition": "Completed reminders in the last 30 days divided by those completed plus non-skipped reminders due by today. Future reminders are excluded.",
        },
        "frequent_predictions": [dict(row) for row in frequent],
        "recent_scans": list_scans(limit=8, user_id=user_id),
    }


def list_tasks(plant_id=None, user_id=None):
    clauses = []
    params = []
    if plant_id is not None:
        clauses.append("plant_id=?")
        params.append(plant_id)
    if user_id is not None:
        clauses.append("user_id=?")
        params.append(user_id)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with connect() as con:
        rows = con.execute(f"SELECT * FROM care_tasks{where} ORDER BY completed, due_on", params).fetchall()
    return [dict(row) for row in rows]


def create_task(payload):
    now = utc_now_naive().isoformat()
    with connect() as con:
        cur = con.execute(
            """
            INSERT INTO care_tasks
            (plant_id, user_id, title, category, due_on, recurrence, created_at, reason, source, notification_opt_in)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.get("plant_id"),
                payload.get("user_id"),
                payload["title"].strip(),
                payload.get("category", "General care").strip(),
                payload["due_on"],
                payload.get("recurrence", "none"),
                now,
                payload.get("reason", ""),
                payload.get("source", "manual"),
                1 if payload.get("notification_opt_in") else 0,
            ),
        )
        row = con.execute("SELECT * FROM care_tasks WHERE id=?", (cur.lastrowid,)).fetchone()
    return dict(row)


def complete_task(task_id, completed=True, skipped=False):
    now = utc_now_naive().isoformat() if completed else None
    with connect() as con:
        con.execute(
            "UPDATE care_tasks SET completed=?, skipped=?, completed_at=? WHERE id=?",
            (1 if completed else 0, 1 if skipped else 0, now, task_id),
        )
        row = con.execute("SELECT * FROM care_tasks WHERE id=?", (task_id,)).fetchone()
        if row and completed and row["plant_id"]:
            con.execute(
                "INSERT INTO care_history (plant_id, activity, details, created_at) VALUES (?, ?, ?, ?)",
                (row["plant_id"], f"Completed task: {row['category']}", row["title"], now),
            )
    return dict(row) if row else None


def edit_task(task_id: int, updates: dict):
    allowed = {k: v for k, v in updates.items() if k in {"title", "category", "due_on", "recurrence"} and v is not None}
    if not allowed:
        with connect() as con:
            row = con.execute("SELECT * FROM care_tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None
    sets = ", ".join(f"{k}=?" for k in allowed)
    with connect() as con:
        con.execute(f"UPDATE care_tasks SET {sets} WHERE id=?", (*allowed.values(), task_id))
        row = con.execute("SELECT * FROM care_tasks WHERE id=?", (task_id,)).fetchone()
    return dict(row) if row else None


def delete_task(task_id):
    with connect() as con:
        con.execute("DELETE FROM care_tasks WHERE id=?", (task_id,))


def snooze_task(task_id, days=1):
    until = (date.today() + timedelta(days=days)).isoformat()
    with connect() as con:
        con.execute("UPDATE care_tasks SET due_on=?, snoozed_until=? WHERE id=?", (until, until, task_id))
        row = con.execute("SELECT * FROM care_tasks WHERE id=?", (task_id,)).fetchone()
    return dict(row) if row else None


def set_task_notification(task_id, enabled):
    with connect() as con:
        con.execute("UPDATE care_tasks SET notification_opt_in=? WHERE id=?", (1 if enabled else 0, task_id))
        row = con.execute("SELECT * FROM care_tasks WHERE id=?", (task_id,)).fetchone()
    return dict(row) if row else None


def create_growth_diary(plant_id, image_path, note, care_actions):
    item_id = uuid.uuid4().hex
    now = utc_now_naive().isoformat()
    with connect() as con:
        con.execute("INSERT INTO growth_diary (id, plant_id, image_path, note, care_actions, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (item_id, plant_id, image_path, note[:1000], care_actions[:1000], now))
        row = con.execute("SELECT * FROM growth_diary WHERE id=?", (item_id,)).fetchone()
    return dict(row)


def growth_diary_records(plant_id):
    with connect() as con:
        rows = con.execute("SELECT * FROM growth_diary WHERE plant_id=? ORDER BY created_at DESC", (plant_id,)).fetchall()
    return [dict(row) for row in rows]


def create_bulk_tasks(tasks_payloads):
    created = []
    for item in tasks_payloads:
        created.append(create_task(item))
    return created


def compute_leaf_color_metrics(image_path: str) -> dict:
    """Compute conservative HSV green vs. yellow/brown pixel ratios for visual trend tracking."""
    try:
        with Image.open(image_path) as img:
            hsv = np.asarray(img.convert("RGB").resize((96, 96)).convert("HSV"), dtype=np.uint8)
        h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        valid = (s >= 35) & (v >= 35)
        total = int(valid.sum()) or 1
        green = ((h >= 38) & (h <= 105) & valid).sum()
        stressed = ((h >= 10) & (h < 38) & valid).sum()
        return {
            "green_ratio": round(float(green) / total * 100.0, 1),
            "stressed_ratio": round(float(stressed) / total * 100.0, 1),
        }
    except Exception:
        return {"green_ratio": None, "stressed_ratio": None}


def recovery_records(plant_id):
    with connect() as con:
        rows = con.execute(
            "SELECT * FROM recovery_records WHERE plant_id=? ORDER BY created_at DESC",
            (plant_id,),
        ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        raw_metrics = item.pop("metrics_json", None) or "{}"
        try:
            item["metrics"] = json.loads(raw_metrics)
        except json.JSONDecodeError:
            item["metrics"] = {}
        img_path = item.get("image_path")
        item["image_url"] = f"/uploads/{Path(img_path).name}" if img_path else None
        result.append(item)
    return result


def create_recovery_record(plant_id, image_path, note, scan_id=None, previous_path=None, previous_metrics=None):
    comparison = "No previous photo available"
    metrics = compute_leaf_color_metrics(image_path) if image_path else {"green_ratio": None, "stressed_ratio": None}
    if previous_path and Path(previous_path).exists() and image_path and Path(image_path).exists():
        try:
            before = Image.open(previous_path).convert("RGB").resize((64, 64))
            after = Image.open(image_path).convert("RGB").resize((64, 64))
            delta = float(np.abs(np.asarray(before, dtype=float) - np.asarray(after, dtype=float)).mean())
            green_now = metrics.get("green_ratio")
            green_prev = (previous_metrics or {}).get("green_ratio")
            if green_now is not None and green_prev is not None:
                diff = round(green_now - green_prev, 1)
                if diff >= 5.0:
                    comparison = f"Green foliage share increased (+{diff}% vs. previous photo); visual observation only, not biological proof."
                elif diff <= -5.0:
                    comparison = f"Green foliage share decreased ({diff}% vs. previous photo); inspect the plant closely."
                else:
                    comparison = "Foliage color balance appears visually similar to the previous photo."
            else:
                comparison = (
                    "Photo appearance changed substantially; this does not prove biological recovery"
                    if delta >= 25
                    else "No clear visual change detected; this does not prove biological stability"
                )
        except Exception:
            comparison = "Comparison unavailable; keep observing the plant"
    record_id = uuid.uuid4().hex
    now = utc_now_naive().isoformat()
    with connect() as con:
        con.execute(
            """
            INSERT INTO recovery_records
            (id, plant_id, scan_id, image_path, note, comparison, metrics_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (record_id, plant_id, scan_id, image_path, note.strip(), comparison, json.dumps(metrics), now),
        )
    return {
        "id": record_id,
        "plant_id": plant_id,
        "comparison": comparison,
        "note": note.strip(),
        "metrics": metrics,
        "created_at": now,
    }


def make_pdf_report(plant, scan, output_path, recovery=None):
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Image as ReportImage
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib import colors

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(output_path), pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    result = scan.get("result", {})
    story = [
        Paragraph("PlantCare AI - Plant Health Report", styles["Title"]),
        Spacer(1, 12),
        Paragraph("AI-assisted report. This is a preliminary prediction, not a confirmed diagnosis.", styles["Normal"]),
        Spacer(1, 16),
    ]
    image_path = scan.get("image_path")
    if image_path and Path(image_path).exists():
        story.append(ReportImage(image_path, width=3.2 * inch, height=2.4 * inch))
        story.append(Spacer(1, 12))
    data = [
        ["Plant", escape(str(plant.get("name", "-")))],
        ["Plant type", escape(str(plant.get("plant_type", "-")))],
        ["Scan date", escape(str(scan.get("created_at", "-")))],
        ["Prediction", escape(str(result.get("predicted_disease", "-")))],
        ["Confidence", f"{escape(str(result.get('confidence', '-')))}%"],
        ["Status", escape(str(result.get("status", "-")))],
    ]
    table = Table(data, colWidths=[1.35 * inch, 5.5 * inch])
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e8f5e9")), ("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(table)
    story.append(Spacer(1, 16))
    story.append(Paragraph("Summary", styles["Heading2"]))
    story.append(Paragraph(escape(str(result.get("summary", "No summary available."))), styles["BodyText"]))
    story.append(Paragraph("Suggested care", styles["Heading2"]))
    for action in result.get("actions", []):
        story.append(Paragraph(f"- {escape(str(action))}", styles["BodyText"]))
    if result.get("severity"):
        story.append(Paragraph("Severity", styles["Heading2"]))
        story.append(Paragraph(f"{escape(str(result['severity'].get('label', 'Not validated')))}: {escape(str(result['severity'].get('explanation', '')))}", styles["BodyText"]))
    if recovery:
        story.append(Paragraph("Recovery observations", styles["Heading2"]))
        for item in recovery[:8]:
            story.append(Paragraph(f"{escape(str(item.get('created_at', '-')))}: {escape(str(item.get('comparison', '')))} {escape(str(item.get('note', '')))}", styles["BodyText"]))
    doc.build(story)


def list_marketplace_items(category: str | None = None, crop: str | None = None):
    clauses, params = [], []
    if category and category.lower() != "all":
        clauses.append("category=?")
        params.append(category)
    if crop:
        clauses.append("(crop_tag=? OR crop_tag='general')")
        params.append(crop.lower())
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with connect() as con:
        rows = con.execute(f"SELECT * FROM marketplace_items{where}", params).fetchall()
    return [dict(row) for row in rows]


def create_marketplace_order(payload: dict):
    order_id = uuid.uuid4().hex[:10]
    now = utc_now_naive().isoformat()
    with connect() as con:
        item = con.execute("SELECT id, title, price_inr FROM marketplace_items WHERE id=?", (payload["item_id"],)).fetchone()
        if not item:
            return None
        con.execute(
            """
            INSERT INTO marketplace_orders (id, item_id, buyer_name, contact, quantity, notes, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'Confirmed', ?)
            """,
            (
                order_id,
                payload["item_id"],
                payload["buyer_name"].strip(),
                payload["contact"].strip(),
                max(1, int(payload.get("quantity", 1))),
                payload.get("notes", "").strip(),
                now,
            ),
        )
    return {
        "order_id": order_id,
        "item_title": item["title"],
        "total_inr": int(item["price_inr"]) * max(1, int(payload.get("quantity", 1))),
        "status": "Confirmed",
        "created_at": now,
    }


def list_marketplace_orders(limit: int = 20):
    with connect() as con:
        rows = con.execute(
            """
            SELECT o.id, o.item_id, m.title AS item_title, m.price_inr, o.buyer_name,
                   o.contact, o.quantity, o.notes, o.status, o.created_at
            FROM marketplace_orders o
            LEFT JOIN marketplace_items m ON m.id = o.item_id
            ORDER BY o.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        price = item.get("price_inr") or 0
        item["total_inr"] = int(price) * int(item.get("quantity") or 1)
        result.append(item)
    return result


def save_seed_plan(*, payload: dict, plan: dict, user_id=None, plant_id=None):
    plan_id = uuid.uuid4().hex[:12]
    now = utc_now_naive().isoformat()
    mix_bd = plan.get("soil_mix_breakdown") or {}
    soil_ratio = f"{mix_bd.get('cocopeat_pct', 40)}% cocopeat / {mix_bd.get('compost_pct', 30)}% compost / {mix_bd.get('sand_pct', 30)}% sand"
    pot_size = f"{plan.get('pot_diameter_cm', 25)} cm × {plan.get('pot_depth_cm', 25)} cm"
    with connect() as con:
        con.execute(
            """
            INSERT INTO seed_plans
            (id, user_id, plant_id, seed_name, plant_type, container, pot_type, pot_size, location_type,
             climate, soil_type, soil_mix, soil_ratio, seed_depth, spacing, water_guidance, sunlight,
             germination_period, current_growth_stage, growth_stages_json, language, seed_date,
             expected_germination_date, plan_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan_id,
                user_id,
                plant_id,
                payload.get("seed_name", "").strip(),
                payload.get("plant_type") or plan.get("label", "Plant"),
                payload.get("container", "pot"),
                plan.get("pot", payload.get("container", "pot")),
                pot_size,
                payload.get("location_type", "outdoor"),
                payload.get("climate", "warm"),
                payload.get("soil_type", "loamy"),
                plan.get("mix", ""),
                soil_ratio,
                plan.get("depth", ""),
                plan.get("spacing", ""),
                plan.get("water", ""),
                payload.get("sunlight", "6+ hours"),
                plan.get("germination", ""),
                plan.get("growth_stage", "Seed planted"),
                json.dumps(plan.get("growth_stages", []), ensure_ascii=False),
                payload.get("language", "en-IN"),
                plan.get("seed_date", date.today().isoformat()),
                plan.get("expected_germination_date", date.today().isoformat()),
                json.dumps(plan, ensure_ascii=False),
                now,
            ),
        )
    return {"id": plan_id, "plant_id": plant_id, "created_at": now, **plan}


def list_seed_plans(user_id=None, plant_id=None, limit: int = 50):
    clauses = []
    params = []
    if user_id is not None:
        clauses.append("user_id=?")
        params.append(user_id)
    if plant_id is not None:
        clauses.append("plant_id=?")
        params.append(plant_id)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    query = f"SELECT * FROM seed_plans{where} ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    with connect() as con:
        rows = con.execute(query, params).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item["plan"] = json.loads(item.pop("plan_json"))
        except json.JSONDecodeError:
            item["plan"] = {}
        try:
            item["growth_stages"] = json.loads(item.pop("growth_stages_json", "[]") or "[]")
        except json.JSONDecodeError:
            item["growth_stages"] = []
        items.append(item)
    return items


def delete_seed_plan(plan_id: str, user_id=None) -> bool:
    with connect() as con:
        row = con.execute("SELECT id, user_id FROM seed_plans WHERE id=?", (plan_id,)).fetchone()
        if not row:
            return False
        if user_id is not None and row["user_id"] not in (user_id, None):
            return False
        if user_id is None and row["user_id"] is not None:
            return False
        con.execute("DELETE FROM seed_plans WHERE id=?", (plan_id,))
    return True


def list_collaborators():
    with connect() as con:
        rows = con.execute("SELECT * FROM collaborators ORDER BY created_at DESC").fetchall()
    seen = set()
    unique = []
    for row in rows:
        key = (row["business_name"].strip().lower(), row["city"].strip().lower())
        if key in seen:
            continue
        seen.add(key)
        unique.append(dict(row))
    return unique


def create_collaborator(payload: dict):
    collab_id = uuid.uuid4().hex[:10]
    now = utc_now_naive().isoformat()
    with connect() as con:
        con.execute(
            """
            INSERT INTO collaborators (id, business_name, specialty, city, contact, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                collab_id,
                payload["business_name"].strip(),
                payload["specialty"].strip(),
                payload["city"].strip(),
                payload["contact"].strip(),
                payload.get("notes", "").strip(),
                now,
            ),
        )
        row = con.execute("SELECT * FROM collaborators WHERE id=?", (collab_id,)).fetchone()
    return dict(row)


def make_plant_dossier_pdf(plant, scans, recovery, tasks, output_path):
    """Build a multi-scan plant dossier PDF combining profile, scans, recovery, and care tasks."""
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib import colors

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(output_path), pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    story = [
        Paragraph(f"PlantCare AI - Plant Dossier: {escape(str(plant.get('name', '-')))}", styles["Title"]),
        Spacer(1, 10),
        Paragraph("Software-assisted care dossier. AI predictions are preliminary screening estimates, not confirmed diagnoses.", styles["Normal"]),
        Spacer(1, 14),
    ]
    profile_data = [
        ["Plant name", escape(str(plant.get("name", "-")))],
        ["Plant type", escape(str(plant.get("plant_type", "-")))],
        ["Planted on", escape(str(plant.get("planted_on", "-")))],
        ["Location", escape(str(plant.get("location") or "-"))],
        ["Notes", escape(str(plant.get("notes") or "-"))],
    ]
    table = Table(profile_data, colWidths=[1.4 * inch, 5.4 * inch])
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e8f5e9")), ("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(table)
    story.append(Spacer(1, 14))

    story.append(Paragraph(f"Scan History ({len(scans)})", styles["Heading2"]))
    if scans:
        for scan in scans[:12]:
            res = scan.get("result", {})
            story.append(Paragraph(
                f"• {escape(str(scan.get('created_at', '-')))} — <b>{escape(str(scan.get('predicted_disease') or scan.get('status') or '-'))}</b> "
                f"(Confidence: {escape(str(scan.get('confidence') if scan.get('confidence') is not None else 'N/A'))}%): "
                f"{escape(str(res.get('summary', '')))}",
                styles["BodyText"],
            ))
    else:
        story.append(Paragraph("No scans recorded yet.", styles["BodyText"]))

    story.append(Spacer(1, 10))
    story.append(Paragraph(f"Recovery Observations ({len(recovery)})", styles["Heading2"]))
    if recovery:
        for item in recovery[:10]:
            m = item.get("metrics") or {}
            metric_text = f" [Green: {m.get('green_ratio')}%]" if m.get("green_ratio") is not None else ""
            story.append(Paragraph(
                f"• {escape(str(item.get('created_at', '-')))}{escape(metric_text)}: {escape(str(item.get('comparison', '')))} {escape(str(item.get('note', '')))}",
                styles["BodyText"],
            ))
    else:
        story.append(Paragraph("No recovery observations recorded yet.", styles["BodyText"]))

    story.append(Spacer(1, 10))
    story.append(Paragraph(f"Care Tasks ({len(tasks)})", styles["Heading2"]))
    if tasks:
        for t in tasks[:15]:
            status = "Completed" if t.get("completed") else "Pending"
            story.append(Paragraph(
                f"• [{status}] {escape(str(t.get('title', '-')))} ({escape(str(t.get('category', 'General care')))}, due {escape(str(t.get('due_on', '-')))})",
                styles["BodyText"],
            ))
    else:
        story.append(Paragraph("No care tasks recorded.", styles["BodyText"]))

    doc.build(story)
