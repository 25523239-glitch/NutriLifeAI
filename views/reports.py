"""Health Report & Export: Harian, Mingguan, Bulanan, Custom Range + ekspor PDF/CSV/JSON/Excel."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st

from nutrilife import design_system, reports, ui
from nutrilife.timeutil import iso

design_system.render_page_header(
    "Laporan Kesehatan & Ekspor",
    "Susun ringkasan nutrisi, hidrasi, tidur, aktivitas, dan indikator kesehatan yang membedakan data aktual, estimasi, dan data tidak tersedia. Siap dibawa ke konsultasi tenaga kesehatan.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
today_d = ui.user_today()
prefs = ui.preferences()

c1, c2, c3 = st.columns([2, 1.2, 1.2])
mode = c1.selectbox("Periode laporan", ["Harian (hari ini)", "Mingguan (7 hari)", "Bulanan (30 hari)", "Rentang kustom"], index=1)
if mode == "Rentang kustom":
    start = c2.date_input("Dari tanggal", value=today_d - timedelta(days=13))
    end = c3.date_input("Sampai tanggal", value=today_d)
    if start > end:
        start, end = end, start
else:
    span = {"Harian (hari ini)": 1, "Mingguan (7 hari)": 7, "Bulanan (30 hari)": 30}[mode]
    end = today_d
    start = end - timedelta(days=span - 1)
    c2.metric("Mulai", iso(start))
    c3.metric("Akhir", iso(end))

rep = reports.build_report_data(u, start, end)
s = rep["summary_metrics"]
t = rep["targets"]

st.info(rep["meta"]["data_distinction_note"], icon=":material/fact_check:")

def _fmt(v, unit=""):
    return f"{v} {unit}".strip() if v is not None else "Tidak tersedia"

m1, m2, m3, m4 = st.columns(4)
m1.metric("Rata-rata Kalori (Est.)", _fmt(s["avg_calories_est"], "kkal"), f"Target {t['calories']} kkal", delta_color="off")
m2.metric("Rata-rata Protein (Est.)", _fmt(s["avg_protein_g_est"], "g"), f"Target {t['protein_g']} g", delta_color="off")
m3.metric(
    "Rata-rata Air (Aktual)",
    ui.fmt_water(s["avg_water_ml_actual"], prefs) if s["avg_water_ml_actual"] is not None else "Tidak tersedia",
    f"Target {ui.fmt_water(t['water_ml'], prefs)}",
    delta_color="off",
)
m4.metric("Rata-rata Tidur (Aktual)", _fmt(s["avg_sleep_hours_actual"], "jam"), f"Target {t['sleep_hours']:g} jam", delta_color="off")

m5, m6, m7, m8 = st.columns(4)
m5.metric("Hari Tercatat Makan", f"{s['food_days_logged']} / {rep['meta']['span_days']}")
m6.metric("Total Olahraga (Aktual)", _fmt(s["total_activity_minutes_actual"], "menit"))
m7.metric(
    "Perubahan Berat (Aktual)",
    ui.fmt_weight_delta(s["weight_delta_kg"], prefs) if s["weight_delta_kg"] is not None else "Tidak tersedia",
)
m8.metric("Rata-rata Natrium (Est.)", _fmt(s["avg_sodium_mg_est"], "mg"), f"Batas {t['sodium_max_mg']} mg", delta_color="off")

st.subheader("Tabel Harian (Sel Kosong = Data Tidak Tersedia)")
tl_df = pd.DataFrame(rep["timeline"]).rename(columns={
    "date": "Tanggal",
    "calories_est": "Kalori (est)",
    "protein_g_est": "Protein g (est)",
    "carbs_g_est": "Karbo g (est)",
    "fat_g_est": "Lemak g (est)",
    "water_ml_actual": "Air ml (aktual)",
    "sleep_hours_actual": "Tidur jam (aktual)",
    "weight_kg_actual": "Berat kg (aktual)",
    "activity_minutes_actual": "Olahraga mnt (aktual)",
})
st.dataframe(tl_df[["Tanggal", "Kalori (est)", "Protein g (est)", "Air ml (aktual)", "Tidur jam (aktual)", "Berat kg (aktual)", "Olahraga mnt (aktual)"]], hide_index=True, width="stretch")

st.subheader("Unduh Laporan")
base_name = f"nutrilife_laporan_{iso(start)}_{iso(end)}"
d1, d2, d3, d4 = st.columns(4)
pdf_bytes = reports.export_report_pdf(rep)
d1.download_button("Unduh PDF (Siap Konsultasi)", data=pdf_bytes, file_name=f"{base_name}.pdf", mime="application/pdf", type="primary", icon=":material/picture_as_pdf:", width="stretch")
d2.download_button("Unduh CSV", data=reports.export_report_csv(rep), file_name=f"{base_name}.csv", mime="text/csv", icon=":material/table_view:", width="stretch")
d3.download_button("Unduh Excel (.xls)", data=reports.export_report_excel_xml(rep), file_name=f"{base_name}.xls", mime="application/vnd.ms-excel", icon=":material/grid_on:", width="stretch")
d4.download_button("Unduh JSON", data=reports.export_report_json(rep), file_name=f"{base_name}.json", mime="application/json", icon=":material/code:", width="stretch")

st.caption(rep["meta"]["disclaimer"])
