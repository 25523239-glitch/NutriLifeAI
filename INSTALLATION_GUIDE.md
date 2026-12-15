# INSTALLATION GUIDE - NUTRILIFE AI

## 1. Prasyarat

- **Mode Aplikasi Penuh (tanpa TensorFlow CNN):** Python 3.10 - 3.14.
- **Mode Aplikasi + Inferensi/Pelatihan TensorFlow CNN:** Python 3.10, 3.11, atau 3.12 (rekomendasi: Python 3.11).
- Opsional sistem untuk fitur tambahan:
  - `tesseract-ocr` + `pytesseract` (untuk OCR langsung dari foto label gizi).
  - `libzbar` + `pyzbar` (untuk dekode barcode langsung dari gambar).
  - `argon2-cffi` (untuk hashing Argon2id; fallback bawaan memakai `scrypt` stdlib).

## 2. Langkah Instalasi Lokal

```bash
git clone <url-repositori>
cd NutriLifeAI
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
# Jika menggunakan fitur ML (Python 3.10-3.12):
# pip install -r requirements-ml.txt
```

## 3. Konfigurasi & Inisialisasi

```bash
cp .env.example .env
python scripts/migrate_db.py upgrade
# Opsional buat akun admin:
python scripts/create_admin.py --username admin --name "Admin NutriLife"
```

## 4. Menjalankan & Memverifikasi

```bash
pytest -v
streamlit run app.py
```

Aplikasi tersedia di `http://localhost:8501`.
