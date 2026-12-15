"""Wearable & Health Platform Integration Hub.

Arsitektur jujur dan aman:
- Apple Health (HealthKit) dan Android Health Connect memerlukan bridge aplikasi mobile native;
  Fitbit dan Garmin live sync memerlukan kredensial OAuth2 resmi yang terdaftar.
- Aplikasi ini TIDAK membuat integrasi web palsu. Sebagai gantinya, menyediakan:
  1. Manajemen koneksi, persetujuan (consent), permission scope, dan revoke access.
  2. Parser & importer nyata untuk file ekspor resmi:
     - Apple Health `export.xml` (aman dari XXE memakai `defusedxml`)
     - Android Health Connect / Fitbit / Garmin ekspor JSON & CSV standar
  3. Deduplikasi otomatis pada `(user_id, provider, external_id)` serta sinkronisasi aman ke `daily_metrics`.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import datetime
from typing import Any

from defusedxml import ElementTree as SafeET

from .exceptions import ValidationError

PLATFORMS: dict[str, dict[str, Any]] = {
    "apple_health": {
        "name": "Apple Health",
        "live_api_status": "Memerlukan aplikasi iOS native (HealthKit tidak dapat diakses dari web browser).",
        "supported_import": "File XML ekspor Apple Health (`export.xml`) atau CSV/JSON ringkasan.",
        "scopes": ["steps", "weight_kg", "heart_rate", "sleep_hours", "active_kcal"],
    },
    "health_connect": {
        "name": "Android Health Connect",
        "live_api_status": "Memerlukan aplikasi Android native dengan SDK Health Connect.",
        "supported_import": "File JSON/CSV ekspor Health Connect.",
        "scopes": ["steps", "weight_kg", "heart_rate", "sleep_hours", "active_kcal"],
    },
    "fitbit": {
        "name": "Fitbit",
        "live_api_status": "Memerlukan OAuth 2.0 Client ID/Secret terdaftar di dev.fitbit.com.",
        "supported_import": "File JSON/CSV ekspor Fitbit Takeout.",
        "scopes": ["steps", "weight_kg", "heart_rate", "sleep_hours", "active_kcal"],
    },
    "garmin": {
        "name": "Garmin Connect",
        "live_api_status": "Memerlukan persetujuan Garmin Health API Partner & OAuth 1.0a/2.0.",
        "supported_import": "File CSV/JSON ekspor Garmin Connect.",
        "scopes": ["steps", "weight_kg", "heart_rate", "sleep_hours", "active_kcal"],
    },
}

_APPLE_TYPE_MAP = {
    "HKQuantityTypeIdentifierStepCount": ("steps", "count", "sum"),
    "HKQuantityTypeIdentifierBodyMass": ("weight_kg", "kg", "last"),
    "HKQuantityTypeIdentifierHeartRate": ("heart_rate", "bpm", "avg"),
    "HKQuantityTypeIdentifierActiveEnergyBurned": ("active_kcal", "kcal", "sum"),
}


def _dedup_id(provider: str, log_date: str, metric_type: str, value: float) -> str:
    raw = f"{provider}:{log_date}:{metric_type}:{round(value, 2)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def parse_apple_health_xml(xml_bytes: bytes) -> list[dict[str, Any]]:
    """Parse file ekspor Apple Health (`export.xml`) secara aman (proteksi XXE via defusedxml)."""
    if len(xml_bytes) > 25 * 1024 * 1024:
        raise ValidationError("Ukuran file XML melebihi batas 25 MB.")
    try:
        root = SafeET.fromstring(xml_bytes)
    except Exception as exc:
        raise ValidationError(f"File XML Apple Health tidak valid: {exc}") from exc

    buckets: dict[tuple[str, str], list[float]] = defaultdict(list)
    modes: dict[str, tuple[str, str]] = {}

    for rec in root.findall(".//Record"):
        rtype = rec.attrib.get("type", "")
        start_raw = rec.attrib.get("startDate", "")
        if len(start_raw) < 10:
            continue
        day = start_raw[:10]

        if rtype in _APPLE_TYPE_MAP:
            metric, unit, agg = _APPLE_TYPE_MAP[rtype]
            try:
                val = float(rec.attrib.get("value", "0"))
            except ValueError:
                continue
            if rtype == "HKQuantityTypeIdentifierBodyMass" and rec.attrib.get("unit", "").lower() == "lb":
                val = round(val * 0.453592, 2)
            buckets[(day, metric)].append(val)
            modes[metric] = (unit, agg)
        elif rtype == "HKCategoryTypeIdentifierSleepAnalysis":
            end_raw = rec.attrib.get("endDate", "")
            try:
                dt0 = datetime.strptime(start_raw[:19], "%Y-%m-%d %H:%M:%S")
                dt1 = datetime.strptime(end_raw[:19], "%Y-%m-%d %H:%M:%S")
                hrs = max(0.0, (dt1 - dt0).total_seconds() / 3600.0)
                if 0 < hrs <= 16:
                    buckets[(day, "sleep_hours")].append(hrs)
                    modes["sleep_hours"] = ("hours", "sum")
            except ValueError:
                continue

    records: list[dict[str, Any]] = []
    for (day, metric), vals in sorted(buckets.items()):
        unit, agg = modes[metric]
        if agg == "sum":
            final_val = round(sum(vals), 2)
        elif agg == "avg":
            final_val = round(sum(vals) / len(vals), 1)
        else:
            final_val = round(vals[-1], 2)
        records.append({
            "external_id": _dedup_id("apple_health", day, metric, final_val),
            "log_date": day,
            "metric_type": metric,
            "value": final_val,
            "unit": unit,
        })
    return records


def parse_wearable_csv(csv_text: str, provider: str) -> list[dict[str, Any]]:
    """Parse file CSV ekspor wearable standar (kolom fleksibel: date, steps, sleep_hours, weight_kg, heart_rate, active_kcal)."""
    reader = csv.DictReader(io.StringIO(csv_text))
    records: list[dict[str, Any]] = []
    col_map = {
        "steps": ("steps", "langkah", "step_count"),
        "sleep_hours": ("sleep_hours", "sleep", "tidur_jam", "sleep_duration_hours"),
        "weight_kg": ("weight_kg", "weight", "berat_kg"),
        "heart_rate": ("heart_rate", "resting_hr", "bpm", "detak_jantung"),
        "active_kcal": ("active_kcal", "calories_burned", "kcal_burned", "active_calories"),
    }
    units = {"steps": "count", "sleep_hours": "hours", "weight_kg": "kg", "heart_rate": "bpm", "active_kcal": "kcal"}

    for row in reader:
        norm_row = {str(k).strip().lower(): str(v).strip() for k, v in row.items() if k}
        raw_date = norm_row.get("date") or norm_row.get("log_date") or norm_row.get("tanggal") or ""
        if len(raw_date) < 10:
            continue
        day = raw_date[:10]
        try:
            datetime.strptime(day, "%Y-%m-%d")
        except ValueError:
            continue
        for metric, aliases in col_map.items():
            for alias in aliases:
                if alias in norm_row and norm_row[alias] != "":
                    try:
                        val = float(norm_row[alias].replace(",", "."))
                    except ValueError:
                        continue
                    if val < 0:
                        continue
                    records.append({
                        "external_id": _dedup_id(provider, day, metric, val),
                        "log_date": day,
                        "metric_type": metric,
                        "value": round(val, 2),
                        "unit": units[metric],
                    })
                    break
    return records


def parse_wearable_json(json_text: str, provider: str) -> list[dict[str, Any]]:
    """Parse file JSON ekspor wearable (daftar objek harian atau daftar record terpisah)."""
    try:
        payload = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Format JSON tidak valid: {exc}") from exc

    rows = payload if isinstance(payload, list) else payload.get("records") or payload.get("data") or []
    if not isinstance(rows, list):
        raise ValidationError("Struktur JSON harus berupa array objek atau mengandung kunci 'records'/'data'.")

    units = {"steps": "count", "sleep_hours": "hours", "weight_kg": "kg", "heart_rate": "bpm", "active_kcal": "kcal"}
    records: list[dict[str, Any]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        day = str(item.get("date") or item.get("log_date") or "")[:10]
        if len(day) != 10:
            continue
        if "metric_type" in item and "value" in item:
            m = str(item["metric_type"])
            val = float(item["value"])
            records.append({
                "external_id": str(item.get("external_id") or _dedup_id(provider, day, m, val)),
                "log_date": day,
                "metric_type": m,
                "value": round(val, 2),
                "unit": str(item.get("unit") or units.get(m, "")),
            })
        else:
            for m, unit in units.items():
                if item.get(m) is not None:
                    val = float(item[m])
                    records.append({
                        "external_id": _dedup_id(provider, day, m, val),
                        "log_date": day,
                        "metric_type": m,
                        "value": round(val, 2),
                        "unit": unit,
                    })
    return records


def sync_records_to_daily_metrics(user_id: int, records: list[dict[str, Any]], allowed_scopes: list[str]) -> int:
    """Salin data wearable yang diizinkan (steps, sleep_hours, weight_kg) ke daily_metrics tanpa menimpa data kosong."""
    from . import db

    scope_set = set(allowed_scopes)
    by_day: dict[str, dict[str, Any]] = defaultdict(dict)
    for r in records:
        m = r["metric_type"]
        if m not in scope_set:
            continue
        if m == "steps":
            by_day[r["log_date"]]["steps"] = int(round(r["value"]))
        elif m == "sleep_hours":
            by_day[r["log_date"]]["sleep_hours"] = round(float(r["value"]), 2)
        elif m == "weight_kg":
            by_day[r["log_date"]]["weight_kg"] = round(float(r["value"]), 1)

    synced = 0
    for day, fields in by_day.items():
        if fields:
            db.upsert_daily(user_id, day, **fields)
            synced += 1
    return synced
