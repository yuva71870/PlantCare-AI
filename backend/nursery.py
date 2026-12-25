from datetime import date, datetime
import json
from pathlib import Path
import uuid

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from db import connect as db_connect, utc_now_naive

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "plantcare.db"
NURSERY_UPLOAD_DIR = BASE_DIR / "uploads"
NURSERY_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def connect():
    return db_connect(DB_PATH)


NURSERY_STATUSES = [
    "Empty",
    "Seed planted",
    "Germinating",
    "Seedling growing",
    "Ready for transplant",
    "Failed germination",
]

COMPANION_TIPS = {
    "Tomato": "Best tower companions: Basil (Level 3/4) and Marigold (pest-deterrent border). Avoid planting next to Potato.",
    "Chilli": "Best tower companions: Marigold and Coriander in adjacent pockets. Keep away from Fennel.",
    "Brinjal": "Best tower companions: Bush Beans or Marigold on sunny upper-mid levels.",
    "Lettuce": "Best tower companions: Spinach, Chives, or Radish on cooler Level 1–2 pockets.",
    "Basil": "Best tower companions: Tomato and Chilli on sunny Level 3–4 pockets.",
    "Cabbage": "Best tower companions: Mint, Dill, or Marigold to help deter cabbage pests.",
    "Cauliflower": "Best tower companions: Spinach or Lettuce in cooler adjacent pockets.",
    "Marigold": "Best tower companions: Tomato, Chilli, and Brinjal across Level 1 and Level 3.",
}

GROWTH_STAGES = [
    "Not sown",
    "Sown",
    "Sprouting",
    "Cotyledon (Seed leaves)",
    "2–4 True leaves",
    "Hardening off",
    "Transplant-ready",
]

NURSERY_CROPS = {
    "Tomato": {
        "crop_family": "Solanaceae",
        "germination_window": "5–10 days",
        "typical_transplant_window": "21–30 days (when 4–6 true leaves & sturdy stem appear)",
        "min_days_hint": 18,
        "target_true_leaves": "4–6 true leaves",
        "recommended_tower_levels": "Level 4 (Direct Sun Top) or Level 3",
        "watering_tip": "Mist gently until sprouting; water at base once true leaves open.",
        "hardening_tip": "Expose seedlings to morning sun for 3–4 days before moving to tower.",
        "ai_disease_supported": True,
    },
    "Chilli": {
        "crop_family": "Solanaceae",
        "germination_window": "7–14 days",
        "typical_transplant_window": "28–38 days (when 4–6 true leaves & woody base form)",
        "min_days_hint": 24,
        "target_true_leaves": "4–6 true leaves",
        "recommended_tower_levels": "Level 4 or Level 3 (Warm sunny pockets)",
        "watering_tip": "Keep warm and lightly moist; chilli seeds rot if waterlogged.",
        "hardening_tip": "Harden off gradually in filtered sun before transplanting.",
        "ai_disease_supported": False,
    },
    "Brinjal": {
        "crop_family": "Solanaceae",
        "germination_window": "7–12 days",
        "typical_transplant_window": "25–35 days (when 4–5 true leaves & ~12 cm tall)",
        "min_days_hint": 22,
        "target_true_leaves": "4–5 true leaves",
        "recommended_tower_levels": "Level 3 or Level 4 (Deep sunny pocket)",
        "watering_tip": "Avoid cold waterlogging; keep cocopeat mix damp, not soggy.",
        "hardening_tip": "Acclimate to terrace breeze 3 days before tower transfer.",
        "ai_disease_supported": False,
    },
    "Lettuce": {
        "crop_family": "Asteraceae",
        "germination_window": "4–8 days",
        "typical_transplant_window": "18–25 days (when 3–4 true leaves & compact rosette form)",
        "min_days_hint": 15,
        "target_true_leaves": "3–4 true leaves",
        "recommended_tower_levels": "Level 2 or Level 1 (Partial shade, cooler tier)",
        "watering_tip": "Keep surface evenly moist; avoid afternoon heat stress.",
        "hardening_tip": "Move carefully with intact root plug to avoid wilting.",
        "ai_disease_supported": False,
    },
    "Basil": {
        "crop_family": "Lamiaceae",
        "germination_window": "5–10 days",
        "typical_transplant_window": "18–26 days (when 2–3 pairs of true leaves appear)",
        "min_days_hint": 16,
        "target_true_leaves": "2–3 pairs of true leaves",
        "recommended_tower_levels": "Level 3 or Level 4 (Companion next to Tomato)",
        "watering_tip": "Water in the morning; avoid wetting tender stems overnight.",
        "hardening_tip": "Pinch tip only after seedling settles into its tower pocket.",
        "ai_disease_supported": False,
    },
    "Cabbage": {
        "crop_family": "Brassicaceae",
        "germination_window": "4–8 days",
        "typical_transplant_window": "22–30 days (when 4–5 true leaves & firm stem form)",
        "min_days_hint": 20,
        "target_true_leaves": "4–5 true leaves",
        "recommended_tower_levels": "Level 2 or Level 3 (Cooler airy pockets)",
        "watering_tip": "Consistent light moisture; avoid crowding seedlings in one cell.",
        "hardening_tip": "Transplant in the evening to minimize leaf wilt.",
        "ai_disease_supported": False,
    },
    "Cauliflower": {
        "crop_family": "Brassicaceae",
        "germination_window": "5–8 days",
        "typical_transplant_window": "24–32 days (when 4–6 true leaves appear without root-binding)",
        "min_days_hint": 21,
        "target_true_leaves": "4–6 true leaves",
        "recommended_tower_levels": "Level 2 or Level 3 (Larger pocket / steady moisture)",
        "watering_tip": "Never let nursery plug dry out completely; check twice daily in heat.",
        "hardening_tip": "Avoid transplanting weak or leggy stems.",
        "ai_disease_supported": False,
    },
    "Marigold": {
        "crop_family": "Asteraceae",
        "germination_window": "4–7 days",
        "typical_transplant_window": "16–24 days (when 2–3 pairs of true leaves form)",
        "min_days_hint": 14,
        "target_true_leaves": "2–3 pairs of true leaves",
        "recommended_tower_levels": "Level 1 or Level 3 (Companion pest-deterrent pockets)",
        "watering_tip": "Light watering; marigold tolerates brief surface drying once sprouted.",
        "hardening_tip": "Ready for sunny tower edges once roots hold the cocopeat plug.",
        "ai_disease_supported": False,
    },
}


def init_nursery_tables():
    with connect() as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS nursery_cells (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cell_code TEXT NOT NULL UNIQUE,
                container_type TEXT NOT NULL DEFAULT 'plastic_tray',
                carton_batch TEXT DEFAULT '',
                row_no INTEGER NOT NULL,
                col_no INTEGER NOT NULL,
                plant_name TEXT DEFAULT '',
                variety TEXT DEFAULT '',
                sowing_date TEXT DEFAULT '',
                germination_status TEXT NOT NULL DEFAULT 'Empty',
                growth_stage TEXT NOT NULL DEFAULT 'Not sown',
                health_status TEXT NOT NULL DEFAULT 'Healthy',
                last_watered_on TEXT DEFAULT '',
                watering_count INTEGER NOT NULL DEFAULT 0,
                latest_photo_url TEXT DEFAULT '',
                latest_ai_summary TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            )
            """
        )
        cell_cols = {r["name"] for r in con.execute("PRAGMA table_info(nursery_cells)").fetchall()}
        if "container_type" not in cell_cols:
            con.execute("ALTER TABLE nursery_cells ADD COLUMN container_type TEXT NOT NULL DEFAULT 'plastic_tray'")
        if "carton_batch" not in cell_cols:
            con.execute("ALTER TABLE nursery_cells ADD COLUMN carton_batch TEXT DEFAULT ''")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS nursery_egg_cartons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                label TEXT NOT NULL,
                compartments INTEGER NOT NULL DEFAULT 12,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS nursery_watering_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cell_id INTEGER NOT NULL,
                watered_on TEXT NOT NULL,
                amount_note TEXT DEFAULT 'Light mist / plug soak',
                moisture_observation TEXT DEFAULT 'Lightly moist',
                created_at TEXT NOT NULL,
                FOREIGN KEY(cell_id) REFERENCES nursery_cells(id) ON DELETE CASCADE
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS nursery_photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cell_id INTEGER NOT NULL,
                photo_url TEXT NOT NULL,
                growth_stage TEXT DEFAULT '',
                green_ratio REAL,
                ai_status TEXT DEFAULT '',
                ai_confidence REAL,
                ai_summary TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(cell_id) REFERENCES nursery_cells(id) ON DELETE CASCADE
            )
            """
        )
        photo_cols = {r["name"] for r in con.execute("PRAGMA table_info(nursery_photos)").fetchall()}
        if "green_ratio" not in photo_cols:
            con.execute("ALTER TABLE nursery_photos ADD COLUMN green_ratio REAL")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS nursery_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cell_code TEXT NOT NULL,
                plant_name TEXT DEFAULT '',
                variety TEXT DEFAULT '',
                event_type TEXT NOT NULL,
                detail TEXT NOT NULL,
                linked_plant_id INTEGER,
                linked_pocket_id INTEGER,
                created_at TEXT NOT NULL
            )
            """
        )
        existing_tray = con.execute("SELECT COUNT(*) AS cnt FROM nursery_cells WHERE container_type='plastic_tray'").fetchone()["cnt"]
        if existing_tray == 0:
            now = utc_now_naive().isoformat()
            cells = []
            for r in range(1, 5):
                for c in range(1, 5):
                    cells.append((f"R{r}C{c}", "plastic_tray", "Reusable Tray #1", r, c, now))
            con.executemany(
                "INSERT INTO nursery_cells (cell_code, container_type, carton_batch, row_no, col_no, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                cells,
            )
        existing_egg = con.execute("SELECT COUNT(*) AS cnt FROM nursery_cells WHERE container_type='egg_carton'").fetchone()["cnt"]
        if existing_egg == 0:
            now = utc_now_naive().isoformat()
            egg_cells = []
            idx = 1
            for r in range(1, 3):
                for c in range(1, 7):
                    egg_cells.append((f"E{idx}", "egg_carton", "Paper-Pulp Carton #1", r, c, now))
                    idx += 1
            con.executemany(
                "INSERT INTO nursery_cells (cell_code, container_type, carton_batch, row_no, col_no, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                egg_cells,
            )


def _days_since(iso_date: str) -> int:
    if not iso_date:
        return 0
    try:
        return max(0, (date.today() - date.fromisoformat(iso_date[:10])).days)
    except ValueError:
        return 0


def compute_transplant_readiness(cell: dict) -> dict:
    status = cell.get("germination_status") or "Empty"
    plant_name = (cell.get("plant_name") or "").strip()
    stage = cell.get("growth_stage") or "Not sown"
    health = cell.get("health_status") or "Healthy"
    days = _days_since(cell.get("sowing_date") or "")

    if status == "Empty" or not plant_name:
        return {
            "ready": False,
            "status_label": "Empty cell",
            "reason": "Assign a seed to start tracking germination and readiness.",
            "recommended_levels": "",
            "disclaimer": "Plant-specific guidance based on growth stage, not a fixed calendar date.",
        }

    crop = NURSERY_CROPS.get(plant_name, NURSERY_CROPS["Tomato"])
    if status == "Failed germination":
        return {
            "ready": False,
            "status_label": "Re-sow advised",
            "reason": f"Germination marked failed after {days} day(s). Clear cell and test fresh seed in moist cocopeat.",
            "recommended_levels": crop["recommended_tower_levels"],
            "disclaimer": "Guidance only; check seed viability and moisture.",
        }

    if health in ("Possible issue", "Failed"):
        return {
            "ready": False,
            "status_label": "Hold transplant (check health)",
            "reason": f"{plant_name} shows possible seedling stress. Inspect leaves/stem before moving to the tower.",
            "recommended_levels": crop["recommended_tower_levels"],
            "disclaimer": "Do not transplant stressed or diseased seedlings into shared tower tiers.",
        }

    if status == "Ready for transplant" or stage in ("Hardening off", "Transplant-ready"):
        return {
            "ready": True,
            "status_label": "Ready for tower transplant",
            "reason": f"{plant_name} ({days}d old, {stage}) meets {crop['target_true_leaves']} readiness guidance. Best in {crop['recommended_tower_levels']}.",
            "recommended_levels": crop["recommended_tower_levels"],
            "disclaimer": "Verify root plug holds together and harden off before transplanting.",
        }

    if stage == "2–4 True leaves" and days >= crop["min_days_hint"]:
        return {
            "ready": True,
            "status_label": "Approaching transplant readiness",
            "reason": f"{plant_name} has reached {stage} at {days} days (typical window: {crop['typical_transplant_window']}). Harden off for 2–3 days, then transfer.",
            "recommended_levels": crop["recommended_tower_levels"],
            "disclaimer": "Readiness depends on true leaves & stem sturdiness, not a fixed date.",
        }

    return {
        "ready": False,
        "status_label": "Keep nurturing in tray",
        "reason": f"{plant_name} is at '{stage}' ({days}d since sowing). Target before transplant: {crop['target_true_leaves']} ({crop['typical_transplant_window']}).",
        "recommended_levels": crop["recommended_tower_levels"],
        "disclaimer": "Plant-specific guidance based on true-leaf development, not a fixed transplant date.",
    }


def _enrich_cell(row) -> dict:
    item = dict(row)
    if item.get("germination_status") == "Growing":
        item["germination_status"] = "Seedling growing"
    item["days_since_sowing"] = _days_since(item.get("sowing_date") or "")
    item["readiness"] = compute_transplant_readiness(item)
    pname = (item.get("plant_name") or "").strip()
    item["companion_tip"] = COMPANION_TIPS.get(pname, "") if pname else ""
    return item


def compute_ecoseed_sustainability(con) -> dict:
    cartons_reused = con.execute("SELECT COUNT(*) AS cnt FROM nursery_egg_cartons").fetchone()["cnt"]
    total_sown = con.execute("SELECT COUNT(*) AS cnt FROM nursery_history WHERE event_type='Seed sown'").fetchone()["cnt"]
    transferred = con.execute("SELECT COUNT(*) AS cnt FROM nursery_history WHERE event_type='Transplanted to Tower'").fetchone()["cnt"]
    failed_hist = con.execute("SELECT COUNT(*) AS cnt FROM nursery_history WHERE detail LIKE '%Failed germination%'").fetchone()["cnt"]
    active_germinated = con.execute(
        "SELECT COUNT(*) AS cnt FROM nursery_cells WHERE germination_status IN ('Germinating', 'Growing', 'Seedling growing', 'Ready for transplant')"
    ).fetchone()["cnt"]
    seedlings_produced = active_germinated + transferred
    germ_rate = round(min(100.0, (seedlings_produced / total_sown) * 100.0), 1) if total_sown > 0 else None
    survival_denom = seedlings_produced + failed_hist
    survival_rate = round((seedlings_produced / survival_denom) * 100.0, 1) if survival_denom > 0 else None
    return {
        "egg_cartons_reused": cartons_reused,
        "seedlings_produced": seedlings_produced,
        "total_sown": total_sown,
        "successful_germination_rate": germ_rate,
        "seedling_survival_rate": survival_rate,
        "seedlings_transferred": transferred,
        "note": "Calculated strictly from recorded sowing, germination, survival, and tower-transfer entries.",
    }


class SowCellRequest(BaseModel):
    plant_name: str = Field(min_length=2, max_length=60)
    variety: str = Field(default="", max_length=80)
    sowing_date: date | None = None
    notes: str = Field(default="", max_length=300)


class UpdateCellRequest(BaseModel):
    germination_status: str = Field(min_length=2, max_length=40)
    growth_stage: str = Field(min_length=2, max_length=50)
    health_status: str = Field(default="Healthy", max_length=40)
    notes: str = Field(default="", max_length=300)


class WaterCellRequest(BaseModel):
    watered_on: date | None = None
    amount_note: str = Field(default="Light mist / plug soak", max_length=120)
    moisture_observation: str = Field(default="Lightly moist", max_length=120)


class TransferCellRequest(BaseModel):
    pocket_id: int
    notes: str = Field(default="", max_length=300)


def create_nursery_router(*, inspect_image_quality_fn, predict_from_image_fn, sym_connect_fn, main_connect_fn):
    router = APIRouter(prefix="/nursery", tags=["AI Smart Seed Nursery"])

    @router.get("/tray")
    def get_nursery_tray():
        with connect() as con:
            cells = [_enrich_cell(r) for r in con.execute("SELECT * FROM nursery_cells ORDER BY container_type DESC, row_no, col_no").fetchall()]
            history = [dict(r) for r in con.execute("SELECT * FROM nursery_history ORDER BY id DESC LIMIT 30").fetchall()]
            egg_cartons = [dict(r) for r in con.execute("SELECT * FROM nursery_egg_cartons ORDER BY id DESC LIMIT 20").fetchall()]
            sustainability = compute_ecoseed_sustainability(con)
        tray_cells = [c for c in cells if c.get("container_type", "plastic_tray") == "plastic_tray"]
        egg_cells = [c for c in cells if c.get("container_type") == "egg_carton"]
        counts = {s: 0 for s in NURSERY_STATUSES}
        for c in cells:
            st = c["germination_status"]
            counts[st] = counts.get(st, 0) + 1
        return {
            "cells": cells,
            "tray_cells": tray_cells,
            "egg_carton_cells": egg_cells,
            "status_counts": counts,
            "sustainability": sustainability,
            "egg_cartons": egg_cartons,
            "supported_crops": NURSERY_CROPS,
            "companion_tips": COMPANION_TIPS,
            "statuses": NURSERY_STATUSES,
            "growth_stages": GROWTH_STAGES,
            "history": history,
        }

    @router.post("/egg-cartons/reuse")
    def log_reused_egg_carton(label: str = "Paper-Pulp Egg Carton", notes: str = "Biodegradable 12-cell starter"):
        now = utc_now_naive().isoformat()
        with connect() as con:
            cur = con.execute(
                "INSERT INTO nursery_egg_cartons (label, compartments, notes, created_at) VALUES (?, 12, ?, ?)",
                (label.strip()[:80] or "Paper-Pulp Egg Carton", notes.strip()[:200], now),
            )
            con.execute(
                "INSERT INTO nursery_history (cell_code, plant_name, variety, event_type, detail, created_at) VALUES ('CARTON', '', '', 'Egg carton reused', ?, ?)",
                (f"Logged recycled egg carton: {label.strip()} (12 compartments).", now),
            )
            sustainability = compute_ecoseed_sustainability(con)
        return {"id": cur.lastrowid, "label": label.strip(), "sustainability": sustainability}

    @router.get("/cells/{cell_id}")
    def get_nursery_cell_detail(cell_id: int):
        with connect() as con:
            row = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Nursery cell not found.")
            watering_logs = [dict(r) for r in con.execute("SELECT * FROM nursery_watering_logs WHERE cell_id=? ORDER BY id DESC LIMIT 20", (cell_id,)).fetchall()]
            photos = [dict(r) for r in con.execute("SELECT * FROM nursery_photos WHERE cell_id=? ORDER BY id DESC LIMIT 20", (cell_id,)).fetchall()]
            history = [dict(r) for r in con.execute("SELECT * FROM nursery_history WHERE cell_code=? ORDER BY id DESC LIMIT 20", (row["cell_code"],)).fetchall()]
        photo_comparison = None
        if len(photos) >= 2:
            curr, prev = photos[0], photos[1]
            curr_g = curr.get("green_ratio")
            prev_g = prev.get("green_ratio")
            delta = round(curr_g - prev_g, 1) if curr_g is not None and prev_g is not None else None
            photo_comparison = {
                "previous": prev,
                "current": curr,
                "green_delta_pct": delta,
                "summary": (
                    f"Visible foliage index changed by {'+' if delta >= 0 else ''}{delta}% between {prev['created_at'][:10]} and {curr['created_at'][:10]}."
                    if delta is not None
                    else "Compare previous and current seedling photos side by side."
                ),
                "disclaimer": "Visual photo comparison does not measure exact plant height, biomass, or germination rate.",
            }
        return {
            "cell": _enrich_cell(row),
            "watering_logs": watering_logs,
            "photos": photos,
            "photo_comparison": photo_comparison,
            "history": history,
        }

    @router.post("/cells/{cell_id}/sow")
    def sow_nursery_cell(cell_id: int, payload: SowCellRequest):
        plant_name = payload.plant_name.strip().title()
        if plant_name not in NURSERY_CROPS:
            raise HTTPException(status_code=400, detail=f"Supported nursery crops: {', '.join(NURSERY_CROPS.keys())}.")
        sow_date = (payload.sowing_date or date.today()).isoformat()
        now = utc_now_naive().isoformat()
        with connect() as con:
            row = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Nursery cell not found.")
            con.execute(
                """
                UPDATE nursery_cells
                SET plant_name=?, variety=?, sowing_date=?, germination_status='Seed planted',
                    growth_stage='Sown', health_status='Healthy', last_watered_on=?,
                    watering_count=0, latest_photo_url='', latest_ai_summary='', notes=?, updated_at=?
                WHERE id=?
                """,
                (plant_name, payload.variety.strip(), sow_date, sow_date, payload.notes.strip(), now, cell_id),
            )
            if row["container_type"] == "egg_carton":
                carton_cnt = con.execute("SELECT COUNT(*) AS cnt FROM nursery_egg_cartons").fetchone()["cnt"]
                if carton_cnt == 0:
                    con.execute(
                        "INSERT INTO nursery_egg_cartons (label, compartments, notes, created_at) VALUES (?, 12, ?, ?)",
                        (row["carton_batch"] or "Paper-Pulp Carton #1", "Auto-logged on first egg carton sowing", now),
                    )
            con.execute(
                """
                INSERT INTO nursery_history (cell_code, plant_name, variety, event_type, detail, created_at)
                VALUES (?, ?, ?, 'Seed sown', ?, ?)
                """,
                (row["cell_code"], plant_name, payload.variety.strip(), f"Sowed {plant_name} ({payload.variety.strip() or 'Standard'}) in {row['container_type'].replace('_', ' ')} on {sow_date}.", now),
            )
            updated = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
        return _enrich_cell(updated)

    @router.put("/cells/{cell_id}")
    def update_nursery_cell(cell_id: int, payload: UpdateCellRequest):
        next_status = "Seedling growing" if payload.germination_status == "Growing" else payload.germination_status
        if next_status not in NURSERY_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid germination status.")
        if payload.growth_stage not in GROWTH_STAGES:
            raise HTTPException(status_code=400, detail="Invalid growth stage.")
        now = utc_now_naive().isoformat()
        with connect() as con:
            row = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Nursery cell not found.")
            con.execute(
                """
                UPDATE nursery_cells
                SET germination_status=?, growth_stage=?, health_status=?, notes=?, updated_at=?
                WHERE id=?
                """,
                (next_status, payload.growth_stage, payload.health_status.strip(), payload.notes.strip(), now, cell_id),
            )
            con.execute(
                """
                INSERT INTO nursery_history (cell_code, plant_name, variety, event_type, detail, created_at)
                VALUES (?, ?, ?, 'Stage updated', ?, ?)
                """,
                (row["cell_code"], row["plant_name"], row["variety"], f"Status → {next_status} · Stage → {payload.growth_stage} ({payload.health_status}).", now),
            )
            updated = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
        return _enrich_cell(updated)

    @router.post("/cells/{cell_id}/water")
    def water_nursery_cell(cell_id: int, payload: WaterCellRequest):
        watered_on = (payload.watered_on or date.today()).isoformat()
        now = utc_now_naive().isoformat()
        with connect() as con:
            row = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Nursery cell not found.")
            con.execute(
                """
                INSERT INTO nursery_watering_logs (cell_id, watered_on, amount_note, moisture_observation, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cell_id, watered_on, payload.amount_note.strip(), payload.moisture_observation.strip(), now),
            )
            con.execute(
                "UPDATE nursery_cells SET last_watered_on=?, watering_count=watering_count+1, updated_at=? WHERE id=?",
                (watered_on, now, cell_id),
            )
            con.execute(
                """
                INSERT INTO nursery_history (cell_code, plant_name, variety, event_type, detail, created_at)
                VALUES (?, ?, ?, 'Watered', ?, ?)
                """,
                (row["cell_code"], row["plant_name"], row["variety"], f"Watered on {watered_on} ({payload.amount_note.strip()} · {payload.moisture_observation.strip()}).", now),
            )
            updated = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
        return _enrich_cell(updated)

    @router.post("/cells/{cell_id}/photo")
    async def upload_nursery_photo(
        cell_id: int,
        file: UploadFile = File(...),
        notes: str = Form(default=""),
    ):
        allowed = {"image/jpeg", "image/png", "image/webp"}
        if file.content_type not in allowed:
            raise HTTPException(status_code=400, detail="Upload a JPG, PNG, or WEBP seedling image.")
        content = await file.read(5 * 1024 * 1024 + 1)
        if not content:
            raise HTTPException(status_code=400, detail="The image is empty.")
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Image must be smaller than 5 MB.")

        with connect() as con:
            row = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Nursery cell not found.")

        quality = inspect_image_quality_fn(content)
        if quality.get("warnings"):
            raise HTTPException(status_code=422, detail="Image quality is too low. " + " ".join(quality["warnings"]))
        if not quality.get("is_plant_or_soil", True):
            raise HTTPException(status_code=422, detail="Incorrect image: Please upload a seedling, leaf, or tray soil photo.")

        ext = ".png" if file.content_type == "image/png" else ".webp" if file.content_type == "image/webp" else ".jpg"
        filename = f"nursery_cell_{cell_id}_{uuid.uuid4().hex[:8]}{ext}"
        (NURSERY_UPLOAD_DIR / filename).write_bytes(content)
        photo_url = f"/uploads/{filename}"

        plant_name = (row["plant_name"] or "").strip()
        crop_info = NURSERY_CROPS.get(plant_name, {})
        pred = predict_from_image_fn(content) if quality.get("green_ratio", 0) >= 4.0 else None

        ai_status = "Visual check saved"
        ai_conf = None
        ai_summary = "Seedling photo saved."
        next_health = row["health_status"] or "Healthy"

        if pred:
            ai_conf = pred.get("confidence")
            label = pred.get("disease") or "Uncertain"
            if crop_info.get("ai_disease_supported"):
                ai_status = label
                if "blight" in label.lower() and (ai_conf or 0) >= 55:
                    next_health = "Possible issue"
                    ai_summary = f"AI screening flagged {label} ({ai_conf}%). Isolate seedling tray cell and check moisture/airflow."
                else:
                    ai_summary = f"AI Tomato leaf screening: {label} ({ai_conf}%)."
            else:
                ai_status = f"Screening only ({label})"
                ai_summary = f"Photo saved (green foliage {quality['green_ratio']}%). Note: CNN model is trained on Tomato/Potato leaves only; {plant_name or 'seedling'} check is visual screening only."

        now = utc_now_naive().isoformat()
        green_pct = quality.get("green_ratio")
        with connect() as con:
            prev_photo = con.execute("SELECT * FROM nursery_photos WHERE cell_id=? ORDER BY id DESC LIMIT 1", (cell_id,)).fetchone()
            con.execute(
                """
                INSERT INTO nursery_photos (cell_id, photo_url, growth_stage, green_ratio, ai_status, ai_confidence, ai_summary, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (cell_id, photo_url, row["growth_stage"], green_pct, ai_status, ai_conf, ai_summary, notes.strip(), now),
            )
            con.execute(
                "UPDATE nursery_cells SET latest_photo_url=?, latest_ai_summary=?, health_status=?, updated_at=? WHERE id=?",
                (photo_url, ai_summary, next_health, now, cell_id),
            )
            con.execute(
                """
                INSERT INTO nursery_history (cell_code, plant_name, variety, event_type, detail, created_at)
                VALUES (?, ?, ?, 'Photo & AI check', ?, ?)
                """,
                (row["cell_code"], row["plant_name"], row["variety"], ai_summary, now),
            )
            updated = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
        return {"cell": _enrich_cell(updated), "photo_url": photo_url, "ai_status": ai_status, "ai_confidence": ai_conf, "ai_summary": ai_summary}

    @router.post("/cells/{cell_id}/transfer")
    def transfer_to_vertical_garden(cell_id: int, payload: TransferCellRequest):
        now = utc_now_naive().isoformat()
        with connect() as con:
            cell = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
            if not cell:
                raise HTTPException(status_code=404, detail="Nursery cell not found.")
            if not cell["plant_name"] or cell["germination_status"] == "Empty":
                raise HTTPException(status_code=400, detail="Cell is empty; sow a seed before transferring.")

        with sym_connect_fn() as scon:
            pocket = scon.execute("SELECT * FROM tower_pockets WHERE id=?", (payload.pocket_id,)).fetchone()
            if not pocket:
                raise HTTPException(status_code=404, detail="Selected vertical tower pocket not found.")
            if pocket["crop_name"]:
                raise HTTPException(status_code=400, detail=f"Pocket L{pocket['level_no']}·P{pocket['pocket_no']} already holds {pocket['crop_name']}. Choose an available pocket.")

        plant_display = f"{cell['plant_name']} ({cell['variety']})" if cell["variety"] else f"{cell['plant_name']} (Nursery)"
        planted_on = cell["sowing_date"] or date.today().isoformat()
        with main_connect_fn() as mcon:
            cur = mcon.execute(
                """
                INSERT INTO plants (name, plant_type, planted_on, current_stage, created_at)
                VALUES (?, ?, ?, 'Seedling stage', ?)
                """,
                (plant_display, cell["plant_name"], planted_on, now),
            )
            new_plant_id = cur.lastrowid
            mcon.execute(
                """
                INSERT INTO care_history (plant_id, activity, details, created_at)
                VALUES (?, 'Nursery transplant', ?, ?)
                """,
                (new_plant_id, f"Transferred from Seed Nursery cell {cell['cell_code']} ({cell['growth_stage']}) to Tower L{pocket['level_no']}·P{pocket['pocket_no']}. {payload.notes.strip()}", now),
            )
            if cell["latest_photo_url"]:
                mcon.execute(
                    """
                    INSERT INTO recovery_records (id, plant_id, image_path, note, comparison, metrics_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        uuid.uuid4().hex[:12],
                        new_plant_id,
                        cell["latest_photo_url"],
                        f"Seedling photo from Nursery cell {cell['cell_code']} before tower transplant.",
                        "Nursery baseline before tower transplant",
                        json.dumps({"source": "AI Smart Seed Nursery", "cell_code": cell["cell_code"]}),
                        now,
                    ),
                )

        with sym_connect_fn() as scon:
            scon.execute(
                """
                UPDATE tower_pockets
                SET plant_id=?, crop_name=?, planted_on=?, growth_stage='Seedling stage', health_status=?, notes=?
                WHERE id=?
                """,
                (
                    new_plant_id,
                    cell["plant_name"],
                    date.today().isoformat(),
                    cell["health_status"] or "Healthy",
                    f"From Nursery {cell['cell_code']} · Sowed {planted_on}. {payload.notes.strip()}".strip(),
                    payload.pocket_id,
                ),
            )

        with connect() as con:
            con.execute(
                """
                INSERT INTO nursery_history (cell_code, plant_name, variety, event_type, detail, linked_plant_id, linked_pocket_id, created_at)
                VALUES (?, ?, ?, 'Transplanted to Tower', ?, ?, ?, ?)
                """,
                (
                    cell["cell_code"],
                    cell["plant_name"],
                    cell["variety"],
                    f"Transferred to Tower L{pocket['level_no']}·P{pocket['pocket_no']} & Plant Digital Twin (#{new_plant_id}).",
                    new_plant_id,
                    payload.pocket_id,
                    now,
                ),
            )
            con.execute(
                """
                UPDATE nursery_cells
                SET plant_name='', variety='', sowing_date='', germination_status='Empty',
                    growth_stage='Not sown', health_status='Healthy', last_watered_on='',
                    watering_count=0, latest_photo_url='', latest_ai_summary='', notes='', updated_at=?
                WHERE id=?
                """,
                (now, cell_id),
            )

        return {
            "transferred": True,
            "plant_id": new_plant_id,
            "pocket_id": payload.pocket_id,
            "pocket_label": f"L{pocket['level_no']}·P{pocket['pocket_no']}",
            "message": f"Transferred {plant_display} from {cell['cell_code']} to Tower L{pocket['level_no']}·P{pocket['pocket_no']} and created its Plant Digital Twin.",
        }

    @router.delete("/cells/{cell_id}")
    def clear_nursery_cell(cell_id: int):
        now = utc_now_naive().isoformat()
        with connect() as con:
            row = con.execute("SELECT * FROM nursery_cells WHERE id=?", (cell_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Nursery cell not found.")
            if row["plant_name"]:
                con.execute(
                    """
                    INSERT INTO nursery_history (cell_code, plant_name, variety, event_type, detail, created_at)
                    VALUES (?, ?, ?, 'Cell cleared', ?, ?)
                    """,
                    (row["cell_code"], row["plant_name"], row["variety"], f"Cleared {row['plant_name']} ({row['germination_status']}).", now),
                )
            con.execute(
                """
                UPDATE nursery_cells
                SET plant_name='', variety='', sowing_date='', germination_status='Empty',
                    growth_stage='Not sown', health_status='Healthy', last_watered_on='',
                    watering_count=0, latest_photo_url='', latest_ai_summary='', notes='', updated_at=?
                WHERE id=?
                """,
                (now, cell_id),
            )
        return {"cleared": True, "cell_code": row["cell_code"]}

    return router
