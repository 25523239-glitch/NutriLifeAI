# DATA SOURCES - NUTRILIFE AI

## 1. Database Komposisi Pangan (`nutrilife/data/foods.csv`)

Katalog bawaan NutriLife AI v2.0 terdiri dari **239 entri makanan Indonesia & pangan sehari-hari tervalidasi** lintas **14 kategori** (`Makanan pokok`, `Lauk hewani`, `Lauk nabati`, `Sayuran`, `Buah`, `Minuman`, `Camilan`, `Makanan tradisional`, `Makanan modern`, `Makanan restoran`, `Makanan kemasan`, `Makanan sehat`, `Bahan makanan`, `Resep`).

Sumber acuan per entri dicatat secara eksplisit pada kolom `data_source`, `verified_date`, `confidence_level`, dan `data_version`:
1. **Tabel Komposisi Pangan Indonesia (TKPI) - Kementerian Kesehatan RI:** acuan utama makanan pokok, lauk, sayur, buah lokal, dan masakan tradisional Indonesia.
2. **USDA FoodData Central (SR Legacy & Foundation Foods):** acuan untuk pangan tunggal internasional/modern, daging/ikan tanpa lemak, telur, biji-bijian, kacang, susu/yogurt, serta profil mikronutrien (kalsium, zat besi, kalium, vitamin C, kolesterol, lemak trans).
3. **Informasi Nilai Gizi Label Kemasan Resmi (produk Indonesia umum):** acuan untuk 11 entri kategori `Makanan kemasan` beserta nomor barcode contoh lokal.
4. **Komputasi Database Terverifikasi (`Komputasi DB TKPI & USDA`):** untuk kategori `Resep` paket seimbang yang dihitung secara matematis dari penjumlahan bahan penyusunnya.
5. **Open Food Facts API v2 (Opsional & Online):** dipakai hanya saat pengguna mencari barcode kemasan yang tidak ada di katalog lokal melalui halaman Barcode Scanner; data yang diambil ditandai jelas sebagai `Open Food Facts (harus diverifikasi pengguna)`.
6. **Data Buatan Pengguna (`user_reported`):** makanan kustom dan hasil koreksi label OCR yang disimpan terpisah pada tabel `food_items` dengan penandaan eksplisit.

## 2. Validitas & Batasan Data

- Seluruh 239 entri katalog bawaan lulus validasi konsistensi energi Atwater (`|kalori - (4*K + 4*P + 9*L)| / kalori <= 20%`), konsistensi `sat_fat <= fat`, `sugar <= carbs`, `fiber <= carbs`, dan keunikan ID.
- Sel kosong untuk mikronutrien/lemak trans/gula tambahan dipertahankan sebagai `None` (*tidak diketahui*), bukan dipaksa menjadi `0`.
- Estimasi harga (`price_idr`) adalah kisaran referensi umum Rupiah untuk membantu fitur Budget Planner & Grocery List, bukan harga pasar real-time; pengguna dapat memasukkan harga pasar daerahnya sendiri.
