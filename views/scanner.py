import pandas as pd
import streamlit as st
from PIL import Image

from nutrilife import ui
from nutrilife.classifier import FoodClassifier, is_confident
from nutrilife.config import MEALS, MIN_CONFIDENCE
from nutrilife.foods import food_for_ml_class, load_foods

st.title("AI Food Scanner")
st.caption("Foto makanan dengan kamera atau unggah gambar. Model mengenali jenis makanan, lalu aplikasi menampilkan gizi dan kesesuaiannya.")

if not ui.require_profile():
    st.stop()


@st.cache_resource(show_spinner="Memuat model...")
def get_classifier() -> FoodClassifier:
    return FoodClassifier()


clf = get_classifier()
if clf.available:
    st.success(f"Model MobileNetV2 aktif ({len(clf.labels)} kelas makanan).", icon=":material/neurology:")
else:
    st.warning(
        f"Pengenalan otomatis belum aktif. {clf.error}  \nAnda tetap bisa mengunggah foto dan memilih makanannya secara manual.",
        icon=":material/info:",
    )

tab_cam, tab_up = st.tabs(["Kamera", "Unggah gambar"])
with tab_cam:
    shot = st.camera_input("Ambil foto makanan", label_visibility="collapsed")
with tab_up:
    upload = st.file_uploader("Pilih gambar (JPG/PNG)", type=["jpg", "jpeg", "png", "webp"], label_visibility="collapsed")

source_file = shot or upload
if source_file is None:
    st.stop()

try:
    image = Image.open(source_file)
    image.load()
except Exception:  # noqa: BLE001
    st.error("File gambar tidak dapat dibaca. Coba foto lain.")
    st.stop()

col_img, col_res = st.columns([1, 1.4])
col_img.image(image, caption="Gambar yang dianalisis", width="stretch")

foods = load_foods()
default_id = None
with col_res:
    if clf.available:
        with st.spinner("Mengenali makanan..."):
            preds = clf.predict(image, top_k=3)
        top = preds[0]
        chart_df = pd.DataFrame({"Makanan": [p.food["name"] if p.food else p.label for p in preds], "Keyakinan": [p.confidence for p in preds]}).set_index("Makanan")
        st.markdown("##### Hasil klasifikasi")
        st.bar_chart(chart_df, horizontal=True, height=160)
        if is_confident(top) and top.food:
            st.success(f"Terdeteksi: **{top.food['name']}** (keyakinan {top.confidence:.0%})")
            default_id = top.food["id"]
        else:
            st.warning(f"Keyakinan model rendah (di bawah {MIN_CONFIDENCE:.0%}). Pastikan hasilnya benar sebelum dipakai.")
            default_id = top.food["id"] if top.food else None
    else:
        st.markdown("##### Pilih makanan pada foto")

    ids = list(foods.index)
    index = ids.index(default_id) if default_id in ids else 0
    chosen_id = st.selectbox("Konfirmasi / koreksi makanan", ids, index=index, format_func=lambda i: foods.loc[i, "name"])

st.divider()
ui.food_detail(foods.loc[chosen_id].to_dict(), key=f"scan_{chosen_id}", source="scan")
