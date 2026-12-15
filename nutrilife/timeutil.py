"""Utilitas waktu berbasis IANA timezone (default Asia/Jakarta) dengan penyimpanan UTC."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import DEFAULT_TIMEZONE

OFFSET_HOURS = float(os.getenv("NUTRILIFE_TZ_OFFSET", "7"))


def get_tz(tz_name: str | None = None):
    """Kembalikan objek tzinfo valid berdasarkan IANA name atau fallback offset."""
    name = (tz_name or DEFAULT_TIMEZONE).strip()
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=OFFSET_HOURS))


TZ = get_tz(DEFAULT_TIMEZONE)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_local(tz_name: str | None = None) -> datetime:
    return datetime.now(get_tz(tz_name))


def to_local(dt_iso: str, tz_name: str | None = None) -> datetime:
    dt = datetime.fromisoformat(dt_iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(get_tz(tz_name))


def today(tz_name: str | None = None) -> date:
    return now_local(tz_name).date()


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def iso(d: date) -> str:
    return d.isoformat()


DAY_NAMES = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
MONTH_NAMES = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


def fmt_date(d: date) -> str:
    return f"{DAY_NAMES[d.weekday()]}, {d.day} {MONTH_NAMES[d.month - 1]} {d.year}"


def fmt_datetime_local(dt_iso: str, tz_name: str | None = None) -> str:
    dt = to_local(dt_iso, tz_name)
    return f"{dt.day} {MONTH_NAMES[dt.month - 1]} {dt.year} {dt.strftime('%H:%M')}"
