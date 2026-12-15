# TRAINING GUIDE - NUTRILIFE AI FOOD CLASSIFIER

Panduan reproduktif untuk melatih, mengevaluasi, dan mengaktifkan model AI pengenalan makanan nyata.

## 1. Prasyarat Lingkungan

- **Python 3.10, 3.11, atau 3.12** (TensorFlow belum mendukung Python 3.14). Alternatif: Google Colab GPU atau Docker build arg `WITH_ML=1`.
- Instalasi dependensi ML:
  ```bash
  pip install -r requirements-ml.txt
  ```

## 2. Siapkan Dataset Berlisensi

Susun gambar asli makanan Indonesia ke folder `data_raw/<ml_class>/`:
```text
data_raw/
  nasi_goreng/*.jpg
  rendang/*.jpg
  soto_ayam/*.jpg
  ... (15 kelas awal atau lebih sesuai kolom ml_class di nutrilife/data/foods.csv)
```

Jalankan pembersihan, deduplikasi (SHA-256 + dHash near-duplicate), dan split 70/15/15:
```bash
python train/prepare_dataset.py \
  --src data_raw \
  --dst dataset \
  --seed 42 \
  --source-name "Nama Dataset Berlisensi Anda" \
  --license "CC-BY-4.0 (atau lisensi terverifikasi)"
```

## 3. Latih Model (Transfer Learning + Fine-Tuning)

Untuk MobileNetV2 (default, cepat di CPU):
```bash
python train/train_model.py --data dataset --out models --arch mobilenetv2 --epochs 12 --fine-tune-epochs 10 --seed 42
```

Untuk EfficientNetB0 (opsional):
```bash
python train/train_model.py --data dataset --out models --arch efficientnet_b0 --epochs 12 --fine-tune-epochs 10 --seed 42
```

Artefak yang dihasilkan di `models/`:
- `food_mobilenetv2.keras` (bobot terbaik berdasarkan `val_loss`)
- `labels.json`
- `history.json`
- `model_meta.json` (versi, konfigurasi training, distribusi kelas, checksum SHA-256)

## 4. Evaluasi pada Data Uji Terpisah

```bash
python train/evaluate_model.py --data dataset --out models
# Opsional: sertakan folder gambar di luar dataset (OOD / non-makanan)
python train/evaluate_model.py --data dataset --out models --ood-dir data_ood
```

Menghasilkan `models/metrics.json` dan `models/confusion_matrix.png`, yang otomatis ditampilkan di halaman **Tentang, Model & Privasi** dan **Admin Dashboard**.

## 5. Aktivasi pada Aplikasi

1. Pastikan folder `models/` berisi `food_mobilenetv2.keras`, `labels.json`, `model_meta.json`, `metrics.json`, dan `confusion_matrix.png`.
2. Jalankan aplikasi di Python 3.11 dengan `requirements-ml.txt` terpasang, atau bangun Docker dengan `docker compose build --build-arg WITH_ML=1`.
3. `FoodClassifier` otomatis memverifikasi checksum SHA-256 dan mengaktifkan mode AI Scanner.
