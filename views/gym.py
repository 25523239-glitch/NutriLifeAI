"""Gym & Fitness Nutrition: skrining medis, akuntansi energi tanpa double counting,
workout planner terstruktur, pencatatan kardio & beban (set/rep/beban/istirahat), dan nutrisi latihan."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, fitness, recommender, ui
from nutrilife.config import ACTIVITY_TYPES, INTENSITY_FACTORS
from nutrilife.timeutil import iso

design_system.render_page_header(
    "Gym & Fitness Nutrition",
    "Perencanaan latihan aman, pencatatan set/repetisi/beban, estimasi pembakaran kalori tanpa penghitungan ganda TDEE, serta nutrisi pra dan pasca latihan.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
p = ui.profile()
tg = ui.targets(p)
prefs = ui.preferences()
strict = bool(prefs.get("strict_allergen_mode", True))
feedback = db.get_food_feedback(u["id"])
favs = db.get_favorites(u["id"])
today_d = ui.user_today()
today_iso = iso(today_d)
w = tg["weight_used_kg"]

today_acts = db.get_activities(u["id"], today_iso, today_iso)
energy_acc = fitness.energy_accounting(p, tg, today_acts)
screen = fitness.medical_exercise_screening(p)
guide = fitness.workout_nutrition_guide(p, tg)

# Skrining keamanan medis
if screen["risk_level"] == "tinggi":
    st.error("Mode Kehati-hatian Latihan Aktif: " + " ".join(screen["advisories"]), icon=":material/health_and_safety:")
elif screen["advisories"]:
    st.warning("Catatan Keselamatan Latihan: " + " ".join(screen["advisories"]), icon=":material/warning:")

c = st.columns(4)
c[0].metric("Target Kalori Harian (TDEE)", f"{tg['calories']} kkal", f"Sudah mencakup aktivitas '{p['activity']}'", delta_color="off")
c[1].metric("Estimasi Burn Tercatat", f"{energy_acc['gross_logged_kcal']} kkal", f"Tambahan di atas TDEE: +{energy_acc['incremental_above_tdee_kcal']} kkal", delta_color="off")
c[2].metric("Target Protein", f"{tg['protein_g']} g", f"{tg['protein_g'] / max(w, 1):.1f} g/kg BB", delta_color="off")
c[3].metric("Target Hidrasi", ui.fmt_water(tg["water_ml"], prefs), f"Pra-latihan: {guide['hydration_pre_ml']}", delta_color="off")
st.caption(energy_acc["explanation"])

tab_plan, tab_cardio, tab_strength, tab_nutr = st.tabs([
    "Program Latihan",
    "Catat Aktivitas & Kardio",
    "Log Beban (Set / Rep / Beban)",
    "Nutrisi & Hidrasi Latihan",
])

with tab_plan:
    wplan = fitness.generate_workout_plan(p)
    st.markdown(f"**{wplan['summary']}**")
    for sess in wplan["sessions"]:
        with st.expander(f"{sess['day']} - {sess['focus']}", expanded=True):
            st.dataframe(pd.DataFrame(sess["exercises"]), hide_index=True, width="stretch")

with tab_cardio:
    st.subheader("Catat Aktivitas Olahraga")
    with st.form("activity_form", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns([2, 1, 1.3, 1.2])
        act = c1.selectbox("Jenis aktivitas", list(ACTIVITY_TYPES))
        minutes = c2.number_input("Durasi (menit)", 5, 480, 45, step=5)
        intensity = c3.selectbox("Intensitas", list(INTENSITY_FACTORS), index=1, format_func=lambda k: INTENSITY_FACTORS[k][0])
        day = c4.date_input("Tanggal", value=today_d)
        notes = st.text_input("Catatan (opsional)", placeholder="mis. lari zona 2 di taman")
        est_kcal = fitness.calculate_activity_burn(act, w, minutes, intensity)
        st.caption(f"Estimasi pembakaran kotor: sekitar **{est_kcal} kkal** (MET {ACTIVITY_TYPES[act]}, berat {w:g} kg). Angka merupakan estimasi, bukan pengukuran langsung.")
        if st.form_submit_button("Simpan Aktivitas", type="primary", icon=":material/fitness_center:"):
            db.add_activity(u["id"], iso(day), act, minutes, est_kcal, notes, intensity=intensity)
            st.toast("Aktivitas olahraga tersimpan.", icon=":material/check:")
            st.rerun()

    hist_acts = db.get_activities(u["id"], iso(today_d - timedelta(days=13)), today_iso)
    if hist_acts:
        st.markdown("##### Riwayat Aktivitas 14 Hari Terakhir")
        for a in hist_acts[::-1][:10]:
            ac1, ac2, ac3 = st.columns([4, 2, 1], vertical_alignment="center")
            ac1.markdown(f"**{a['log_date']}** | {a['activity']} ({a.get('intensity') or 'sedang'}) {a.get('notes') or ''}")
            ac2.markdown(f"{a['minutes']:.0f} menit | ~{a['kcal_burned']:.0f} kkal (est.)")
            if ac3.button("", key=f"gym_del_a_{a['id']}", icon=":material/delete:", help="Hapus aktivitas"):
                db.delete_activity(u["id"], a["id"])
                st.rerun()

with tab_strength:
    st.subheader("Catat Latihan Kekuatan (Set, Repetisi, Beban, Istirahat)")
    with st.form("workout_log_form", clear_on_submit=True):
        w1, w2, w3 = st.columns([2, 1.2, 1])
        ex_name = w1.text_input("Nama gerakan*", placeholder="mis. Dumbbell Goblet Squat / Push-up")
        muscle = w2.selectbox("Kelompok otot", ["Dada", "Punggung", "Kaki", "Bahu", "Lengan", "Core", "Seluruh tubuh"])
        w_date = w3.date_input("Tanggal", value=today_d, key="wl_date")

        w4, w5, w6, w7, w8 = st.columns(5)
        sets = w4.number_input("Set", 1, 20, 3)
        reps = w5.number_input("Repetisi", 1, 100, 10)
        load_kg = w6.number_input("Beban (kg, 0=bodyweight)", 0.0, 500.0, 0.0, 2.5)
        rest_sec = w7.number_input("Istirahat (detik)", 15, 300, 60, step=15)
        rpe = w8.number_input("RPE (1-10)", 1.0, 10.0, 7.0, 0.5)
        w_notes = st.text_input("Catatan teknik / progres")
        if st.form_submit_button("Simpan Log Latihan", type="primary", icon=":material/add:"):
            if not ex_name.strip():
                st.error("Nama gerakan wajib diisi.")
            else:
                db.add_workout_log(u["id"], iso(w_date), ex_name, sets, reps, load_kg, rest_sec, muscle, rpe, w_notes)
                st.toast("Log latihan kekuatan tersimpan.", icon=":material/check:")
                st.rerun()

    wlogs = db.get_workout_logs(u["id"], iso(today_d - timedelta(days=29)), today_iso)
    if wlogs:
        wdf = pd.DataFrame(wlogs)
        wdf["volume"] = wdf["sets"] * wdf["reps"] * wdf["load_kg"].clip(lower=1.0)
        st.dataframe(
            wdf[["log_date", "exercise_name", "muscle_group", "sets", "reps", "load_kg", "rest_sec", "rpe"]].iloc[::-1],
            hide_index=True,
            width="stretch",
        )
        vol_day = wdf.groupby("log_date")["volume"].sum()
        if len(vol_day) >= 2:
            st.markdown("**Progres Volume Latihan 30 Hari**")
            st.line_chart(vol_day)
    else:
        st.caption("Belum ada log latihan beban 30 hari terakhir.")

with tab_nutr:
    st.subheader("Panduan Nutrisi & Hidrasi Sekitar Latihan")
    st.table({
        "Fase": ["Sebelum latihan (1-3 jam)", "Saat latihan (>60 menit)", "Sesudah latihan (<2 jam)", "Hidrasi"],
        "Rekomendasi": [guide["pre_workout"], guide["intra_workout"], guide["post_workout"], f"Pra: {guide['hydration_pre_ml']}. {guide['hydration_post_note']}"],
    })
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Rekomendasi Makanan Pra-Latihan**")
        for r in recommender.recommend(p, tg, meal=None, top_n=4, user_id=u["id"], strict_allergen=strict, context="pre_workout", feedback=feedback, favorites=favs):
            f = r["food"]
            st.markdown(f"- **{f['name']}** ({f['calories']:.0f} kkal, karbo {f['carbs']:g} g, lemak {f['fat']:g} g)")
    with c2:
        st.markdown("**Rekomendasi Makanan Pasca-Latihan**")
        for r in recommender.recommend(p, tg, meal=None, top_n=4, user_id=u["id"], strict_allergen=strict, context="post_workout", feedback=feedback, favorites=favs):
            f = r["food"]
            st.markdown(f"- **{f['name']}** (protein {f['protein']:g} g, {f['calories']:.0f} kkal)")
