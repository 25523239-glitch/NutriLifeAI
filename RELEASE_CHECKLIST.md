# RELEASE CHECKLIST - NUTRILIFE AI v2.0.0-rc1

## 1. Kesiapan Teknis Perangkat Lunak
- [x] Seluruh 21 halaman Streamlit berjalan tanpa exception (terverifikasi via Streamlit `AppTest`).
- [x] Seluruh unit, integration, regression, security, property, migration, backup/restore, dan concurrency tests lulus 100%.
- [x] Kontras warna Light Mode dan Dark Mode terverifikasi WCAG AA (>= 5,47:1 untuk seluruh pasangan warna teks).
- [x] Tidak ada API key, kata sandi default admin, maupun secret tersimpan dalam source code.
- [x] Migrasi database berversi (`v1 -> v2`), rollback, dan backup/restore terverifikasi.
- [x] Tidak ada data nutrisi palsu, metrik AI palsu, tombol dummy, maupun koersi hari kosong menjadi nol.
- [x] Benchmark performa seluruh operasi utama tercatat.

## 2. Item yang Wajib Diselesaikan Sebelum Rilis Publik Luas
- [ ] **Tinjauan Klinis:** Validasi database 239 makanan, status alergen, dan ambang batas nutrisi oleh Ahli Gizi / Dokter terdaftar.
- [ ] **Tinjauan Hukum & Privasi:** Audit Kebijakan Privasi dan pemrosesan data sensitif terhadap UU PDP Indonesia.
- [ ] **Pelatihan Model CNN:** Akuisisi dataset gambar makanan Indonesia berlisensi sah dan jalankan pelatihan di Python 3.11 / GPU (`TRAINING_GUIDE.md`).
- [ ] **Verifikasi Live Browser & Docker di Staging:** Jalankan verifikasi visual Chrome (mobile & desktop) dan `docker compose up --build` pada server staging dengan TLS HTTPS aktif.
- [ ] **Penyiapan Admin & Backup Terjadwal:** Jalankan `scripts/create_admin.py` dan pasang jadwal cron `scripts/backup_db.py` pada server produksi.
