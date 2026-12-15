"""AI Food Scanner: kamera/unggah gambar, validasi keamanan file, deteksi kualitas/non-makanan,
prediksi Top-3 MobileNetV2 (jika terlatih), konfirmasi wajib, dan piring multi-komponen manual."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, rules, ui
from nutrilife.classifier import (
    FoodClassifier,
    classify_confidence_status,
    validate_and_load_image,
)
from nutrilife.config import MAX_UPLOAD_MB, MEALS, MIN_CONFIDENCE
from nutrilife.foods import load_foods
from nutrilife.timeutil import iso

design_system.render_page_header(
    "AI Food Scanner",
    "Unggah atau ambil foto makanan. Aplikasi memvalidasi gambar, menjalankan model klasifikasi jika aktif, lalu mewajibkan konfirmasi porsi sebelum dicatat.",
)

if not ui.require_profile():
    st.stop()


@st.cache_resource(show_spinner="Memuat model AI...")
def get_classifier() -> FoodClassifier:
    return FoodClassifier()


clf = get_classifier()
if clf.available:
    st.success(f"Model klasifikasi aktif ({len(clf.labels)} kelas makanan Indonesia).", icon=":material/neurology:")
else:
    st.info(
        f"Mode manual aktif. {clf.error}  \nAnda tetap dapat memfoto makanan, mengecek gizi & keselamatan alergi, serta mencatatnya.",
        icon=":material/info:",
    )

st.caption(
    "Penting: Foto tidak dapat menentukan berat porsi, minyak tersembunyi, garam, maupun alergen secara pasti. "
    "Selalu verifikasi jenis dan jumlah porsi sebelum mencatat."
)

tab_cam, tab_up = st.tabs(["Kamera langsung", "Unggah gambar (JPG/PNG/WEBP)"])
with tab_cam:
    shot = st.camera_input("Ambil foto makanan", key="scanner_camera")
with tab_up:
    upload = st.file_uploader(
        f"Pilih gambar (maks {MAX_UPLOAD_MB:g} MB)",
        type=["jpg", "jpeg", "png", "webp"],
        key="scanner_upload",
    )

source_file = shot or upload
if source_file is None:
    design_system.render_empty_state(
        "Belum ada foto dipilih",
        "Ambil foto makanan langsung dari kamera atau unggah gambar JPG/PNG/WEBP.",
        "Setelah foto diunggah, Anda dapat mengonfirmasi 1 makanan utama atau menyusun beberapa komponen makanan dalam 1 piring.",
    )
    st.stop()

check = validate_and_load_image(source_file.getvalue(), max_mb=MAX_UPLOAD_MB)
if not check.ok or check.image is None:
    st.error(check.error or "File gambar tidak valid.", icon=":material/error:")
    st.stop()

for warn in check.warnings or []:
    st.warning(warn, icon=":material/warning:")

col_img, col_res = st.columns([1, 1.35], gap="large")
with col_img:
    st.image(check.image, caption=f"Preview ({check.format_name}, {check.dimensions[0]}x{check.dimensions[1]} px)", width="stretch")
    st.caption("Untuk mengambil ulang foto, klik 'Clear photo' atau unggah file baru di atas.")

u = ui.user()
foods = load_foods(user_id=u["id"])
default_id = None

with col_res:
    if clf.available:
        with st.spinner("Menganalisis foto makanan..."):
            preds = clf.predict(check.image, top_k=3)
        status = classify_confidence_status(preds, likely_non_food=check.likely_non_food)
        chart_df = pd.DataFrame(
            {"Makanan": [p.food["name"] if p.food else p.label for p in preds], "Keyakinan (%)": [round(p.confidence * 100, 1) for p in preds]}
        ).set_index("Makanan")
        st.markdown("##### Top-3 Kandidat Prediksi AI")
        st.bar_chart(chart_df, horizontal=True, height=160)
        top = preds[0]
        if status == "non_food":
            st.error("Gambar terdeteksi kemungkinan bukan foto makanan. Pastikan foto jelas atau pilih makanan manual.")
        elif status == "unknown":
            st.warning("Makanan tidak dikenali dengan pasti (keyakinan < 30%). Silakan pilih manual di bawah.")
        elif status == "low_confidence":
            st.warning(f"Keyakinan model rendah ({top.confidence:.0%}, di bawah ambang {MIN_CONFIDENCE:.0%}). Wajib periksa kandidat atau koreksi manual.")
            default_id = top.food["id"] if top.food else None
        else:
            st.success(f"Kandidat utama: **{top.food['name']}** (keyakinan {top.confidence:.0%})")
            default_id = top.food["id"] if top.food else None
    else:
        st.markdown("##### Konfirmasi Makanan pada Foto (Fallback Manual)")
        st.caption("Model CNN belum aktif pada lingkungan ini; pilih makanan yang sesuai dengan foto Anda.")

    mode = st.radio(
        "Komposisi foto",
        ["Satu makanan", "Beberapa makanan dalam satu piring (multi-komponen manual)"],
        horizontal=True,
    )

    ids = list(foods.index)
    if mode == "Satu makanan":
        idx = ids.index(default_id) if default_id in ids else 0
        chosen_id = st.selectbox("Konfirmasi / koreksi jenis makanan", ids, index=idx, format_func=lambda i: foods.loc[i, "name"])
    else:
        st.caption("Model klasifikasi satu-label tidak mendeteksi banyak makanan otomatis. Pilih setiap komponen pada piring Anda secara manual:")
        multi_ids = st.multiselect(
            "Komponen makanan pada foto",
            ids,
            default=[default_id] if default_id in ids else [],
            format_func=lambda i: foods.loc[i, "name"],
        )

st.divider()
if mode == "Satu makanan":
    ui.food_detail(foods.loc[chosen_id].to_dict(), key=f"scan_{chosen_id}", source="scan")
else:
    if not multi_ids:
        st.info("Pilih minimal satu komponen makanan untuk menghitung total gizi piring ini.")
    else:
        prof = ui.profile()
        tg = ui.targets(prof)
        parts = []
        pcols = st.columns(min(len(multi_ids), 3))
        for i, fid in enumerate(multi_ids):
            mult = pcols[i % len(pcols)].number_input(
                f"{foods.loc[fid, 'name']} (porsi)", 0.25, 10.0, 1.0, 0.25, key=f"scan_m_{fid}"
            )
            parts.append((foods.loc[fid].to_dict(), mult))
        meal_sel = st.selectbox("Waktu makan", list(MEALS), index=1, format_func=MEALS.get, key="scan_multi_meal")
        strict = bool(ui.preferences().get("strict_allergen_mode", True))
        ev = rules.evaluate(parts, prof, tg, meal_sel, daily_consumed=ui.today_consumed(), strict_allergen=strict)
        ui.macro_metrics(ev["nutrients"])
        ui.assessment_box(ev)
        if st.button("Konfirmasi & Catat Seluruh Komponen Piring", type="primary", icon=":material/add:"):
            day_str = iso(ui.user_today())
            for f_item, m in parts:
                db.add_food_log(u["id"], day_str, meal_sel, f_item, m, "scan_multi")
            st.toast(f"{len(parts)} komponen piring dicatat ke {MEALS[meal_sel].lower()}.", icon=":material/check:")
