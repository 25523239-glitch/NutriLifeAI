"""Personalized Hybrid AI Recommendation System dengan feedback pembelajaran & penjelasan transparan."""
from __future__ import annotations

import streamlit as st

from nutrilife import db, design_system, recommender, rules, ui
from nutrilife.config import MEALS
from nutrilife.foods import load_foods
from nutrilife.timeutil import iso

design_system.render_page_header(
    "Rekomendasi Makanan Personal",
    "Filter keselamatan alergi dan kondisi kesehatan dijalankan lebih dulu sebelum pemeringkatan preferensi, sisa target harian, anggaran, dan variasi.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
tg = ui.targets(prof)
prefs = ui.preferences()
strict = bool(prefs.get("strict_allergen_mode", True))
eaten = ui.today_consumed()
feedback = db.get_food_feedback(u["id"])
favs = db.get_favorites(u["id"])
recent = db.recent_food_ids(u["id"], limit=10)
user_prices = db.get_user_food_prices(u["id"])

tab_rec, tab_sport, tab_budget, tab_alt = st.tabs([
    "Menurut Waktu Makan",
    "Pra & Pasca Olahraga",
    "Sesuai Anggaran & Bahan",
    "Alternatif Makanan",
])


def _render_rec_cards(recs: list[dict], meal_for_log: str, prefix: str) -> None:
    if not recs:
        design_system.render_empty_state(
            "Tidak ada rekomendasi yang lolos semua batasan saat ini",
            "Filter alergi, diet, anggaran, atau sisa batas harian mungkin terlalu sempit.",
            "Coba longgarkan anggaran atau cek menu Profil Kesehatan / Makanan Kustom.",
        )
        return
    day_str = iso(ui.user_today())
    for r in recs:
        f, ev = r["food"], r["assessment"]
        n = ev["nutrients"]
        fid = f["id"]
        price_txt = f" | Est. Rp {r['effective_price_idr']:,}" if r.get("effective_price_idr") else ""
        fb_cur = feedback.get(fid, "")
        with st.container(border=True):
            c1, c2 = st.columns([4, 1.3], vertical_alignment="center")
            c1.markdown(
                f"**{f['name']}** ({f['portion_desc']})  \n"
                f"{n['calories']:.0f} kkal | P {n['protein']:.1f} g | K {n['carbs']:.1f} g | L {n['fat']:.1f} g | Na {n['sodium_mg']:.0f} mg{price_txt}"
            )
            c1.caption("Mengapa disarankan: " + " | ".join(r["reasons"]))
            if c2.button("Catat", key=f"{prefix}_log_{fid}", type="primary", icon=":material/add:", width="stretch"):
                db.add_food_log(u["id"], day_str, meal_for_log, f, 1.0, "recommendation")
                db.set_food_feedback(u["id"], fid, "consumed")
                st.toast(f"{f['name']} dicatat.", icon=":material/check:")
                st.rerun()

            fb_cols = st.columns(5)
            fb_map = [
                ("like", "Suka", ":material/thumb_up:"),
                ("dislike", "Kurang suka", ":material/thumb_down:"),
                ("too_expensive", "Terlalu mahal", ":material/money_off:"),
                ("unavailable", "Tidak tersedia", ":material/inventory_2:"),
                ("hide", "Sembunyikan", ":material/visibility_off:"),
            ]
            for col, (fb_val, fb_lbl, fb_ico) in zip(fb_cols, fb_map, strict=True):
                active_mark = " *" if fb_cur == fb_val else ""
                if col.button(f"{fb_lbl}{active_mark}", key=f"{prefix}_fb_{fb_val}_{fid}", icon=fb_ico, width="stretch"):
                    db.set_food_feedback(u["id"], fid, fb_val)
                    st.toast(f"Preferensi '{fb_lbl}' disimpan untuk {f['name']}.", icon=":material/check:")
                    st.rerun()


with tab_rec:
    rem_cal = max(0.0, tg["calories"] - eaten["calories"])
    rem_prot = max(0.0, tg["protein_g"] - eaten["protein"])
    st.caption(f"Sisa target hari ini: ~{rem_cal:.0f} kkal | ~{rem_prot:.0f} g protein (feedback tidak pernah mengabaikan aturan keselamatan alergi).")
    meal = st.radio("Waktu makan", list(MEALS), format_func=MEALS.get, horizontal=True)
    recs = recommender.recommend(
        prof, tg, meal=meal, top_n=8, user_id=u["id"], strict_allergen=strict,
        daily_consumed=eaten, user_prices=user_prices, feedback=feedback, favorites=favs, recent_ids=recent,
    )
    _render_rec_cards(recs, meal, f"rec_{meal}")

with tab_sport:
    c_s1, c_s2 = st.columns(2)
    with c_s1:
        st.subheader("Sebelum Olahraga (1-3 jam pra-latihan)")
        pre_recs = recommender.recommend(
            prof, tg, meal=None, top_n=5, user_id=u["id"], strict_allergen=strict,
            context="pre_workout", feedback=feedback, favorites=favs,
        )
        _render_rec_cards(pre_recs, "camilan", "rec_pre")
    with c_s2:
        st.subheader("Setelah Olahraga (pemulihan protein)")
        post_recs = recommender.recommend(
            prof, tg, meal=None, top_n=5, user_id=u["id"], strict_allergen=strict,
            context="post_workout", feedback=feedback, favorites=favs,
        )
        _render_rec_cards(post_recs, "makan_siang", "rec_post")

with tab_budget:
    cb1, cb2 = st.columns(2)
    max_b = cb1.number_input("Anggaran maksimal per makan (Rp)", 3000, 200000, int((prof.get("budget_daily_idr") or 45000) // 3), step=2000)
    ing_txt = cb2.text_input("Bahan tersedia di dapur (pisahkan koma)", value=", ".join(prof.get("available_ingredients") or []))
    avail_list = [x.strip() for x in ing_txt.split(",") if x.strip()]
    b_recs = recommender.recommend(
        prof, tg, meal=None, top_n=8, user_id=u["id"], strict_allergen=strict,
        max_budget_idr=int(max_b), user_prices=user_prices, available_ingredients=avail_list,
        feedback=feedback, favorites=favs,
    )
    _render_rec_cards(b_recs, "makan_siang", "rec_bud")

with tab_alt:
    foods = load_foods(user_id=u["id"])
    base = st.selectbox("Makanan yang ingin diganti", list(foods.index), format_func=lambda i: foods.loc[i, "name"])
    meal_alt = st.selectbox("Untuk waktu makan", list(MEALS), index=1, format_func=MEALS.get)
    base_ev = rules.evaluate([(foods.loc[base].to_dict(), 1.0)], prof, tg, meal_alt, strict_allergen=strict)
    st.markdown("**Evaluasi Makanan Awal**")
    ui.assessment_box(base_ev)
    alts = recommender.alternatives(base, prof, tg, meal_alt, top_n=6, user_id=u["id"], strict_allergen=strict)
    st.markdown("**Alternatif Lebih Sesuai**")
    if not alts:
        st.info("Tidak ada alternatif yang lebih sesuai di database.")
    for a in alts:
        f, n = a["food"], a["assessment"]["nutrients"]
        st.markdown(
            f"- **{f['name']}** ({f['portion_desc']}): {n['calories']:.0f} kkal, P {n['protein']:.1f} g, "
            f"Na {n['sodium_mg']:.0f} mg, Gula {n['sugar']:.1f} g | _{'; '.join(a.get('reasons') or [])}_"
        )
