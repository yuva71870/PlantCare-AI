"""Shared SQLite connection helper and timezone-safe UTC helper."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import os


BACKEND_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("PLANTCARE_DB_PATH", BACKEND_DIR / "plantcare.db"))


class ClosingConnection(sqlite3.Connection):
    """SQLite connection that commits/rolls back and closes on context exit."""

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            return super().__exit__(exc_type, exc_val, exc_tb)
        finally:
            self.close()


def connect(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(db_path, factory=ClosingConnection, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def utc_now_naive() -> datetime:
    """Return current UTC datetime without tzinfo (replaces deprecated datetime.utcnow)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
