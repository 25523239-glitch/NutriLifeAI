"""Health Report & Export Engine:
- Laporan Harian, Mingguan, Bulanan, dan Custom Date Range
- Membedakan dengan tegas: Data Aktual, Estimasi, dan Data Tidak Tersedia (tanpa koersi 0 palsu)
- Ekspor PDF (fpdf2 + grafik tren Matplotlib), CSV, JSON, dan Excel-compatible SpreadsheetML (.xls)
- Format ringkasan konsultasi tenaga kesehatan
"""
from __future__ import annotations

import csv
import io
import json
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from fpdf import FPDF  # noqa: E402
from fpdf.enums import XPos, YPos  # noqa: E402

from . import db
from .config import APP_NAME, APP_VERSION, DISCLAIMER
from .health import analyze_health, bmi, bmi_category, daily_targets


def _mean_or_none(values: list[float]) -> float | None:
    clean = [float(v) for v in values if v is not None]
    return round(sum(clean) / len(clean), 1) if clean else None


def build_report_data(user: dict, start: date, end: date) -> dict[str, Any]:
    """Kumpulkan seluruh data aktual dan estimasi secara konsisten untuk rentang tanggal."""
    uid = user["id"]
    s_iso, e_iso = start.isoformat(), end.isoformat()
    prof = db.get_profile(uid)
    recent_w = db.recent_weights(uid, limit=7)
    targets = daily_targets(prof, recent_tracker_weights=recent_w)

    food_logs = db.get_food_logs(uid, s_iso, e_iso)
    daily_rows = db.get_daily(uid, s_iso, e_iso)
    activities = db.get_activities(uid, s_iso, e_iso)
    measurements = db.get_health_measurements(uid, s_iso, e_iso)

    span_days = max(1, (end - start).days + 1)
    # Agregasi nutrisi per hari HANYA pada hari yang memiliki catatan makan (bukan fillna(0)!)
    food_by_day: dict[str, dict[str, float]] = {}
    for l in food_logs:
        d = food_by_day.setdefault(
            l["log_date"],
            {"calories": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "fiber": 0.0, "sodium_mg": 0.0, "sugar": 0.0},
        )
        for k in d:
            d[k] += float(l.get(k) or 0.0)

    daily_map = {r["log_date"]: r for r in daily_rows}
    act_by_day: dict[str, dict[str, float]] = {}
    for a in activities:
        d = act_by_day.setdefault(a["log_date"], {"minutes": 0.0, "kcal_burned": 0.0})
        d["minutes"] += float(a.get("minutes") or 0.0)
        d["kcal_burned"] += float(a.get("kcal_burned") or 0.0)

    timeline: list[dict[str, Any]] = []
    for i in range(span_days):
        cur_d = (start + timedelta(days=i)).isoformat()
        f = food_by_day.get(cur_d)
        dm = daily_map.get(cur_d, {})
        ac = act_by_day.get(cur_d)
        timeline.append({
            "date": cur_d,
            "calories_est": round(f["calories"], 1) if f else None,
            "protein_g_est": round(f["protein"], 1) if f else None,
            "carbs_g_est": round(f["carbs"], 1) if f else None,
            "fat_g_est": round(f["fat"], 1) if f else None,
            "fiber_g_est": round(f["fiber"], 1) if f else None,
            "sodium_mg_est": round(f["sodium_mg"], 1) if f else None,
            "sugar_g_est": round(f["sugar"], 1) if f else None,
            "water_ml_actual": dm.get("water_ml"),
            "sleep_hours_actual": dm.get("sleep_hours"),
            "weight_kg_actual": dm.get("weight_kg"),
            "steps_actual": dm.get("steps"),
            "activity_minutes_actual": round(ac["minutes"], 1) if ac else None,
            "activity_kcal_est": round(ac["kcal_burned"], 1) if ac else None,
        })

    weights = [r["weight_kg_actual"] for r in timeline if r["weight_kg_actual"] is not None]
    weight_delta = round(weights[-1] - weights[0], 1) if len(weights) >= 2 else None
    cur_bmi = bmi(targets["weight_used_kg"], prof["height_cm"])
    latest_meas = measurements[-1] if measurements else None

    return {
        "meta": {
            "app": f"{APP_NAME} v{APP_VERSION}",
            "user_display_name": user["display_name"],
            "period_start": s_iso,
            "period_end": e_iso,
            "span_days": span_days,
            "disclaimer": DISCLAIMER,
            "data_distinction_note": (
                "Data Aktual = dicatat langsung oleh pengguna (berat badan, air, tidur, durasi aktivitas, biometrik). "
                "Estimasi = dihitung dari tabel komposisi pangan/MET (kalori, makro, kalori terbakar). "
                "Tidak Tersedia = belum ada catatan pada hari tersebut (tidak diubah menjadi nol)."
            ),
        },
        "profile_summary": {
            "age": prof["age"],
            "sex": prof["sex"],
            "height_cm": prof["height_cm"],
            "weight_used_kg": targets["weight_used_kg"],
            "bmi": cur_bmi,
            "bmi_category": bmi_category(cur_bmi),
            "goals": prof.get("goals") or [],
            "conditions": prof.get("conditions") or [],
            "allergies": prof.get("allergies") or [],
        },
        "targets": targets,
        "summary_metrics": {
            "food_days_logged": len(food_by_day),
            "avg_calories_est": _mean_or_none([v["calories"] for v in food_by_day.values()]),
            "avg_protein_g_est": _mean_or_none([v["protein"] for v in food_by_day.values()]),
            "avg_carbs_g_est": _mean_or_none([v["carbs"] for v in food_by_day.values()]),
            "avg_fat_g_est": _mean_or_none([v["fat"] for v in food_by_day.values()]),
            "avg_fiber_g_est": _mean_or_none([v["fiber"] for v in food_by_day.values()]),
            "avg_sodium_mg_est": _mean_or_none([v["sodium_mg"] for v in food_by_day.values()]),
            "avg_water_ml_actual": _mean_or_none([r["water_ml_actual"] for r in timeline if r["water_ml_actual"] is not None]),
            "avg_sleep_hours_actual": _mean_or_none([r["sleep_hours_actual"] for r in timeline if r["sleep_hours_actual"] is not None]),
            "total_activity_minutes_actual": round(sum(a["minutes"] for a in activities), 1) if activities else None,
            "total_activity_kcal_est": round(sum(a["kcal_burned"] for a in activities), 1) if activities else None,
            "weight_start_kg": weights[0] if weights else None,
            "weight_end_kg": weights[-1] if weights else None,
            "weight_delta_kg": weight_delta,
        },
        "health_findings": analyze_health(prof, latest_measurement=latest_meas),
        "measurements": measurements,
        "timeline": timeline,
        "food_logs": food_logs,
    }


def export_report_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    cols = [
        "date", "calories_est", "protein_g_est", "carbs_g_est", "fat_g_est",
        "fiber_g_est", "sodium_mg_est", "sugar_g_est", "water_ml_actual",
        "sleep_hours_actual", "weight_kg_actual", "steps_actual",
        "activity_minutes_actual", "activity_kcal_est",
    ]
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    for row in report["timeline"]:
        writer.writerow({c: ("" if row[c] is None else row[c]) for c in cols})
    return buf.getvalue()


def export_report_json(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False, default=str)


def export_report_excel_xml(report: dict[str, Any]) -> bytes:
    """Hasilkan workbook Excel SpreadsheetML (.xls) multi-sheet tanpa dependency tambahan."""
    def _cell(val: Any) -> str:
        if val is None or val == "":
            return '<Cell><Data ss:Type="String">Tidak tersedia</Data></Cell>'
        if isinstance(val, (int, float)):
            return f'<Cell><Data ss:Type="Number">{val}</Data></Cell>'
        return f'<Cell><Data ss:Type="String">{escape(str(val))}</Data></Cell>'

    def _sheet(name: str, headers: list[str], rows: list[list[Any]]) -> str:
        out = [f'<Worksheet ss:Name="{escape(name[:31])}"><Table>']
        out.append("<Row>" + "".join(_cell(h) for h in headers) + "</Row>")
        for r in rows:
            out.append("<Row>" + "".join(_cell(v) for v in r) + "</Row>")
        out.append("</Table></Worksheet>")
        return "".join(out)

    s = report["summary_metrics"]
    t = report["targets"]
    p = report["profile_summary"]
    summary_rows = [
        ["Periode", f"{report['meta']['period_start']} s/d {report['meta']['period_end']}", "Metadata"],
        ["IMT", f"{p['bmi']} ({p['bmi_category']})", "Kalkulasi"],
        ["Target Kalori (kkal/hari)", t["calories"], "Target Estimasi"],
        ["Rata-rata Kalori Tercatat (kkal)", s["avg_calories_est"], "Estimasi (hari tercatat saja)"],
        ["Rata-rata Protein (g)", s["avg_protein_g_est"], "Estimasi"],
        ["Rata-rata Air Minum (ml)", s["avg_water_ml_actual"], "Data Aktual"],
        ["Rata-rata Tidur (jam)", s["avg_sleep_hours_actual"], "Data Aktual"],
        ["Total Durasi Aktivitas (menit)", s["total_activity_minutes_actual"], "Data Aktual"],
        ["Perubahan Berat Badan (kg)", s["weight_delta_kg"], "Data Aktual"],
    ]
    tl_headers = ["Tanggal", "Kalori (est)", "Protein g (est)", "Karbo g (est)", "Lemak g (est)", "Air ml (aktual)", "Tidur jam (aktual)", "Berat kg (aktual)", "Menit olahraga (aktual)"]
    tl_rows = [
        [r["date"], r["calories_est"], r["protein_g_est"], r["carbs_g_est"], r["fat_g_est"], r["water_ml_actual"], r["sleep_hours_actual"], r["weight_kg_actual"], r["activity_minutes_actual"]]
        for r in report["timeline"]
    ]
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<?mso-application progid="Excel.Sheet"?>'
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" '
        'xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
        + _sheet("Ringkasan", ["Indikator", "Nilai", "Klasifikasi Data"], summary_rows)
        + _sheet("Harian", tl_headers, tl_rows)
        + "</Workbook>"
    )
    return xml.encode("utf-8")


def _safe_ascii(text: str) -> str:
    return (text or "").encode("latin-1", errors="replace").decode("latin-1")


def _render_trend_chart(report: dict[str, Any]) -> Path | None:
    tl = report["timeline"]
    logged = [(r["date"][5:], r["calories_est"]) for r in tl if r["calories_est"] is not None]
    if not logged:
        return None
    fig, ax = plt.subplots(figsize=(6.4, 2.4))
    xs = [x[0] for x in logged]
    ys = [x[1] for x in logged]
    ax.plot(xs, ys, marker="o", color="#0F766E", linewidth=2, label="Konsumsi (estimasi)")
    ax.axhline(report["targets"]["calories"], color="#64748B", linestyle="--", linewidth=1.2, label="Target harian")
    ax.set_ylabel("kkal")
    ax.set_title("Tren Asupan Kalori Harian (Hanya Hari Tercatat)")
    if len(xs) > 10:
        step = max(1, len(xs) // 8)
        ax.set_xticks(range(0, len(xs), step))
        ax.set_xticklabels(xs[::step], rotation=30, fontsize=8)
    else:
        ax.tick_params(axis="x", labelsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    fig.savefig(tmp.name, dpi=140)
    plt.close(fig)
    return Path(tmp.name)


def export_report_pdf(report: dict[str, Any]) -> bytes:
    """Bangun laporan kesehatan PDF profesional siap bawa ke konsultasi dokter/ahli gizi."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header
    pdf.set_fill_color(15, 118, 110)
    pdf.rect(0, 0, 210, 26, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_xy(12, 6)
    pdf.cell(0, 8, _safe_ascii("NutriLife AI - Laporan Nutrisi & Kesehatan Personal"))
    pdf.set_font("Helvetica", "", 9)
    pdf.set_xy(12, 15)
    meta = report["meta"]
    pdf.cell(0, 6, _safe_ascii(f"Pengguna: {meta['user_display_name']}  |  Periode: {meta['period_start']} s/d {meta['period_end']} ({meta['span_days']} hari)"))

    pdf.set_text_color(20, 30, 35)
    pdf.set_y(32)

    def _fmt(v: Any, unit: str = "") -> str:
        if v is None:
            return "Tidak tersedia"
        return f"{v} {unit}".strip()

    # Ringkasan Profil & Target
    p = report["profile_summary"]
    t = report["targets"]
    s = report["summary_metrics"]

    pdf.set_font("Helvetica", "B", 11)
    pdf.set_x(pdf.l_margin)
    pdf.cell(pdf.epw, 7, _safe_ascii("1. Ringkasan Profil & Target Harian (untuk Konsultasi Tenaga Kesehatan)"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 9.5)
    lines = [
        f"Usia / Jenis Kelamin : {p['age']} tahun / {p['sex']}",
        f"Tinggi / Berat Acuan : {p['height_cm']} cm / {p['weight_used_kg']} kg (IMT: {p['bmi']} - {p['bmi_category']})",
        f"Alergi / Kondisi     : {', '.join(p['allergies']) or 'Tidak ada'} | {', '.join(p['conditions']) or 'Tidak ada'}",
        f"Target Harian (Est.) : {t['calories']} kkal | Protein {t['protein_g']} g | Karbo {t['carbs_g']} g | Lemak {t['fat_g']} g | Air {t['water_ml']} ml",
        f"Batas Aman Harian    : Natrium <= {t['sodium_max_mg']} mg | Gula <= {t['sugar_max_g']} g | Lemak Jenuh <= {t['sat_fat_max_g']} g",
    ]
    for ln in lines:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5.5, _safe_ascii(ln), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_x(pdf.l_margin)
    pdf.cell(pdf.epw, 7, _safe_ascii("2. Ringkasan Periode (Data Aktual vs Estimasi)"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 9.5)
    summary_lines = [
        f"Hari dengan catatan makanan   : {s['food_days_logged']} dari {meta['span_days']} hari",
        f"Rata-rata kalori (estimasi)   : {_fmt(s['avg_calories_est'], 'kkal/hari')}",
        f"Rata-rata protein (estimasi)  : {_fmt(s['avg_protein_g_est'], 'g/hari')}",
        f"Rata-rata serat (estimasi)    : {_fmt(s['avg_fiber_g_est'], 'g/hari')}",
        f"Rata-rata natrium (estimasi)  : {_fmt(s['avg_sodium_mg_est'], 'mg/hari')}",
        f"Rata-rata air minum (aktual)  : {_fmt(s['avg_water_ml_actual'], 'ml/hari')}",
        f"Rata-rata tidur (aktual)      : {_fmt(s['avg_sleep_hours_actual'], 'jam/hari')}",
        f"Total olahraga (aktual/est.)  : {_fmt(s['total_activity_minutes_actual'], 'menit')} | {_fmt(s['total_activity_kcal_est'], 'kkal est.')}",
        f"Tren berat badan (aktual)     : {_fmt(s['weight_start_kg'], 'kg')} -> {_fmt(s['weight_end_kg'], 'kg')} (selisih: {_fmt(s['weight_delta_kg'], 'kg')})",
    ]
    for ln in summary_lines:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5.5, _safe_ascii(ln), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Grafik tren jika ada data
    chart_path = _render_trend_chart(report)
    if chart_path and chart_path.exists():
        pdf.ln(3)
        pdf.image(str(chart_path), x=14, w=182)
        try:
            chart_path.unlink()
        except OSError:
            pass

    # Temuan indikator kesehatan
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_x(pdf.l_margin)
    pdf.cell(pdf.epw, 7, _safe_ascii("3. Ringkasan Indikator Kesehatan (Bukan Diagnosis)"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 9)
    for f in report["health_findings"][:8]:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5, _safe_ascii(f"- [{f['level'].upper()}] {f['title']}: {f['detail']}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Catatan keterbatasan & disclaimer
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_x(pdf.l_margin)
    pdf.cell(pdf.epw, 6, _safe_ascii("4. Catatan Metodologi, Keterbatasan Data & Disclaimer Medis"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 4.5, _safe_ascii(meta["data_distinction_note"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(1.5)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 4.5, _safe_ascii(meta["disclaimer"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    return bytes(pdf.output())
