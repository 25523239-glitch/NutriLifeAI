import pandas as pd
import streamlit as st

from nutrilife import db, ui
from nutrilife.config import MEALS
from nutrilife.health import bmi, bmi_category
from nutrilife.planner import CATEGORY_LABELS
from nutrilife.timeutil import fmt_date, iso, today

u = ui.user()
d = today()
st.title(f"Halo, {u['display_name']}")
st.caption(fmt_date(d))

if not ui.require_profile():
    st.stop()

prof = ui.profile()
tg = ui.targets(prof)
day = iso(d)

logs = db.get_food_logs(u["id"], day, day)
acts = db.get_activities(u["id"], day, day)
daily = (db.get_daily(u["id"], day, day) or [{}])[0]

eaten = {k: sum(l[k] or 0 for l in logs) for k in ("calories", "protein", "carbs", "fat", "sodium_mg", "sugar", "sat_fat", "fiber")}
burned = sum(a["kcal_burned"] for a in acts)
water = daily.get("water_ml") or 0
sleep = daily.get("sleep_hours")

c = st.columns(4)
c[0].metric("Kalori hari ini", f"{eaten['calories']:.0f} / {tg['calories']}", f"sisa {tg['calories'] - eaten['calories']:.0f} kkal", delta_color="off")
c[1].metric("Protein", f"{eaten['protein']:.0f} / {tg['protein_g']} g")
c[2].metric("Air minum", f"{water} / {tg['water_ml']} ml")
c[3].metric("Aktivitas", f"{burned:.0f} kkal", f"{sum(a['minutes'] for a in acts):.0f} menit", delta_color="off")

st.progress(min(eaten["calories"] / tg["calories"], 1.0), text=f"Kalori {eaten['calories'] / tg['calories']:.0%} dari target")
st.progress(min(eaten["protein"] / tg["protein_g"], 1.0), text=f"Protein {eaten['protein'] / tg['protein_g']:.0%} dari target")
st.progress(min(water / tg["water_ml"], 1.0), text=f"Air {water / tg['water_ml']:.0%} dari target")

warnings = []
if eaten["sodium_mg"] > tg["sodium_max_mg"]:
    warnings.append(f"Natrium hari ini {eaten['sodium_mg']:.0f} mg melebihi batas {tg['sodium_max_mg']} mg.")
if eaten["sugar"] > tg["sugar_max_g"]:
    warnings.append(f"Gula hari ini {eaten['sugar']:.0f} g melebihi batas {tg['sugar_max_g']} g.")
if eaten["sat_fat"] > tg["sat_fat_max_g"]:
    warnings.append(f"Lemak jenuh hari ini {eaten['sat_fat']:.1f} g melebihi batas {tg['sat_fat_max_g']} g.")
for w in warnings:
    st.warning(w, icon=":material/warning:")

left, right = st.columns([3, 2])
with left:
    st.subheader("Makanan hari ini")
    if logs:
        df = pd.DataFrame(logs)
        df["Waktu"] = df["meal"].map(MEALS)
        df = df.rename(columns={"food_name": "Makanan", "portion": "Porsi", "calories": "Kkal", "protein": "Protein (g)"})
        st.dataframe(df[["Waktu", "Makanan", "Porsi", "Kkal", "Protein (g)"]].round(1), hide_index=True, width="stretch")
    else:
        st.write("Belum ada makanan tercatat. Pindai atau cari makanan lalu catat.")
        cc = st.columns(2)
        cc[0].page_link("views/scanner.py", label="Pindai makanan", icon=":material/photo_camera:")
        cc[1].page_link("views/search.py", label="Cari makanan", icon=":material/search:")

with right:
    st.subheader("Rencana hari ini")
    plan = db.get_plan_items(u["id"], day, day)
    if not plan:
        st.write("Belum ada rencana untuk hari ini.")
        st.page_link("views/planner.py", label="Buat rencana", icon=":material/calendar_month:")
    for item in plan:
        label = f"{item['plan_time'] or '--:--'} | {CATEGORY_LABELS.get(item['category'], item['category'])}: {item['title']}"
        checked = st.checkbox(label, value=bool(item["done"]), key=f"dash_plan_{item['id']}", help=item["detail"] or None)
        if checked != bool(item["done"]):
            db.set_plan_done(u["id"], item["id"], checked)
            st.rerun()

st.divider()
bmi_value = bmi(prof["weight_kg"], prof["height_cm"])
st.caption(f"IMT Anda {bmi_value} ({bmi_category(bmi_value)}). Target harian: {tg['calories']} kkal, protein {tg['protein_g']} g, karbohidrat {tg['carbs_g']} g, lemak {tg['fat_g']} g.")
if sleep:
    st.caption(f"Tidur semalam: {sleep:g} jam (target {tg['sleep_hours']:g} jam).")
