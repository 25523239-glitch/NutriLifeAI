"""Smart Reminder & Notification Engine.

Mendukung:
- Pengingat terjadwal & berulang berdasarkan zona waktu pengguna (IANA timezone)
- Jam hening (quiet hours)
- Snooze dan tandai selesai secara idempoten (tidak memicu notifikasi duplikat)
- Opt-in / opt-out preferensi notifikasi

Catatan jujur:
Pada deployment Streamlit standar tanpa background push worker, pengingat ditampilkan
sebagai notifikasi in-app saat aplikasi dibuka. Pengiriman push OS/email saat aplikasi ditutup
memerlukan konfigurasi worker/SMTP eksternal terpisah.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from .timeutil import now_local

HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def is_valid_hhmm(value: str) -> bool:
    return bool(HHMM_RE.match(str(value or "").strip()))

REMINDER_CATEGORIES = {
    "makan": "Waktu makan",
    "air": "Minum air",
    "olahraga": "Olahraga",
    "gym": "Jadwal gym",
    "tidur": "Jam tidur",
    "berat_badan": "Timbang berat badan",
    "planner": "Jadwal planner",
    "kebiasaan": "Kebiasaan sehat",
}


def _hhmm_to_minutes(hhmm: str) -> int:
    try:
        h, m = str(hhmm).strip().split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:
        return 0


def is_in_quiet_hours(now_dt: datetime, quiet_start: str | None, quiet_end: str | None) -> bool:
    if not quiet_start or not quiet_end:
        return False
    cur = now_dt.hour * 60 + now_dt.minute
    start = _hhmm_to_minutes(quiet_start)
    end = _hhmm_to_minutes(quiet_end)
    if start == end:
        return False
    if start < end:
        return start <= cur < end
    # Melewati tengah malam (mis. 22:00 - 06:00)
    return cur >= start or cur < end


def evaluate_reminders(
    reminders: list[dict],
    preferences: dict,
    *,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Klasifikasikan pengingat hari ini menjadi: due (aktif), upcoming, snoozed, done, atau muted."""
    tz_name = preferences.get("timezone") or "Asia/Jakarta"
    now = now_dt or now_local(tz_name)
    today_str = now.date().isoformat()
    wd = str(now.weekday())
    cur_min = now.hour * 60 + now.minute
    notifications_on = bool(preferences.get("notifications_enabled", True))
    quiet = is_in_quiet_hours(now, preferences.get("quiet_start"), preferences.get("quiet_end"))

    due: list[dict] = []
    upcoming: list[dict] = []
    done_today: list[dict] = []
    snoozed: list[dict] = []

    for r in reminders:
        if not r.get("enabled"):
            continue
        days = {d.strip() for d in str(r.get("days_of_week") or "0,1,2,3,4,5,6").split(",") if d.strip()}
        if wd not in days:
            continue
        if r.get("last_done_date") == today_str:
            done_today.append(r)
            continue
        if r.get("snoozed_until"):
            try:
                sn = datetime.fromisoformat(r["snoozed_until"])
                if sn.tzinfo is None:
                    sn = sn.replace(tzinfo=now.tzinfo)
                if sn > now:
                    snoozed.append(r)
                    continue
            except ValueError:
                pass
        sched_min = _hhmm_to_minutes(r.get("schedule_time") or "08:00")
        if cur_min >= sched_min and (cur_min - sched_min) <= 180:
            due.append(r)
        elif sched_min > cur_min:
            upcoming.append(r)

    return {
        "now_local": now,
        "today": today_str,
        "notifications_enabled": notifications_on,
        "in_quiet_hours": quiet,
        "active_alerts": [] if (not notifications_on or quiet) else due,
        "due": due,
        "upcoming": upcoming,
        "snoozed": snoozed,
        "done_today": done_today,
    }


def default_reminders_from_profile(profile: dict) -> list[dict[str, str]]:
    """Susun daftar pengingat awal yang selaras dengan jadwal makan, latihan, dan tidur profil."""
    sched = profile.get("meal_schedule") or {}
    return [
        {"category": "makan", "title": "Sarapan seimbang", "schedule_time": sched.get("sarapan", "07:00"), "days_of_week": "0,1,2,3,4,5,6"},
        {"category": "air", "title": "Minum segelas air putih (pagi)", "schedule_time": "09:30", "days_of_week": "0,1,2,3,4,5,6"},
        {"category": "makan", "title": "Makan siang sesuai target", "schedule_time": sched.get("makan_siang", "12:30"), "days_of_week": "0,1,2,3,4,5,6"},
        {"category": "air", "title": "Minum segelas air putih (sore)", "schedule_time": "15:00", "days_of_week": "0,1,2,3,4,5,6"},
        {"category": "olahraga", "title": "Sesi olahraga / gym terjadwal", "schedule_time": profile.get("workout_time", "17:30"), "days_of_week": "0,2,4"},
        {"category": "makan", "title": "Makan malam seimbang", "schedule_time": sched.get("makan_malam", "19:00"), "days_of_week": "0,1,2,3,4,5,6"},
        {"category": "tidur", "title": "Persiapan tidur berkualitas", "schedule_time": profile.get("sleep_bedtime", "22:00"), "days_of_week": "0,1,2,3,4,5,6"},
        {"category": "berat_badan", "title": "Timbang berat badan mingguan (pagi)", "schedule_time": "06:30", "days_of_week": "0"},
    ]


def snooze_timestamp(minutes: int = 30, tz_name: str = "Asia/Jakarta") -> str:
    return (now_local(tz_name) + timedelta(minutes=minutes)).isoformat()
