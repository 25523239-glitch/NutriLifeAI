# CHANGELOG - NUTRILIFE AI

## [2.0.0] - 2026-12-15

### Perbaikan Bug Kritis
- **Health Engine (`AUD-01`, `AUD-02`, `AUD-03`):** Memperbaiki bug defisit ekstrem -750 kkal pada tujuan ganda `turun_bb + otot` menjadi rekomposisi aman -250 kkal; menambahkan proteksi mode edukasi untuk usia <18 tahun, kehamilan, menyusui, penyakit kronis berat, dan IMT <18,5; menyelaraskan total energi makronutrien dengan target kalori; mengintegrasikan berat badan tracker terhaluskan (median 7 hari) dan `target_history`.
- **Smart Planner (`AUD-04`, `AUD-05`):** Mengganti pemilihan menu statis menjadi optimasi MILP (`scipy.optimize.milp`) yang memprioritaskan batas keselamatan nutrisi dan mencapai deviasi energi ~2% (<=10%) bila feasible; menambahkan idempotency pencatatan planner di level database (`idx_food_logs_plan_idempotent`); memperbaiki duplikasi widget key antara tab Harian & Mingguan.
- **Tracker & Fitness (`AUD-09`, `AUD-10`):** Menghapus koersi data kosong menjadi nol pada grafik progres; menerapkan akuntansi energi anti-double-counting antara TDEE dan aktivitas tercatat.
- **Test Runner & PDF Export:** Menambahkan `pyproject.toml` agar `pytest` berjalan langsung; memperbaiki posisi margin `fpdf2` agar bebas error dan bebas warning depresiasi.

### Fitur Baru & Peningkatan Besar
- **Database & Migrasi:** Migrasi SQLite berversi (`v1 -> v2`), rollback, backup/restore terverifikasi, 27 tabel lengkap, dan referensi skema PostgreSQL (`docs/postgres_schema.sql`).
- **Keamanan & Autentikasi:** Hashing `scrypt` (+ opsi `Argon2id`, kompatibilitas mundur PBKDF2 + auto-rehash), kekuatan kata sandi, TOTP 2FA (RFC 6238), recovery codes, reset kata sandi terverifikasi, sesi bertenggat, exponential lockout, re-autentikasi hapus akun, redaksi PII di log, dan Admin Dashboard RBAC.
- **Database Makanan (239 Entri):** Diperluas dari 43 menjadi 239 makanan Indonesia tervalidasi lintas 14 kategori dengan normalisasi per 100g, mikronutrien, bahan penyusun, halal/vegan, custom food, komparator, fuzzy/sinonim search, dan impor/ekspor CSV.
- **Nutrition Safety Engine:** 4 status jujur termasuk `tidak_dapat_dipastikan`, evaluasi kumulatif harian, intoleransi, halal/vegan/pantangan, dan sitasi referensi.
- **Modul Lanjutan Baru:** AI Nutrition Assistant (grounded RAG lokal + LLM eksternal opsional + anti prompt injection), Barcode & OCR Label Scanner, Personalized Recipe Generator, Smart Grocery List, Budget Meal Planner (IDR), Smart Reminder & Notification Center, Wearable Import Hub (Apple Health XML / CSV / JSON), dan Laporan Kesehatan PDF/CSV/JSON/Excel.
- **UI/UX Redesign:** Design system Emerald/Teal dengan Light & Dark Mode terverifikasi WCAG AA, progress ring SVG, empty state informatif, serta aset PWA (`static/manifest.json`, `sw.js`, icons).
- **Pipeline ML:** Perceptual dHash near-duplicate removal, opsi EfficientNetB0, ModelCheckpoint, SHA-256 checksum, Top-3, Macro/Weighted F1, dan latency benchmark.

## [1.0.0] - Baseline (`baseline-v1` / `13f619a`)
- Rilis awal Streamlit dengan 11 halaman, 43 makanan, PBKDF2 auth, dan 27 baseline tests.
