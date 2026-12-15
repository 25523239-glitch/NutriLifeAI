# DATA LICENSES - NUTRILIFE AI

| Sumber Data | Status Lisensi / Ketentuan Penggunaan | Penggunaan dalam NutriLife AI |
|---|---|---|
| **TKPI Kemenkes RI** | Data referensi pangan publik pemerintah RI (Kementerian Kesehatan) untuk keperluan edukasi & kesehatan masyarakat | Acuan rentang komposisi gizi makanan Indonesia pada `nutrilife/data/foods.csv` |
| **USDA FoodData Central** | Domain Publik (CC0 1.0 Universal, U.S. Department of Agriculture) | Acuan nilai gizi & mikronutrien pangan standar |
| **Open Food Facts API v2** | Open Database License (ODbL v1.0) - atribusi wajib kepada kontributor Open Food Facts | Lookup barcode opsional secara on-demand via `nutrilife/barcode_ocr.py` dengan atribusi sumber eksplisit |
| **Compendium of Physical Activities (MET)** | Publikasi ilmiah terbuka (Ainsworth et al., 2011) | Nilai pendekatan MET pada `nutrilife/config.py` |
| **Dataset Gambar Makanan (untuk Training CNN)** | **Belum disertakan di repositori.** Pengembang wajib memverifikasi lisensi dataset pihak ketiga (mis. CC-BY / Open License) sebelum melatih & mendistribusikan model | Dikelola melalui `train/prepare_dataset.py --license ...` dan dicatat pada `dataset_manifest.json` |
