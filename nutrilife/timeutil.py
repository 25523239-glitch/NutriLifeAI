"""Utilitas waktu: aplikasi memakai zona WIB (UTC+7) secara default, bukan zona server."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

OFFSET_HOURS = float(os.getenv("NUTRILIFE_TZ_OFFSET", "7"))
TZ = timezone(timedelta(hours=OFFSET_HOURS))


def today() -> date:
    return datetime.now(TZ).date()


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def iso(d: date) -> str:
    return d.isoformat()


DAY_NAMES = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
MONTH_NAMES = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


def fmt_date(d: date) -> str:
    return f"{DAY_NAMES[d.weekday()]}, {d.day} {MONTH_NAMES[d.month - 1]} {d.year}"
