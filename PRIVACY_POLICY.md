# PRIVACY POLICY - NUTRILIFE AI

**Versi Kebijakan:** 2.0  
**Berlaku Efektif:** 2026-12-15

> Catatan Kepatuhan: Kebijakan ini disusun dengan menerapkan prinsip *privacy-by-design* dan mempertimbangkan prinsip perlindungan data sensitif pada UU No. 27 Tahun 2022 tentang Pelindungan Data Pribadi (UU PDP Indonesia). Peninjauan konsultan hukum tetap diperlukan sebelum rilis komersial/publik luas.

---

## 1. Data yang Dikumpulkan dan Tujuannya

NutriLife AI hanya mengumpulkan data yang secara langsung dibutuhkan oleh fitur aplikasi (*data minimization*):
- **Data Akun:** username, nama tampilan, email opsional, hash kata sandi, pengaturan 2FA, dan catatan persetujuan (*consent records*).
- **Data Kesehatan & Profil Sensitif:** usia, parameter fisiologis, tinggi & berat badan, tujuan kesehatan, alergi, intoleransi, kondisi kesehatan yang dilaporkan, dan pengukuran biometrik opsional (tensi, gula darah, lipid, lingkar pinggang, detak jantung). Digunakan untuk menghitung target nutrisi aman dan menyaring risiko makanan.
- **Data Aktivitas & Gaya Hidup:** catatan makanan, air minum, tidur, olahraga, jadwal planner, resep, daftar belanja, serta data wearable yang diimpor atas persetujuan Anda.

## 2. Penyimpanan, Keamanan & Pembagian Data

- Seluruh data disimpan pada database lokal deployment (`SQLite` / `PostgreSQL`) dan diisolasi ketat per akun pengguna.
- Aplikasi **tidak menjual** dan **tidak mengirimkan** data kesehatan sensitif Anda ke layanan analytics pihak ketiga maupun log sistem.
- Jika pengguna mengaktifkan fitur opsional Open Food Facts (pencarian barcode), hanya nomor barcode yang dikirim ke API publik Open Food Facts.
- Jika administrator mengonfigurasi provider AI eksternal (`NUTRILIFE_AI_PROVIDER != local`), pengguna dapat mematikan berbagi konteks profil melalui toggle privasi di halaman AI Assistant.
- Service worker PWA tidak pernah menyimpan data kesehatan sensitif ke offline cache.

## 3. Hak Pengguna & Retensi Data

- **Hak Persetujuan & Pencabutan:** Anda dapat mengelola opt-in/opt-out untuk konteks AI, pengingat, dan koneksi wearable kapan saja.
- **Hak Akses & Portabilitas:** Anda dapat mengunduh seluruh data pribadi Anda dalam format JSON melalui **Pengaturan Akun -> Ekspor & Hapus Akun**.
- **Hak Penghapusan (Right to Erasure):** Anda dapat menghapus akun dan seluruh catatan terkait secara permanen (dengan re-autentikasi kata sandi). Foreign key `ON DELETE CASCADE` menghapus seluruh data turunan akun secara tuntas.
- **Retensi:** Data disimpan selama akun aktif atau hingga pengguna menghapusnya. Backup operasional disarankan memiliki jadwal rotasi retensi maksimum 30 hari pada deployment produksi.
