"""Food Risk & Suitability Checker: evaluasi tunggal & hidangan gabungan terhadap Nutrition Safety Engine."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, recommender, rules, ui
from nutrilife.config import MEALS
from nutrilife.foods import load_foods
from nutrilife.timeutil import iso

design_system.render_page_header(
    "Cek Keselamatan & Kesesuaian Makanan",
    "Evaluasi satu makanan atau hidangan gabungan terhadap alergi, potensi kontaminasi silang, intoleransi, kondisi kesehatan, dan sisa jatah harian Anda.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
foods = load_foods(user_id=u["id"])
prof = ui.profile()
tg = ui.targets(prof)
prefs = ui.preferences()

c_top1, c_top2, c_top3 = st.columns([2, 1.5, 1.5], vertical_alignment="bottom")
meal = c_top1.selectbox("Waktu makan", list(MEALS), index=1, format_func=MEALS.get)
include_today = c_top2.checkbox("Sertakan konsumsi hari ini (evaluasi kumulatif)", value=True)
strict_mode = c_top3.checkbox("Mode alergen ketat (blokir kontaminasi silang)", value=bool(prefs.get("strict_allergen_mode", True)))

selected = st.multiselect(
    "Pilih satu atau beberapa makanan dalam satu hidangan",
    list(foods.index),
    format_func=lambda i: f"{foods.loc[i, 'name']} ({foods.loc[i, 'portion_desc']})",
)

if not selected:
    design_system.render_empty_state(
        "Belum ada makanan dipilih untuk diperiksa",
        "Pilih 1 makanan untuk evaluasi tunggal atau beberapa komponen (mis. nasi + lauk + sayur + minuman) untuk evaluasi total hidangan.",
        "Gunakan kotak pencarian di atas untuk memilih komponen hidangan.",
    )
    st.stop()

items = []
cols = st.columns(min(len(selected), 3))
for n, fid in enumerate(selected):
    portion = cols[n % len(cols)].number_input(
        f"{foods.loc[fid, 'name']} (porsi)",
        0.25,
        10.0,
        1.0,
        0.25,
        key=f"chk_{fid}",
        help=foods.loc[fid, "portion_desc"],
    )
    items.append((foods.loc[fid].to_dict(), portion))

consumed = ui.today_consumed() if include_today else None
ev = rules.evaluate(items, prof, tg, meal, daily_consumed=consumed, strict_allergen=strict_mode)

st.divider()
ui.assessment_box(ev)

if ev.get("nutrients_to_watch"):
    st.caption("Nutrisi yang perlu diperhatikan pada hidangan ini: " + ", ".join(ev["nutrients_to_watch"]))

left, right = st.columns(2)
with left:
    ui.macro_metrics(ev["nutrients"])
    rows = []
    for f, m in items:
        rows.append({
            "Makanan": f["name"],
            "Porsi": m,
            "Kkal": f["calories"] * m,
            "Protein (g)": f["protein"] * m,
            "Karbo (g)": f["carbs"] * m,
            "Lemak (g)": f["fat"] * m,
            "Gula (g)": f["sugar"] * m,
            "Natrium (mg)": f["sodium_mg"] * m,
        })
    st.dataframe(pd.DataFrame(rows).round(1), hide_index=True, width="stretch")
    ui.allergen_caption({"allergens": ev["allergens"], "may_contain": ev["may_contain"]})
with right:
    ui.nutrient_chart(ev["nutrients"], tg)

if st.button("Catat Seluruh Hidangan ke Food Diary", icon=":material/add:", type="primary"):
    day_str = iso(ui.user_today())
    for f, m in items:
        db.add_food_log(u["id"], day_str, meal, f, m, "checker")
    st.toast("Hidangan berhasil dicatat ke tracker hari ini.", icon=":material/check:")

# Alternatif jika hasil tidak sesuai atau perlu perhatian
if ev["verdict"] != "sesuai" and selected:
    with st.expander("Alternatif lebih aman untuk komponen utama"):
        alts = recommender.alternatives(selected[0], prof, tg, meal, top_n=5, user_id=u["id"], strict_allergen=strict_mode)
        if not alts:
            st.write("Belum ada alternatif lebih baik di katalog.")
        for a in alts:
            af = a["food"]
            st.markdown(f"- **{af['name']}** ({af['calories']:.0f} kkal, Na {af['sodium_mg']:.0f} mg, Gula {af['sugar']:g} g): {'; '.join(a.get('reasons') or [])}")

st.caption("Hasil evaluasi bersifat edukatif. Tidak ada aplikasi yang dapat menjamin keamanan alergi 100%; verifikasi komposisi bahan secara langsung.")
