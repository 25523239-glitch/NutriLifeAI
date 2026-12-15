"""Lapisan database SQLite untuk NutriLife AI."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from . import auth
from .config import DB_PATH
from .health import DEFAULT_PROFILE

MAX_FAILED = 5
LOCK_MINUTES = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    failed_count INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    consent_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS food_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date TEXT NOT NULL,
    meal TEXT NOT NULL,
    food_id TEXT NOT NULL,
    food_name TEXT NOT NULL,
    portion REAL NOT NULL DEFAULT 1,
    calories REAL, carbs REAL, protein REAL, fat REAL, sat_fat REAL, sugar REAL, sodium_mg REAL, fiber REAL,
    source TEXT NOT NULL DEFAULT 'manual'
);
CREATE INDEX IF NOT EXISTS idx_food_logs ON food_logs(user_id, log_date);
CREATE TABLE IF NOT EXISTS daily_metrics (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date TEXT NOT NULL,
    water_ml INTEGER,
    sleep_hours REAL,
    weight_kg REAL,
    PRIMARY KEY (user_id, log_date)
);
CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date TEXT NOT NULL,
    activity TEXT NOT NULL,
    minutes REAL NOT NULL,
    kcal_burned REAL NOT NULL,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_activity ON activity_logs(user_id, log_date);
CREATE TABLE IF NOT EXISTS planner_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_date TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT,
    plan_time TEXT,
    ref TEXT,
    done INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'auto'
);
CREATE INDEX IF NOT EXISTS idx_planner ON planner_items(user_id, plan_date);
"""


class AuthError(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


# ---------------------------------------------------------------- pengguna
def create_user(username: str, display_name: str, password: str) -> int:
    username = username.strip().lower()
    pw_hash, salt = auth.hash_password(password)
    now = _now().isoformat()
    try:
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, display_name, password_hash, salt, consent_at, created_at) VALUES (?,?,?,?,?,?)",
                (username, display_name.strip() or username, pw_hash, salt, now, now),
            )
            return int(cur.lastrowid)
    except sqlite3.IntegrityError as exc:
        raise AuthError("Username sudah digunakan.") from exc


def login(username: str, password: str) -> dict:
    username = username.strip().lower()
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            # Kerjakan hashing tetap agar waktu respons tidak membocorkan keberadaan akun.
            auth.hash_password(password)
            raise AuthError("Username atau kata sandi salah.")
        if row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > _now():
            raise AuthError(f"Terlalu banyak percobaan gagal. Coba lagi dalam {LOCK_MINUTES} menit.")
        if not auth.verify_password(password, row["password_hash"], row["salt"]):
            failed = row["failed_count"] + 1
            locked = (_now() + timedelta(minutes=LOCK_MINUTES)).isoformat() if failed >= MAX_FAILED else None
            conn.execute("UPDATE users SET failed_count = ?, locked_until = ? WHERE id = ?", (0 if locked else failed, locked, row["id"]))
            conn.commit()
            raise AuthError("Username atau kata sandi salah.")
        conn.execute("UPDATE users SET failed_count = 0, locked_until = NULL WHERE id = ?", (row["id"],))
        return {"id": row["id"], "username": row["username"], "display_name": row["display_name"]}


def delete_user(user_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


def export_user_data(user_id: int) -> dict:
    with connect() as conn:
        user = conn.execute("SELECT username, display_name, consent_at, created_at FROM users WHERE id = ?", (user_id,)).fetchone()
        data = {"user": dict(user) if user else {}, "profile": get_profile(user_id)}
        for table in ("food_logs", "daily_metrics", "activity_logs", "planner_items"):
            rows = conn.execute(f"SELECT * FROM {table} WHERE user_id = ?", (user_id,)).fetchall()
            data[table] = [dict(r) for r in rows]
    return data


# ------------------------------------------------------------------ profil
def get_profile(user_id: int) -> dict:
    with connect() as conn:
        row = conn.execute("SELECT data FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
    profile = dict(DEFAULT_PROFILE)
    if row:
        profile.update(json.loads(row["data"]))
    return profile


def has_profile(user_id: int) -> bool:
    with connect() as conn:
        return conn.execute("SELECT 1 FROM profiles WHERE user_id = ?", (user_id,)).fetchone() is not None


def save_profile(user_id: int, data: dict) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO profiles (user_id, data, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            (user_id, json.dumps(data), _now().isoformat()),
        )


# ------------------------------------------------------------- catatan makan
def add_food_log(user_id: int, log_date: str, meal: str, food: dict, portion: float, source: str = "manual") -> None:
    p = float(portion)
    with connect() as conn:
        conn.execute(
            "INSERT INTO food_logs (user_id, log_date, meal, food_id, food_name, portion, calories, carbs, protein, fat, sat_fat, sugar, sodium_mg, fiber, source) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                user_id, log_date, meal, food["id"], food["name"], p,
                float(food["calories"]) * p, float(food["carbs"]) * p, float(food["protein"]) * p, float(food["fat"]) * p,
                float(food["sat_fat"]) * p, float(food["sugar"]) * p, float(food["sodium_mg"]) * p, float(food["fiber"]) * p,
                source,
            ),
        )


def get_food_logs(user_id: int, start: str, end: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM food_logs WHERE user_id = ? AND log_date BETWEEN ? AND ? ORDER BY log_date, id",
            (user_id, start, end),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_food_log(user_id: int, log_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM food_logs WHERE id = ? AND user_id = ?", (log_id, user_id))


# ------------------------------------------------------------ metrik harian
def upsert_daily(user_id: int, log_date: str, **fields) -> None:
    allowed = {"water_ml", "sleep_hours", "weight_kg"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    cols = ", ".join(fields)
    marks = ", ".join("?" for _ in fields)
    updates = ", ".join(f"{k} = excluded.{k}" for k in fields)
    with connect() as conn:
        conn.execute(
            f"INSERT INTO daily_metrics (user_id, log_date, {cols}) VALUES (?, ?, {marks}) "
            f"ON CONFLICT(user_id, log_date) DO UPDATE SET {updates}",
            (user_id, log_date, *fields.values()),
        )


def get_daily(user_id: int, start: str, end: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM daily_metrics WHERE user_id = ? AND log_date BETWEEN ? AND ? ORDER BY log_date",
            (user_id, start, end),
        ).fetchall()
    return [dict(r) for r in rows]


def latest_weight(user_id: int) -> float | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT weight_kg FROM daily_metrics WHERE user_id = ? AND weight_kg IS NOT NULL ORDER BY log_date DESC LIMIT 1",
            (user_id,),
        ).fetchone()
    return float(row["weight_kg"]) if row else None


# ------------------------------------------------------------------ aktivitas
def add_activity(user_id: int, log_date: str, activity: str, minutes: float, kcal: float, notes: str = "") -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO activity_logs (user_id, log_date, activity, minutes, kcal_burned, notes) VALUES (?,?,?,?,?,?)",
            (user_id, log_date, activity, minutes, kcal, notes),
        )


def get_activities(user_id: int, start: str, end: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM activity_logs WHERE user_id = ? AND log_date BETWEEN ? AND ? ORDER BY log_date, id",
            (user_id, start, end),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_activity(user_id: int, activity_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM activity_logs WHERE id = ? AND user_id = ?", (activity_id, user_id))


# -------------------------------------------------------------------- planner
def replace_auto_plan(user_id: int, start: str, end: str, items: list[dict]) -> None:
    """Hapus item otomatis pada rentang tanggal lalu simpan rencana baru (item manual tetap)."""
    with connect() as conn:
        conn.execute(
            "DELETE FROM planner_items WHERE user_id = ? AND source = 'auto' AND plan_date BETWEEN ? AND ?",
            (user_id, start, end),
        )
        conn.executemany(
            "INSERT INTO planner_items (user_id, plan_date, category, title, detail, plan_time, ref, source) VALUES (?,?,?,?,?,?,?, 'auto')",
            [(user_id, i["date"], i["category"], i["title"], i.get("detail", ""), i.get("time", ""), i.get("ref", "")) for i in items],
        )


def add_plan_item(user_id: int, plan_date: str, category: str, title: str, detail: str = "", plan_time: str = "") -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO planner_items (user_id, plan_date, category, title, detail, plan_time, ref, source) VALUES (?,?,?,?,?,?, '', 'manual')",
            (user_id, plan_date, category, title, detail, plan_time),
        )


def get_plan_items(user_id: int, start: str, end: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM planner_items WHERE user_id = ? AND plan_date BETWEEN ? AND ? ORDER BY plan_date, COALESCE(NULLIF(plan_time, ''), '99:99'), id",
            (user_id, start, end),
        ).fetchall()
    return [dict(r) for r in rows]


def set_plan_done(user_id: int, item_id: int, done: bool) -> None:
    with connect() as conn:
        conn.execute("UPDATE planner_items SET done = ? WHERE id = ? AND user_id = ?", (1 if done else 0, item_id, user_id))


def delete_plan_item(user_id: int, item_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM planner_items WHERE id = ? AND user_id = ?", (item_id, user_id))
