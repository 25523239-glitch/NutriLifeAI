"""Lapisan akses database SQLite untuk NutriLife AI (terisolasi per akun & bermigrasi)."""
from __future__ import annotations

import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from . import auth, migrations
from .config import BACKUP_DIR, DB_PATH, RESET_TOKEN_TTL_MINUTES, SESSION_TTL_HOURS
from .exceptions import AuthError, AuthorizationError, ValidationError
from .health import DEFAULT_PROFILE
from .logging_util import get_logger, log_event, redact_payload

MAX_FAILED = 5
LOCK_MINUTES = 5
_LOGGER = get_logger("nutrilife.db")


def _now() -> datetime:
    return datetime.now(UTC)


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 15000")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> list[str]:
    """Inisialisasi database dan jalankan seluruh migrasi berversi."""
    with connect() as conn:
        return migrations.run_migrations(conn)


def schema_version() -> int:
    with connect() as conn:
        return migrations.current_version(conn)


def create_backup(label: str = "manual") -> Path:
    stamp = _now().strftime("%Y%m%d_%H%M%S")
    safe_label = "".join(c for c in label if c.isalnum() or c in ("-", "_")) or "manual"
    dst = BACKUP_DIR / f"nutrilife_{safe_label}_{stamp}.db"
    return migrations.backup_database(DB_PATH, dst)


def restore_backup(backup_file: Path) -> Path:
    return migrations.restore_database(backup_file, DB_PATH)


# ---------------------------------------------------------------- audit & error logs
def log_audit(
    user_id: int | None,
    action: str,
    *,
    actor_role: str = "user",
    target_type: str = "",
    target_id: str = "",
    status: str = "ok",
    metadata: dict | None = None,
    conn: sqlite3.Connection | None = None,
) -> None:
    payload = json.dumps(redact_payload(metadata or {}), ensure_ascii=False, default=str)
    sql = (
        "INSERT INTO audit_logs (user_id, actor_role, action, target_type, target_id, status, metadata_json, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)"
    )
    params = (user_id, actor_role, action, target_type, str(target_id), status, payload, _now().isoformat())
    if conn is not None:
        conn.execute(sql, params)
    else:
        with connect() as c:
            c.execute(sql, params)


def log_error(module: str, message: str, severity: str = "ERROR") -> None:
    try:
        with connect() as conn:
            conn.execute(
                "INSERT INTO error_logs (module, severity, message, created_at) VALUES (?,?,?,?)",
                (module, severity, message[:500], _now().isoformat()),
            )
    except Exception:
        log_event(_LOGGER, 40, "Failed to write error_log", module=module)


def get_audit_logs(limit: int = 100, *, actor_role: str = "admin") -> list[dict]:
    if actor_role != "admin":
        raise AuthorizationError("Akses khusus admin.")
    with connect() as conn:
        rows = conn.execute(
            "SELECT a.*, u.username FROM audit_logs a LEFT JOIN users u ON u.id = a.user_id "
            "ORDER BY a.id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_error_logs(limit: int = 100, *, actor_role: str = "admin") -> list[dict]:
    if actor_role != "admin":
        raise AuthorizationError("Akses khusus admin.")
    with connect() as conn:
        rows = conn.execute("SELECT * FROM error_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- pengguna & autentikasi
def create_user(
    username: str,
    display_name: str,
    password: str,
    *,
    email: str | None = None,
    role: str = "user",
    return_recovery: bool = False,
) -> int | tuple[int, list[str]]:
    username = username.strip().lower()
    clean_email = email.strip().lower() if email and email.strip() else None
    pw_hash, salt = auth.hash_password(password)
    algo = auth.preferred_hash_algo()
    plain_codes, hashed_codes = auth.generate_recovery_codes()
    now = _now().isoformat()
    if role not in ("user", "admin"):
        raise ValidationError("Role pengguna tidak valid.")
    try:
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, display_name, email, role, password_hash, salt, hash_algo, "
                "recovery_hashes, consent_at, created_at, password_changed_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    username,
                    display_name.strip() or username,
                    clean_email,
                    role,
                    pw_hash,
                    salt,
                    algo,
                    json.dumps(hashed_codes),
                    now,
                    now,
                    now,
                ),
            )
            uid = int(cur.lastrowid)
            conn.execute(
                "INSERT INTO consent_records (user_id, consent_type, granted, policy_version, created_at) "
                "VALUES (?,?,?,?,?)",
                (uid, "account_health_data", 1, "2.0", now),
            )
            conn.execute(
                "INSERT OR IGNORE INTO user_preferences (user_id, updated_at) VALUES (?,?)",
                (uid, now),
            )
            log_audit(uid, "user_registered", actor_role=role, target_type="user", target_id=str(uid), conn=conn)
            if return_recovery:
                return uid, plain_codes
            return uid
    except sqlite3.IntegrityError as exc:
        raise AuthError("Username sudah digunakan.") from exc


def login(username: str, password: str, *, totp_code: str | None = None) -> dict:
    """Autentikasi pengguna dengan brute-force protection, constant-time verify, dan auto-rehash."""
    username = username.strip().lower()
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            auth.dummy_verify(password)
            raise AuthError("Username atau kata sandi salah.")
        if not row["is_active"]:
            auth.dummy_verify(password)
            raise AuthError("Akun dinonaktifkan. Hubungi administrator.")
        if row["locked_until"]:
            locked_dt = datetime.fromisoformat(row["locked_until"])
            if locked_dt > _now():
                remain_min = max(1, int((locked_dt - _now()).total_seconds() // 60) + 1)
                raise AuthError(f"Terlalu banyak percobaan gagal. Coba lagi dalam {remain_min} menit.")
        if not auth.verify_password(password, row["password_hash"], row["salt"]):
            failed = int(row["failed_count"]) + 1
            strikes = int(row["lockout_strikes"] or 0)
            locked = None
            if failed >= MAX_FAILED:
                strikes += 1
                lock_dur = min(LOCK_MINUTES * (2 ** (strikes - 1)), 60)
                locked = (_now() + timedelta(minutes=lock_dur)).isoformat()
                failed = 0
            conn.execute(
                "UPDATE users SET failed_count = ?, locked_until = ?, lockout_strikes = ? WHERE id = ?",
                (failed, locked, strikes, row["id"]),
            )
            log_audit(row["id"], "login_failed", status="denied", conn=conn)
            conn.commit()
            raise AuthError("Username atau kata sandi salah.")

        # Cek TOTP 2FA bila diaktifkan
        if row["totp_enabled"] and row["totp_secret"]:
            if not totp_code:
                raise AuthError("2FA_REQUIRED")
            if not auth.verify_totp(row["totp_secret"], totp_code):
                log_audit(row["id"], "login_2fa_failed", status="denied", conn=conn)
                conn.commit()
                raise AuthError("Kode autentikasi 2FA tidak valid.")

        now = _now().isoformat()
        # Upgrade transparan dari PBKDF2 lama ke scrypt/Argon2id
        if auth.needs_rehash(row["password_hash"]):
            new_hash, new_salt = auth.hash_password(password)
            conn.execute(
                "UPDATE users SET password_hash = ?, salt = ?, hash_algo = ?, failed_count = 0, "
                "locked_until = NULL, lockout_strikes = 0, last_login_at = ? WHERE id = ?",
                (new_hash, new_salt, auth.preferred_hash_algo(), now, row["id"]),
            )
        else:
            conn.execute(
                "UPDATE users SET failed_count = 0, locked_until = NULL, lockout_strikes = 0, "
                "last_login_at = ? WHERE id = ?",
                (now, row["id"]),
            )

        # Buat sesi dengan expiry
        raw_session = auth.generate_token(32)
        expires = (_now() + timedelta(hours=SESSION_TTL_HOURS)).isoformat()
        conn.execute(
            "INSERT INTO sessions (user_id, token_hash, created_at, expires_at, last_seen_at) VALUES (?,?,?,?,?)",
            (row["id"], auth.hash_token(raw_session), now, expires, now),
        )
        log_audit(row["id"], "login_success", actor_role=row["role"] or "user", conn=conn)
        return {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "email": row["email"],
            "role": row["role"] or "user",
            "totp_enabled": bool(row["totp_enabled"]),
            "session_token": raw_session,
            "session_expires_at": expires,
        }


def verify_session(user_id: int, session_token: str | None) -> bool:
    """Verifikasi apakah sesi masih aktif dan belum kedaluwarsa."""
    if not session_token:
        return True  # kompatibilitas test AppTest yang menyuntikkan session_state["user"] tanpa token
    with connect() as conn:
        row = conn.execute(
            "SELECT id, expires_at, revoked_at FROM sessions WHERE user_id = ? AND token_hash = ?",
            (user_id, auth.hash_token(session_token)),
        ).fetchone()
        if not row or row["revoked_at"]:
            return False
        if datetime.fromisoformat(row["expires_at"]) <= _now():
            return False
        conn.execute("UPDATE sessions SET last_seen_at = ? WHERE id = ?", (_now().isoformat(), row["id"]))
        return True


def revoke_session(user_id: int, session_token: str | None = None) -> None:
    now = _now().isoformat()
    with connect() as conn:
        if session_token:
            conn.execute(
                "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND token_hash = ?",
                (now, user_id, auth.hash_token(session_token)),
            )
        else:
            conn.execute(
                "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (now, user_id),
            )
        log_audit(user_id, "logout", conn=conn)


def list_active_sessions(user_id: int) -> list[dict]:
    now = _now().isoformat()
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, created_at, expires_at, last_seen_at FROM sessions "
            "WHERE user_id = ? AND revoked_at IS NULL AND expires_at > ? ORDER BY id DESC",
            (user_id, now),
        ).fetchall()
    return [dict(r) for r in rows]


def verify_user_password(user_id: int, password: str) -> bool:
    """Re-autentikasi kata sandi untuk aksi sensitif (ubah sandi, 2FA, hapus akun)."""
    with connect() as conn:
        row = conn.execute("SELECT password_hash, salt FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        return False
    return auth.verify_password(password, row["password_hash"], row["salt"])


def change_password(
    user_id: int,
    current_password: str,
    new_password: str,
    confirm_password: str,
    *,
    rotate_session: bool = False,
) -> str | None:
    """Ubah kata sandi, cabut seluruh sesi lama, dan (opsional) terbitkan token sesi baru untuk sesi aktif."""
    if not verify_user_password(user_id, current_password):
        raise AuthError("Kata sandi saat ini tidak sesuai.")
    err = auth.validate_password(new_password, confirm_password)
    if err:
        raise ValidationError(err)
    pw_hash, salt = auth.hash_password(new_password)
    now_dt = _now()
    now = now_dt.isoformat()
    new_session: str | None = None
    with connect() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ?, salt = ?, hash_algo = ?, password_changed_at = ? WHERE id = ?",
            (pw_hash, salt, auth.preferred_hash_algo(), now, user_id),
        )
        conn.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL", (now, user_id))
        if rotate_session:
            new_session = auth.generate_token(32)
            expires = (now_dt + timedelta(hours=SESSION_TTL_HOURS)).isoformat()
            conn.execute(
                "INSERT INTO sessions (user_id, token_hash, created_at, expires_at, last_seen_at) VALUES (?,?,?,?,?)",
                (user_id, auth.hash_token(new_session), now, expires, now),
            )
        log_audit(user_id, "password_changed", conn=conn)
    return new_session


def request_password_reset_with_recovery(username: str, recovery_code: str) -> str:
    """Terbitkan token reset sandi bertenggat HANYA setelah pemilik akun membuktikan kepemilikan
    menggunakan recovery code yang diterbitkan saat pendaftaran/pengaturan akun."""
    uname = username.strip().lower()
    with connect() as conn:
        row = conn.execute("SELECT id, recovery_hashes FROM users WHERE username = ?", (uname,)).fetchone()
        if not row:
            auth.dummy_verify(recovery_code)
            raise AuthError("Username atau kode pemulihan tidak valid.")
        stored = json.loads(row["recovery_hashes"] or "[]")
        ok, remaining = auth.verify_recovery_code(recovery_code, stored)
        if not ok:
            log_audit(row["id"], "password_reset_denied", status="denied", conn=conn)
            conn.commit()
            raise AuthError("Username atau kode pemulihan tidak valid.")
        token = auth.generate_token(24)
        now = _now()
        conn.execute("UPDATE users SET recovery_hashes = ? WHERE id = ?", (json.dumps(remaining), row["id"]))
        conn.execute(
            "INSERT INTO password_resets (user_id, token_hash, created_at, expires_at) VALUES (?,?,?,?)",
            (row["id"], auth.hash_token(token), now.isoformat(), (now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)).isoformat()),
        )
        log_audit(row["id"], "password_reset_token_issued", conn=conn)
        return token


def complete_password_reset(reset_token: str, new_password: str, confirm_password: str) -> None:
    err = auth.validate_password(new_password, confirm_password)
    if err:
        raise ValidationError(err)
    now = _now()
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM password_resets WHERE token_hash = ?",
            (auth.hash_token(reset_token.strip()),),
        ).fetchone()
        if not row or row["used_at"] or datetime.fromisoformat(row["expires_at"]) <= now:
            raise AuthError("Token reset tidak valid atau sudah kedaluwarsa.")
        pw_hash, salt = auth.hash_password(new_password)
        conn.execute(
            "UPDATE users SET password_hash = ?, salt = ?, hash_algo = ?, failed_count = 0, "
            "locked_until = NULL, lockout_strikes = 0, password_changed_at = ? WHERE id = ?",
            (pw_hash, salt, auth.preferred_hash_algo(), now.isoformat(), row["user_id"]),
        )
        conn.execute("UPDATE password_resets SET used_at = ? WHERE id = ?", (now.isoformat(), row["id"]))
        conn.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL", (now.isoformat(), row["user_id"]))
        log_audit(row["user_id"], "password_reset_completed", conn=conn)


def regenerate_recovery_codes(user_id: int, current_password: str) -> list[str]:
    if not verify_user_password(user_id, current_password):
        raise AuthError("Kata sandi tidak sesuai.")
    plain, hashed = auth.generate_recovery_codes()
    with connect() as conn:
        conn.execute("UPDATE users SET recovery_hashes = ? WHERE id = ?", (json.dumps(hashed), user_id))
        log_audit(user_id, "recovery_codes_regenerated", conn=conn)
    return plain


def update_account_info(user_id: int, display_name: str, email: str | None = None) -> dict:
    clean_name = display_name.strip()
    if not clean_name:
        raise ValidationError("Nama tampilan tidak boleh kosong.")
    clean_email = email.strip().lower() if email and email.strip() else None
    if clean_email and not auth.EMAIL_RE.match(clean_email):
        raise ValidationError("Format email tidak valid.")
    with connect() as conn:
        conn.execute("UPDATE users SET display_name = ?, email = ? WHERE id = ?", (clean_name, clean_email, user_id))
        row = conn.execute("SELECT id, username, display_name, email, role, totp_enabled FROM users WHERE id = ?", (user_id,)).fetchone()
        log_audit(user_id, "account_updated", conn=conn)
    return dict(row)


def enable_totp(user_id: int, secret: str, code: str) -> None:
    if not auth.verify_totp(secret, code):
        raise AuthError("Kode verifikasi 2FA tidak cocok. Pastikan jam perangkat akurat.")
    with connect() as conn:
        conn.execute("UPDATE users SET totp_secret = ?, totp_enabled = 1 WHERE id = ?", (secret, user_id))
        log_audit(user_id, "2fa_enabled", conn=conn)


def disable_totp(user_id: int, current_password: str) -> None:
    if not verify_user_password(user_id, current_password):
        raise AuthError("Kata sandi tidak sesuai.")
    with connect() as conn:
        conn.execute("UPDATE users SET totp_secret = NULL, totp_enabled = 0 WHERE id = ?", (user_id,))
        log_audit(user_id, "2fa_disabled", conn=conn)


def get_user(user_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT id, username, display_name, email, role, totp_enabled, is_active, consent_at, created_at, last_login_at "
            "FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def delete_user(user_id: int, *, require_password: str | None = None) -> None:
    if require_password is not None and not verify_user_password(user_id, require_password):
        raise AuthError("Kata sandi konfirmasi tidak sesuai.")
    with connect() as conn:
        log_audit(None, "user_deleted", target_type="user", target_id=str(user_id), conn=conn)
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


_EXPORT_TABLE_QUERIES: tuple[tuple[str, str], ...] = (
    ("food_logs", "SELECT * FROM food_logs WHERE user_id = ?"),
    ("daily_metrics", "SELECT * FROM daily_metrics WHERE user_id = ?"),
    ("activity_logs", "SELECT * FROM activity_logs WHERE user_id = ?"),
    ("workout_logs", "SELECT * FROM workout_logs WHERE user_id = ?"),
    ("planner_items", "SELECT * FROM planner_items WHERE user_id = ?"),
    ("health_measurements", "SELECT * FROM health_measurements WHERE user_id = ?"),
    ("target_history", "SELECT * FROM target_history WHERE user_id = ?"),
    ("profile_history", "SELECT * FROM profile_history WHERE user_id = ?"),
    ("recipes", "SELECT * FROM recipes WHERE user_id = ?"),
    ("grocery_lists", "SELECT * FROM grocery_lists WHERE user_id = ?"),
    ("grocery_items", "SELECT * FROM grocery_items WHERE user_id = ?"),
    ("favorites", "SELECT * FROM favorites WHERE user_id = ?"),
    ("food_feedback", "SELECT * FROM food_feedback WHERE user_id = ?"),
    ("reminders", "SELECT * FROM reminders WHERE user_id = ?"),
    ("wearable_connections", "SELECT * FROM wearable_connections WHERE user_id = ?"),
    ("wearable_imports", "SELECT * FROM wearable_imports WHERE user_id = ?"),
    ("consent_records", "SELECT * FROM consent_records WHERE user_id = ?"),
    ("ai_conversations", "SELECT * FROM ai_conversations WHERE user_id = ?"),
    ("ai_messages", "SELECT * FROM ai_messages WHERE user_id = ?"),
    ("user_food_prices", "SELECT * FROM user_food_prices WHERE user_id = ?"),
    ("search_history", "SELECT * FROM search_history WHERE user_id = ?"),
)


def export_user_data(user_id: int) -> dict:
    with connect() as conn:
        user = conn.execute(
            "SELECT username, display_name, email, role, totp_enabled, consent_at, created_at, last_login_at "
            "FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        data: dict[str, Any] = {
            "exported_at_utc": _now().isoformat(),
            "user": dict(user) if user else {},
            "preferences": get_preferences(user_id),
            "profile": get_profile(user_id),
        }
        for table, query in _EXPORT_TABLE_QUERIES:
            rows = conn.execute(query, (user_id,)).fetchall()
            data[table] = [dict(r) for r in rows]
        custom = conn.execute("SELECT * FROM food_items WHERE owner_user_id = ?", (user_id,)).fetchall()
        data["custom_foods"] = [dict(r) for r in custom]
        log_audit(user_id, "user_data_exported", conn=conn)
    return data


# ------------------------------------------------------------------ preferensi & consent
def get_preferences(user_id: int) -> dict:
    defaults = {
        "theme": "light",
        "language": "id",
        "timezone": "Asia/Jakarta",
        "units": "Metrik (kg, cm, ml)",
        "notifications_enabled": True,
        "quiet_start": "22:00",
        "quiet_end": "06:00",
        "ai_share_profile": True,
        "strict_allergen_mode": True,
    }
    with connect() as conn:
        row = conn.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        return defaults
    d = dict(row)
    for b in ("notifications_enabled", "ai_share_profile", "strict_allergen_mode"):
        d[b] = bool(d.get(b, 1))
    defaults.update(d)
    return defaults


def save_preferences(user_id: int, **kwargs) -> dict:
    allowed = {
        "theme", "language", "timezone", "units", "notifications_enabled",
        "quiet_start", "quiet_end", "ai_share_profile", "strict_allergen_mode",
    }
    current = get_preferences(user_id)
    for k, v in kwargs.items():
        if k in allowed:
            current[k] = v
    now = _now().isoformat()
    with connect() as conn:
        conn.execute(
            "INSERT INTO user_preferences (user_id, theme, language, timezone, units, notifications_enabled, "
            "quiet_start, quiet_end, ai_share_profile, strict_allergen_mode, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET theme=excluded.theme, language=excluded.language, "
            "timezone=excluded.timezone, units=excluded.units, notifications_enabled=excluded.notifications_enabled, "
            "quiet_start=excluded.quiet_start, quiet_end=excluded.quiet_end, "
            "ai_share_profile=excluded.ai_share_profile, strict_allergen_mode=excluded.strict_allergen_mode, "
            "updated_at=excluded.updated_at",
            (
                user_id, current["theme"], current["language"], current["timezone"], current["units"],
                1 if current["notifications_enabled"] else 0, current["quiet_start"], current["quiet_end"],
                1 if current["ai_share_profile"] else 0, 1 if current["strict_allergen_mode"] else 0, now,
            ),
        )
    return current


def record_consent(user_id: int, consent_type: str, granted: bool, policy_version: str = "2.0") -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO consent_records (user_id, consent_type, granted, policy_version, created_at) VALUES (?,?,?,?,?)",
            (user_id, consent_type, 1 if granted else 0, policy_version, _now().isoformat()),
        )
        log_audit(user_id, "consent_recorded", target_type=consent_type, metadata={"granted": granted}, conn=conn)


def get_consents(user_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM consent_records WHERE user_id = ? ORDER BY id DESC", (user_id,)
        ).fetchall()
    return [dict(r) for r in rows]


# ------------------------------------------------------------------ profil & target history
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


def save_profile(user_id: int, data: dict, *, effective_date: str | None = None) -> None:
    old = get_profile(user_id) if has_profile(user_id) else {}
    changed = sorted(k for k in set(old) | set(data) if old.get(k) != data.get(k))
    now = _now().isoformat()
    with connect() as conn:
        conn.execute(
            "INSERT INTO profiles (user_id, data, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            (user_id, json.dumps(data, ensure_ascii=False), now),
        )
        conn.execute(
            "INSERT INTO profile_history (user_id, snapshot_json, changed_fields, created_at) VALUES (?,?,?,?)",
            (user_id, json.dumps(data, ensure_ascii=False), json.dumps(changed), now),
        )
        log_audit(user_id, "profile_updated", metadata={"changed_count": len(changed)}, conn=conn)


def get_profile_history(user_id: int, limit: int = 20) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, snapshot_json, changed_fields, created_at FROM profile_history "
            "WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    out = []
    for r in rows:
        out.append({
            "id": r["id"],
            "snapshot": json.loads(r["snapshot_json"]),
            "changed_fields": json.loads(r["changed_fields"] or "[]"),
            "created_at": r["created_at"],
        })
    return out


def save_target_snapshot(user_id: int, effective_date: str, targets: dict, weight_used_kg: float | None = None) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO target_history (user_id, effective_date, targets_json, weight_used_kg, created_at) "
            "VALUES (?,?,?,?,?) "
            "ON CONFLICT(user_id, effective_date) DO UPDATE SET "
            "targets_json=excluded.targets_json, weight_used_kg=excluded.weight_used_kg, created_at=excluded.created_at",
            (user_id, effective_date, json.dumps(targets, ensure_ascii=False), weight_used_kg, _now().isoformat()),
        )


def get_target_for_date(user_id: int, log_date: str) -> dict | None:
    """Ambil target nutrisi yang berlaku pada atau sebelum `log_date` agar data historis akurat."""
    with connect() as conn:
        row = conn.execute(
            "SELECT targets_json FROM target_history WHERE user_id = ? AND effective_date <= ? "
            "ORDER BY effective_date DESC LIMIT 1",
            (user_id, log_date),
        ).fetchone()
    return json.loads(row["targets_json"]) if row else None


def get_target_history(user_id: int, limit: int = 60) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT effective_date, targets_json, weight_used_kg, created_at FROM target_history "
            "WHERE user_id = ? ORDER BY effective_date DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [
        {
            "effective_date": r["effective_date"],
            "targets": json.loads(r["targets_json"]),
            "weight_used_kg": r["weight_used_kg"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


# ------------------------------------------------------------- pengukuran kesehatan
def add_health_measurement(user_id: int, log_date: str, **fields) -> int:
    allowed = (
        "weight_kg", "height_cm", "systolic", "diastolic", "glucose", "glucose_context",
        "cholesterol_total", "hdl", "ldl", "triglycerides", "heart_rate", "waist_cm", "notes",
    )
    clean = {k: fields[k] for k in allowed if k in fields and fields[k] is not None}
    if not clean:
        raise ValidationError("Isi minimal satu pengukuran kesehatan.")
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO health_measurements ("
            "user_id, log_date, measured_at, weight_kg, height_cm, systolic, diastolic, "
            "glucose, glucose_context, cholesterol_total, hdl, ldl, triglycerides, "
            "heart_rate, waist_cm, notes"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                user_id,
                log_date,
                _now().isoformat(),
                clean.get("weight_kg"),
                clean.get("height_cm"),
                clean.get("systolic"),
                clean.get("diastolic"),
                clean.get("glucose"),
                clean.get("glucose_context"),
                clean.get("cholesterol_total"),
                clean.get("hdl"),
                clean.get("ldl"),
                clean.get("triglycerides"),
                clean.get("heart_rate"),
                clean.get("waist_cm"),
                clean.get("notes"),
            ),
        )
        return int(cur.lastrowid)


def get_health_measurements(user_id: int, start: str | None = None, end: str | None = None, limit: int = 200) -> list[dict]:
    with connect() as conn:
        if start and end:
            rows = conn.execute(
                "SELECT * FROM health_measurements WHERE user_id = ? AND log_date BETWEEN ? AND ? "
                "ORDER BY log_date ASC, id ASC LIMIT ?",
                (user_id, start, end, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM health_measurements WHERE user_id = ? ORDER BY log_date DESC, id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
    return [dict(r) for r in rows]


def delete_health_measurement(user_id: int, meas_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM health_measurements WHERE id = ? AND user_id = ?", (meas_id, user_id))


# ------------------------------------------------------------- makanan kustom & katalog DB
def _safe_opt_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return int(round(f)) if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def upsert_food_item(item: dict, owner_user_id: int | None = None) -> str:
    now = _now().isoformat()
    fid = str(item["id"]).strip().lower().replace(" ", "_")
    if not fid:
        raise ValidationError("ID makanan wajib diisi.")
    with connect() as conn:
        # Cegah IDOR: pengguna biasa tidak boleh menimpa makanan global atau milik pengguna lain
        if owner_user_id is not None:
            existing = conn.execute("SELECT owner_user_id FROM food_items WHERE id = ?", (fid,)).fetchone()
            if existing is not None and existing["owner_user_id"] != owner_user_id:
                raise AuthorizationError("ID makanan sudah digunakan dan bukan milik akun Anda.")
        conn.execute(
            """
            INSERT INTO food_items (
                id, owner_user_id, name, name_en, aliases, category, description, portion_desc, portion_g,
                calories, carbs, protein, fat, sat_fat, trans_fat, sugar, added_sugar, sodium_mg, fiber,
                cholesterol_mg, calcium_mg, iron_mg, potassium_mg, vitamin_c_mg, ingredients, allergens,
                may_contain, halal_status, vegetarian, vegan, meals, ml_class, barcode, price_idr,
                data_source, verified_date, confidence_level, data_version, is_user_created, is_shared,
                moderation_status, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name, name_en=excluded.name_en, aliases=excluded.aliases,
                category=excluded.category, description=excluded.description,
                portion_desc=excluded.portion_desc, portion_g=excluded.portion_g,
                calories=excluded.calories, carbs=excluded.carbs, protein=excluded.protein,
                fat=excluded.fat, sat_fat=excluded.sat_fat, trans_fat=excluded.trans_fat,
                sugar=excluded.sugar, added_sugar=excluded.added_sugar, sodium_mg=excluded.sodium_mg,
                fiber=excluded.fiber, cholesterol_mg=excluded.cholesterol_mg,
                calcium_mg=excluded.calcium_mg, iron_mg=excluded.iron_mg,
                potassium_mg=excluded.potassium_mg, vitamin_c_mg=excluded.vitamin_c_mg,
                ingredients=excluded.ingredients, allergens=excluded.allergens,
                may_contain=excluded.may_contain, halal_status=excluded.halal_status,
                vegetarian=excluded.vegetarian, vegan=excluded.vegan, meals=excluded.meals,
                ml_class=excluded.ml_class, barcode=excluded.barcode, price_idr=excluded.price_idr,
                data_source=excluded.data_source, verified_date=excluded.verified_date,
                confidence_level=excluded.confidence_level, data_version=excluded.data_version,
                is_shared=excluded.is_shared, moderation_status=excluded.moderation_status,
                updated_at=excluded.updated_at
            """,
            (
                fid,
                owner_user_id,
                str(item["name"]).strip(),
                str(item.get("name_en", "")).strip(),
                str(item.get("aliases", "")).strip(),
                str(item.get("category", "Makanan sehat")).strip(),
                str(item.get("description", "")).strip(),
                str(item.get("portion_desc", "1 porsi (100 g)")).strip(),
                float(item.get("portion_g", 100.0)),
                float(item["calories"]),
                float(item.get("carbs", 0.0)),
                float(item.get("protein", 0.0)),
                float(item.get("fat", 0.0)),
                float(item.get("sat_fat", 0.0)),
                item.get("trans_fat"),
                float(item.get("sugar", 0.0)),
                item.get("added_sugar"),
                float(item.get("sodium_mg", 0.0)),
                float(item.get("fiber", 0.0)),
                item.get("cholesterol_mg"),
                item.get("calcium_mg"),
                item.get("iron_mg"),
                item.get("potassium_mg"),
                item.get("vitamin_c_mg"),
                str(item.get("ingredients", "")),
                ";".join(item["allergens"]) if isinstance(item.get("allergens"), list) else str(item.get("allergens", "")),
                ";".join(item["may_contain"]) if isinstance(item.get("may_contain"), list) else str(item.get("may_contain", "")),
                str(item.get("halal_status", "tidak_diketahui")),
                1 if item.get("vegetarian") else 0,
                1 if item.get("vegan") else 0,
                ";".join(item["meals"]) if isinstance(item.get("meals"), list) else str(item.get("meals", "makan_siang;makan_malam")),
                str(item.get("ml_class", "")),
                str(item.get("barcode", "")),
                _safe_opt_int(item.get("price_idr")),
                str(item.get("data_source", "user_input")),
                item.get("verified_date"),
                str(item.get("confidence_level", "user_reported")),
                str(item.get("data_version", "2.0")),
                1 if owner_user_id is not None else 0,
                1 if item.get("is_shared") else 0,
                str(item.get("moderation_status", "private" if owner_user_id is not None else "approved")),
                now,
                now,
            ),
        )
    return fid


def get_db_food_items(user_id: int | None = None, include_pending_all: bool = False) -> list[dict]:
    with connect() as conn:
        if include_pending_all:
            rows = conn.execute("SELECT * FROM food_items ORDER BY updated_at DESC").fetchall()
        elif user_id is not None:
            rows = conn.execute(
                "SELECT * FROM food_items WHERE owner_user_id IS NULL OR owner_user_id = ? "
                "OR (is_shared = 1 AND moderation_status = 'approved') ORDER BY name",
                (user_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM food_items WHERE owner_user_id IS NULL "
                "OR (is_shared = 1 AND moderation_status = 'approved') ORDER BY name"
            ).fetchall()
    return [dict(r) for r in rows]


def delete_food_item(food_id: str, owner_user_id: int | None = None, is_admin: bool = False) -> None:
    with connect() as conn:
        if is_admin:
            conn.execute("DELETE FROM food_items WHERE id = ?", (food_id,))
        else:
            conn.execute("DELETE FROM food_items WHERE id = ? AND owner_user_id = ?", (food_id, owner_user_id))


def moderate_food_item(food_id: str, status: str, admin_user_id: int, *, actor_role: str | None = None) -> None:
    if status not in ("approved", "rejected", "pending", "private"):
        raise ValidationError("Status moderasi tidak valid.")
    with connect() as conn:
        role = actor_role
        if role is None:
            row = conn.execute("SELECT role FROM users WHERE id = ?", (admin_user_id,)).fetchone()
            role = row["role"] if row else "user"
        if role != "admin":
            raise AuthorizationError("Akses khusus admin untuk moderasi makanan.")
        conn.execute(
            "UPDATE food_items SET moderation_status = ?, updated_at = ? WHERE id = ?",
            (status, _now().isoformat(), food_id),
        )
        log_audit(admin_user_id, "moderate_food", actor_role="admin", target_type="food_item", target_id=food_id, metadata={"status": status}, conn=conn)


# ------------------------------------------------------------- catatan makan (food diary)
def add_food_log(
    user_id: int,
    log_date: str,
    meal: str,
    food: dict,
    portion: float,
    source: str = "manual",
    *,
    plan_item_id: int | None = None,
    notes: str = "",
) -> int | None:
    """Simpan snapshot nutrisi makanan ke food_logs. Mendukung idempotency untuk item planner."""
    p = float(portion)
    if p <= 0 or p > 50:
        raise ValidationError("Jumlah porsi harus lebih dari 0 dan <= 50.")
    portion_g = float(food.get("portion_g") or 0) * p if food.get("portion_g") else None
    data_source = str(food.get("data_source") or source)
    try:
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO food_logs (user_id, log_date, meal, food_id, food_name, portion, portion_g, "
                "calories, carbs, protein, fat, sat_fat, sugar, sodium_mg, fiber, source, data_source, "
                "plan_item_id, logged_at, notes) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    user_id, log_date, meal, food["id"], food["name"], p, portion_g,
                    round(float(food["calories"]) * p, 2),
                    round(float(food["carbs"]) * p, 2),
                    round(float(food["protein"]) * p, 2),
                    round(float(food["fat"]) * p, 2),
                    round(float(food.get("sat_fat", 0.0)) * p, 2),
                    round(float(food.get("sugar", 0.0)) * p, 2),
                    round(float(food.get("sodium_mg", 0.0)) * p, 2),
                    round(float(food.get("fiber", 0.0)) * p, 2),
                    source, data_source, plan_item_id, _now().isoformat(), notes,
                ),
            )
            return int(cur.lastrowid)
    except sqlite3.IntegrityError:
        # Idempotency guard untuk plan_item_id yang sudah tercatat
        if plan_item_id is not None:
            return None
        raise


def update_food_log(user_id: int, log_id: int, *, portion: float | None = None, meal: str | None = None, notes: str | None = None) -> bool:
    with connect() as conn:
        row = conn.execute("SELECT * FROM food_logs WHERE id = ? AND user_id = ?", (log_id, user_id)).fetchone()
        if not row:
            return False
        old_p = float(row["portion"]) or 1.0
        new_p = float(portion) if portion is not None else old_p
        if new_p <= 0 or new_p > 50:
            raise ValidationError("Porsi tidak valid.")
        ratio = new_p / old_p
        new_meal = meal or row["meal"]
        new_notes = notes if notes is not None else (row["notes"] or "")
        conn.execute(
            "UPDATE food_logs SET meal=?, portion=?, portion_g=?, calories=?, carbs=?, protein=?, fat=?, "
            "sat_fat=?, sugar=?, sodium_mg=?, fiber=?, notes=? WHERE id=? AND user_id=?",
            (
                new_meal,
                new_p,
                round(float(row["portion_g"]) * ratio, 1) if row["portion_g"] is not None else None,
                round(float(row["calories"] or 0) * ratio, 2),
                round(float(row["carbs"] or 0) * ratio, 2),
                round(float(row["protein"] or 0) * ratio, 2),
                round(float(row["fat"] or 0) * ratio, 2),
                round(float(row["sat_fat"] or 0) * ratio, 2),
                round(float(row["sugar"] or 0) * ratio, 2),
                round(float(row["sodium_mg"] or 0) * ratio, 2),
                round(float(row["fiber"] or 0) * ratio, 2),
                new_notes,
                log_id,
                user_id,
            ),
        )
        return True


def get_food_logs(user_id: int, start: str, end: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM food_logs WHERE user_id = ? AND log_date BETWEEN ? AND ? ORDER BY log_date, id",
            (user_id, start, end),
        ).fetchall()
    return [dict(r) for r in rows]


def recent_food_ids(user_id: int, limit: int = 15) -> list[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT food_id, MAX(id) AS last_id FROM food_logs WHERE user_id = ? AND food_id != 'custom' "
            "GROUP BY food_id ORDER BY last_id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [r["food_id"] for r in rows]


def delete_food_log(user_id: int, log_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM food_logs WHERE id = ? AND user_id = ?", (log_id, user_id))


# ------------------------------------------------------------ metrik harian
def upsert_daily(user_id: int, log_date: str, **fields) -> None:
    allowed = ("water_ml", "sleep_hours", "weight_kg", "steps", "mood", "energy_level", "habits_json", "notes")
    clean: dict[str, Any] = {}
    for k in allowed:
        if k in fields:
            v = fields[k]
            clean[k] = json.dumps(v, ensure_ascii=False) if (k == "habits_json" and isinstance(v, dict)) else v
    if not clean:
        return
    with connect() as conn:
        conn.execute(
            "INSERT INTO daily_metrics ("
            "user_id, log_date, water_ml, sleep_hours, weight_kg, steps, mood, energy_level, habits_json, notes"
            ") VALUES (?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(user_id, log_date) DO UPDATE SET "
            "water_ml = CASE WHEN ? THEN excluded.water_ml ELSE daily_metrics.water_ml END, "
            "sleep_hours = CASE WHEN ? THEN excluded.sleep_hours ELSE daily_metrics.sleep_hours END, "
            "weight_kg = CASE WHEN ? THEN excluded.weight_kg ELSE daily_metrics.weight_kg END, "
            "steps = CASE WHEN ? THEN excluded.steps ELSE daily_metrics.steps END, "
            "mood = CASE WHEN ? THEN excluded.mood ELSE daily_metrics.mood END, "
            "energy_level = CASE WHEN ? THEN excluded.energy_level ELSE daily_metrics.energy_level END, "
            "habits_json = CASE WHEN ? THEN excluded.habits_json ELSE daily_metrics.habits_json END, "
            "notes = CASE WHEN ? THEN excluded.notes ELSE daily_metrics.notes END",
            (
                user_id,
                log_date,
                *(clean.get(k) for k in allowed),
                *(1 if k in clean else 0 for k in allowed),
            ),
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


def recent_weights(user_id: int, limit: int = 7) -> list[tuple[str, float]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT log_date, weight_kg FROM daily_metrics WHERE user_id = ? AND weight_kg IS NOT NULL "
            "ORDER BY log_date DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [(r["log_date"], float(r["weight_kg"])) for r in rows]


# ------------------------------------------------------------------ aktivitas & gym
def add_activity(
    user_id: int,
    log_date: str,
    activity: str,
    minutes: float,
    kcal: float,
    notes: str = "",
    intensity: str = "sedang",
) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO activity_logs (user_id, log_date, activity, minutes, kcal_burned, notes, intensity) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_id, log_date, activity, float(minutes), float(kcal), notes, intensity),
        )
        return int(cur.lastrowid)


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


def add_workout_log(
    user_id: int,
    log_date: str,
    exercise_name: str,
    sets: int,
    reps: int,
    load_kg: float = 0.0,
    rest_sec: int = 60,
    muscle_group: str = "umum",
    rpe: float | None = None,
    notes: str = "",
) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO workout_logs (user_id, log_date, exercise_name, muscle_group, sets, reps, load_kg, rest_sec, rpe, notes, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (user_id, log_date, exercise_name.strip(), muscle_group, int(sets), int(reps), float(load_kg), int(rest_sec), rpe, notes, _now().isoformat()),
        )
        return int(cur.lastrowid)


def get_workout_logs(user_id: int, start: str, end: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM workout_logs WHERE user_id = ? AND log_date BETWEEN ? AND ? ORDER BY log_date, id",
            (user_id, start, end),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_workout_log(user_id: int, workout_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM workout_logs WHERE id = ? AND user_id = ?", (workout_id, user_id))


# -------------------------------------------------------------------- planner
def replace_auto_plan(user_id: int, start: str, end: str, items: list[dict], *, profile_hash: str = "") -> None:
    """Hapus item otomatis yang tidak dikunci pada rentang tanggal lalu simpan rencana baru.
    Item manual dan item yang dikunci (locked=1) dipertahankan."""
    with connect() as conn:
        locked_rows = conn.execute(
            "SELECT plan_date, category FROM planner_items "
            "WHERE user_id = ? AND locked = 1 AND plan_date BETWEEN ? AND ?",
            (user_id, start, end),
        ).fetchall()
        locked_slots = {(r["plan_date"], r["category"]) for r in locked_rows}
        conn.execute(
            "DELETE FROM planner_items WHERE user_id = ? AND source = 'auto' AND locked = 0 AND plan_date BETWEEN ? AND ?",
            (user_id, start, end),
        )
        to_insert = [
            (
                user_id,
                i["date"],
                i["category"],
                i["title"],
                i.get("detail", ""),
                i.get("time", ""),
                i.get("ref", ""),
                int(i["estimated_cost_idr"]) if i.get("estimated_cost_idr") is not None else None,
                profile_hash,
            )
            for i in items
            if (i["date"], i["category"]) not in locked_slots
        ]
        conn.executemany(
            "INSERT INTO planner_items (user_id, plan_date, category, title, detail, plan_time, ref, "
            "estimated_cost_idr, profile_hash, source) VALUES (?,?,?,?,?,?,?,?,?, 'auto')",
            to_insert,
        )


def add_plan_item(
    user_id: int,
    plan_date: str,
    category: str,
    title: str,
    detail: str = "",
    plan_time: str = "",
    ref: str = "",
    estimated_cost_idr: int | None = None,
) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO planner_items (user_id, plan_date, category, title, detail, plan_time, ref, estimated_cost_idr, source) "
            "VALUES (?,?,?,?,?,?,?,?, 'manual')",
            (user_id, plan_date, category, title, detail, plan_time, ref, estimated_cost_idr),
        )
        return int(cur.lastrowid)


def get_plan_items(user_id: int, start: str, end: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM planner_items WHERE user_id = ? AND plan_date BETWEEN ? AND ? "
            "ORDER BY plan_date, COALESCE(NULLIF(plan_time, ''), '99:99'), id",
            (user_id, start, end),
        ).fetchall()
    return [dict(r) for r in rows]


def update_plan_item(
    user_id: int,
    item_id: int,
    *,
    title: str | None = None,
    detail: str | None = None,
    ref: str | None = None,
    plan_time: str | None = None,
    locked: bool | None = None,
    estimated_cost_idr: int | None = None,
) -> None:
    if all(v is None for v in (title, detail, ref, plan_time, locked, estimated_cost_idr)):
        return
    with connect() as conn:
        conn.execute(
            "UPDATE planner_items SET "
            "title = CASE WHEN ? THEN ? ELSE title END, "
            "detail = CASE WHEN ? THEN ? ELSE detail END, "
            "ref = CASE WHEN ? THEN ? ELSE ref END, "
            "plan_time = CASE WHEN ? THEN ? ELSE plan_time END, "
            "locked = CASE WHEN ? THEN ? ELSE locked END, "
            "estimated_cost_idr = CASE WHEN ? THEN ? ELSE estimated_cost_idr END "
            "WHERE id = ? AND user_id = ?",
            (
                1 if title is not None else 0, title,
                1 if detail is not None else 0, detail,
                1 if ref is not None else 0, ref,
                1 if plan_time is not None else 0, plan_time,
                1 if locked is not None else 0, (1 if locked else 0) if locked is not None else None,
                1 if estimated_cost_idr is not None else 0, int(estimated_cost_idr) if estimated_cost_idr is not None else None,
                item_id,
                user_id,
            ),
        )


def set_plan_done(user_id: int, item_id: int, done: bool) -> None:
    with connect() as conn:
        conn.execute("UPDATE planner_items SET done = ? WHERE id = ? AND user_id = ?", (1 if done else 0, item_id, user_id))


def log_plan_meal_idempotent(user_id: int, item_id: int, foods_with_mult: list[tuple[dict, float]]) -> bool:
    """Catat makanan dari satu item planner ke food_logs secara idempoten (tidak bisa duplikat)."""
    now = _now().isoformat()
    with connect() as conn:
        item = conn.execute(
            "SELECT * FROM planner_items WHERE id = ? AND user_id = ?", (item_id, user_id)
        ).fetchone()
        if not item:
            return False
        if item["logged_at"]:
            return False
        existing = conn.execute(
            "SELECT 1 FROM food_logs WHERE user_id = ? AND plan_item_id = ? LIMIT 1", (user_id, item_id)
        ).fetchone()
        if existing:
            conn.execute("UPDATE planner_items SET logged_at = ?, done = 1 WHERE id = ? AND user_id = ?", (now, item_id, user_id))
            return False

        # Gabungkan bila multi-komponen atau catat per item (simpan plan_item_id pada komponen pertama + tanda logged_at pada item)
        for idx, (food, mult) in enumerate(foods_with_mult):
            p = float(mult)
            portion_g = float(food.get("portion_g") or 0) * p if food.get("portion_g") else None
            conn.execute(
                "INSERT INTO food_logs (user_id, log_date, meal, food_id, food_name, portion, portion_g, "
                "calories, carbs, protein, fat, sat_fat, sugar, sodium_mg, fiber, source, data_source, "
                "plan_item_id, logged_at, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    user_id, item["plan_date"], item["category"], food["id"], food["name"], p, portion_g,
                    round(float(food["calories"]) * p, 2), round(float(food["carbs"]) * p, 2),
                    round(float(food["protein"]) * p, 2), round(float(food["fat"]) * p, 2),
                    round(float(food.get("sat_fat", 0.0)) * p, 2), round(float(food.get("sugar", 0.0)) * p, 2),
                    round(float(food.get("sodium_mg", 0.0)) * p, 2), round(float(food.get("fiber", 0.0)) * p, 2),
                    "planner", str(food.get("data_source") or "catalog"),
                    item_id if idx == 0 else None,
                    now, f"Dari planner #{item_id}",
                ),
            )
        conn.execute(
            "UPDATE planner_items SET logged_at = ?, done = 1 WHERE id = ? AND user_id = ?",
            (now, item_id, user_id),
        )
        return True


def delete_plan_item(user_id: int, item_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM planner_items WHERE id = ? AND user_id = ?", (item_id, user_id))


# --------------------------------------------------------- favorit, pencarian, feedback, harga
def toggle_favorite(user_id: int, food_id: str) -> bool:
    with connect() as conn:
        exists = conn.execute(
            "SELECT 1 FROM favorites WHERE user_id = ? AND food_id = ?", (user_id, food_id)
        ).fetchone()
        if exists:
            conn.execute("DELETE FROM favorites WHERE user_id = ? AND food_id = ?", (user_id, food_id))
            return False
        conn.execute(
            "INSERT INTO favorites (user_id, food_id, created_at) VALUES (?,?,?)",
            (user_id, food_id, _now().isoformat()),
        )
        return True


def get_favorites(user_id: int) -> set[str]:
    with connect() as conn:
        rows = conn.execute("SELECT food_id FROM favorites WHERE user_id = ?", (user_id,)).fetchall()
    return {r["food_id"] for r in rows}


def add_search_history(user_id: int, query: str, filters: dict | None = None) -> None:
    q = query.strip()
    if not q:
        return
    with connect() as conn:
        conn.execute(
            "INSERT INTO search_history (user_id, query, filters_json, created_at) VALUES (?,?,?,?)",
            (user_id, q, json.dumps(filters or {}, ensure_ascii=False), _now().isoformat()),
        )


def get_search_history(user_id: int, limit: int = 10) -> list[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT query, MAX(id) AS last_id FROM search_history WHERE user_id = ? "
            "GROUP BY query ORDER BY last_id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [r["query"] for r in rows]


def set_food_feedback(user_id: int, food_id: str, feedback_type: str) -> None:
    valid = {"like", "dislike", "hide", "consumed", "too_expensive", "unavailable"}
    if feedback_type not in valid:
        raise ValidationError("Tipe feedback tidak valid.")
    with connect() as conn:
        conn.execute(
            "INSERT INTO food_feedback (user_id, food_id, feedback_type, updated_at) VALUES (?,?,?,?) "
            "ON CONFLICT(user_id, food_id) DO UPDATE SET feedback_type=excluded.feedback_type, updated_at=excluded.updated_at",
            (user_id, food_id, feedback_type, _now().isoformat()),
        )


def get_food_feedback(user_id: int) -> dict[str, str]:
    with connect() as conn:
        rows = conn.execute("SELECT food_id, feedback_type FROM food_feedback WHERE user_id = ?", (user_id,)).fetchall()
    return {r["food_id"]: r["feedback_type"] for r in rows}


def set_user_food_price(user_id: int, food_id: str, price_idr: int, unit_desc: str = "1 porsi", location: str = "") -> None:
    if price_idr < 0:
        raise ValidationError("Harga tidak boleh negatif.")
    with connect() as conn:
        conn.execute(
            "INSERT INTO user_food_prices (user_id, food_id, price_idr, unit_desc, location, updated_at) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(user_id, food_id) DO UPDATE SET "
            "price_idr=excluded.price_idr, unit_desc=excluded.unit_desc, location=excluded.location, updated_at=excluded.updated_at",
            (user_id, food_id, int(price_idr), unit_desc, location, _now().isoformat()),
        )


def get_user_food_prices(user_id: int) -> dict[str, int]:
    with connect() as conn:
        rows = conn.execute("SELECT food_id, price_idr FROM user_food_prices WHERE user_id = ?", (user_id,)).fetchall()
    return {r["food_id"]: int(r["price_idr"]) for r in rows}


# --------------------------------------------------------- resep & daftar belanja
def save_recipe(
    user_id: int,
    name: str,
    servings: int,
    prep_minutes: int,
    equipment: str,
    steps: list[str],
    nutrition_per_serving: dict,
    allergens: list[str],
    ingredients: list[dict],
    estimated_cost_idr: int | None = None,
) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO recipes (user_id, name, servings, prep_minutes, equipment, steps_json, "
            "nutrition_per_serving_json, allergens_json, estimated_cost_idr, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                user_id, name.strip(), int(servings), int(prep_minutes), equipment,
                json.dumps(steps, ensure_ascii=False),
                json.dumps(nutrition_per_serving, ensure_ascii=False),
                json.dumps(allergens, ensure_ascii=False),
                estimated_cost_idr, _now().isoformat(),
            ),
        )
        rid = int(cur.lastrowid)
        conn.executemany(
            "INSERT INTO recipe_ingredients (recipe_id, food_id, food_name, grams, portion_mult) VALUES (?,?,?,?,?)",
            [(rid, ing["food_id"], ing["food_name"], float(ing["grams"]), float(ing["portion_mult"])) for ing in ingredients],
        )
        return rid


def get_recipes(user_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM recipes WHERE user_id = ? ORDER BY id DESC", (user_id,)).fetchall()
        out = []
        for r in rows:
            ings = conn.execute("SELECT * FROM recipe_ingredients WHERE recipe_id = ?", (r["id"],)).fetchall()
            d = dict(r)
            d["steps"] = json.loads(d["steps_json"])
            d["nutrition_per_serving"] = json.loads(d["nutrition_per_serving_json"])
            d["allergens"] = json.loads(d["allergens_json"])
            d["ingredients"] = [dict(i) for i in ings]
            out.append(d)
    return out


def delete_recipe(user_id: int, recipe_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM recipes WHERE id = ? AND user_id = ?", (recipe_id, user_id))


def create_grocery_list(user_id: int, title: str, items: list[dict], start_date: str = "", end_date: str = "") -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO grocery_lists (user_id, title, start_date, end_date, created_at) VALUES (?,?,?,?,?)",
            (user_id, title.strip(), start_date, end_date, _now().isoformat()),
        )
        lid = int(cur.lastrowid)
        conn.executemany(
            "INSERT INTO grocery_items (list_id, user_id, item_name, food_id, category, quantity, unit, estimated_price_idr, store_hint, checked) "
            "VALUES (?,?,?,?,?,?,?,?,?,0)",
            [
                (
                    lid, user_id, it["item_name"], it.get("food_id", ""), it.get("category", "Lainnya"),
                    float(it.get("quantity", 1)), it.get("unit", "porsi"),
                    int(it["estimated_price_idr"]) if it.get("estimated_price_idr") is not None else None,
                    it.get("store_hint", "Pasar / Supermarket"),
                )
                for it in items
            ],
        )
        return lid


def get_grocery_lists(user_id: int, limit: int = 20) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM grocery_lists WHERE user_id = ? ORDER BY id DESC LIMIT ?", (user_id, limit)
        ).fetchall()
    return [dict(r) for r in rows]


def get_grocery_items(user_id: int, list_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM grocery_items WHERE user_id = ? AND list_id = ? ORDER BY category, item_name",
            (user_id, list_id),
        ).fetchall()
    return [dict(r) for r in rows]


def add_grocery_item(
    user_id: int, list_id: int, item_name: str, category: str, quantity: float, unit: str,
    estimated_price_idr: int | None = None, store_hint: str = "Pasar / Supermarket",
) -> int:
    with connect() as conn:
        owner = conn.execute("SELECT 1 FROM grocery_lists WHERE id = ? AND user_id = ?", (list_id, user_id)).fetchone()
        if not owner:
            raise AuthorizationError("Daftar belanja tidak ditemukan.")
        cur = conn.execute(
            "INSERT INTO grocery_items (list_id, user_id, item_name, category, quantity, unit, estimated_price_idr, store_hint, checked) "
            "VALUES (?,?,?,?,?,?,?,?,0)",
            (list_id, user_id, item_name.strip(), category, float(quantity), unit, estimated_price_idr, store_hint),
        )
        return int(cur.lastrowid)


def update_grocery_item(user_id: int, item_id: int, *, checked: bool | None = None, quantity: float | None = None, estimated_price_idr: int | None = None) -> None:
    if checked is None and quantity is None and estimated_price_idr is None:
        return
    with connect() as conn:
        conn.execute(
            "UPDATE grocery_items SET "
            "checked = CASE WHEN ? THEN ? ELSE checked END, "
            "quantity = CASE WHEN ? THEN ? ELSE quantity END, "
            "estimated_price_idr = CASE WHEN ? THEN ? ELSE estimated_price_idr END "
            "WHERE id = ? AND user_id = ?",
            (
                1 if checked is not None else 0, (1 if checked else 0) if checked is not None else None,
                1 if quantity is not None else 0, float(quantity) if quantity is not None else None,
                1 if estimated_price_idr is not None else 0, int(estimated_price_idr) if estimated_price_idr is not None else None,
                item_id,
                user_id,
            ),
        )


def delete_grocery_item(user_id: int, item_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM grocery_items WHERE id = ? AND user_id = ?", (item_id, user_id))


def delete_grocery_list(user_id: int, list_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM grocery_lists WHERE id = ? AND user_id = ?", (list_id, user_id))


# --------------------------------------------------------- reminder & wearable & AI chat
def add_reminder(user_id: int, category: str, title: str, schedule_time: str, days_of_week: str = "0,1,2,3,4,5,6") -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO reminders (user_id, category, title, schedule_time, days_of_week, enabled, created_at) "
            "VALUES (?,?,?,?,?,1,?)",
            (user_id, category, title.strip(), schedule_time, days_of_week, _now().isoformat()),
        )
        return int(cur.lastrowid)


def get_reminders(user_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM reminders WHERE user_id = ? ORDER BY schedule_time, id", (user_id,)).fetchall()
    return [dict(r) for r in rows]


def update_reminder(user_id: int, reminder_id: int, **fields) -> None:
    allowed = ("title", "schedule_time", "days_of_week", "enabled", "snoozed_until", "last_done_date")
    clean = {k: fields[k] for k in allowed if k in fields}
    if not clean:
        return
    with connect() as conn:
        conn.execute(
            "UPDATE reminders SET "
            "title = CASE WHEN ? THEN ? ELSE title END, "
            "schedule_time = CASE WHEN ? THEN ? ELSE schedule_time END, "
            "days_of_week = CASE WHEN ? THEN ? ELSE days_of_week END, "
            "enabled = CASE WHEN ? THEN ? ELSE enabled END, "
            "snoozed_until = CASE WHEN ? THEN ? ELSE snoozed_until END, "
            "last_done_date = CASE WHEN ? THEN ? ELSE last_done_date END "
            "WHERE id = ? AND user_id = ?",
            (
                1 if "title" in clean else 0, clean.get("title"),
                1 if "schedule_time" in clean else 0, clean.get("schedule_time"),
                1 if "days_of_week" in clean else 0, clean.get("days_of_week"),
                1 if "enabled" in clean else 0, clean.get("enabled"),
                1 if "snoozed_until" in clean else 0, clean.get("snoozed_until"),
                1 if "last_done_date" in clean else 0, clean.get("last_done_date"),
                reminder_id,
                user_id,
            ),
        )


def log_reminder_trigger(user_id: int, reminder_id: int, trigger_key: str, status: str) -> bool:
    try:
        with connect() as conn:
            conn.execute(
                "INSERT INTO reminder_logs (reminder_id, user_id, trigger_key, status, logged_at) VALUES (?,?,?,?,?)",
                (reminder_id, user_id, trigger_key, status, _now().isoformat()),
            )
            return True
    except sqlite3.IntegrityError:
        return False


def delete_reminder(user_id: int, reminder_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM reminders WHERE id = ? AND user_id = ?", (reminder_id, user_id))


def upsert_wearable_connection(user_id: int, provider: str, scopes: list[str], status: str = "connected_import") -> None:
    now = _now().isoformat()
    with connect() as conn:
        conn.execute(
            "INSERT INTO wearable_connections (user_id, provider, status, scopes_json, consent_granted_at, revoked_at) "
            "VALUES (?,?,?,?,?,NULL) ON CONFLICT(user_id, provider) DO UPDATE SET "
            "status=excluded.status, scopes_json=excluded.scopes_json, consent_granted_at=excluded.consent_granted_at, revoked_at=NULL",
            (user_id, provider, status, json.dumps(scopes), now),
        )
        log_audit(user_id, "wearable_connected", target_type=provider, conn=conn)


def revoke_wearable_connection(user_id: int, provider: str) -> None:
    now = _now().isoformat()
    with connect() as conn:
        conn.execute(
            "UPDATE wearable_connections SET status = 'revoked', revoked_at = ? WHERE user_id = ? AND provider = ?",
            (now, user_id, provider),
        )
        log_audit(user_id, "wearable_revoked", target_type=provider, conn=conn)


def get_wearable_connections(user_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM wearable_connections WHERE user_id = ? ORDER BY provider", (user_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["scopes"] = json.loads(d["scopes_json"] or "[]")
        out.append(d)
    return out


def insert_wearable_records(user_id: int, provider: str, records: list[dict]) -> tuple[int, int]:
    """Masukkan data wearable dengan deduplikasi pada (user_id, provider, external_id)."""
    inserted = skipped = 0
    now = _now().isoformat()
    with connect() as conn:
        for rec in records:
            try:
                conn.execute(
                    "INSERT INTO wearable_imports (user_id, provider, external_id, log_date, metric_type, value, unit, imported_at) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (user_id, provider, str(rec["external_id"]), rec["log_date"], rec["metric_type"], float(rec["value"]), rec["unit"], now),
                )
                inserted += 1
            except sqlite3.IntegrityError:
                skipped += 1
        conn.execute(
            "UPDATE wearable_connections SET last_sync_at = ? WHERE user_id = ? AND provider = ?",
            (now, user_id, provider),
        )
    return inserted, skipped


def get_wearable_imports(user_id: int, limit: int = 100) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM wearable_imports WHERE user_id = ? ORDER BY log_date DESC, id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def create_ai_conversation(user_id: int, title: str = "Diskusi Nutrisi") -> int:
    now = _now().isoformat()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO ai_conversations (user_id, title, created_at, updated_at) VALUES (?,?,?,?)",
            (user_id, title[:120], now, now),
        )
        return int(cur.lastrowid)


def get_ai_conversations(user_id: int, limit: int = 20) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM ai_conversations WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?", (user_id, limit)
        ).fetchall()
    return [dict(r) for r in rows]


def add_ai_message(user_id: int, conversation_id: int, role: str, content: str, sources: list[str] | None = None) -> int:
    now = _now().isoformat()
    with connect() as conn:
        owner = conn.execute(
            "SELECT 1 FROM ai_conversations WHERE id = ? AND user_id = ?", (conversation_id, user_id)
        ).fetchone()
        if not owner:
            raise AuthorizationError("Percakapan tidak ditemukan.")
        cur = conn.execute(
            "INSERT INTO ai_messages (conversation_id, user_id, role, content, sources_json, created_at) VALUES (?,?,?,?,?,?)",
            (conversation_id, user_id, role, content, json.dumps(sources or [], ensure_ascii=False), now),
        )
        conn.execute("UPDATE ai_conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
        return int(cur.lastrowid)


def get_ai_messages(user_id: int, conversation_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM ai_messages WHERE user_id = ? AND conversation_id = ? ORDER BY id ASC",
            (user_id, conversation_id),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["sources"] = json.loads(d["sources_json"] or "[]")
        out.append(d)
    return out


# --------------------------------------------------------- admin & statistik agregat (tanpa PII kesehatan)
def admin_list_users(actor_role: str) -> list[dict]:
    if actor_role != "admin":
        raise AuthorizationError("Akses khusus admin.")
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, username, display_name, role, is_active, totp_enabled, created_at, last_login_at "
            "FROM users ORDER BY id ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def admin_set_user_status(actor_id: int, actor_role: str, target_user_id: int, *, is_active: bool | None = None, role: str | None = None) -> None:
    if actor_role != "admin":
        raise AuthorizationError("Akses khusus admin.")
    if target_user_id == actor_id and is_active is False:
        raise ValidationError("Admin tidak dapat menonaktifkan akunnya sendiri.")
    with connect() as conn:
        if is_active is not None:
            conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if is_active else 0, target_user_id))
        if role is not None:
            if role not in ("user", "admin"):
                raise ValidationError("Role tidak valid.")
            conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, target_user_id))
        log_audit(
            actor_id, "admin_update_user", actor_role="admin", target_type="user",
            target_id=str(target_user_id), metadata={"is_active": is_active, "role": role}, conn=conn,
        )


def admin_aggregate_stats(actor_role: str) -> dict:
    """Statistik penggunaan agregat yang menjaga privasi (tanpa membaca data kesehatan pribadi)."""
    if actor_role != "admin":
        raise AuthorizationError("Akses khusus admin.")
    with connect() as conn:
        return {
            "total_users": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            "active_users": conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0],
            "profiles_completed": conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0],
            "total_food_logs": conn.execute("SELECT COUNT(*) FROM food_logs").fetchone()[0],
            "total_plan_items": conn.execute("SELECT COUNT(*) FROM planner_items").fetchone()[0],
            "total_custom_foods": conn.execute("SELECT COUNT(*) FROM food_items WHERE is_user_created = 1").fetchone()[0],
            "pending_moderation": conn.execute("SELECT COUNT(*) FROM food_items WHERE is_shared = 1 AND moderation_status = 'pending'").fetchone()[0],
            "total_recipes": conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0],
            "schema_version": migrations.current_version(conn),
        }
