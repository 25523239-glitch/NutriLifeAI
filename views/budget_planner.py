"""Budget Meal Planner (IDR): optimasi menu sehat ekonomis tanpa mengorbankan batas keselamatan nutrisi."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, grocery, planner, ui
from nutrilife.foods import load_foods
from nutrilife.health import profile_signature
from nutrilife.timeutil import iso

design_system.render_page_header(
    "Budget Meal Planner (Rupiah)",
    "Rencanakan pola makan bergizi sesuai anggaran mahasiswa, anak kos, pekerja, atau keluarga tanpa pernah mengorbankan batas keselamatan alergi dan kondisi klinis.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
tg = ui.targets(prof)
prefs = ui.preferences()
strict = bool(prefs.get("strict_allergen_mode", True))
user_prices = db.get_user_food_prices(u["id"])
today_d = ui.user_today()

tab_opt, tab_prices, tab_tips = st.tabs(["Optimasi Menu Hemat", "Sesuaikan Harga Lokal Anda", "Tips Meal Prep & Sisa Bahan"])

with tab_opt:
    c1, c2, c3 = st.columns(3)
    period = c1.selectbox("Basis anggaran", ["Per makan", "Harian", "Mingguan (7 hari)", "Bulanan (30 hari)"], index=1)
    amount = c2.number_input("Nominal anggaran (Rp)", 5000, 10_000_000, 45000 if period == "Harian" else 300000, step=5000)
    plan_days = c3.selectbox("Durasi rencana yang dibuat", [1, 7, 14, 30], index=1, format_func=lambda x: f"{x} hari")

    daily_budget = {
        "Per makan": int(amount * 3),
        "Harian": int(amount),
        "Mingguan (7 hari)": int(amount // 7),
        "Bulanan (30 hari)": int(amount // 30),
    }[period]
    st.info(
        f"Anggaran harian efektif: **Rp {daily_budget:,}/hari** (Rp {daily_budget * 7:,}/minggu | Rp {daily_budget * 30:,}/bulan). "
        "Catatan: harga katalog bawaan adalah estimasi referensi, bukan harga pasar terkini.",
        icon=":material/payments:",
    )

    if st.button("Susun Rencana Hemat Teroptimasi (MILP)", type="primary", icon=":material/auto_awesome:"):
        with st.spinner("Mengoptimasi menu ekonomis yang tetap aman..."):
            out = planner.generate_plan_with_report(
                prof, tg, today_d, int(plan_days), user_id=u["id"],
                strict_allergen=strict, budget_daily_idr=daily_budget,
                user_prices=user_prices, feedback=db.get_food_feedback(u["id"]),
            )
            st.session_state["budget_plan_preview"] = out

    prev = st.session_state.get("budget_plan_preview")
    if prev:
        rep = prev["report"]
        m1, m2, m3 = st.columns(3)
        m1.metric("Estimasi Biaya Total", f"Rp {rep['estimated_total_cost_idr']:,}")
        m2.metric("Rata-rata / Hari", f"Rp {rep['estimated_total_cost_idr'] // max(rep['days'], 1):,}")
        m3.metric("Deviasi Energi Rata-rata", f"{rep['avg_calorie_dev_pct']}%" if rep["avg_calorie_dev_pct"] is not None else "-")

        if rep["feasible"]:
            st.success("Solusi ekonomis dan aman ditemukan sesuai anggaran serta batas kesehatan Anda!", icon=":material/check_circle:")
        else:
            st.warning("Anggaran sangat ketat untuk memenuhi seluruh target gizi secara penuh tanpa mengorbankan keselamatan nutrisi:", icon=":material/warning:")
            for u_msg in rep["unmet_constraints"][:5]:
                st.markdown(f"- {u_msg}")
            for s_msg in rep["safe_suggestions"]:
                st.caption("Saran aman: " + s_msg)

        # Ringkas menu hari 1
        d1_meals = [it for it in prev["items"] if it["date"] == iso(today_d) and it["category"] in ("sarapan", "makan_siang", "camilan", "makan_malam")]
        st.markdown("##### Pratinjau Menu Hari Pertama")
        for it in d1_meals:
            st.markdown(f"- **{it['category'].replace('_', ' ').title()}**: {it['title']} | _{it['detail']}_")

        b1, b2 = st.columns(2)
        if b1.button("Terapkan ke Smart Planner", type="primary", icon=":material/calendar_month:", width="stretch"):
            db.replace_auto_plan(
                u["id"], iso(today_d), iso(today_d + timedelta(days=rep["days"] - 1)),
                prev["items"], profile_hash=profile_signature(prof),
            )
            st.toast("Rencana hemat diterapkan ke Smart Planner!", icon=":material/check:")
        if b2.button("Buat Daftar Belanja Hemat", icon=":material/shopping_cart:", width="stretch"):
            g_items = grocery.build_grocery_from_plan(prev["items"], user_id=u["id"], user_prices=user_prices)
            db.create_grocery_list(u["id"], f"Belanja Hemat {rep['days']} Hari", g_items, iso(today_d), iso(today_d + timedelta(days=rep["days"] - 1)))
            st.toast("Daftar belanja hemat berhasil dibuat!", icon=":material/check:")

with tab_prices:
    st.subheader("Masukkan Harga Bahan di Daerah Anda")
    st.caption("Harga yang Anda masukkan akan memprioritaskan estimasi di Budget Planner dan Daftar Belanja.")
    foods = load_foods(user_id=u["id"])
    with st.form("custom_price_form"):
        p1, p2, p3 = st.columns([2.5, 1.2, 1.5])
        def _fmt_price_opt(i: str) -> str:
            raw_p = foods.loc[i, "price_idr"]
            price_s = f"Rp {int(round(float(raw_p))):,}" if pd.notna(raw_p) else "belum ada ref"
            return f"{foods.loc[i, 'name']} (ref: {price_s})"

        pfid = p1.selectbox("Pilih makanan", list(foods.index), format_func=_fmt_price_opt)
        p_val = p2.number_input("Harga lokal (Rp / porsi)", 500, 500000, 10000, step=500)
        p_loc = p3.text_input("Lokasi / pasar (opsional)", placeholder="mis. Pasar Minggu, Warteg")
        if st.form_submit_button("Simpan Harga Lokal", type="primary", icon=":material/save:"):
            db.set_user_food_price(u["id"], pfid, int(p_val), foods.loc[pfid, "portion_desc"], p_loc)
            st.toast("Harga lokal tersimpan.", icon=":material/check:")
            st.rerun()

    if user_prices:
        st.markdown("##### Harga Lokal Tersimpan Anda")
        for fid, pr in user_prices.items():
            nm = foods.loc[fid, "name"] if fid in foods.index else fid
            st.markdown(f"- **{nm}**: Rp {pr:,}")

with tab_tips:
    st.subheader("Panduan Meal Prep Hemat & Pemanfaatan Sisa Bahan")
    for tip in grocery.budget_meal_prep_tips(daily_budget):
        st.markdown(f"- {tip}")
