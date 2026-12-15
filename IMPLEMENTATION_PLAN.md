# IMPLEMENTATION PLAN - NUTRILIFE AI

Dokumen ini merinci rencana arsitektur dan urutan implementasi nyata dari Phase 1 hingga Phase 10 untuk mengubah baseline NutriLife AI (`baseline-v1`) menjadi sistem asisten nutrisi, kesehatan, kebugaran, dan gaya hidup yang terintegrasi, aman, dan siap secara teknis untuk produksi.

---

## Keputusan Arsitektur Utama

1. **Frontend Foundation:** Tetap menggunakan **Streamlit** (sesuai arahan untuk tidak melakukan migrasi teknologi tanpa alasan kuat) dengan peningkatan Design System kustom (Emerald/Teal, Light & Dark mode terverifikasi kontras WCAG AA, layout responsif, komponen reusable di `nutrilife/design_system.py` dan `nutrilife/ui.py`).
2. **Database:** Mempertahankan **SQLite (WAL mode + FK enforcement)** dengan sistem migrasi berversi (`nutrilife/migrations.py`), rollback, backup/restore otomatis, dan menyediakan skema serta panduan migrasi **PostgreSQL** (`docs/postgres_schema.sql`) untuk deployment produksi berkonkurensi tinggi.
3. **Security & Auth:** Upgrade hashing kata sandi ke `scrypt` (memory-hard stdlib, kompatibel penuh dengan hash PBKDF2 lama + rehash otomatis saat login), opsional Argon2id bila `argon2-cffi` terpasang, TOTP 2FA (RFC 6238), reset password berbasis recovery code/token aman bertenggat, manajemen sesi dengan kedaluwarsa, exponential lockout, audit logging, dan RBAC Admin (least privilege, tanpa password default lemah).
4. **Meal Optimization:** Menggunakan Mixed-Integer Linear Programming (`scipy.optimize.milp`) disertai fallback constraint-aware optimizer untuk menghasilkan menu yang memprioritaskan batas keamanan nutrisi, menjaga deviasi energi ±10% bila feasible, meminimalkan pengulangan, mendukung anggaran Rupiah, dan menjelaskan infeasibility secara transparan.
5. **AI & Data Honesty:** Tidak ada data nutrisi palsu, metrik AI palsu, atau integrasi wearable palsu. Seluruh 120+ entri makanan mengacu pada rentang acuan TKPI Kemenkes RI dan USDA FoodData Central dengan provenance dan tingkat kepercayaan eksplisit.

---

## Rencana Eksekusi Per Fase

### Phase 1 - Project Discovery (SELESAI)
- Audit menyeluruh source code, DB, dependency, keamanan, perhitungan gizi, UI/UX, dan test.
- Baseline run (`streamlit` health check) dan baseline test (`27 passed`).
- Checkpoint Git: tag `baseline-v1` dan branch `feat/production-upgrade`.
- Dokumen: `AUDIT_REPORT.md`, `IMPLEMENTATION_PLAN.md`, `TASK_CHECKLIST.md`.

### Phase 2 - Core Foundation
- Tambah `pyproject.toml`, `nutrilife/exceptions.py`, `nutrilife/logging_util.py`.
- Upgrade `nutrilife/config.py` (konstanta klinis, referensi, i18n, env vars) dan `nutrilife/timeutil.py` (`zoneinfo.ZoneInfo`, multi-timezone).
- Upgrade `nutrilife/auth.py` (scrypt + PBKDF2 compat, password strength, TOTP 2FA, recovery codes, session tokens).
- Bangun `nutrilife/migrations.py` (migrasi berversi, rollback, backup/restore) dan perluas `nutrilife/db.py` (seluruh entitas baru dengan backward compatibility penuh).
- Perbaiki `nutrilife/health.py` (fix bug `turun_bb + otot`, proteksi <18/hamil/menyusui/IMT rendah, konsistensi energi makronutrien, smoothing berat badan terbaru, target history, analisis biometrik lengkap).
- Upgrade `nutrilife/rules.py` menjadi Nutrition Safety Engine (4 verdict termasuk `tidak_dapat_dipastikan`, evaluasi kumulatif harian, intoleransi, halal/vegan/pantangan, referensi aturan, rekomendasi porsi).

### Phase 3 - Data & AI
- Perluas `nutrilife/data/foods.csv` ke 120+ makanan Indonesia tervalidasi lintas 14 kategori + `nutrilife/data/allergens.json`.
- Upgrade `nutrilife/foods.py` menjadi Nutrition Data Engine (custom food, deduplikasi, validasi, import/export, fuzzy search, sinonim, filter, komparasi).
- Upgrade `nutrilife/classifier.py` (validasi gambar/magic bytes, EXIF fix, batas ukuran, proteksi decompression bomb, deteksi non-makanan/low-confidence, checksum & model card metadata).
- Perkuat `train/prepare_dataset.py`, `train/train_model.py`, `train/evaluate_model.py` (perceptual near-duplicate detection, stratified split, EfficientNet/MobileNetV2 option, checkpointing, weighted F1, top-k, latency, checksum, dataset/model metadata).

### Phase 4 - Core Features
- Upgrade `nutrilife/recommender.py` (hybrid safety-first recommender + feedback + remaining daily budget + budget + ingredients + explainability).
- Upgrade `nutrilife/planner.py` (MILP meal optimizer + feasibility diagnostic + swap/lock/portion/copy + budget mode + shopping list extraction).
- Tambah `nutrilife/fitness.py` (workout planner, set/rep/load tracking, anti-double-counting TDEE, medical safety screen).
- Perbarui semua halaman inti: `views/profile.py` (onboarding + profil lengkap + completeness + riwayat), `views/scanner.py` (multi-food plate + retake + validation), `views/search.py` (fuzzy + filters + compare + favorites), `views/checker.py`, `views/health_analysis.py` (longitudinal biometrics + charts + emergency guidance), `views/recommend.py` (feedback + pre/post workout + budget/ingredients), `views/gym.py`, `views/planner.py` (idempotency + lock/swap/edit + grocery link), `views/tracker.py` (tanpa koersi 0, edit log, step/mood/habit, custom range), `views/dashboard.py` (smart dashboard data aktual).

### Phase 5 - Advanced Features
- `nutrilife/assistant.py` + `views/assistant.py`: AI Nutrition Assistant (grounded local RAG + configurable external LLM via env + prompt injection guard + rate limit + confirmation dialog untuk perubahan data).
- `nutrilife/barcode_ocr.py` + `views/barcode_scanner.py`: Barcode lookup (lokal + Open Food Facts) & parser/normalizer OCR label gizi dengan koreksi manual wajib.
- `nutrilife/recipes.py` + `views/recipes.py`: Personalized Recipe Generator (gizi dari DB, lolos safety engine, simpan/planner/catat).
- `nutrilife/grocery.py` + `views/grocery.py`: Smart Grocery List & Budget Meal Planner (`views/budget_planner.py`).
- `nutrilife/reminders.py` + `views/reminders.py`: Smart Reminder & Notification Center (timezone, quiet hours, snooze, opt-in/out).
- `nutrilife/wearables.py` + `views/wearables.py`: Wearable & Health Platform Integration Hub (Apple Health XML, Health Connect/Fitbit/Garmin JSON/CSV import, consent, deduplication, revoke).
- `nutrilife/reports.py` + `views/reports.py`: Health Report & Export (PDF, CSV, JSON, Excel-ready, laporan konsultasi tenaga kesehatan).

### Phase 6 - UI/UX & Mobile/PWA
- `nutrilife/design_system.py`: Design tokens Emerald/Teal, Light & Dark mode toggle terverifikasi kontras WCAG AA, tipografi bersih, komponen card/progress ring/status pill, empty/loading/error states.
- Landing & auth screen modern (`app.py`), onboarding flow, account settings (`views/account.py`), privacy/legal (`views/about.py`).
- Aset PWA (`static/manifest.json`, `static/icon-192.png`, `static/icon-512.png`, `static/sw.js`) beserta dokumentasi keterbatasan PWA pada Streamlit.

### Phase 7 - Security, Admin & DevOps
- `views/admin.py`: Admin Dashboard dengan RBAC least privilege, manajemen katalog makanan, validasi nutrisi, statistik agregat bebas PII, system health, model info, backup/restore, audit & error logs.
- Skrip operasional (`scripts/backup_db.py`, `scripts/restore_db.py`, `scripts/migrate_db.py`, `scripts/create_admin.py`, `scripts/benchmark.py`), `.env.example`, pembaruan `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`, `requirements.txt`, `requirements-ml.txt`.

### Phase 8 - Full System Integration
- Verifikasi end-to-end seluruh alur lintas modul (single source of truth untuk target, nutrisi, safety, tracker, planner, grocery, dashboard, assistant).

### Phase 9 - Testing, Performance & Browser Verification
- Perluas test suite (unit, integrasi, keamanan, properti, migrasi, backup/restore, 55 skenario wajib, AppTest semua halaman).
- Benchmark performa sebelum & sesudah optimasi.
- Pengujian live browser (desktop + mobile viewport + dark/light mode) melalui browser subagent dengan verifikasi elemen interaktif nyata.

### Phase 10 - Final Review & Documentation
- Lengkapi seluruh dokumen yang disyaratkan (`ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `SECURITY.md`, `PRIVACY_POLICY.md`, `TERMS_OF_SERVICE.md`, `MEDICAL_DISCLAIMER.md`, `NUTRITION_REFERENCES.md`, `DATA_SOURCES.md`, `DATA_LICENSES.md`, `MODEL_CARD.md`, `DATASET_CARD.md`, `TRAINING_GUIDE.md`, `USER_GUIDE.md`, `DEVELOPER_GUIDE.md`, `INSTALLATION_GUIDE.md`, `DEPLOYMENT_GUIDE.md`, `TEST_REPORT.md`, `CHANGELOG.md`, `KNOWN_LIMITATIONS.md`, `RELEASE_CHECKLIST.md`, `FINAL_COMPLETION_REPORT.md`, pembaruan `README.md`).
- Audit ulang seluruh checklist dan siapkan Git checkpoint final.
