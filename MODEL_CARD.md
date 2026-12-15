# MODEL CARD - NUTRILIFE AI FOOD CLASSIFIER

## 1. Ringkasan Model

- **Nama Model:** NutriLife AI Indonesian Food Image Classifier
- **Arsitektur yang Didukung:** MobileNetV2 (default, ringan CPU/edge) dan EfficientNetB0 (opsi `--arch efficientnet_b0`) dengan transfer learning ImageNet + fine-tuning selektif (BatchNorm dibekukan).
- **Status Saat Ini pada Repositori:** **BELUM TERLATIH (`untrained`)** — file bobot `models/food_mobilenetv2.keras` dan `models/metrics.json` belum disertakan karena:
  1. Host pengembangan menggunakan **Python 3.14.0**, sedangkan runtime TensorFlow/Keras saat ini mendukung Python **3.10–3.12**.
  2. Repositori belum menyertakan dataset gambar makanan Indonesia berlisensi yang terverifikasi. Sesuai prinsip kejujuran ilmiah, model **tidak** dilatih pada gambar sintetis untuk mengklaim akurasi makanan nyata.

## 2. Target Kelas Awal (15 Kelas Terdaftar di `foods.csv`)

`nasi_goreng`, `rendang`, `soto_ayam`, `bakso`, `sate_ayam`, `gado_gado`, `ayam_goreng`, `pecel`, `mie_goreng`, `gudeg`, `rawon`, `tempe_goreng`, `tahu_goreng`, `nasi_uduk`, `bubur_ayam`.

Skema mendukung perluasan bertahap ke 50–200+ kelas cukup dengan mengisi kolom `ml_class` di katalog makanan dan melatih ulang pipeline.

## 3. Input, Output & Guardrails

- **Input:** Gambar RGB (JPG/JPEG/PNG/WEBP, maks 8 MB, maks 25 MP), diverifikasi magic bytes, dikoreksi orientasi EXIF, dan diubah ukuran menjadi 224x224 px.
- **Output:** Top-3 prediksi kelas + skor probabilitas terkalibrasi (temperature scaling) + status (`confident`, `low_confidence`, `unknown`, `non_food`).
- **Threshold:** `MIN_CONFIDENCE = 0.50`, peringatan confidence rendah `< 0.65`, unknown `< 0.30`.
- **Single-Label Honesty:** Model klasifikasi single-label tidak diklaim mendeteksi banyak makanan sekaligus; untuk piring multi-komponen disediakan antarmuka manual di `views/scanner.py`.

## 4. Evaluasi & Integritas

Setelah pelatihan dijalankan di lingkungan Python 3.11 / GPU / Docker `WITH_ML=1`, skrip `train/evaluate_model.py` menghasilkan metrik nyata pada test set terpisah: Accuracy, Top-3 Accuracy, Macro & Weighted Precision/Recall/F1, Per-Class Report, Confusion Matrix PNG, Inference Latency (ms/img), evaluasi gambar OOD, dan verifikasi integritas SHA-256 (`models/model_meta.json`).

## 5. Keterbatasan & Risiko

- Foto tidak dapat mengukur gramasi aktual, jumlah minyak goreng, kadar garam/natrium, maupun kontaminasi silang alergen.
- Pencahayaan buruk, sudut foto tidak biasa, atau makanan di luar kelas pelatihan dapat menyebabkan salah klasifikasi. Konfirmasi pengguna selalu wajib sebelum pencatatan.
