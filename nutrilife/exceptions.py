"""Hierarki exception terpusat untuk NutriLife AI."""
from __future__ import annotations


class NutriLifeError(Exception):
    """Base exception untuk seluruh error domain NutriLife AI."""


class AuthError(NutriLifeError):
    """Kesalahan autentikasi, otorisasi, atau sesi."""


class AuthorizationError(AuthError):
    """Pengguna tidak memiliki hak akses untuk tindakan yang diminta."""


class ValidationError(NutriLifeError):
    """Data masukan tidak valid atau melanggar batasan domain."""


class SafetyError(NutriLifeError):
    """Operasi melanggar aturan keselamatan nutrisi atau klinis."""


class DataError(NutriLifeError):
    """Kesalahan integritas, migrasi, atau akses data."""


class RateLimitError(NutriLifeError):
    """Batas frekuensi permintaan terlampaui."""


class ExternalServiceError(NutriLifeError):
    """Layanan eksternal tidak tersedia atau mengembalikan respons tidak valid."""
