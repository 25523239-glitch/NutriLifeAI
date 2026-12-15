"""Personalized Recipe Generator: nilai gizi 100% dihitung dari database bahan & divalidasi Safety Engine."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, grocery, recipes, ui
from nutrilife.config import COOKING_EQUIPMENT
from nutrilife.foods import allergen_labels, load_foods
from nutrilife.timeutil import iso

design_system.render_page_header(
    "Generator Resep Personal",
    "Menyusun resep sehat Indonesia sesuai alergi, target gizi, anggaran, waktu memasak, dan alat dapur Anda. Seluruh nilai nutrisi dihitung langsung dari database bahan.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
tg = ui.targets(prof)
prefs = ui.preferences()
strict = bool(prefs.get("strict_allergen_mode", True))
user_prices = db.get_user_food_prices(u["id"])
alg_labels = allergen_labels()

tab_gen, tab_saved, tab_custom = st.tabs(["Generator Otomatis", "Resep Tersimpan", "Buat Resep Kustom"])

with tab_gen:
    c1, c2, c3, c4 = st.columns(4)
    max_min = c1.slider("Waktu memasak maks. (menit)", 5, 60, 30, 5)
    servings = c2.number_input("Jumlah porsi", 1, 8, 1)
    max_budget = c3.number_input("Anggaran maks / porsi (Rp, 0=bebas)", 0, 150000, int((prof.get("budget_daily_idr") or 0) // 3), step=2000)
    avail_txt = c4.text_input("Bahan tersedia (koma)", value=", ".join(prof.get("available_ingredients") or []))
    equip_sel = st.multiselect(
        "Peralatan memasak",
        list(COOKING_EQUIPMENT),
        default=[e for e in (prof.get("cooking_equipment") or ["kompor", "rice_cooker"]) if e in COOKING_EQUIPMENT],
        format_func=COOKING_EQUIPMENT.get,
    )

    gen_list = recipes.generate_recipes(
        prof,
        tg,
        user_id=u["id"],
        available_ingredients=[x.strip() for x in avail_txt.split(",") if x.strip()],
        max_minutes=max_min,
        max_budget_per_serving=int(max_budget) if max_budget > 0 else None,
        servings=int(servings),
        equipment=equip_sel,
        strict_allergen=strict,
        user_prices=user_prices,
    )

    if not gen_list:
        design_system.render_empty_state(
            "Tidak ada template resep yang memenuhi seluruh filter sekaligus",
            "Batas waktu masak, peralatan, anggaran, atau kombinasi alergi sangat spesifik.",
            "Longgarkan filter waktu/alat atau buat resep sendiri di tab 'Buat Resep Kustom'.",
        )
    else:
        for r in gen_list:
            n = r["nutrition_per_serving"]
            cost_s = f" | Est. Rp {r['estimated_cost_per_serving_idr']:,}/porsi" if r.get("estimated_cost_per_serving_idr") else ""
            with st.expander(f"{r['name']} ({r['prep_minutes']} mnt | {n['calories']:.0f} kkal/porsi | P {n['protein']:.1f} g{cost_s})", expanded=False):
                ui.macro_metrics(n)
                if r["substitutions_applied"]:
                    st.info("Penyesuaian bahan otomatis: " + "; ".join(r["substitutions_applied"]), icon=":material/swap_horiz:")

                st.markdown("**Bahan (untuk " + f"{r['servings']} porsi)**")
                st.dataframe(
                    pd.DataFrame([{"Bahan": i["food_name"], "Berat (g)": i["grams"], "Porsi bahan": i["portion_mult"]} for i in r["ingredients"]]),
                    hide_index=True,
                    width="stretch",
                )
                st.markdown("**Langkah Memasak**")
                for idx, step in enumerate(r["steps"], 1):
                    st.markdown(f"{idx}. {step}")
                if r["allergens"]:
                    st.caption("Alergen diketahui: " + ", ".join(alg_labels.get(a, a) for a in r["allergens"]))
                if r["alternative_ingredients"]:
                    st.caption("Alternatif bahan aman: " + " | ".join(r["alternative_ingredients"]))

                ui.assessment_box(r["assessment"])

                b1, b2, b3 = st.columns(3)
                if b1.button("Simpan Resep", key=f"sv_rec_{r['id']}", icon=":material/bookmark:", width="stretch"):
                    db.save_recipe(
                        u["id"], r["name"], r["servings"], r["prep_minutes"], r["equipment"],
                        r["steps"], n, r["allergens"], r["ingredients"], r["estimated_total_cost_idr"],
                    )
                    st.toast("Resep disimpan.", icon=":material/check:")
                if b2.button("Tambah ke Planner Hari Ini", key=f"pl_rec_{r['id']}", icon=":material/calendar_add_on:", width="stretch"):
                    db.add_plan_item(
                        u["id"], iso(ui.user_today()), "makan_siang", r["name"],
                        f"{n['calories']:.0f} kkal | P {n['protein']:.0f} g", "12:30",
                        r["ref_per_serving"], r.get("estimated_cost_per_serving_idr"),
                    )
                    st.toast("Resep ditambahkan ke Planner hari ini.", icon=":material/check:")
                if b3.button("Catat 1 Porsi ke Diary", key=f"lg_rec_{r['id']}", type="primary", icon=":material/add:", width="stretch"):
                    day_str = iso(ui.user_today())
                    for f_item, m in r["parts_per_serving"]:
                        db.add_food_log(u["id"], day_str, "makan_siang", f_item, m, "recipe")
                    st.toast("1 porsi resep dicatat ke Food Diary.", icon=":material/check:")

with tab_saved:
    saved = db.get_recipes(u["id"])
    if not saved:
        design_system.render_empty_state(
            "Belum ada resep tersimpan",
            "Simpan resep dari tab Generator Otomatis atau buat resep sendiri.",
            "Resep tersimpan dapat langsung dijadikan daftar belanja otomatis.",
        )
    else:
        if st.button("Buat Daftar Belanja dari Semua Resep Tersimpan", icon=":material/shopping_cart:"):
            g_items = grocery.build_grocery_from_recipes(saved, user_id=u["id"], user_prices=user_prices)
            if g_items:
                db.create_grocery_list(u["id"], f"Belanja Resep {iso(ui.user_today())}", g_items)
                st.toast("Daftar belanja dari resep dibuat!", icon=":material/check:")
        for sr in saved:
            n = sr["nutrition_per_serving"]
            with st.container(border=True):
                sc1, sc2 = st.columns([5, 1], vertical_alignment="center")
                sc1.markdown(f"**{sr['name']}** ({sr['servings']} porsi | {sr['prep_minutes']} mnt)")
                sc1.caption(f"Per porsi: {n['calories']:.0f} kkal | P {n['protein']:.1f}g | K {n['carbs']:.1f}g | L {n['fat']:.1f}g")
                if sc2.button("", key=f"del_sr_{sr['id']}", icon=":material/delete:", help="Hapus resep"):
                    db.delete_recipe(u["id"], sr["id"])
                    st.rerun()

with tab_custom:
    st.subheader("Buat Resep Kustom (Gizi Dihitung Otomatis dari Bahan)")
    foods = load_foods(user_id=u["id"])
    c_rname = st.text_input("Nama resep kustom*", placeholder="mis. Tumis Tempe Brokoli Ala Kos")
    c_ings = st.multiselect("Pilih bahan dari database*", list(foods.index), format_func=lambda i: f"{foods.loc[i, 'name']} ({foods.loc[i, 'portion_desc']})")
    pairs = []
    if c_ings:
        cols = st.columns(min(len(c_ings), 3))
        for idx, fid in enumerate(c_ings):
            m = cols[idx % len(cols)].number_input(f"Jumlah porsi {foods.loc[fid, 'name']}", 0.25, 10.0, 1.0, 0.25, key=f"crec_{fid}")
            pairs.append((fid, m))
    c_s1, c_s2 = st.columns(2)
    c_serv = c_s1.number_input("Hasil jumlah porsi", 1, 10, 2, key="crec_serv")
    c_min = c_s2.number_input("Estimasi waktu (menit)", 5, 120, 20, key="crec_min")
    c_steps = st.text_area("Langkah memasak (satu baris satu langkah)", height=100)
    if st.button("Hitung Gizi & Simpan Resep Kustom", type="primary", icon=":material/save:"):
        if not c_rname.strip() or not pairs:
            st.error("Nama resep dan minimal satu bahan wajib diisi.")
        else:
            built = recipes.build_custom_recipe(
                c_rname, pairs, int(c_serv), c_steps.splitlines(), prof, tg,
                user_id=u["id"], prep_minutes=int(c_min), strict_allergen=strict,
            )
            db.save_recipe(
                u["id"], built["name"], int(c_serv), int(c_min), "kustom",
                built["steps"], built["nutrition_per_serving"], built["allergens"],
                built["ingredients"], built["estimated_total_cost_idr"],
            )
            ui.assessment_box(built["assessment"])
            st.success(f"Resep '{built['name']}' berhasil disimpan.")
