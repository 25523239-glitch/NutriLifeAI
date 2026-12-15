# DEVELOPER GUIDE - NUTRILIFE AI

## 1. Struktur Kode & Pemisahan Lapisan

- `app.py`: Entry point, gate autentikasi/sesi, tema global, dan `st.navigation`.
- `nutrilife/`: Seluruh logika bisnis, layanan domain, akses data, dan keamanan (tanpa logika bisnis tersebar di `views/`):
  - Core: `config.py`, `exceptions.py`, `logging_util.py`, `timeutil.py`, `auth.py`, `migrations.py`, `db.py`.
  - Nutrition & Health: `health.py`, `foods.py`, `rules.py`, `recommender.py`, `planner.py`, `fitness.py`.
  - Advanced: `classifier.py`, `assistant.py`, `barcode_ocr.py`, `recipes.py`, `grocery.py`, `reminders.py`, `wearables.py`, `reports.py`.
  - UI Helpers: `design_system.py`, `ui.py`.
- `views/`: 21 halaman presentasi Streamlit.
- `train/`: Pipeline ML reprodusibel (`prepare_dataset.py`, `train_model.py`, `evaluate_model.py`).
- `scripts/`: Utilitas CLI produksi (`migrate_db.py`, `backup_db.py`, `restore_db.py`, `create_admin.py`, `benchmark.py`, `start.sh`).
- `tests/`: Automated tests (`test_core.py`, `test_comprehensive.py`, `test_coverage_boost.py`, `test_audit_regressions.py`, `test_app.py`).

## 2. Konvensi Pengembangan

1. **Single Source of Truth:** Panggil `ui.targets()` dan `rules.evaluate()` daripada menghitung ulang target atau ambang gizi di file `views/`.
2. **Isolasi Data Pengguna & SQL Statis:** Setiap fungsi DB untuk entitas milik pengguna WAJIB menerima `user_id`, memfilter `WHERE user_id = ?`, dan menggunakan query SQL statis terparameterisasi (tanpa f-string SQL agar lulus Bandit `B608`).
3. **Migrasi Skema Aman:** Tambahkan versi baru di `nutrilife/migrations.py` secara *additive*; jangan menghapus tabel/data pengguna.
4. **Kualitas Kode & Pemeriksaan Pra-Commit (Python 3.11):** Jalankan seluruh gerbang CI secara lokal sebelum commit:
   - `python -m ruff check nutrilife views tests scripts train app.py`
   - `python -m bandit -r nutrilife views train app.py -ll -q`
   - `python -m pytest --cov=nutrilife --cov-report=term-missing -v`
5. **Larangan Data & Metrik Palsu:** Setiap makanan baru di `foods.csv` wajib memiliki sumber referensi dan lulus `foods.validate_food_record()`.
