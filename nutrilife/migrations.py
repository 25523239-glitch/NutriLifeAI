"""Sistem migrasi skema SQLite berversi, rollback aman, serta utilitas backup & restore."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .exceptions import DataError

LATEST_VERSION = 2


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r[1] == column for r in rows)


def _add_column_if_missing(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
    if not _column_exists(conn, table, column):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


V1_SCHEMA = """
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

V2_TABLES = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, expires_at);

CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);

CREATE TABLE IF NOT EXISTS profile_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    snapshot_json TEXT NOT NULL,
    changed_fields TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_profile_history ON profile_history(user_id, created_at);

CREATE TABLE IF NOT EXISTS target_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    effective_date TEXT NOT NULL,
    targets_json TEXT NOT NULL,
    weight_used_kg REAL,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, effective_date)
);
CREATE INDEX IF NOT EXISTS idx_target_history ON target_history(user_id, effective_date);

CREATE TABLE IF NOT EXISTS health_measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date TEXT NOT NULL,
    measured_at TEXT NOT NULL,
    weight_kg REAL,
    height_cm REAL,
    systolic INTEGER,
    diastolic INTEGER,
    glucose REAL,
    glucose_context TEXT DEFAULT 'puasa',
    cholesterol_total REAL,
    hdl REAL,
    ldl REAL,
    triglycerides REAL,
    heart_rate INTEGER,
    waist_cm REAL,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_health_meas ON health_measurements(user_id, log_date);

CREATE TABLE IF NOT EXISTS food_items (
    id TEXT PRIMARY KEY,
    owner_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    name_en TEXT DEFAULT '',
    aliases TEXT DEFAULT '',
    category TEXT NOT NULL,
    description TEXT DEFAULT '',
    portion_desc TEXT NOT NULL,
    portion_g REAL NOT NULL DEFAULT 100,
    calories REAL NOT NULL,
    carbs REAL NOT NULL,
    protein REAL NOT NULL,
    fat REAL NOT NULL,
    sat_fat REAL NOT NULL DEFAULT 0,
    trans_fat REAL,
    sugar REAL NOT NULL DEFAULT 0,
    added_sugar REAL,
    sodium_mg REAL NOT NULL DEFAULT 0,
    fiber REAL NOT NULL DEFAULT 0,
    cholesterol_mg REAL,
    calcium_mg REAL,
    iron_mg REAL,
    potassium_mg REAL,
    vitamin_c_mg REAL,
    ingredients TEXT DEFAULT '',
    allergens TEXT DEFAULT '',
    may_contain TEXT DEFAULT '',
    halal_status TEXT DEFAULT 'tidak_diketahui',
    vegetarian INTEGER NOT NULL DEFAULT 0,
    vegan INTEGER NOT NULL DEFAULT 0,
    meals TEXT DEFAULT 'makan_siang;makan_malam',
    ml_class TEXT DEFAULT '',
    barcode TEXT DEFAULT '',
    price_idr INTEGER,
    data_source TEXT NOT NULL DEFAULT 'user_input',
    verified_date TEXT,
    confidence_level TEXT DEFAULT 'user_reported',
    data_version TEXT DEFAULT '2.0',
    is_user_created INTEGER NOT NULL DEFAULT 1,
    is_shared INTEGER NOT NULL DEFAULT 0,
    moderation_status TEXT NOT NULL DEFAULT 'private',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_food_items_owner ON food_items(owner_user_id);
CREATE INDEX IF NOT EXISTS idx_food_items_barcode ON food_items(barcode);

CREATE TABLE IF NOT EXISTS workout_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    experience TEXT NOT NULL,
    goal TEXT NOT NULL,
    equipment TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workout_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date TEXT NOT NULL,
    exercise_name TEXT NOT NULL,
    muscle_group TEXT DEFAULT 'umum',
    sets INTEGER NOT NULL DEFAULT 1,
    reps INTEGER NOT NULL DEFAULT 10,
    load_kg REAL NOT NULL DEFAULT 0,
    rest_sec INTEGER NOT NULL DEFAULT 60,
    rpe REAL,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_workout_logs ON workout_logs(user_id, log_date);

CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    servings INTEGER NOT NULL DEFAULT 1,
    prep_minutes INTEGER NOT NULL DEFAULT 20,
    equipment TEXT DEFAULT '',
    steps_json TEXT NOT NULL,
    nutrition_per_serving_json TEXT NOT NULL,
    allergens_json TEXT NOT NULL DEFAULT '[]',
    estimated_cost_idr INTEGER,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recipes_user ON recipes(user_id, created_at);

CREATE TABLE IF NOT EXISTS recipe_ingredients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    food_id TEXT NOT NULL,
    food_name TEXT NOT NULL,
    grams REAL NOT NULL,
    portion_mult REAL NOT NULL DEFAULT 1.0
);

CREATE TABLE IF NOT EXISTS grocery_lists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    start_date TEXT,
    end_date TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS grocery_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    list_id INTEGER NOT NULL REFERENCES grocery_lists(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_name TEXT NOT NULL,
    food_id TEXT DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Lainnya',
    quantity REAL NOT NULL DEFAULT 1,
    unit TEXT NOT NULL DEFAULT 'porsi',
    estimated_price_idr INTEGER,
    store_hint TEXT DEFAULT 'Pasar / Supermarket',
    checked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_grocery_items ON grocery_items(list_id, user_id);

CREATE TABLE IF NOT EXISTS favorites (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    food_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, food_id)
);

CREATE TABLE IF NOT EXISTS search_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    query TEXT NOT NULL,
    filters_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_search_history ON search_history(user_id, created_at);

CREATE TABLE IF NOT EXISTS food_feedback (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    food_id TEXT NOT NULL,
    feedback_type TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, food_id)
);

CREATE TABLE IF NOT EXISTS user_food_prices (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    food_id TEXT NOT NULL,
    price_idr INTEGER NOT NULL,
    unit_desc TEXT DEFAULT '1 porsi',
    location TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, food_id)
);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    schedule_time TEXT NOT NULL,
    days_of_week TEXT NOT NULL DEFAULT '0,1,2,3,4,5,6',
    enabled INTEGER NOT NULL DEFAULT 1,
    snoozed_until TEXT,
    last_done_date TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reminders_user ON reminders(user_id, enabled);

CREATE TABLE IF NOT EXISTS reminder_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reminder_id INTEGER NOT NULL REFERENCES reminders(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    trigger_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    logged_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wearable_connections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'connected_import',
    scopes_json TEXT NOT NULL DEFAULT '[]',
    consent_granted_at TEXT NOT NULL,
    last_sync_at TEXT,
    revoked_at TEXT,
    UNIQUE(user_id, provider)
);

CREATE TABLE IF NOT EXISTS wearable_imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    external_id TEXT NOT NULL,
    log_date TEXT NOT NULL,
    metric_type TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    UNIQUE(user_id, provider, external_id)
);
CREATE INDEX IF NOT EXISTS idx_wearable_imports ON wearable_imports(user_id, log_date);

CREATE TABLE IF NOT EXISTS ai_conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES ai_conversations(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    sources_json TEXT DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_messages ON ai_messages(conversation_id, id);

CREATE TABLE IF NOT EXISTS consent_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consent_type TEXT NOT NULL,
    granted INTEGER NOT NULL,
    policy_version TEXT NOT NULL DEFAULT '2.0',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_consent_user ON consent_records(user_id, consent_type);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL DEFAULT 'user',
    action TEXT NOT NULL,
    target_type TEXT DEFAULT '',
    target_id TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ok',
    metadata_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_logs ON audit_logs(created_at, user_id);

CREATE TABLE IF NOT EXISTS error_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'ERROR',
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_metadata (
    version TEXT PRIMARY KEY,
    architecture TEXT NOT NULL,
    classes_count INTEGER NOT NULL DEFAULT 0,
    metrics_json TEXT DEFAULT '{}',
    checksum_sha256 TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'untrained',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    theme TEXT NOT NULL DEFAULT 'light',
    language TEXT NOT NULL DEFAULT 'id',
    timezone TEXT NOT NULL DEFAULT 'Asia/Jakarta',
    units TEXT NOT NULL DEFAULT 'Metrik (kg, cm, ml)',
    notifications_enabled INTEGER NOT NULL DEFAULT 1,
    quiet_start TEXT DEFAULT '22:00',
    quiet_end TEXT DEFAULT '06:00',
    ai_share_profile INTEGER NOT NULL DEFAULT 1,
    strict_allergen_mode INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);
"""

V2_ROLLBACK_TABLES = [
    "user_preferences", "model_metadata", "error_logs", "audit_logs", "consent_records",
    "ai_messages", "ai_conversations", "wearable_imports", "wearable_connections",
    "reminder_logs", "reminders", "user_food_prices", "food_feedback", "search_history",
    "favorites", "grocery_items", "grocery_lists", "recipe_ingredients", "recipes",
    "workout_logs", "workout_plans", "food_items", "health_measurements",
    "target_history", "profile_history", "password_resets", "sessions",
]


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
        """
    )


def current_version(conn: sqlite3.Connection) -> int:
    _ensure_migrations_table(conn)
    row = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
    return int(row[0]) if row and row[0] is not None else 0


def _apply_v1(conn: sqlite3.Connection) -> None:
    conn.executescript(V1_SCHEMA)


def _apply_v2(conn: sqlite3.Connection) -> None:
    # Kolom tambahan aman pada tabel v1 tanpa menghapus data lama
    _add_column_if_missing(conn, "users", "email", "TEXT")
    _add_column_if_missing(conn, "users", "role", "TEXT NOT NULL DEFAULT 'user'")
    _add_column_if_missing(conn, "users", "hash_algo", "TEXT NOT NULL DEFAULT 'pbkdf2'")
    _add_column_if_missing(conn, "users", "totp_secret", "TEXT")
    _add_column_if_missing(conn, "users", "totp_enabled", "INTEGER NOT NULL DEFAULT 0")
    _add_column_if_missing(conn, "users", "recovery_hashes", "TEXT DEFAULT '[]'")
    _add_column_if_missing(conn, "users", "email_verified", "INTEGER NOT NULL DEFAULT 0")
    _add_column_if_missing(conn, "users", "is_active", "INTEGER NOT NULL DEFAULT 1")
    _add_column_if_missing(conn, "users", "lockout_strikes", "INTEGER NOT NULL DEFAULT 0")
    _add_column_if_missing(conn, "users", "last_login_at", "TEXT")
    _add_column_if_missing(conn, "users", "password_changed_at", "TEXT")

    _add_column_if_missing(conn, "food_logs", "portion_g", "REAL")
    _add_column_if_missing(conn, "food_logs", "data_source", "TEXT DEFAULT 'catalog'")
    _add_column_if_missing(conn, "food_logs", "plan_item_id", "INTEGER")
    _add_column_if_missing(conn, "food_logs", "logged_at", "TEXT")
    _add_column_if_missing(conn, "food_logs", "notes", "TEXT DEFAULT ''")

    _add_column_if_missing(conn, "daily_metrics", "steps", "INTEGER")
    _add_column_if_missing(conn, "daily_metrics", "mood", "TEXT")
    _add_column_if_missing(conn, "daily_metrics", "energy_level", "INTEGER")
    _add_column_if_missing(conn, "daily_metrics", "habits_json", "TEXT DEFAULT '{}'")
    _add_column_if_missing(conn, "daily_metrics", "notes", "TEXT DEFAULT ''")

    _add_column_if_missing(conn, "activity_logs", "intensity", "TEXT DEFAULT 'sedang'")

    _add_column_if_missing(conn, "planner_items", "locked", "INTEGER NOT NULL DEFAULT 0")
    _add_column_if_missing(conn, "planner_items", "portion_json", "TEXT DEFAULT '{}'")
    _add_column_if_missing(conn, "planner_items", "estimated_cost_idr", "INTEGER")
    _add_column_if_missing(conn, "planner_items", "logged_at", "TEXT")
    _add_column_if_missing(conn, "planner_items", "profile_hash", "TEXT DEFAULT ''")

    conn.executescript(V2_TABLES)
    # Indeks idempotency untuk pencatatan item planner (menolak pencatatan ganda)
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_food_logs_plan_idempotent "
        "ON food_logs(user_id, plan_item_id) WHERE plan_item_id IS NOT NULL"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")


MIGRATIONS = [
    (1, "001_initial_baseline", _apply_v1),
    (2, "002_v2_comprehensive_schema", _apply_v2),
]


def run_migrations(conn: sqlite3.Connection) -> list[str]:
    """Jalankan semua migrasi yang belum diterapkan secara berurutan dan idempoten."""
    _ensure_migrations_table(conn)
    cur = current_version(conn)
    applied: list[str] = []
    for ver, name, fn in MIGRATIONS:
        if ver > cur:
            fn(conn)
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, name, applied_at) VALUES (?,?,?)",
                (ver, name, _now_iso()),
            )
            applied.append(name)
    return applied


def rollback_to(conn: sqlite3.Connection, target_version: int) -> list[str]:
    """Rollback tabel tambahan v2 ke versi 1 secara aman tanpa menghapus tabel pengguna v1."""
    _ensure_migrations_table(conn)
    cur = current_version(conn)
    if target_version < 1 or target_version > cur:
        raise DataError(f"Target rollback tidak valid: {target_version} (versi aktif: {cur})")
    rolled: list[str] = []
    if cur >= 2 and target_version < 2:
        conn.execute("DROP INDEX IF EXISTS idx_food_logs_plan_idempotent")
        for tbl in V2_ROLLBACK_TABLES:
            conn.execute(f"DROP TABLE IF EXISTS {tbl}")
        conn.execute("DELETE FROM schema_migrations WHERE version = 2")
        rolled.append("002_v2_comprehensive_schema")
    return rolled


def backup_database(src_path: Path, dst_path: Path) -> Path:
    """Buat backup konsisten menggunakan SQLite Online Backup API."""
    if not src_path.exists():
        raise DataError(f"Database sumber tidak ditemukan: {src_path}")
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(src_path, timeout=15)
    dst = sqlite3.connect(dst_path, timeout=15)
    try:
        src.backup(dst)
        check = dst.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise DataError(f"Backup gagal verifikasi integritas: {check}")
    finally:
        dst.close()
        src.close()
    return dst_path


def restore_database(backup_path: Path, target_path: Path) -> Path:
    """Verifikasi file backup lalu pulihkan ke lokasi database target secara atomik."""
    if not backup_path.exists():
        raise DataError(f"File backup tidak ditemukan: {backup_path}")
    # Verifikasi integritas file backup sebelum menimpa target
    conn = sqlite3.connect(backup_path, timeout=15)
    try:
        res = conn.execute("PRAGMA integrity_check").fetchone()
        if not res or res[0] != "ok":
            raise DataError(f"File backup rusak: {res}")
    finally:
        conn.close()

    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".restore.tmp")
    shutil.copy2(backup_path, tmp_path)
    # Hapus file WAL/SHM lama jika ada agar tidak mencampuri file restore
    for suffix in ("-wal", "-shm"):
        side = Path(str(target_path) + suffix)
        if side.exists():
            side.unlink()
    tmp_path.replace(target_path)
    return target_path
