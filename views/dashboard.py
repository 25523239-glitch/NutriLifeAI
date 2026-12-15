"""Smart Dashboard: ringkasan personal real-time berbasis data aktual pengguna."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, fitness, recommender, ui
from nutrilife.config import MEALS
from nutrilife.health import bmi, bmi_category
from nutrilife.planner import CATEGORY_LABELS
from nutrilife.timeutil import fmt_date, iso

u = ui.user()
d = ui.user_today()
theme = ui.current_theme()

design_system.render_page_header(f"Halo, {u['display_name']}", fmt_date(d))

if not ui.require_profile():
    st.stop()

prof = ui.profile()
tg = ui.targets(prof)
prefs = ui.preferences()
day = iso(d)

logs = db.get_food_logs(u["id"], day, day)
acts = db.get_activities(u["id"], day, day)
daily = (db.get_daily(u["id"], day, day) or [{}])[0]

eaten = {
    k: sum(float(entry.get(k) or 0.0) for entry in logs)
    for k in ("calories", "protein", "carbs", "fat", "sodium_mg", "sugar", "sat_fat", "fiber")
}
energy_info = fitness.energy_accounting(prof, tg, acts)
water = daily.get("water_ml")
sleep = daily.get("sleep_hours")
steps = daily.get("steps")

# Peringatan klinis & mode keamanan
if tg.get("safety_mode") != "normal":
    st.info(
        "Profil berada pada mode edukasi/kehati-hatian klinis. Angka target bersifat acuan umum dan perlu diverifikasi tenaga kesehatan.",
        icon=":material/health_and_safety:",
    )

# Baris ring visual utama (Progress Ring SVG dengan angka aktual)
r1, r2, r3, r4 = st.columns(4)
with r1:
    design_system.render_progress_ring("Kalori Hari Ini", eaten["calories"], tg["calories"], "kkal", theme=theme)
with r2:
    design_system.render_progress_ring("Protein", eaten["protein"], tg["protein_g"], "g", theme=theme)
with r3:
    design_system.render_progress_ring("Karbohidrat", eaten["carbs"], tg["carbs_g"], "g", theme=theme)
with r4:
    design_system.render_progress_ring("Lemak", eaten["fat"], tg["fat_g"], "g", theme=theme)

st.write("")
m1, m2, m3, m4 = st.columns(4)
m1.metric(
    "Hidrasi",
    f"{ui.fmt_water(water, prefs)} / {ui.fmt_water(tg['water_ml'], prefs)}" if water is not None else f"Belum dicatat / {ui.fmt_water(tg['water_ml'], prefs)}",
)
m2.metric(
    "Aktivitas (est.)",
    f"{energy_info['gross_logged_kcal']} kkal" if acts else "0 menit",
    f"{energy_info['total_minutes']} menit tercatat" if acts else "Belum ada latihan",
    delta_color="off",
)
m3.metric("Tidur semalam", f"{sleep:g} jam" if sleep is not None else "Belum dicatat", f"Target {tg['sleep_hours']:g} jam", delta_color="off")
bmi_val = bmi(tg["weight_used_kg"], prof["height_cm"])
m4.metric("IMT & Berat Acuan", f"{bmi_val} ({ui.fmt_weight(tg['weight_used_kg'], prefs)})", bmi_category(bmi_val), delta_color="off")

# Progress bar tambahan untuk hidrasi & serat
p1, p2 = st.columns(2)
with p1:
    w_pct = min((water or 0) / max(tg["water_ml"], 1), 1.0)
    st.progress(w_pct, text=f"Hidrasi: {ui.fmt_water(water or 0, prefs)} / {ui.fmt_water(tg['water_ml'], prefs)} ({w_pct:.0%})")
with p2:
    f_pct = min(eaten["fiber"] / max(tg["fiber_min_g"], 1), 1.0)
    st.progress(f_pct, text=f"Serat: {eaten['fiber']:.1f} / {tg['fiber_min_g']} g ({f_pct:.0%})")

# Peringatan batas harian yang terlampaui
alerts = []
if eaten["sodium_mg"] > tg["sodium_max_mg"]:
    alerts.append(f"Natrium hari ini {eaten['sodium_mg']:.0f} mg melebihi batas {tg['sodium_max_mg']} mg.")
if eaten["sugar"] > tg["sugar_max_g"]:
    alerts.append(f"Gula hari ini {eaten['sugar']:.1f} g melebihi batas {tg['sugar_max_g']} g.")
if eaten["sat_fat"] > tg["sat_fat_max_g"]:
    alerts.append(f"Lemak jenuh hari ini {eaten['sat_fat']:.1f} g melebihi batas {tg['sat_fat_max_g']} g.")
for a_msg in alerts:
    st.warning(a_msg, icon=":material/warning:")

# Shortcut cepat fitur utama
st.markdown("##### Aksi Cepat")
sc = st.columns(5)
sc[0].page_link("views/scanner.py", label="Pindai Makanan", icon=":material/photo_camera:")
sc[1].page_link("views/search.py", label="Cari Makanan", icon=":material/search:")
sc[2].page_link("views/planner.py", label="Smart Planner", icon=":material/calendar_month:")
sc[3].page_link("views/tracker.py", label="Catat Harian", icon=":material/show_chart:")
sc[4].page_link("views/assistant.py", label="Tanya AI", icon=":material/forum:")

st.divider()

left, right = st.columns([1.35, 1.0], gap="large")
with left:
    st.subheader("Catatan Makanan Hari Ini")
    if logs:
        df = pd.DataFrame(logs)
        df["Waktu"] = df["meal"].map(MEALS)
        df = df.rename(columns={"food_name": "Makanan", "portion": "Porsi", "calories": "Kkal", "protein": "Protein (g)", "sodium_mg": "Natrium (mg)"})
        st.dataframe(df[["Waktu", "Makanan", "Porsi", "Kkal", "Protein (g)", "Natrium (mg)"]].round(1), hide_index=True, width="stretch")
    else:
        design_system.render_empty_state(
            "Belum ada catatan makanan hari ini",
            "Catatan asupan harian membantu melacak sisa kalori, protein, dan batas natrium/gula Anda.",
            "Gunakan AI Food Scanner, Cari Makanan, atau tab Tracker untuk mencatat makanan pertama hari ini.",
        )

    st.subheader("Rekomendasi Makanan untuk Sisa Target Hari Ini")
    recs = recommender.recommend(
        prof,
        tg,
        top_n=3,
        user_id=u["id"],
        strict_allergen=bool(prefs.get("strict_allergen_mode", True)),
        daily_consumed=eaten,
        feedback=db.get_food_feedback(u["id"]),
        favorites=db.get_favorites(u["id"]),
        recent_ids=db.recent_food_ids(u["id"], limit=10),
    )
    if recs:
        for r in recs:
            f = r["food"]
            with st.container(border=True):
                rc1, rc2 = st.columns([4, 1], vertical_alignment="center")
                rc1.markdown(
                    f"**{f['name']}** ({f['portion_desc']})  \n"
                    f"{f['calories']:.0f} kkal | P {f['protein']:g} g | K {f['carbs']:g} g | L {f['fat']:g} g"
                )
                rc1.caption("Alasan: " + "; ".join(r["reasons"]))
                if rc2.button("Catat", key=f"dash_rec_{f['id']}", icon=":material/add:"):
                    db.add_food_log(u["id"], day, "makan_siang", f, 1.0, "recommendation")
                    st.toast(f"{f['name']} dicatat.", icon=":material/check:")
                    st.rerun()
    else:
        st.caption("Tidak ada rekomendasi yang lolos seluruh batasan profil saat ini.")

with right:
    st.subheader("Jadwal & Rencana Hari Ini")
    plan = db.get_plan_items(u["id"], day, day)
    if not plan:
        design_system.render_empty_state(
            "Belum ada rencana untuk hari ini",
            "Buat rencana makan, minum, latihan, dan tidur otomatis di Smart Planner.",
            "Buka halaman Smart Planner untuk menyusun jadwal mingguan/bulanan.",
        )
    else:
        done_cnt = sum(1 for it in plan if it["done"])
        st.caption(f"Progres jadwal hari ini: {done_cnt}/{len(plan)} selesai")
        for item in plan:
            label = f"{item['plan_time'] or '--:--'} | {CATEGORY_LABELS.get(item['category'], item['category'])}: {item['title']}"
            checked = st.checkbox(label, value=bool(item["done"]), key=f"dash_plan_{item['id']}", help=item["detail"] or None)
            if checked != bool(item["done"]):
                db.set_plan_done(u["id"], item["id"], checked)
                st.rerun()

    st.subheader("Tren Berat Badan (30 Hari Terakhir)")
    w_rows = db.get_daily(u["id"], iso(d - timedelta(days=29)), day)
    w_points = [(r["log_date"], r["weight_kg"]) for r in w_rows if r.get("weight_kg") is not None]
    if len(w_points) >= 2:
        wdf = pd.DataFrame(w_points, columns=["Tanggal", "Berat (kg)"]).set_index("Tanggal")
        st.line_chart(wdf, height=200, color=design_system.get_tokens(theme)["chart_primary"])
        delta_w = w_points[-1][1] - w_points[0][1]
        st.caption(
            f"Perubahan 30 hari: {ui.fmt_weight_delta(delta_w, prefs)} "
            f"({ui.fmt_weight(w_points[0][1], prefs)} ke {ui.fmt_weight(w_points[-1][1], prefs)})."
        )
    elif len(w_points) == 1:
        st.caption(f"Tercatat 1 titik berat badan: {ui.fmt_weight(w_points[0][1], prefs)} pada {w_points[0][0]}. Catat kembali di Tracker untuk melihat tren.")
    else:
        st.caption("Belum ada catatan berat badan dalam 30 hari terakhir. Catat berat badan berkala di Tracker.")
