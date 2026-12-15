"""Tentang, Model AI, Privasi, dan Ketentuan Penggunaan NutriLife AI."""
from __future__ import annotations

import json

import streamlit as st

from nutrilife import db, design_system, ui
from nutrilife.classifier import MODELS_DIR, load_metrics, load_model_metadata
from nutrilife.config import APP_NAME, APP_VERSION, BASE_DIR, DATA_NOTE, DISCLAIMER
from nutrilife.foods import load_foods

design_system.render_page_header(
    f"Tentang {APP_NAME}, Model AI & Privasi",
    f"Versi {APP_VERSION} | Transparansi sumber data gizi, status model AI aktual, kebijakan privasi, dan batasan klinis.",
)

st.subheader("Batasan Penggunaan & Disclaimer Medis")
st.warning(DISCLAIMER, icon=":material/health_and_safety:")
st.info(DATA_NOTE, icon=":material/database:")

df_foods = load_foods(include_db=False)
st.caption(
    f"Katalog makanan bawaan tervalidasi: **{len(df_foods)} entri** lintas **{df_foods['category'].nunique()} kategori**, "
    f"mencakup **{df_foods[df_foods['ml_class'] != '']['ml_class'].nunique()} kelas target AI scanner**."
)

st.subheader("Status & Evaluasi Model Pengenalan Makanan")
meta = load_model_metadata()
metrics = load_metrics()
if not metrics:
    st.info(
        f"Status model saat ini: **{meta['status']}** (`{meta['architecture']}`). "
        "Belum ada artefak evaluasi terlatih (`models/metrics.json`). Aplikasi tidak pernah memalsukan akurasi; "
        "latih model menggunakan dataset berlisensi melalui `train/prepare_dataset.py`, `train/train_model.py`, dan `train/evaluate_model.py`.",
        icon=":material/neurology:",
    )
else:
    c = st.columns(5)
    c[0].metric("Accuracy", f"{metrics['accuracy']:.1%}")
    c[1].metric("Top-3 Accuracy", f"{metrics.get('top3_accuracy', 0):.1%}" if "top3_accuracy" in metrics else "-")
    c[2].metric("Macro F1", f"{metrics['f1_macro']:.1%}")
    c[3].metric("Weighted F1", f"{metrics.get('f1_weighted', 0):.1%}" if "f1_weighted" in metrics else "-")
    c[4].metric("Latensi (ms/img)", f"{metrics.get('latency_ms_per_image', '-')}")
    st.caption(
        f"Dihitung pada {metrics.get('n_test', '?')} gambar uji terpisah | "
        f"SHA-256: `{meta.get('checksum_sha256', '-')[:16]}...`"
    )
    rows = metrics.get("per_class", {})
    if rows:
        st.dataframe(
            [{"Kelas": k, "Precision": round(v["precision"], 3), "Recall": round(v["recall"], 3), "F1": round(v["f1-score"], 3), "Jumlah uji": v["support"]} for k, v in rows.items()],
            hide_index=True,
            width="stretch",
        )
    cm = MODELS_DIR / "confusion_matrix.png"
    if cm.exists():
        st.image(str(cm), caption="Confusion matrix pada data uji")

st.subheader("Privasi, Keamanan & Tata Kelola Data")
st.markdown(
    "- **Isolasi Data Per Akun:** Seluruh data kesehatan dan catatan hanya dapat diakses oleh akun pemiliknya.\n"
    "- **Keamanan Kredensial:** Kata sandi dilindungi hashing memory-hard (`scrypt` / `Argon2id` opsional, kompatibel mundur `PBKDF2-SHA256`), mendukung TOTP 2FA dan kode pemulihan ter-hash.\n"
    "- **Minimisasi Data & Transparansi:** Data kesehatan sensitif tidak dikirim ke analytics pihak ketiga dan diredaksi otomatis dari log aplikasi.\n"
    "- **Hak Subjek Data (acuan prinsip UU PDP Indonesia):** Anda dapat meninjau persetujuan, mengunduh seluruh data JSON, atau menghapus akun permanen kapan saja."
)

st.subheader("Dokumen Kebijakan Privasi, Ketentuan Layanan & Disclaimer Medis")
for label, fname in (
    ("Kebijakan Privasi (PRIVACY_POLICY.md)", "PRIVACY_POLICY.md"),
    ("Ketentuan Layanan (TERMS_OF_SERVICE.md)", "TERMS_OF_SERVICE.md"),
    ("Disclaimer Medis Lengkap (MEDICAL_DISCLAIMER.md)", "MEDICAL_DISCLAIMER.md"),
):
    doc_path = BASE_DIR / fname
    if doc_path.exists():
        with st.expander(label, expanded=False):
            st.markdown(doc_path.read_text(encoding="utf-8"))

if "user" in st.session_state:
    u = ui.user()
    c1, c2 = st.columns(2)
    c1.download_button(
        "Unduh Semua Data Saya (JSON)",
        data=json.dumps(db.export_user_data(u["id"]), indent=2, ensure_ascii=False, default=str),
        file_name=f"nutrilife_data_{u['username']}.json",
        mime="application/json",
        icon=":material/download:",
        width="stretch",
    )
    c2.page_link("views/account.py", label="Buka Pengaturan Keamanan & Hapus Akun", icon=":material/manage_accounts:")
