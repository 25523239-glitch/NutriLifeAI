import streamlit as st

from nutrilife import db, recommender, rules, ui
from nutrilife.config import MEALS
from nutrilife.foods import load_foods
from nutrilife.timeutil import iso, today

st.title("Rekomendasi Makanan")
st.caption("Disaring dari alergi, preferensi, dan kondisi kesehatan Anda, lalu diurutkan menurut tujuan dan kebutuhan gizi.")

if not ui.require_profile():
    st.stop()

prof = ui.profile()
tg = ui.targets(prof)

tab_rec, tab_alt = st.tabs(["Untuk waktu makan", "Alternatif sebuah makanan"])

with tab_rec:
    meal = st.radio("Waktu makan", list(MEALS), format_func=MEALS.get, horizontal=True)
    recs = recommender.recommend(prof, tg, meal=meal, top_n=8)
    if not recs:
        st.warning("Tidak ada makanan di database yang lolos semua batasan profil Anda untuk waktu makan ini.")
    for r in recs:
        f, ev = r["food"], r["assessment"]
        n = ev["nutrients"]
        with st.container(border=True):
            c1, c2 = st.columns([4, 1], vertical_alignment="center")
            c1.markdown(f"**{f['name']}**  \n{f['portion_desc']} | {n['calories']:.0f} kkal | protein {n['protein']:.0f} g | karbo {n['carbs']:.0f} g | lemak {n['fat']:.0f} g")
            if c2.button("Catat", key=f"rec_{meal}_{f['id']}", icon=":material/add:"):
                db.add_food_log(ui.user()["id"], iso(today()), meal, f, 1.0, "recommendation")
                st.toast(f"{f['name']} dicatat.", icon=":material/check:")
            reasons = [x["text"] for x in ev["findings"] if x["level"] in ("ok", "warn")][:2]
            if reasons:
                st.caption(" ".join(reasons))

with tab_alt:
    foods = load_foods()
    base = st.selectbox("Makanan yang ingin diganti", list(foods.index), format_func=lambda i: foods.loc[i, "name"])
    meal_alt = st.selectbox("Untuk waktu makan", list(MEALS), index=1, format_func=MEALS.get)

    base_ev = rules.evaluate([(foods.loc[base].to_dict(), 1.0)], prof, tg, meal_alt)
    st.markdown("**Makanan awal**")
    ui.assessment_box(base_ev)
    alts = recommender.alternatives(base, prof, tg, meal_alt, top_n=6)
    st.markdown("**Alternatif yang lebih sesuai**")
    if not alts:
        st.info("Tidak ada alternatif yang lebih sesuai di database.")
    for a in alts:
        f, n = a["food"], a["assessment"]["nutrients"]
        st.markdown(f"- **{f['name']}** ({f['portion_desc']}): {n['calories']:.0f} kkal, protein {n['protein']:.0f} g, natrium {n['sodium_mg']:.0f} mg, gula {n['sugar']:.0f} g")
