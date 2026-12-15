"""Health Analysis: pencatatan pengukuran biometrik longitudinal, grafik tren, interpretasi acuan klinis, dan arahan darurat."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, ui
from nutrilife.config import DISCLAIMER, GLUCOSE_CONTEXTS
from nutrilife.health import analyze_health, bmi, bmi_category, bmr, ideal_weight_range, tdee
from nutrilife.timeutil import iso

design_system.render_page_header(
    "Analisis Kesehatan & Pengukuran Biometrik",
    "Catat indikator kesehatan berkala untuk memantau tren terhadap rentang acuan klinis umum. Aplikasi tidak memberikan diagnosis penyakit.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
p = ui.profile()
tg = ui.targets(p)
prefs = ui.preferences()
meas_list = db.get_health_measurements(u["id"], limit=100)
latest = meas_list[0] if meas_list else None

value = bmi(tg["weight_used_kg"], p["height_cm"])
low, high = ideal_weight_range(p["height_cm"])
c = st.columns(4)
c[0].metric("IMT (Kemenkes RI)", value, bmi_category(value), delta_color="off")
c[1].metric("Rentang berat acuan", f"{ui.fmt_weight(low, prefs)} - {ui.fmt_weight(high, prefs)}", "Tidak membedakan otot vs lemak", delta_color="off")
c[2].metric("BMR (Mifflin-St Jeor)", f"{bmr(p, weight_override=tg['weight_used_kg']):.0f} kkal")
c[3].metric("TDEE (Estimasi)", f"{tdee(p, weight_override=tg['weight_used_kg']):.0f} kkal")

tab_overview, tab_log, tab_trends, tab_targets = st.tabs([
    "Ringkasan & Indikator",
    "Catat Pengukuran Baru",
    "Riwayat & Grafik Tren",
    "Target Gizi & Referensi",
])

with tab_overview:
    findings = analyze_health(p, latest_measurement=latest)
    urgent = [f for f in findings if f.get("urgent")]
    if urgent:
        st.error(
            "PERHATIAN MEDIS SEGERA: Ditemukan angka pengukuran berada pada rentang ekstrem. "
            "Segera hubungi tenaga medis atau kunjungi fasilitas gawat darurat jika disertai keluhan.",
            icon=":material/emergency:",
        )

    icons = {"ok": ":material/check_circle:", "info": ":material/info:", "warn": ":material/warning:", "danger": ":material/dangerous:"}
    boxes = {"ok": st.success, "info": st.info, "warn": st.warning, "danger": st.error}
    for f in findings:
        ref = f"  \n_Referensi: {f['reference']}_" if f.get("reference") else ""
        boxes[f["level"]](f"**{f['title']}**  \n{f['detail']}{ref}", icon=icons[f["level"]])

    if not latest and not (p.get("systolic") or p.get("glucose") or p.get("cholesterol")):
        design_system.render_empty_state(
            "Belum ada catatan biometrik laboratorium atau tensi",
            "Analisis saat ini baru menggunakan antropometri profil (berat & tinggi badan).",
            "Buka tab 'Catat Pengukuran Baru' untuk menyimpan tekanan darah, gula darah, kolesterol, lingkar pinggang, atau detak jantung.",
        )

with tab_log:
    st.subheader("Catat Pengukuran Kesehatan")
    st.caption("Isi hanya angka yang Anda ukur hari ini (biarkan 0 untuk parameter yang tidak diukur). Semua nilai divalidasi rentang wajarnya.")
    with st.form("meas_form", clear_on_submit=True):
        r1 = st.columns(4)
        m_date = r1[0].date_input("Tanggal pengukuran", value=ui.user_today())
        m_weight = r1[1].number_input("Berat badan (kg)", 0.0, 300.0, 0.0, 0.1)
        m_hr = r1[2].number_input("Detak jantung istirahat (bpm)", 0, 220, 0)
        m_waist = r1[3].number_input("Lingkar pinggang (cm)", 0.0, 200.0, 0.0, 0.5)

        r2 = st.columns(4)
        m_sys = r2[0].number_input("Tekanan sistolik (mmHg)", 0, 260, 0)
        m_dia = r2[1].number_input("Tekanan diastolik (mmHg)", 0, 160, 0)
        m_glu = r2[2].number_input("Gula darah (mg/dL)", 0.0, 600.0, 0.0, 1.0)
        m_gctx = r2[3].selectbox("Konteks gula darah", list(GLUCOSE_CONTEXTS), format_func=GLUCOSE_CONTEXTS.get)

        r3 = st.columns(4)
        m_chol = r3[0].number_input("Kolesterol total (mg/dL)", 0.0, 600.0, 0.0, 1.0)
        m_hdl = r3[1].number_input("HDL (mg/dL)", 0.0, 200.0, 0.0, 1.0)
        m_ldl = r3[2].number_input("LDL (mg/dL)", 0.0, 400.0, 0.0, 1.0)
        m_trig = r3[3].number_input("Trigliserida (mg/dL)", 0.0, 1500.0, 0.0, 1.0)

        m_notes = st.text_input("Catatan konteks (mis. setelah istirahat 5 menit, hasil cek lab)")
        if st.form_submit_button("Simpan Pengukuran", type="primary", icon=":material/save:"):
            errs = []
            if m_sys > 0 and m_dia > 0 and m_dia >= m_sys:
                errs.append("Diastolik harus lebih kecil dari sistolik.")
            if m_sys > 0 and not (60 <= m_sys <= 260):
                errs.append("Sistolik harus antara 60 dan 260 mmHg.")
            if m_dia > 0 and not (35 <= m_dia <= 160):
                errs.append("Diastolik harus antara 35 dan 160 mmHg.")
            if m_glu > 0 and not (30 <= m_glu <= 600):
                errs.append("Gula darah harus antara 30 dan 600 mg/dL.")
            payload = {
                "weight_kg": m_weight if m_weight > 0 else None,
                "systolic": int(m_sys) if m_sys > 0 else None,
                "diastolic": int(m_dia) if m_dia > 0 else None,
                "glucose": m_glu if m_glu > 0 else None,
                "glucose_context": m_gctx if m_glu > 0 else None,
                "cholesterol_total": m_chol if m_chol > 0 else None,
                "hdl": m_hdl if m_hdl > 0 else None,
                "ldl": m_ldl if m_ldl > 0 else None,
                "triglycerides": m_trig if m_trig > 0 else None,
                "heart_rate": int(m_hr) if m_hr > 0 else None,
                "waist_cm": m_waist if m_waist > 0 else None,
                "notes": m_notes.strip() or None,
            }
            if errs:
                for e in errs:
                    st.error(e)
            elif not any(v is not None for k, v in payload.items() if k not in ("notes", "glucose_context")):
                st.error("Isi minimal satu angka pengukuran.")
            else:
                db.add_health_measurement(u["id"], iso(m_date), **payload)
                if payload["weight_kg"]:
                    db.upsert_daily(u["id"], iso(m_date), weight_kg=payload["weight_kg"])
                st.success("Pengukuran kesehatan berhasil disimpan.")
                st.rerun()

with tab_trends:
    if not meas_list:
        st.info("Belum ada riwayat pengukuran biometrik.")
    else:
        df_m = pd.DataFrame(meas_list[::-1])
        show_cols = [
            "log_date", "weight_kg", "systolic", "diastolic", "glucose", "glucose_context",
            "cholesterol_total", "hdl", "ldl", "triglycerides", "heart_rate", "waist_cm", "notes",
        ]
        st.dataframe(df_m[show_cols], hide_index=True, width="stretch")

        c_ch1, c_ch2 = st.columns(2)
        with c_ch1:
            bp = df_m.dropna(subset=["systolic", "diastolic"])
            if len(bp) >= 2:
                st.markdown("**Tren Tekanan Darah (mmHg)**")
                st.line_chart(bp.set_index("log_date")[["systolic", "diastolic"]])
        with c_ch2:
            gl = df_m.dropna(subset=["glucose"])
            if len(gl) >= 2:
                st.markdown("**Tren Gula Darah (mg/dL)**")
                st.line_chart(gl.set_index("log_date")[["glucose"]])

        del_id = st.selectbox("Hapus entri pengukuran tertentu", [None] + [m["id"] for m in meas_list], format_func=lambda x: "Pilih ID..." if x is None else f"ID #{x}")
        if del_id and st.button("Hapus Pengukuran Terpilih", icon=":material/delete:"):
            db.delete_health_measurement(u["id"], del_id)
            st.rerun()

with tab_targets:
    st.subheader("Target Gizi & Mikronutrien Harian Anda")
    micro = tg.get("micronutrient_refs") or {}
    rows = {
        "Kalori target": f"{tg['calories']} kkal (total makro: {tg['macro_kcal_total']} kkal)",
        "Protein": f"{tg['protein_g']} g",
        "Karbohidrat": f"{tg['carbs_g']} g",
        "Lemak total": f"{tg['fat_g']} g",
        "Serat (minimal)": f"{tg['fiber_min_g']} g",
        "Lemak jenuh (maks.)": f"{tg['sat_fat_max_g']} g",
        "Gula bebas/tambahan (maks.)": f"{tg['sugar_max_g']} g",
        "Natrium (maks.)": f"{tg['sodium_max_mg']} mg",
        "Air minum": ui.fmt_water(tg["water_ml"], prefs),
        "Tidur": f"{tg['sleep_hours']:g} jam",
        "Acuan Kalsium (AKG)": f"{micro.get('calcium_mg', 1000):.0f} mg",
        "Acuan Zat Besi (AKG)": f"{micro.get('iron_mg', 9):.0f} mg",
        "Acuan Kalium (AKG)": f"{micro.get('potassium_mg', 4700):.0f} mg",
        "Acuan Vitamin C (AKG)": f"{micro.get('vitamin_c_mg', 75):.0f} mg",
    }
    st.table({"Zat gizi": list(rows), "Target / Acuan": list(rows.values())})
    for n in tg["notes"]:
        st.info(n)
    st.caption(f"Formula aktif: {tg['eer_formula']} | Referensi: {'; '.join(tg.get('references') or [])}")

st.caption(DISCLAIMER)
