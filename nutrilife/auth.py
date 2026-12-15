"""Autentikasi sederhana: hashing PBKDF2 dan validasi input."""
from __future__ import annotations

import hashlib
import hmac
import os
import re

ITERATIONS = 240_000
USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,30}$")
MIN_PASSWORD = 8


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return digest.hex(), salt.hex()


def verify_password(password: str, password_hash: str, salt_hex: str) -> bool:
    digest, _ = hash_password(password, bytes.fromhex(salt_hex))
    return hmac.compare_digest(digest, password_hash)


def validate_registration(username: str, password: str, confirm: str) -> str | None:
    """Mengembalikan pesan error atau None bila valid."""
    if not USERNAME_RE.match(username):
        return "Username 3-30 karakter: huruf kecil, angka, titik, atau garis bawah."
    if len(password) < MIN_PASSWORD:
        return f"Kata sandi minimal {MIN_PASSWORD} karakter."
    if password != confirm:
        return "Konfirmasi kata sandi tidak sama."
    return None
