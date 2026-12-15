"""Keamanan autentikasi: hashing kata sandi (scrypt/Argon2id + kompatibilitas PBKDF2),
validasi kekuatan kata sandi, token aman, recovery code, dan TOTP 2FA (RFC 6238)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import struct
import time

try:
    from argon2 import PasswordHasher as _Argon2Hasher
    from argon2.exceptions import VerifyMismatchError as _Argon2Mismatch

    _ARGON2 = _Argon2Hasher(time_cost=2, memory_cost=65536, parallelism=2)
except ImportError:  # pragma: no cover - optional extra
    _ARGON2 = None
    _Argon2Mismatch = Exception

ITERATIONS = 240_000
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,30}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
MIN_PASSWORD = 8

COMMON_WEAK_PASSWORDS = {
    "password", "password1", "password123", "12345678", "123456789", "1234567890",
    "qwerty123", "admin123", "rahasia1", "nutrilife", "nutrilife123", "abcdefgh",
    "00000000", "11111111", "iloveyou", "welcome1",
}


def preferred_hash_algo() -> str:
    return "argon2id" if _ARGON2 is not None else "scrypt"


def hash_password(password: str, salt: bytes | None = None, algo: str | None = None) -> tuple[str, str]:
    """Hash kata sandi dengan salt acak.

    Bila `salt` diberikan eksplisit tanpa `algo`, gunakan PBKDF2 untuk kompatibilitas mundur.
    Secara default untuk kata sandi baru menggunakan Argon2id (jika terpasang) atau scrypt.
    """
    if algo is None and salt is not None:
        algo = "pbkdf2"
    selected = algo or preferred_hash_algo()

    if selected == "argon2id" and _ARGON2 is not None:
        salt_hex = (salt or os.urandom(16)).hex()
        return f"argon2id${_ARGON2.hash(password)}", salt_hex

    raw_salt = salt or os.urandom(16)
    if selected == "scrypt":
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=raw_salt,
            n=SCRYPT_N,
            r=SCRYPT_R,
            p=SCRYPT_P,
            dklen=32,
        )
        return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${digest.hex()}", raw_salt.hex()

    # Fallback PBKDF2-HMAC-SHA256 (kompatibel penuh dengan hash legacy)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), raw_salt, ITERATIONS)
    return digest.hex(), raw_salt.hex()


def verify_password(password: str, password_hash: str, salt_hex: str) -> bool:
    """Verifikasi kata sandi secara constant-time untuk Argon2id, scrypt, maupun PBKDF2 legacy."""
    if not password_hash:
        return False
    if password_hash.startswith("argon2id$") and _ARGON2 is not None:
        raw = password_hash[len("argon2id$"):]
        try:
            return bool(_ARGON2.verify(raw, password))
        except _Argon2Mismatch:
            return False
        except Exception:
            return False

    if password_hash.startswith("scrypt$"):
        parts = password_hash.split("$")
        if len(parts) != 5:
            return False
        try:
            n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
            expected = parts[4]
            digest = hashlib.scrypt(
                password.encode("utf-8"),
                salt=bytes.fromhex(salt_hex),
                n=n,
                r=r,
                p=p,
                dklen=32,
            ).hex()
            return hmac.compare_digest(digest, expected)
        except Exception:
            return False

    # Format PBKDF2-SHA256 legacy (hex digest polos)
    try:
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), ITERATIONS
        ).hex()
        return hmac.compare_digest(digest, password_hash)
    except Exception:
        return False


def needs_rehash(password_hash: str) -> bool:
    """True bila hash memakai algoritma lama (PBKDF2) sehingga perlu di-upgrade saat login."""
    pref = preferred_hash_algo()
    if pref == "argon2id":
        return not password_hash.startswith("argon2id$")
    return not password_hash.startswith("scrypt$")


def dummy_verify(password: str) -> None:
    """Jalankan pekerjaan hashing konstan untuk mencegah timing attack account enumeration."""
    hash_password(password, algo="scrypt")


def password_strength_score(password: str) -> tuple[int, list[str]]:
    """Nilai kekuatan kata sandi 0-4 dan daftar saran perbaikan."""
    tips: list[str] = []
    score = 0
    if len(password) >= MIN_PASSWORD:
        score += 1
    else:
        tips.append(f"Minimal {MIN_PASSWORD} karakter")
    if any(c.isalpha() for c in password):
        score += 1
    else:
        tips.append("Sertakan huruf")
    if any(c.isdigit() for c in password):
        score += 1
    else:
        tips.append("Sertakan angka")
    if len(password) >= 12 or any(not c.isalnum() for c in password):
        score += 1
    else:
        tips.append("Gunakan simbol atau panjang >= 12 karakter agar lebih kuat")
    return score, tips


def validate_password(password: str, confirm: str | None = None) -> str | None:
    if len(password) < MIN_PASSWORD:
        return f"Kata sandi minimal {MIN_PASSWORD} karakter."
    if len(password) > 128:
        return "Kata sandi maksimal 128 karakter."
    if password.lower() in COMMON_WEAK_PASSWORDS:
        return "Kata sandi terlalu umum. Pilih kombinasi huruf dan angka yang lebih unik."
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        return "Kata sandi harus mengandung kombinasi huruf dan angka."
    if confirm is not None and password != confirm:
        return "Konfirmasi kata sandi tidak sama."
    return None


def validate_registration(
    username: str,
    password: str,
    confirm: str,
    email: str | None = None,
) -> str | None:
    """Mengembalikan pesan error atau None bila valid."""
    if not USERNAME_RE.match(username):
        return "Username 3-30 karakter: huruf kecil, angka, titik, atau garis bawah."
    if email and not EMAIL_RE.match(email.strip()):
        return "Format alamat email tidak valid."
    return validate_password(password, confirm)


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_recovery_codes(count: int = 6) -> tuple[list[str], list[str]]:
    """Hasilkan pasangan (kode_plaintext_untuk_ditampilkan_sekali, daftar_hash_tersimpan)."""
    plain: list[str] = []
    hashed: list[str] = []
    for _ in range(count):
        raw = secrets.token_hex(4).upper()
        code = f"{raw[:4]}-{raw[4:]}"
        plain.append(code)
        hashed.append(hash_token(code))
    return plain, hashed


def verify_recovery_code(code: str, stored_hashes: list[str]) -> tuple[bool, list[str]]:
    """Cocokkan recovery code secara constant-time dan hapus kode yang telah terpakai."""
    norm = code.strip().upper()
    cand_hash = hash_token(norm)
    matched_idx = -1
    for i, h in enumerate(stored_hashes):
        if hmac.compare_digest(h, cand_hash):
            matched_idx = i
    if matched_idx < 0:
        return False, stored_hashes
    remaining = [h for i, h in enumerate(stored_hashes) if i != matched_idx]
    return True, remaining


# ------------------------------------------------------------------ TOTP 2FA (RFC 6238)
def generate_totp_secret() -> str:
    """Buat secret Base32 160-bit yang kompatibel dengan Google Authenticator / Authy."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_uri(secret: str, username: str, issuer: str = "NutriLife AI") -> str:
    from urllib.parse import quote

    label = quote(f"{issuer}:{username}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"


def _totp_at(secret: str, counter: int, digits: int = 6) -> str:
    pad = "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(secret.upper() + pad, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10**digits)).zfill(digits)


def generate_totp(secret: str, for_time: int | None = None, period: int = 30) -> str:
    ts = int(time.time()) if for_time is None else int(for_time)
    return _totp_at(secret, ts // period)


def verify_totp(secret: str, code: str, for_time: int | None = None, window: int = 1, period: int = 30) -> bool:
    """Verifikasi kode 6 digit TOTP dengan toleransi clock drift +-1 langkah (30 detik)."""
    clean = re.sub(r"\s+", "", code or "")
    if not clean.isdigit() or len(clean) != 6 or not secret:
        return False
    ts = int(time.time()) if for_time is None else int(for_time)
    step = ts // period
    matched = False
    for delta in range(-window, window + 1):
        expected = _totp_at(secret, step + delta)
        if hmac.compare_digest(clean, expected):
            matched = True
    return matched
