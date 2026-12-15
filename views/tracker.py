from datetime import timedelta

import pandas as pd
import streamlit as st

from nutrilife import db, ui
from nutrilife.config import ACTIVITY_TYPES, MEALS
from nutrilife.foods import load_foods
from nutrilife.health import estimate_burn
from nutrilife.timeutil import fmt_date, iso, today

st.title("Tracker & Progres")

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
tg = ui.targets(prof)

tab_day, tab_progress = st.tabs(["Catat harian", "Perkembangan"])

# ------------------------------------------------------------------ catat harian
with tab_day:
    day = st.date_input("Tanggal", value=today(), max_value=today() + timedelta(days=1), key="trk_day")
    d = iso(day)
    st.caption(fmt_date(day))
    daily = (db.get_daily(u["id"], d, d) or [{}])[0]

    st.subheader("Makanan")
    foods = load_foods()
    with st.form("quick_food", clear_on_submit=True):
        c = st.columns([3, 1, 2, 1], vertical_alignment="bottom")
        fid = c[0].selectbox("Makanan", list(foods.index), format_func=lambda i: foods.loc[i, "name"])
        portion = c[1].number_input("Porsi", 0.25, 10.0, 1.0, 0.25)
        meal = c[2].selectbox("Waktu makan", list(MEALS), format_func=MEALS.get)
        if c[3].form_submit_button("Tambah", type="primary", icon=":material/add:"):
            db.add_food_log(u["id"], d, meal, foods.loc[fid].to_dict(), portion, "tracker")
            st.rerun()

    with st.expander("Catat makanan yang tidak ada di daftar"):
        with st.form("custom_food", clear_on_submit=True):
            name = st.text_input("Nama makanan")
            c = st.columns(4)
            kcal = c[0].number_input("Kalori (kkal)", 0.0, 5000.0, 0.0)
            prot = c[1].number_input("Protein (g)", 0.0, 500.0, 0.0)
            carb = c[2].number_input("Karbohidrat (g)", 0.0, 800.0, 0.0)
            fat = c[3].number_input("Lemak (g)", 0.0, 500.0, 0.0)
            c = st.columns(4)
            sat = c[0].number_input("Lemak jenuh (g)", 0.0, 200.0, 0.0)
            sug = c[1].number_input("Gula (g)", 0.0, 500.0, 0.0)
            sod = c[2].number_input("Natrium (mg)", 0.0, 20000.0, 0.0)
            fib = c[3].number_input("Serat (g)", 0.0, 200.0, 0.0)
            meal_c = st.selectbox("Waktu makan", list(MEALS), format_func=MEALS.get, key="custom_meal")
            if st.form_submit_button("Simpan", icon=":material/save:"):
                if not name.strip():
                    st.error("Nama makanan wajib diisi.")
                else:
                    custom = {"id": "custom", "name": name.strip(), "calories": kcal, "protein": prot, "carbs": carb, "fat": fat, "sat_fat": sat, "sugar": sug, "sodium_mg": sod, "fiber": fib}
                    db.add_food_log(u["id"], d, meal_c, custom, 1.0, "manual")
                    st.rerun()

    logs = db.get_food_logs(u["id"], d, d)
    if logs:
        for l in logs:
            c = st.columns([5, 2, 1], vertical_alignment="center")
            c[0].markdown(f"**{l['food_name']}** x{l['portion']:g}  \n{MEALS.get(l['meal'], l['meal'])}")
            c[1].markdown(f"{l['calories']:.0f} kkal  \nP {l['protein']:.0f} g")
            if c[2].button("", key=f"del_food_{l['id']}", icon=":material/delete:", help="Hapus"):
                db.delete_food_log(u["id"], l["id"])
                st.rerun()
        total = {k: sum(l[k] or 0 for l in logs) for k in ("calories", "protein", "carbs", "fat")}
        st.markdown(f"**Total:** {total['calories']:.0f} / {tg['calories']} kkal | protein {total['protein']:.0f} / {tg['protein_g']} g | karbo {total['carbs']:.0f} g | lemak {total['fat']:.0f} g")
        st.progress(min(total["calories"] / tg["calories"], 1.0))
    else:
        st.caption("Belum ada makanan tercatat pada tanggal ini.")

    st.subheader("Air, tidur, dan berat badan")
    water = daily.get("water_ml") or 0
    c = st.columns([2, 1, 1, 1], vertical_alignment="center")
    c[0].progress(min(water / tg["water_ml"], 1.0), text=f"Air {water} / {tg['water_ml']} ml")
    for col, ml in zip(c[1:], (250, 500, -250)):
        if col.button(f"{ml:+d} ml", key=f"water_{ml}"):
            db.upsert_daily(u["id"], d, water_ml=max(0, water + ml))
            st.rerun()
    with st.form("metrics"):
        c = st.columns([1, 1, 1], vertical_alignment="bottom")
        sleep = c[0].number_input("Tidur (jam)", 0.0, 24.0, float(daily.get("sleep_hours") or 0.0), 0.5)
        weight = c[1].number_input("Berat badan (kg)", 0.0, 250.0, float(daily.get("weight_kg") or 0.0), 0.1)
        if c[2].form_submit_button("Simpan", icon=":material/save:"):
            fields = {}
            if sleep:
                fields["sleep_hours"] = sleep
            if weight:
                fields["weight_kg"] = weight
            db.upsert_daily(u["id"], d, **fields)
            st.toast("Tersimpan.", icon=":material/check:")

    st.subheader("Aktivitas")
    with st.form("act_form", clear_on_submit=True):
        c = st.columns([3, 1, 1], vertical_alignment="bottom")
        act = c[0].selectbox("Jenis", list(ACTIVITY_TYPES))
        mins = c[1].number_input("Menit", 5, 480, 30, 5)
        if c[2].form_submit_button("Tambah", icon=":material/add:"):
            db.add_activity(u["id"], d, act, mins, estimate_burn(ACTIVITY_TYPES[act], prof["weight_kg"], mins))
            st.rerun()
    for a in db.get_activities(u["id"], d, d):
        c = st.columns([5, 2, 1], vertical_alignment="center")
        c[0].markdown(f"**{a['activity']}** {a['notes'] or ''}")
        c[1].markdown(f"{a['minutes']:.0f} menit | {a['kcal_burned']:.0f} kkal")
        if c[2].button("", key=f"del_act_{a['id']}", icon=":material/delete:", help="Hapus"):
            db.delete_activity(u["id"], a["id"])
            st.rerun()

# ------------------------------------------------------------------ perkembangan
with tab_progress:
    span = st.radio("Rentang", [7, 30, 90], format_func=lambda n: {7: "Mingguan (7 hari)", 30: "Bulanan (30 hari)", 90: "3 bulan"}[n], horizontal=True)
    end = today()
    start = end - timedelta(days=span - 1)
    s_iso, e_iso = iso(start), iso(end)
    dates = pd.date_range(start, end).date
    index = pd.Index([x.isoformat() for x in dates], name="Tanggal")

    logs = pd.DataFrame(db.get_food_logs(u["id"], s_iso, e_iso))
    acts = pd.DataFrame(db.get_activities(u["id"], s_iso, e_iso))
    daily_df = pd.DataFrame(db.get_daily(u["id"], s_iso, e_iso))

    if logs.empty and acts.empty and daily_df.empty:
        st.info("Belum ada data pada rentang ini. Mulai catat makanan dan aktivitas di tab 'Catat harian'.")
        st.stop()

    if not logs.empty:
        per_day = logs.groupby("log_date")[["calories", "protein", "carbs", "fat"]].sum().reindex(index, fill_value=0)
        days_logged = int((per_day["calories"] > 0).sum())
        avg = per_day[per_day["calories"] > 0].mean()
        c = st.columns(4)
        c[0].metric("Hari tercatat", f"{days_logged} / {span}")
        c[1].metric("Rata-rata kalori", f"{avg['calories']:.0f} kkal", f"target {tg['calories']}", delta_color="off")
        c[2].metric("Rata-rata protein", f"{avg['protein']:.0f} g", f"target {tg['protein_g']}", delta_color="off")
        near = ((per_day["calories"] >= 0.9 * tg["calories"]) & (per_day["calories"] <= 1.1 * tg["calories"])).sum()
        c[3].metric("Hari sesuai target kalori", f"{near}", help="Kalori dalam rentang 90-110% target")

        st.markdown("**Konsumsi kalori**")
        cal = per_day[["calories"]].rename(columns={"calories": "Kalori"})
        cal["Target"] = tg["calories"]
        st.line_chart(cal, color=["#2E7D5B", "#999999"])
        st.markdown("**Konsumsi protein**")
        pr = per_day[["protein"]].rename(columns={"protein": "Protein (g)"})
        pr["Target"] = tg["protein_g"]
        st.line_chart(pr, color=["#2E7D5B", "#999999"])
    else:
        st.caption("Belum ada catatan makanan pada rentang ini.")

    if not daily_df.empty:
        wdf = daily_df.dropna(subset=["weight_kg"])
        if not wdf.empty:
            st.markdown("**Perkembangan berat badan**")
            st.line_chart(wdf.set_index("log_date")[["weight_kg"]].rename(columns={"weight_kg": "Berat (kg)"}))
            change = wdf["weight_kg"].iloc[-1] - wdf["weight_kg"].iloc[0]
            st.caption(f"Perubahan pada rentang ini: {change:+.1f} kg (dari {wdf['weight_kg'].iloc[0]:g} ke {wdf['weight_kg'].iloc[-1]:g} kg).")
        w = daily_df.set_index("log_date").reindex(index)
        c = st.columns(2)
        with c[0]:
            st.markdown("**Air minum (ml)**")
            st.bar_chart(w[["water_ml"]].fillna(0).rename(columns={"water_ml": "Air (ml)"}), color="#3A8FB7")
        with c[1]:
            st.markdown("**Tidur (jam)**")
            st.bar_chart(w[["sleep_hours"]].fillna(0).rename(columns={"sleep_hours": "Tidur (jam)"}), color="#7B6CB5")

    if not acts.empty:
        st.markdown("**Aktivitas fisik**")
        a_day = acts.groupby("log_date")[["minutes", "kcal_burned"]].sum().reindex(index, fill_value=0)
        c = st.columns(3)
        c[0].metric("Total menit", f"{a_day['minutes'].sum():.0f}")
        c[1].metric("Total kalori terbakar", f"{a_day['kcal_burned'].sum():.0f} kkal")
        c[2].metric("Hari aktif", int((a_day["minutes"] > 0).sum()))
        st.bar_chart(a_day[["minutes"]].rename(columns={"minutes": "Menit"}), color="#E0A030")
