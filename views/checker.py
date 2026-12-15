import pandas as pd
import streamlit as st

from nutrilife import db, rules, ui
from nutrilife.config import MEALS
from nutrilife.foods import load_foods
from nutrilife.timeutil import iso, today

st.title("Cek Kesesuaian Makanan")
st.caption("Gabungkan beberapa makanan menjadi satu hidangan, lalu periksa kesesuaiannya dengan alergi, kondisi kesehatan, dan tujuan Anda.")

if not ui.require_profile():
    st.stop()

foods = load_foods()
prof = ui.profile()
tg = ui.targets(prof)

meal = st.selectbox("Waktu makan", list(MEALS), index=1, format_func=MEALS.get)
selected = st.multiselect("Makanan dalam hidangan", list(foods.index), format_func=lambda i: foods.loc[i, "name"])
if not selected:
    st.info("Pilih satu atau lebih makanan.")
    st.stop()

items = []
cols = st.columns(min(len(selected), 3))
for n, fid in enumerate(selected):
    portion = cols[n % len(cols)].number_input(f"{foods.loc[fid, 'name']} (porsi)", 0.25, 10.0, 1.0, 0.25, key=f"chk_{fid}", help=foods.loc[fid, "portion_desc"])
    items.append((foods.loc[fid].to_dict(), portion))

ev = rules.evaluate(items, prof, tg, meal)
st.divider()
ui.assessment_box(ev)

left, right = st.columns(2)
with left:
    ui.macro_metrics(ev["nutrients"])
    rows = []
    for f, m in items:
        rows.append({"Makanan": f["name"], "Porsi": m, "Kkal": f["calories"] * m, "Protein": f["protein"] * m, "Karbo": f["carbs"] * m, "Lemak": f["fat"] * m, "Natrium": f["sodium_mg"] * m})
    st.dataframe(pd.DataFrame(rows).round(1), hide_index=True, width="stretch")
    ui.allergen_caption({"allergens": ev["allergens"], "may_contain": ev["may_contain"]})
with right:
    ui.nutrient_chart(ev["nutrients"], tg)

if st.button("Catat semua ke tracker", icon=":material/add:", type="primary"):
    for f, m in items:
        db.add_food_log(ui.user()["id"], iso(today()), meal, f, m, "checker")
    st.toast("Hidangan dicatat.", icon=":material/check:")
st.caption("Hasil bersifat edukatif. Verifikasi alergen lewat label bahan dan konsultasikan kondisi medis Anda dengan tenaga kesehatan.")
