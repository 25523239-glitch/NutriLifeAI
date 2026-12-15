# DATASET CARD - NUTRILIFE AI

## 1. Dataset Katalog Nutrisi (`nutrilife/data/foods.csv`)

- **Ukuran Tervalidasi:** 239 entri unik lintas 14 kategori makanan Indonesia & harian.
- **Struktur Kolom:** 38 kolom meliputi identitas, nama Indonesia & Inggris, alias pencarian, kategori, deskripsi, ukuran & berat porsi (g/ml), 8 makronutrien/gizi utama, 7 gizi/mikronutrien opsional (null-aware), bahan penyusun, alergen, potensi kontaminasi silang, status halal, vegetarian, vegan, waktu makan, kelas ML, barcode, estimasi harga IDR, sumber data, tanggal verifikasi, tingkat keyakinan, dan versi.
- **Kualitas:** 100% lulus validasi Atwater (toleransi <=20%), bebas ID duplikat, `sat_fat <= fat`, `sugar <= carbs`, `fiber <= carbs`.

## 2. Dataset Gambar Makanan untuk Pelatihan CNN (`data_raw/` -> `dataset/`)

- **Status:** Belum dibundel dalam repositori (menunggu akuisisi dataset gambar nyata berlisensi sah oleh pengelola deployment).
- **Kandidat Sumber Legal (Wajib Verifikasi Lisensi Sebelum Digunakan):**
  - Indonesian Food Image Dataset (Kaggle / repositori riset akademis dengan lisensi terbuka yang jelas)
  - Koleksi foto mandiri berizin milik tim pengembang
- **Prosedur Pembersihan Otomatis (`train/prepare_dataset.py`):**
  1. Validasi kelas terhadap kolom `ml_class` di `foods.csv`.
  2. Verifikasi integritas decode gambar Pillow dan resolusi minimum (`>= 96x96 px`).
  3. Deduplikasi eksak lintas seluruh kelas menggunakan **SHA-256** (mencegah *data leakage* antar train/val/test).
  4. Deduplikasi near-duplicate menggunakan **64-bit Perceptual dHash** (Hamming distance `<= 4`).
  5. Stratified split reprodusibel (`seed=42`, default 70% train / 15% val / 15% test) + pencatatan otomatis ke `dataset/dataset_manifest.json`.
  6. Rekomendasi minimal 100 gambar valid per kelas (peringatan otomatis bila `< 30`).
