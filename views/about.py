import json

import streamlit as st

from nutrilife import db, ui
from nutrilife.classifier import MODELS_DIR, load_metrics
from nutrilife.config import DATA_NOTE, DISCLAIMER

st.title("Tentang, Model & Privasi")

st.subheader("Batasan penggunaan")
st.warning(DISCLAIMER, icon=":material/health_and_safety:")
st.info(DATA_NOTE, icon=":material/database:")

st.subheader("Evaluasi model pengenalan makanan")
metrics = load_metrics()
if not metrics:
    st.write("Belum ada hasil evaluasi. Latih model dengan `train/train_model.py` lalu jalankan `train/evaluate_model.py`; hasilnya muncul di sini.")
else:
    c = st.columns(4)
    c[0].metric("Accuracy", f"{metrics['accuracy']:.1%}")
    c[1].metric("Precision (macro)", f"{metrics['precision_macro']:.1%}")
    c[2].metric("Recall (macro)", f"{metrics['recall_macro']:.1%}")
    c[3].metric("F1-score (macro)", f"{metrics['f1_macro']:.1%}")
    st.caption(f"Dihitung pada {metrics.get('n_test', '?')} gambar uji yang tidak dipakai saat pelatihan.")
    rows = metrics.get("per_class", {})
    if rows:
        st.dataframe(
            [{"Kelas": k, "Precision": v["precision"], "Recall": v["recall"], "F1": v["f1-score"], "Jumlah uji": v["support"]} for k, v in rows.items()],
            hide_index=True, width="stretch",
        )
    cm = MODELS_DIR / "confusion_matrix.png"
    if cm.exists():
        st.image(str(cm), caption="Confusion matrix pada data uji")

st.subheader("Data & privasi")
st.write("Data profil, catatan makanan, dan aktivitas Anda disimpan di database aplikasi dan hanya ditampilkan kepada akun Anda. Kata sandi disimpan dalam bentuk hash (PBKDF2).")
if "user" in st.session_state:
    u = ui.user()
    st.download_button(
        "Unduh semua data saya (JSON)",
        data=json.dumps(db.export_user_data(u["id"]), indent=2, ensure_ascii=False, default=str),
        file_name="nutrilife_data_saya.json",
        mime="application/json",
        icon=":material/download:",
    )
    with st.expander("Hapus akun"):
        st.error("Menghapus akun akan menghapus permanen profil, catatan, dan rencana Anda.")
        confirm = st.text_input("Ketik username Anda untuk konfirmasi", key="del_confirm")
        if st.button("Hapus akun saya", type="primary", disabled=confirm.strip().lower() != u["username"], icon=":material/delete_forever:"):
            db.delete_user(u["id"])
            st.session_state.clear()
            st.rerun()
