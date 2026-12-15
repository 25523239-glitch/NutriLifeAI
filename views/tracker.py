"""Daily Lifestyle Tracker & Progress:
Food diary (edit porsi/hapus), air, berat badan, tidur, langkah, mood, kebiasaan, olahraga,
serta grafik harian/mingguan/bulanan/tahunan/custom yang membedakan data kosong dari nol."""
from __future__ import annotations

import json
from datetime import timedelta

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, fitness, ui
from nutrilife.config import ACTIVITY_TYPES, MEALS, MOOD_OPTIONS
from nutrilife.foods import load_foods
from nutrilife.timeutil import fmt_date, iso

design_system.render_page_header(
    "Tracker & Progres Gaya Hidup",
    "Catat konsumsi makanan, hidrasi, berat badan, tidur, langkah, suasana hati, kebiasaan, dan aktivitas fisik. Data kosong ditampilkan apa adanya (tidak diubah menjadi nol).",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
tg = ui.targets(prof)
today_d = ui.user_today()
theme = ui.current_theme()
prefs = ui.preferences()

tab_day, tab_progress = st.tabs(["Catat Harian", "Grafik & Perkembangan"])

with tab_day:
    day = st.date_input("Tanggal", value=today_d, max_value=today_d + timedelta(days=1), key="trk_day")
    d = iso(day)
    st.caption(fmt_date(day))
    daily = (db.get_daily(u["id"], d, d) or [{}])[0]

    # Target aktif pada tanggal terpilih (historical target consistency!)
    day_tg = db.get_target_for_date(u["id"], d) or tg

    st.subheader("Food Diary")
    foods = load_foods(user_id=u["id"])
    with st.form("quick_food", clear_on_submit=True):
        c = st.columns([3, 1, 1.8, 1.1], vertical_alignment="bottom")
        fid = c[0].selectbox("Pilih makanan", list(foods.index), format_func=lambda i: f"{foods.loc[i, 'name']} ({foods.loc[i, 'calories']:.0f} kkal)")
        portion = c[1].number_input("Porsi", 0.25, 10.0, 1.0, 0.25)
        meal = c[2].selectbox("Waktu makan", list(MEALS), format_func=MEALS.get)
        if c[3].form_submit_button("Tambah", type="primary", icon=":material/add:"):
            db.add_food_log(u["id"], d, meal, foods.loc[fid].to_dict(), portion, "tracker")
            st.rerun()

    with st.expander("Catat makanan manual (snapshot nutrisi langsung)"):
        with st.form("custom_food", clear_on_submit=True):
            name = st.text_input("Nama makanan*")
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
            if st.form_submit_button("Simpan Catatan Manual", icon=":material/save:"):
                if not name.strip():
                    st.error("Nama makanan wajib diisi.")
                else:
                    custom = {
                        "id": "custom", "name": name.strip(), "calories": kcal, "protein": prot,
                        "carbs": carb, "fat": fat, "sat_fat": sat, "sugar": sug, "sodium_mg": sod,
                        "fiber": fib, "data_source": "manual_entry",
                    }
                    db.add_food_log(u["id"], d, meal_c, custom, 1.0, "manual")
                    st.rerun()

    logs = db.get_food_logs(u["id"], d, d)
    if logs:
        for log in logs:
            c = st.columns([4.2, 1.8, 1.4, 0.8], vertical_alignment="center")
            c[0].markdown(f"**{log['food_name']}** x{log['portion']:g}  \n{MEALS.get(log['meal'], log['meal'])} | sumber: {log.get('source', 'manual')}")
            c[1].markdown(f"{log['calories']:.0f} kkal  \nP {log['protein']:.1f}g | K {log['carbs']:.1f}g | L {log['fat']:.1f}g")
            new_p = c[2].number_input("Edit porsi", 0.25, 10.0, float(log["portion"]), 0.25, key=f"ed_p_{log['id']}", label_visibility="collapsed")
            if abs(new_p - float(log["portion"])) > 1e-6:
                db.update_food_log(u["id"], log["id"], portion=new_p)
                st.rerun()
            if c[3].button("", key=f"del_food_{log['id']}", icon=":material/delete:", help="Hapus catatan"):
                db.delete_food_log(u["id"], log["id"])
                st.rerun()

        total = {k: sum(float(log.get(k) or 0) for log in logs) for k in ("calories", "protein", "carbs", "fat", "fiber")}
        st.markdown(
            f"**Total hari ini:** {total['calories']:.0f} / {day_tg['calories']} kkal | "
            f"Protein {total['protein']:.1f} / {day_tg['protein_g']} g | Karbo {total['carbs']:.1f} g | "
            f"Lemak {total['fat']:.1f} g | Serat {total['fiber']:.1f} g"
        )
        st.progress(min(total["calories"] / max(day_tg["calories"], 1), 1.0))
    else:
        st.caption("Belum ada makanan tercatat pada tanggal ini.")

    st.divider()
    st.subheader("Air, Berat Badan, Tidur, Langkah & Suasana Hati")
    water = daily.get("water_ml")
    w_display = water if water is not None else 0
    cw = st.columns([2.2, 1, 1, 1], vertical_alignment="center")
    cw[0].progress(
        min(w_display / max(day_tg["water_ml"], 1), 1.0),
        text=(
            f"Air: {ui.fmt_water(water, prefs)} / {ui.fmt_water(day_tg['water_ml'], prefs)}"
            if water is not None
            else f"Air belum dicatat (target {ui.fmt_water(day_tg['water_ml'], prefs)})"
        ),
    )
    for col, ml in zip(cw[1:], (250, 500, -250), strict=True):
        if col.button(f"{ml:+d} ml", key=f"water_{ml}", width="stretch"):
            db.upsert_daily(u["id"], d, water_ml=max(0, w_display + ml))
            st.rerun()

    with st.form("metrics_daily"):
        cm1, cm2, cm3, cm4 = st.columns(4)
        sleep = cm1.number_input("Tidur (jam, 0=kosong)", 0.0, 24.0, float(daily.get("sleep_hours") or 0.0), 0.5)
        weight = cm2.number_input("Berat badan (kg, 0=kosong)", 0.0, 300.0, float(daily.get("weight_kg") or 0.0), 0.1)
        steps = cm3.number_input("Langkah kaki (0=kosong)", 0, 100000, int(daily.get("steps") or 0), step=500)
        mood_keys = [""] + list(MOOD_OPTIONS)
        cur_mood = daily.get("mood") or ""
        mood = cm4.selectbox("Suasana hati (opsional)", mood_keys, index=mood_keys.index(cur_mood) if cur_mood in mood_keys else 0, format_func=lambda k: "Belum dipilih" if not k else MOOD_OPTIONS[k])

        # Habit tracker positif harian
        cur_habits = json.loads(daily.get("habits_json") or "{}")
        st.markdown("**Kebiasaan Sehat Hari Ini**")
        ch = st.columns(4)
        h_sayur = ch[0].checkbox("Makan sayur/buah", value=bool(cur_habits.get("sayur_buah")))
        h_gula = ch[1].checkbox("Batasi minuman manis", value=bool(cur_habits.get("batasi_gula")))
        h_gerak = ch[2].checkbox("Bergerak aktif >= 20 mnt", value=bool(cur_habits.get("aktif")))
        h_screen = ch[3].checkbox("Jeda layar sebelum tidur", value=bool(cur_habits.get("jeda_layar")))

        if st.form_submit_button("Simpan Metrik Harian", type="primary", icon=":material/save:"):
            fields = {"habits_json": {"sayur_buah": h_sayur, "batasi_gula": h_gula, "aktif": h_gerak, "jeda_layar": h_screen}}
            if sleep > 0:
                fields["sleep_hours"] = sleep
            if weight > 0:
                fields["weight_kg"] = weight
            if steps > 0:
                fields["steps"] = steps
            if mood:
                fields["mood"] = mood
            db.upsert_daily(u["id"], d, **fields)
            if weight > 0:
                # Picu evaluasi ulang target nutrisi secara halus berdasarkan berat terbaru
                new_tg = ui.targets(prof)
                db.save_target_snapshot(u["id"], d, new_tg, weight_used_kg=new_tg["weight_used_kg"])
            st.toast("Metrik harian tersimpan.", icon=":material/check:")
            st.rerun()

    st.subheader("Aktivitas Fisik")
    with st.form("act_form", clear_on_submit=True):
        c = st.columns([3, 1, 1.1], vertical_alignment="bottom")
        act = c[0].selectbox("Jenis aktivitas", list(ACTIVITY_TYPES))
        mins = c[1].number_input("Menit", 5, 480, 30, 5)
        if c[2].form_submit_button("Tambah", icon=":material/add:"):
            est = fitness.calculate_activity_burn(act, tg["weight_used_kg"], mins)
            db.add_activity(u["id"], d, act, mins, est)
            st.rerun()
    for a in db.get_activities(u["id"], d, d):
        c = st.columns([5, 2, 1], vertical_alignment="center")
        c[0].markdown(f"**{a['activity']}** {a.get('notes') or ''}")
        c[1].markdown(f"{a['minutes']:.0f} menit | ~{a['kcal_burned']:.0f} kkal (est.)")
        if c[2].button("", key=f"del_act_{a['id']}", icon=":material/delete:", help="Hapus"):
            db.delete_activity(u["id"], a["id"])
            st.rerun()

with tab_progress:
    range_mode = st.radio(
        "Rentang analisis",
        ["Harian (1 hari)", "Mingguan (7 hari)", "Bulanan (30 hari)", "3 Bulan (90 hari)", "Tahunan (365 hari)", "Rentang kustom"],
        index=1,
        horizontal=True,
    )
    end = today_d
    if range_mode == "Rentang kustom":
        rc1, rc2 = st.columns(2)
        start = rc1.date_input("Dari tanggal", value=today_d - timedelta(days=13))
        end = rc2.date_input("Sampai tanggal", value=today_d)
        if start > end:
            start, end = end, start
    else:
        span_map = {"Harian (1 hari)": 1, "Mingguan (7 hari)": 7, "Bulanan (30 hari)": 30, "3 Bulan (90 hari)": 90, "Tahunan (365 hari)": 365}
        start = end - timedelta(days=span_map[range_mode] - 1)

    span = max(1, (end - start).days + 1)
    s_iso, e_iso = iso(start), iso(end)
    dates = pd.date_range(start, end).date
    index = pd.Index([x.isoformat() for x in dates], name="Tanggal")

    logs = pd.DataFrame(db.get_food_logs(u["id"], s_iso, e_iso))
    acts = pd.DataFrame(db.get_activities(u["id"], s_iso, e_iso))
    daily_df = pd.DataFrame(db.get_daily(u["id"], s_iso, e_iso))

    if logs.empty and acts.empty and daily_df.empty:
        design_system.render_empty_state(
            "Belum ada data pada rentang tanggal ini",
            "Grafik hanya menampilkan data aktual dan tidak mengisi hari kosong dengan nol.",
            "Catat makanan, air minum, tidur, atau aktivitas di tab 'Catat Harian'.",
        )
        st.stop()

    tk = design_system.get_tokens(theme)

    # Apresiasi konsistensi positif (non-shaming, tidak hanya fokus kalori!)
    active_days_set: set[str] = set()
    if not logs.empty:
        active_days_set.update(logs["log_date"].unique())
    if not daily_df.empty:
        active_days_set.update(daily_df["log_date"].unique())
    if not acts.empty:
        active_days_set.update(acts["log_date"].unique())
    if active_days_set:
        st.info(
            f"Konsistensi pencatatan positif: Anda aktif mencatat kesehatan pada **{len(active_days_set)} dari {span} hari** "
            "(meliputi nutrisi, hidrasi, tidur, atau aktivitas fisik).",
            icon=":material/workspace_premium:",
        )

    if not logs.empty:
        # PENTING: reindex TANPA fill_value=0 agar hari tanpa catatan tetap NaN (tidak disamarkan jadi 0 kkal)
        per_day = logs.groupby("log_date")[["calories", "protein", "carbs", "fat", "fiber"]].sum().reindex(index)
        logged_only = per_day.dropna(subset=["calories"])
        days_logged = len(logged_only)
        avg = logged_only.mean()

        c = st.columns(4)
        c[0].metric("Hari tercatat makan", f"{days_logged} / {span}")
        c[1].metric("Rata-rata kalori (hari tercatat)", f"{avg['calories']:.0f} kkal", f"target {tg['calories']}", delta_color="off")
        c[2].metric("Rata-rata protein", f"{avg['protein']:.1f} g", f"target {tg['protein_g']} g", delta_color="off")
        c[3].metric("Rata-rata serat", f"{avg['fiber']:.1f} g", f"target >= {tg['fiber_min_g']} g", delta_color="off")

        st.markdown("**Konsumsi Kalori Harian (hari tanpa catatan tidak diisi nol)**")
        cal_chart = pd.DataFrame({"Kalori (est.)": per_day["calories"], "Target": tg["calories"]}, index=index)
        st.line_chart(cal_chart, color=[tk["chart_primary"], tk["chart_muted"]])

        st.markdown("**Konsumsi Protein Harian (g)**")
        pr_chart = pd.DataFrame({"Protein (g)": per_day["protein"], "Target": tg["protein_g"]}, index=index)
        st.line_chart(pr_chart, color=[tk["chart_accent"], tk["chart_muted"]])
    else:
        st.caption("Belum ada catatan makanan pada rentang ini.")

    if not daily_df.empty:
        wdf = daily_df.dropna(subset=["weight_kg"])
        if not wdf.empty:
            st.markdown("**Tren Berat Badan Aktual (kg)**")
            st.line_chart(wdf.set_index("log_date")[["weight_kg"]].rename(columns={"weight_kg": "Berat (kg)"}), color=tk["chart_primary"])
            if len(wdf) >= 2:
                change = wdf["weight_kg"].iloc[-1] - wdf["weight_kg"].iloc[0]
                st.caption(
                    f"Perubahan pada rentang ini: {ui.fmt_weight_delta(change, prefs)} "
                    f"({ui.fmt_weight(wdf['weight_kg'].iloc[0], prefs)} -> {ui.fmt_weight(wdf['weight_kg'].iloc[-1], prefs)})."
                )

        d_idx = daily_df.set_index("log_date").reindex(index)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Hidrasi Aktual (ml, hari kosong = tidak tersedia)**")
            if d_idx["water_ml"].notna().any():
                st.bar_chart(d_idx[["water_ml"]].rename(columns={"water_ml": "Air (ml)"}), color="#0284C7")
            else:
                st.caption("Belum ada catatan air minum pada rentang ini.")
        with c2:
            st.markdown("**Durasi Tidur Aktual (jam, hari kosong = tidak tersedia)**")
            if d_idx["sleep_hours"].notna().any():
                st.bar_chart(d_idx[["sleep_hours"]].rename(columns={"sleep_hours": "Tidur (jam)"}), color="#6D28D9")
            else:
                st.caption("Belum ada catatan tidur pada rentang ini.")

    if not acts.empty:
        st.markdown("**Aktivitas Fisik (Menit & Estimasi Kalori Terbakar)**")
        a_day = acts.groupby("log_date")[["minutes", "kcal_burned"]].sum().reindex(index)
        c = st.columns(3)
        c[0].metric("Total menit", f"{acts['minutes'].sum():.0f}")
        c[1].metric("Total burn (est.)", f"{acts['kcal_burned'].sum():.0f} kkal")
        c[2].metric("Hari aktif", int(a_day["minutes"].notna().sum()))
        st.bar_chart(a_day[["minutes"]].rename(columns={"minutes": "Menit"}), color="#D97706")
