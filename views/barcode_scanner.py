"""Barcode & Nutrition Label OCR Scanner dengan konfirmasi & koreksi manual wajib."""
from __future__ import annotations

import streamlit as st

from nutrilife import barcode_ocr, db, design_system, rules, ui
from nutrilife.classifier import validate_and_load_image
from nutrilife.config import MEALS
from nutrilife.foods import allergen_labels, validate_food_record
from nutrilife.timeutil import iso

design_system.render_page_header(
    "Barcode & Pemindai Label Nilai Gizi",
    "Cari produk kemasan berdasarkan barcode (katalog lokal & Open Food Facts) atau ekstrak informasi nilai gizi dari label dengan normalisasi satuan dan koreksi manual.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
tg = ui.targets(prof)
caps = barcode_ocr.capabilities()

tab_bc, tab_ocr = st.tabs(["Cari / Pindai Barcode", "Ekstrak Label Informasi Nilai Gizi (OCR / Teks)"])

with tab_bc:
    st.caption("Contoh barcode tersedia di katalog lokal: `8998866200578`, `8998009010101`, `8992745610019`, `8992802501018`.")
    bc_img = None
    if caps["image_barcode_decode"]:
        bc_img = st.file_uploader("Unggah foto barcode (opsional)", type=["jpg", "jpeg", "png", "webp"], key="bc_img")
    else:
        st.caption("Dekode barcode langsung dari gambar membutuhkan library `pyzbar` + libzbar di sistem. Anda tetap dapat memasukkan nomor barcode langsung di bawah.")

    detected_code = ""
    if bc_img is not None:
        chk = validate_and_load_image(bc_img.getvalue())
        if chk.ok and chk.image:
            codes = barcode_ocr.decode_barcode_from_image(chk.image)
            if codes:
                detected_code = codes[0]
                st.success(f"Barcode terdeteksi dari gambar: `{detected_code}`")
            else:
                st.warning("Barcode tidak terbaca dari gambar. Masukkan angka barcode secara manual.")

    c1, c2, c3 = st.columns([2.5, 1.2, 1], vertical_alignment="bottom")
    code_in = c1.text_input("Nomor Barcode (EAN-13 / UPC)", value=detected_code, placeholder="mis. 8998009010101")
    use_off = c2.checkbox("Cari Open Food Facts jika tidak ada lokal", value=caps["openfoodfacts_enabled"])
    if c3.button("Cari Produk", type="primary", icon=":material/search:", width="stretch"):
        res = barcode_ocr.lookup_barcode(code_in, user_id=u["id"], allow_network=use_off)
        st.session_state["bc_result"] = res

    bc_res = st.session_state.get("bc_result")
    if bc_res:
        if not bc_res["found"]:
            st.warning(bc_res.get("error") or "Produk tidak ditemukan.")
        else:
            prod = bc_res["product"]
            st.success(f"Produk ditemukan: **{prod['name']}** (sumber: {bc_res['source']})", icon=":material/inventory:")
            ui.food_detail(prod, key=f"bc_{prod['id']}", source="barcode")

with tab_ocr:
    st.caption(
        "Unggah foto label nilai gizi (jika Tesseract OCR tersedia) atau tempel teks label Informasi Nilai Gizi. "
        "Hasil ekstraksi otomatis TIDAK selalu 100% akurat; selalu periksa dan koreksi pada formulir sebelum menyimpan."
    )
    ocr_text = ""
    if caps["image_ocr"]:
        lbl_img = st.file_uploader("Unggah foto label gizi", type=["jpg", "jpeg", "png", "webp"], key="ocr_img")
        if lbl_img is not None:
            chk = validate_and_load_image(lbl_img.getvalue())
            if chk.ok and chk.image:
                txt, err = barcode_ocr.ocr_image_to_text(chk.image)
                if err:
                    st.warning(err)
                else:
                    ocr_text = txt or ""
    else:
        st.info("OCR gambar otomatis memerlukan binary Tesseract (`tesseract-ocr`) di host. Gunakan parser teks label di bawah untuk ekstraksi & normalisasi satuan (kJ/kkal, g garam/mg natrium, per 100g vs per sajian).", icon=":material/info:")

    sample = (
        "Takaran Saji 40 g\nSajian per kemasan 5\nEnergi Total 753 kJ\nLemak Total 7 g\n"
        "Lemak Jenuh 2 g\nProtein 4.5 g\nKarbohidrat Total 25 g\nSerat Pangan 3.5 g\n"
        "Gula 6 g\nNatrium 45 mg\nKomposisi: Oat, kacang almond, madu, minyak kelapa"
    )
    raw_label = st.text_area("Teks label Informasi Nilai Gizi", value=ocr_text or sample, height=150)
    basis = st.radio("Basis nilai pada teks label", ["per_sajian", "per_100g"], format_func={"per_sajian": "Per sajian", "per_100g": "Per 100 g / 100 ml"}.get, horizontal=True)

    if st.button("Ekstrak & Normalisasi Nilai Gizi", type="primary", icon=":material/document_scanner:"):
        st.session_state["ocr_parsed"] = barcode_ocr.parse_nutrition_label(raw_label, basis=basis)

    parsed = st.session_state.get("ocr_parsed")
    if parsed:
        st.metric("Tingkat keyakinan ekstraksi", f"{parsed['confidence']:.0%}")
        for w in parsed["warnings"]:
            st.warning(w, icon=":material/warning:")

        n = parsed["nutrients_per_serving"]
        all_alg = allergen_labels()
        st.subheader("Formulir Koreksi Manual (Wajib Verifikasi Sebelum Simpan)")
        with st.form("ocr_verify_form"):
            v1, v2, v3 = st.columns([2, 1, 1])
            p_name = v1.text_input("Nama produk*", value="Produk Kemasan Terverifikasi")
            p_serv_g = v2.number_input("Takaran saji (g/ml)", 1.0, 2000.0, float(parsed["serving_g"]))
            p_meal = v3.selectbox("Catat ke waktu makan", list(MEALS), index=3, format_func=MEALS.get)

            n1, n2, n3, n4 = st.columns(4)
            p_cal = n1.number_input("Kalori / sajian (kkal)", 0.0, 3000.0, float(n["calories"]))
            p_prot = n2.number_input("Protein (g)", 0.0, 200.0, float(n["protein"]))
            p_carb = n3.number_input("Karbohidrat (g)", 0.0, 400.0, float(n["carbs"]))
            p_fat = n4.number_input("Lemak total (g)", 0.0, 200.0, float(n["fat"]))

            n5, n6, n7, n8 = st.columns(4)
            p_sat = n5.number_input("Lemak jenuh (g)", 0.0, 100.0, float(n["sat_fat"]))
            p_sug = n6.number_input("Gula (g)", 0.0, 200.0, float(n["sugar"]))
            p_sod = n7.number_input("Natrium (mg)", 0.0, 10000.0, float(n["sodium_mg"]))
            p_fib = n8.number_input("Serat (g)", 0.0, 100.0, float(n["fiber"]))

            p_ing = st.text_input("Komposisi", value=parsed["ingredients"])
            p_alg = st.multiselect("Alergen terdeteksi / dikonfirmasi", list(all_alg), default=[a for a in parsed["allergens"] if a in all_alg], format_func=all_alg.get)

            b_save, b_log = st.columns(2)
            save_catalog = b_save.form_submit_button("Simpan ke Katalog Kustom", icon=":material/save:", width="stretch")
            log_now = b_log.form_submit_button("Simpan & Catat ke Diary Hari Ini", type="primary", icon=":material/add:", width="stretch")

        if save_catalog or log_now:
            slug = "".join(ch if ch.isalnum() else "_" for ch in p_name.strip().lower()).strip("_") or "produk_label"
            rec = {
                "id": f"u{u['id']}_lbl_{slug}",
                "name": p_name.strip(),
                "category": "Makanan kemasan",
                "portion_desc": f"1 sajian ({p_serv_g:g} g)",
                "portion_g": p_serv_g,
                "calories": p_cal,
                "carbs": p_carb,
                "protein": p_prot,
                "fat": p_fat,
                "sat_fat": p_sat,
                "sugar": p_sug,
                "sodium_mg": p_sod,
                "fiber": p_fib,
                "ingredients": p_ing,
                "allergens": p_alg,
                "may_contain": [],
                "halal_status": "tidak_diketahui",
                "vegetarian": False,
                "vegan": False,
                "meals": ["camilan", "sarapan", "makan_siang"],
                "data_source": "Label Kemasan (diverifikasi pengguna)",
                "confidence_level": "user_reported",
            }
            errs = validate_food_record(rec)
            if errs:
                for e in errs:
                    st.error(e)
            else:
                db.upsert_food_item(rec, owner_user_id=u["id"])
                strict = bool(ui.preferences().get("strict_allergen_mode", True))
                ev = rules.evaluate([(rec, 1.0)], prof, tg, p_meal, strict_allergen=strict)
                ui.assessment_box(ev)
                if log_now:
                    db.add_food_log(u["id"], iso(ui.user_today()), p_meal, rec, 1.0, "label_ocr")
                    st.success(f"'{p_name}' disimpan ke katalog dan dicatat ke Food Diary.")
                else:
                    st.success(f"'{p_name}' disimpan ke katalog makanan kustom Anda.")
