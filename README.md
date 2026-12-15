# NutriLife AI

Aplikasi web asisten nutrisi, kesehatan, dan gaya hidup sehat (Python + Streamlit + SQLite, klasifikasi makanan dengan MobileNetV2).
Sesuai proposal: 9 fitur utama, sistem aturan nutrisi, rekomendasi, planner, tracker, dan pipeline pelatihan CNN.

> NutriLife AI adalah alat edukasi, bukan pengganti dokter atau ahli gizi. Aplikasi tidak mendiagnosis penyakit dan tidak menjamin keamanan makanan hanya dari gambar.

## Fitur

| # | Fitur | Halaman |
|---|-------|---------|
| 1 | Personal Health Profile (multi-tujuan, alergi, kondisi) | `views/profile.py` |
| 2 | AI Food Scanner (kamera / unggah, MobileNetV2) | `views/scanner.py` |
| 3 | Food Search | `views/search.py` |
| 4 | Food Risk & Suitability Checker (hidangan gabungan) | `views/checker.py` |
| 5 | Health Analysis (IMT, tekanan darah, gula darah, kolesterol) | `views/health_analysis.py` |
| 6 | Personalized Nutrition Recommendation + alternatif | `views/recommend.py` |
| 7 | Gym & Fitness Nutrition (pra/pasca latihan, kalkulator kalori) | `views/gym.py` |
| 8 | Weekly & Monthly Planner (otomatis + manual) | `views/planner.py` |
| 9 | Daily Lifestyle Tracker & Progress (grafik harian/mingguan/bulanan) | `views/tracker.py` |

Tambahan: akun pengguna (PBKDF2, kunci akun setelah 5 gagal login), persetujuan data, ekspor data JSON, hapus akun.

## Menjalankan lokal

```bash
pip install -r requirements.txt
streamlit run app.py
```

Tes: `pip install pytest` lalu `python -m pytest tests -q`.

## Model pengenalan makanan

Repositori tidak menyertakan model terlatih atau dataset gambar (belum ada sumber yang lisensinya diperiksa). Tanpa model, Food Scanner tetap jalan dalam mode **pilih makanan manual**; seluruh fitur lain tidak terpengaruh.

15 kelas awal: `nasi_goreng, rendang, soto_ayam, bakso, sate_ayam, gado_gado, ayam_goreng, pecel, mie_goreng, gudeg, rawon, tempe_goreng, tahu_goreng, nasi_uduk, bubur_ayam`.

1. Kumpulkan gambar ke `data_raw/<kelas>/*.jpg` (kandidat: Indonesian Food Image Dataset, Kaggle; periksa lisensi). Minimal ~100 gambar per kelas disarankan.
2. Gunakan Python 3.10-3.12 (atau Google Colab), lalu:
   ```bash
   pip install -r requirements-ml.txt
   python train/prepare_dataset.py --src data_raw --dst dataset      # validasi, hapus duplikat, split 70/15/15
   python train/train_model.py --data dataset                        # transfer learning + fine-tuning
   python train/evaluate_model.py --data dataset                     # metrics.json + confusion_matrix.png
   ```
3. Commit isi folder `models/` (`food_mobilenetv2.keras`, `labels.json`, `metrics.json`, `confusion_matrix.png`) dan aktifkan baris `tensorflow-cpu` di `requirements.txt`.

Halaman **Tentang & Privasi** otomatis menampilkan accuracy, precision, recall, F1, dan confusion matrix dari `metrics.json`. Nilai evaluasi ditentukan oleh data Anda; aplikasi tidak memalsukannya.

## Publikasi

**Opsi A: Streamlit Community Cloud (paling cepat, gratis)**
1. Push repositori ke GitHub.
2. https://share.streamlit.io, pilih repositori, file utama `app.py`, Python 3.11.
3. Penting: penyimpanan Streamlit Cloud tidak permanen. Database SQLite bisa tereset saat aplikasi restart atau redeploy. Cocok untuk demo; untuk pengguna sungguhan pakai opsi B.

**Opsi B: Docker dengan penyimpanan permanen (Render, Railway, Fly.io, VPS, Hugging Face Spaces)**
```bash
docker compose up --build -d          # http://localhost:8501, data di volume nutrilife_data
```
Di platform cloud: deploy dari `Dockerfile`, pasang *persistent disk/volume* di `/data` (database di `/data/nutrilife.db`), dan set `WITH_ML=1` sebagai build arg bila memakai model.

## Konfigurasi (environment variable)

| Variabel | Default | Fungsi |
|----------|---------|--------|
| `NUTRILIFE_DB_PATH` | `data_store/nutrilife.db` | Lokasi file SQLite |
| `NUTRILIFE_MODEL_DIR` | `models/` | Lokasi model terlatih |
| `NUTRILIFE_TZ_OFFSET` | `7` | Selisih jam dari UTC (WIB = 7) |
| `PORT` | `8501` | Port server (Docker) |

## Struktur

```
app.py                  entri + login + navigasi
views/                  halaman Streamlit
nutrilife/              logika: rules, recommender, planner, health, db, classifier
nutrilife/data/foods.csv  database gizi + alergen (45 makanan)
train/                  prepare_dataset, train_model, evaluate_model
tests/                  unit test + smoke test semua halaman
```

## Catatan data

Nilai gizi di `foods.csv` adalah estimasi per porsi standar berdasarkan rentang umum (TKPI Kemenkes, USDA), bukan hasil laboratorium. Sebelum rilis publik luas, validasi dan lengkapi dengan TKPI resmi dan tambahkan makanan sesuai kebutuhan; kolom `allergens`/`may_contain` juga perlu ditinjau ahli gizi.
Ambang peringatan (natrium, lemak jenuh, gula, kalori) adalah aturan umum yang transparan di `nutrilife/rules.py` dan `nutrilife/health.py`.
