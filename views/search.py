"""Food Search, Multi-Facet Filter, Comparison, Favorites & Custom Food Engine."""
from __future__ import annotations

import streamlit as st

from nutrilife import db, design_system, ui
from nutrilife.config import FOOD_CATEGORIES, MEALS
from nutrilife.foods import (
    allergen_labels,
    categories,
    compare_foods,
    load_foods,
    search_foods,
    validate_food_record,
)

design_system.render_page_header(
    "Cari & Bandingkan Makanan",
    "Pencarian real-time dengan toleransi salah ketik, sinonim bahasa Indonesia, filter gizi & alergen, perbandingan nutrisi, dan makanan kustom.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
favs = db.get_favorites(u["id"])
all_allergens = allergen_labels()

tab_search, tab_compare, tab_custom = st.tabs(["Cari Makanan", "Bandingkan Makanan", "Tambah Makanan Kustom"])

with tab_search:
    c1, c2, c3 = st.columns([3, 1.3, 1.2])
    query = c1.text_input("Cari nama, sinonim, atau bahan", placeholder="mis. soto, telor, nasgor, ikan, oat", key="srch_q")
    category = c2.selectbox("Kategori", ["Semua"] + categories(u["id"]), key="srch_cat")
    sort_by = c3.selectbox(
        "Urutkan",
        ["relevance", "calories_asc", "calories_desc", "protein_desc", "sodium_asc", "price_asc", "name_asc"],
        format_func={
            "relevance": "Paling relevan",
            "calories_asc": "Kalori terendah",
            "calories_desc": "Kalori tertinggi",
            "protein_desc": "Protein tertinggi",
            "sodium_asc": "Natrium terendah",
            "price_asc": "Estimasi harga termurah",
            "name_asc": "Nama A-Z",
        }.get,
    )

    with st.expander("Filter lanjutan (kalori, protein, harga, diet & alergen)"):
        f1, f2, f3, f4 = st.columns(4)
        max_cal = f1.number_input("Kalori maks (0=bebas)", 0, 2000, 0, step=50)
        min_prot = f2.number_input("Protein min (g)", 0, 100, 0, step=5)
        max_price = f3.number_input("Harga maks (Rp, 0=bebas)", 0, 200000, 0, step=5000)
        meal_f = f4.selectbox("Waktu makan", ["Semua"] + list(MEALS), format_func=lambda k: "Semua" if k == "Semua" else MEALS[k])

        t1, t2, t3, t4, t5 = st.columns(5)
        veg_only = t1.checkbox("Vegetarian", value=bool(prof.get("vegetarian")))
        vegan_only = t2.checkbox("Vegan", value=bool(prof.get("vegan")))
        halal_only = t3.checkbox("Halal", value=bool(prof.get("halal_only")))
        fav_only = t4.checkbox("Hanya favorit", value=False)
        use_prof_allergies = t5.checkbox("Hindari alergen profil", value=bool(prof.get("allergies")))
        ex_allergens = st.multiselect(
            "Filter bebas alergen",
            list(all_allergens),
            default=list(prof.get("allergies") or []) if use_prof_allergies else [],
            format_func=all_allergens.get,
        )

    # Riwayat pencarian & makanan baru dikonsumsi
    hist_col, rec_col = st.columns(2)
    hist_q = db.get_search_history(u["id"], limit=6)
    if hist_q:
        hist_col.caption("Riwayat pencarian terakhir: " + " | ".join(hist_q))
    recent_ids = db.recent_food_ids(u["id"], limit=5)
    all_df = load_foods(user_id=u["id"])
    recent_names = [all_df.loc[fid, "name"] for fid in recent_ids if fid in all_df.index]
    if recent_names:
        rec_col.caption("Baru-baru ini dicatat: " + ", ".join(recent_names))

    if query.strip() and st.session_state.get("_last_saved_q") != query.strip():
        db.add_search_history(u["id"], query.strip(), {"category": category})
        st.session_state["_last_saved_q"] = query.strip()

    all_matches = search_foods(
        query=query,
        category=category,
        limit=500,
        user_id=u["id"],
        max_calories=max_cal if max_cal > 0 else None,
        min_protein=min_prot if min_prot > 0 else None,
        max_price=max_price if max_price > 0 else None,
        vegetarian_only=veg_only,
        vegan_only=vegan_only,
        halal_only=halal_only,
        exclude_allergens=ex_allergens,
        meal=meal_f,
        favorite_ids=favs,
        favorites_only=fav_only,
        sort_by=sort_by,
    )

    if all_matches.empty:
        design_system.render_empty_state(
            "Tidak ada makanan yang cocok dengan kriteria",
            "Filter saat ini terlalu ketat atau kata kunci belum tersedia di katalog.",
            "Longgarkan filter di atas atau tambahkan makanan sendiri di tab 'Tambah Makanan Kustom'.",
        )
    else:
        page_size = 20
        total_pages = max(1, (len(all_matches) + page_size - 1) // page_size)
        pg_c1, pg_c2 = st.columns([3, 1], vertical_alignment="center")
        page_num = int(pg_c2.number_input("Halaman", 1, total_pages, 1, key="srch_page")) if total_pages > 1 else 1
        pg_c1.caption(f"Menampilkan {len(all_matches)} makanan cocok (halaman {page_num} dari {total_pages})")
        page_df = all_matches.iloc[(page_num - 1) * page_size : page_num * page_size]

        chosen = st.selectbox(
            "Pilih makanan untuk detail lengkap",
            list(page_df.index),
            format_func=lambda i: (
                f"{'[Favorit] ' if i in favs else ''}{page_df.loc[i, 'name']} | "
                f"{page_df.loc[i, 'calories']:.0f} kkal | P {page_df.loc[i, 'protein']:g}g | {page_df.loc[i, 'portion_desc']}"
            ),
        )
        st.divider()
        ui.food_detail(all_df.loc[chosen].to_dict(), key=f"search_{chosen}", source="search")

with tab_compare:
    st.subheader("Bandingkan Dua atau Lebih Makanan")
    comp_ids = st.multiselect(
        "Pilih 2 sampai 4 makanan",
        list(all_df.index),
        default=[x for x in ("nasi_merah", "nasi_putih") if x in all_df.index],
        max_selections=4,
        format_func=lambda i: f"{all_df.loc[i, 'name']} ({all_df.loc[i, 'portion_desc']})",
    )
    if len(comp_ids) < 2:
        st.info("Pilih minimal 2 makanan untuk dibandingkan berdampingan.")
    else:
        cdf = compare_foods(comp_ids, user_id=u["id"])
        st.dataframe(cdf, hide_index=True, width="stretch")
        chart_cmp = cdf.set_index("Makanan")[["Kalori (kkal)", "Protein (g)", "Karbo (g)", "Lemak (g)"]]
        st.bar_chart(chart_cmp)

with tab_custom:
    st.subheader("Tambah Makanan Kustom Anda")
    st.caption("Data yang Anda buat akan ditandai sebagai 'Data buatan pengguna' dan hanya tampil di akun Anda kecuali Anda memilih membagikannya untuk moderasi.")
    with st.form("add_custom_catalog", clear_on_submit=True):
        cc1, cc2, cc3 = st.columns([2, 1.5, 1.5])
        c_name = cc1.text_input("Nama makanan*")
        c_cat = cc2.selectbox("Kategori", FOOD_CATEGORIES)
        c_pdesc = cc3.text_input("Deskripsi porsi*", value="1 porsi (150 g)")

        cn1, cn2, cn3, cn4, cn5 = st.columns(5)
        c_pg = cn1.number_input("Berat porsi (g/ml)*", 1.0, 2000.0, 150.0)
        c_cal = cn2.number_input("Kalori (kkal)*", 0.0, 3000.0, 200.0)
        c_carb = cn3.number_input("Karbohidrat (g)*", 0.0, 500.0, 25.0)
        c_prot = cn4.number_input("Protein (g)*", 0.0, 200.0, 10.0)
        c_fat = cn5.number_input("Lemak total (g)*", 0.0, 200.0, 6.0)

        cn6, cn7, cn8, cn9, cn10 = st.columns(5)
        c_sat = cn6.number_input("Lemak jenuh (g)", 0.0, 100.0, 1.5)
        c_sug = cn7.number_input("Gula (g)", 0.0, 200.0, 2.0)
        c_sod = cn8.number_input("Natrium (mg)", 0.0, 10000.0, 250.0)
        c_fib = cn9.number_input("Serat (g)", 0.0, 100.0, 2.0)
        c_price = cn10.number_input("Estimasi harga (Rp, 0=kosong)", 0, 500000, 0, step=1000)

        c_ing = st.text_input("Bahan penyusun utama (disarankan untuk evaluasi alergi)", placeholder="mis. beras merah, dada ayam, bawang putih")
        c_alg = st.multiselect("Alergen yang diketahui", list(all_allergens), format_func=all_allergens.get)
        c_meals = st.multiselect("Cocok untuk waktu makan", list(MEALS), default=["makan_siang", "makan_malam"], format_func=MEALS.get)
        ck1, ck2, ck3 = st.columns(3)
        c_veg = ck1.checkbox("Vegetarian")
        c_vegan = ck2.checkbox("Vegan")
        c_share = ck3.checkbox("Ajukan ke katalog publik (menunggu moderasi admin)")

        if st.form_submit_button("Simpan ke Database Makanan Saya", type="primary", icon=":material/save:"):
            slug = "".join(ch if ch.isalnum() else "_" for ch in c_name.strip().lower()).strip("_")
            rec = {
                "id": f"u{u['id']}_{slug}",
                "name": c_name.strip(),
                "category": c_cat,
                "portion_desc": c_pdesc.strip(),
                "portion_g": c_pg,
                "calories": c_cal,
                "carbs": c_carb,
                "protein": c_prot,
                "fat": c_fat,
                "sat_fat": c_sat,
                "sugar": c_sug,
                "sodium_mg": c_sod,
                "fiber": c_fib,
                "ingredients": c_ing.strip(),
                "allergens": c_alg,
                "may_contain": [],
                "halal_status": "tidak_diketahui",
                "vegetarian": c_veg or c_vegan,
                "vegan": c_vegan,
                "meals": c_meals or ["makan_siang"],
                "price_idr": int(c_price) if c_price > 0 else None,
                "data_source": "Data buatan pengguna",
                "confidence_level": "user_reported",
                "is_shared": c_share,
                "moderation_status": "pending" if c_share else "private",
            }
            errs = validate_food_record(rec)
            if errs:
                for e in errs:
                    st.error(e)
            else:
                db.upsert_food_item(rec, owner_user_id=u["id"])
                st.success(f"Makanan kustom '{c_name}' tersimpan dan langsung tersedia di seluruh fitur.")
                st.rerun()
