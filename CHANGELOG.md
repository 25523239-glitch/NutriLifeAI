# CHANGELOG - NUTRILIFE AI

## [2.0.1-ci] - 2026-12-16 (CI/CD Pipeline, Ruff, Bandit & Docker Hardening)

### Perbaikan CI/CD & Kualitas Kode
- **Ruff Lint (0 error, tanpa menonaktifkan aturan):** Memperbaiki seluruh 19 error Ruff (`S110` mengganti `except: pass` menjadi structured logging di `app.py`, `classifier.py`, `foods.py`, `ui.py`, `train/evaluate_model.py`; `E741` penamaan variabel jelas di `reports.py`, `ui.py`, `dashboard.py`, `grocery.py`, `tracker.py`; `B905` `zip(..., strict=True)` di `planner.py`, `ui.py`, `recommend.py`, `tracker.py`; `S311` mengganti `random.Random` dengan `np.random.default_rng` di `train/prepare_dataset.py`; serta `UP017` `datetime.UTC` selaras `requires-python = ">=3.11"`).
- **Bandit Security Scan (0 Medium, 0 High, 0 `#nosec`):** Menghapus seluruh 6 temuan `B608` (dynamic SQL f-string) di `nutrilife/db.py` dengan memfaktorkan ulang ke query SQL statis 100% terparameterisasi (`_EXPORT_TABLE_QUERIES`, `add_health_measurement`, `upsert_daily`, `update_plan_item`, `update_grocery_item`, `update_reminder`).
- **GitHub Actions Node.js 24:** Memperbarui `.github/workflows/ci.yml` dari `actions/checkout@v4` & `actions/setup-python@v5` ke `actions/checkout@v6` & `actions/setup-python@v7` untuk menghilangkan deprecation warning Node.js 20.
- **Performa & Stabilitas CI:** Menambahkan caching per kategori waktu makan untuk `swap_meal_options` pada `views/planner.py` (memangkas 32 panggilan ke maksimal 4 panggilan per render) dan menyelaraskan timeout AppTest di `tests/test_audit_regressions.py`.
- **Docker & Line Endings:** Mengeraskan `.dockerignore` (melindungi `.venv311`, `.env`, secrets, DB), menambahkan `.gitattributes` (`*.sh text eol=lf`), menormalkan `scripts/start.sh` ke LF, serta menambah `sed`/`chmod +x` defense-in-depth di `Dockerfile`.
- **Verifikasi Python 3.11.9 (`.venv311`):** `ruff` PASS, `bandit` PASS, `pytest --cov=nutrilife` **69/69 passed (91% coverage)**.

## [2.0.0-rc2] - 2026-12-15 (Independent Final Audit Hardening)

### Perbaikan Audit Independen
- **Runtime Crash (`NaN`-to-`int`):** Memperbaiki `ValueError: cannot convert float NaN to integer` pada `views/budget_planner.py`, `nutrilife/ui.py`, `nutrilife/recipes.py`, dan `nutrilife/db.py` ketika pengguna memiliki makanan kustom tanpa estimasi harga.
- **Keamanan Data Layer (IDOR & RBAC):** Memblokir upaya IDOR overwrite lintas akun pada `db.upsert_food_item`; menegakkan `actor_role == "admin"` pada `db.moderate_food_item`, `db.get_audit_logs`, dan `db.get_error_logs`; menerapkan `redact_payload` pada `db.log_audit`; melengkapi 4 tabel yang terlewat di `db.export_user_data`; mengeraskan unggah foto profil dengan `classifier.validate_and_load_image` dan menampilkannya di sidebar.
- **Session Rotation (`change_password`):** `db.change_password(..., rotate_session=True)` mencabut seluruh sesi lama dan menerbitkan token sesi baru untuk sesi aktif sehingga pengguna tidak terlempar saat mengubah kata sandi.
- **Klinis & Data Makanan:** Menggunakan Adjusted Body Weight untuk target protein & cairan pada dewasa dengan IMT > 30 (`nutrilife/health.py`); memindahkan alergen `susu` ke `allergens` pada `sandwich_telur_gandum` dan membersihkan 283 sel spasi kosong di `nutrilife/data/foods.csv`.
- **Dark Mode, Satuan & Kelengkapan UI:** Menambahkan styling Dark Mode WCAG AA untuk widget native Streamlit (`nutrilife/design_system.py`), mengaktifkan format satuan Metrik/Imperial lintas halaman (`nutrilife/ui.py`), melengkapi form makanan Admin tanpa nilai hardcoded, menambahkan edit item di `views/grocery.py`, penampil kebijakan/disclaimer penuh di `views/about.py`, validasi format `HH:MM`, perbaikan caption pagination `views/search.py`, serta menghapus 10 unused imports & 2 em-dash.
- **Pengujian:** Menambahkan `tests/test_audit_regressions.py` (**69/69 pytest passed**, **60/60 interactive E2E passed**, **89,0% core coverage**) dan menerbitkan [INDEPENDENT_FINAL_AUDIT.md](INDEPENDENT_FINAL_AUDIT.md).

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
