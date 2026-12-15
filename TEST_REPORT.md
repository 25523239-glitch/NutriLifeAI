# TEST REPORT - NUTRILIFE AI v2.0

**Tanggal Pengujian:** 2026-12-16  
**Environment:** Windows 11 (`Windows-11-10.0.26300-SP0`), Python `3.11.9` (`.venv311` — identik dengan target CI `ubuntu-latest` / `python:3.11-slim`), Pytest `9.2.0`, pytest-cov `7.1.0`, Ruff `0.17.7`, Bandit `1.9.4`, Streamlit `1.68.0`, SciPy `1.17.1`, Pandas `3.1.2`, fpdf2 `2.8.8`.

---

## 1. Ringkasan Eksekusi Automated Tests (Pytest + Streamlit AppTest)

| Kategori Status | Jumlah | Rincian |
|---|---:|---|
| **Passed** | **69** | `tests/test_app.py` (24 passed), `tests/test_audit_regressions.py` (8 passed: regresi audit independen & interactive E2E), `tests/test_core.py` (14 passed), `tests/test_comprehensive.py` (18 passed), `tests/test_coverage_boost.py` (5 passed) |
| **Failed** | **0** | Seluruh bug yang ditemukan selama pengujian telah diperbaiki beserta regression tests |
| **Skipped** | **0** | Tidak ada test yang di-skip atau dihapus |
| **Blocked (Eksternal)** | **3** | (1) Live training/evaluasi TensorFlow CNN (Python 3.14 tidak didukung TF & tidak ada dataset berlisensi), (2) Live Chrome screenshot QA (`chrome_devtools` MCP timeout pada dialog *"Allow remote debugging?"*), (3) Live Docker build lokal (Docker Desktop engine tidak aktif di host) |

---

## 2. Pengukuran Code Coverage Aktual (`nutrilife/` Business Logic)

Diukur langsung melalui `python -m pytest --cov=nutrilife --cov-report=term-missing -v` pada Python `3.11.9` (`.venv311`, 69 tests):

| Modul | Stmts | Miss | Coverage |
|---|---:|---:|---:|
| `nutrilife/__init__.py` | 0 | 0 | **100%** |
| `nutrilife/config.py` | 52 | 0 | **100%** |
| `nutrilife/exceptions.py` | 9 | 0 | **100%** |
| `nutrilife/fitness.py` | 78 | 0 | **100%** |
| `nutrilife/grocery.py` | 87 | 2 | **98%** |
| `nutrilife/logging_util.py` | 42 | 1 | **98%** |
| `nutrilife/health.py` | 345 | 10 | **97%** |
| `nutrilife/recommender.py` | 184 | 6 | **97%** |
| `nutrilife/timeutil.py` | 35 | 1 | **97%** |
| `nutrilife/migrations.py` | 113 | 4 | **96%** |
| `nutrilife/reports.py` | 179 | 8 | **96%** |
| `nutrilife/rules.py` | 212 | 9 | **96%** |
| `nutrilife/design_system.py` | 37 | 2 | **95%** |
| `nutrilife/planner.py` | 342 | 19 | **94%** |
| `nutrilife/db.py` | 734 | 51 | **93%** |
| `nutrilife/foods.py` | 299 | 22 | **93%** |
| `nutrilife/auth.py` | 157 | 16 | **90%** |
| `nutrilife/reminders.py` | 68 | 8 | **88%** |
| `nutrilife/ui.py` | 215 | 27 | **87%** |
| `nutrilife/wearables.py` | 133 | 18 | **86%** |
| `nutrilife/assistant.py` | 169 | 26 | **85%** |
| `nutrilife/recipes.py` | 91 | 15 | **84%** |
| `nutrilife/classifier.py` | 187 | 57 | **70%** (cabang inferensi TF tidak aktif tanpa artefak terlatih) |
| `nutrilife/barcode_ocr.py` | 152 | 58 | **62%** (cabang jaringan live OFF & pyzbar/tesseract opsional) |
| **TOTAL CORE (`nutrilife/`)** | **3.920** | **360** | **91%** |

Target coverage >= 85% untuk business logic utama **TERPENUHI (91%)**, dengan modul klinis/keselamatan/DB kritis di atas 93% (`fitness.py` 100%, `health.py` 97%, `recommender.py` 97%, `rules.py` 96%, `migrations.py` 96%, `reports.py` 96%, `planner.py` 94%, `db.py` 93%, `foods.py` 93%).

### 2.1 Verifikasi CI/CD (Sebelum vs Sesudah Perbaikan)

| Tahap CI (`.github/workflows/ci.yml`) | Sebelum Perbaikan (`83f2ace`) | Sesudah Perbaikan |
|---|---|---|
| GitHub Actions runtime | `actions/checkout@v4`, `actions/setup-python@v5` (warning deprecation Node.js 20) | `actions/checkout@v6`, `actions/setup-python@v7` (Node.js 24, bebas warning) |
| `python -m ruff check nutrilife views tests scripts train app.py` | **FAIL** (exit code 1: 19 error — S110, E741, B905, S311 + UP017) | **PASS** (`All checks passed!`, exit code 0, 0 aturan dinonaktifkan) |
| `python -m bandit -r nutrilife views train app.py -ll -q` | **FAIL** (exit code 1: 6 Medium `B608` dynamic SQL di `nutrilife/db.py`) | **PASS** (exit code 0: 0 Medium, 0 High, 0 `#nosec` bypass) |
| `python -m pytest --cov=nutrilife --cov-report=term-missing -v` | 69 passed (51s); timeout terdeteksi pada `views/planner.py` saat render 32x `swap_meal_options` | **PASS** (69 passed, 0 failed, **91%** coverage; `views/planner.py` dioptimasi cache per kategori) |
| `docker build --build-arg WITH_ML=0 -t nutrilife-ci:test .` | **BLOCKED** lokal (Docker Desktop engine tidak aktif di host Windows) | `.dockerignore`, `.gitattributes` (LF `*.sh`), dan `Dockerfile` dikeraskan; siap diverifikasi di GitHub Actions Ubuntu runner |

---

## 3. Verifikasi Startup & Benchmark Performa

Diukur melalui `scripts/benchmark.py` dan live health probe Streamlit (`/_stcore/health`):

| Operasi | Baseline (v1.0) | Setelah Upgrade (v2.0) | Catatan |
|---|---:|---:|---|
| Startup Streamlit (`/_stcore/health`) | 2,54 s | **2,56 s** | Tanpa regresi meski 21 halaman & 239 makanan; manifest & sw.js 200 OK |
| Load katalog makanan (cached, 239 entri) | - | **1,74 ms** | `lru_cache` katalog bawaan |
| Fuzzy search (`'nasgor'`) | - | **38,86 ms** | Termasuk sinonim & typo tolerance |
| Safety Engine evaluasi hidangan gabungan | - | **13,04 ms** | 4 status, alergi, kondisi & kumulatif |
| Hybrid Recommender (top 8) | - | **22,56 ms** | Safety gate -> hybrid scoring |
| MILP Smart Planner (7 hari) | - | **253,38 ms** | Deviasi energi rata-rata **2,0%** |
| MILP Smart Planner (30 hari) | - | **942,29 ms** | Deviasi energi rata-rata **2,1%** |
| Health Report + Ekspor PDF (7 hari + grafik) | - | **106,76 ms** | `fpdf2` + Matplotlib |

---

## 4. Verifikasi Kontras Aksesibilitas (WCAG AA)

Seluruh 17 pasangan warna utama pada Light Mode dan Dark Mode diuji dengan rumus luminans WCAG 2.x:
- **Light Mode:** rasio minimum **5,47:1** (`#0F766E` pada `#FFFFFF`) hingga **17,06:1** (`#0F172A` pada `#F8FAFC`) — **100% PASS AA**.
- **Dark Mode:** rasio minimum **5,48:1** (`#FFFFFF` pada `#047857`) hingga **17,13:1** (`#F1F5F9` pada `#0B1316`) — **100% PASS AA**.

---

## 5. Daftar Bug yang Ditemukan & Regression Tests yang Ditambahkan

1. **Bug AUD-01 (`nutrilife/health.py`):** `turun_bb + otot` sebelumnya menghasilkan defisit -750 kkal -> diperbaiki ke -250 kkal; diverifikasi oleh `test_regression_turun_bb_plus_otot_is_not_extreme_deficit`.
2. **Bug `fpdf2` horizontal margin (`nutrilife/reports.py`):** `multi_cell(0, ...)` melempar `FPDFException` setelah `cell(..., ln=1)` -> diperbaiki dengan `pdf.set_x(pdf.l_margin)` & `XPos.LMARGIN`/`YPos.NEXT`; diverifikasi oleh `test_page_renders_without_error[views/reports.py]` & `test_recipes_grocery_reminders_wearables_and_pdf_reports`.
3. **Bug duplikasi widget key (`views/planner.py`):** tab Harian dan Mingguan merender item hari ini dengan key sama -> diperbaiki dengan parameter `scope` unik; diverifikasi oleh `test_planner_generate_and_tracker`.
4. **Bug false-positive retrieval (`nutrilife/assistant.py`):** kata *"natrium"* dan sapaan *"salam"* sempat memicu fuzzy lookup makanan yang tidak relevan -> diperbaiki lewat perluasan stop-word dan pencocokan eksak nama/alias; diverifikasi oleh `test_ai_assistant_grounding_injection_medical_guard_and_rate_limit` & `test_fitness_grocery_recipes_wearables_barcode_reminders_branches`.
5. **Temuan Audit Independen `v2.0.0-rc2` (`tests/test_audit_regressions.py`):** 8 regression test baru untuk `NaN`-to-`int` crash (`budget_planner.py`, `ui.py`, `recipes.py`), proteksi IDOR `upsert_food_item` & RBAC data-layer (`db.py`), redaksi `audit_logs` + kelengkapan `export_user_data`, rotasi sesi `change_password`, Adjusted Body Weight protein obesitas berat (`health.py`), alergen `susu` pada `sandwich_telur_gandum` + pembersihan 283 sel spasi di `foods.csv`, format satuan Metrik/Imperial + validasi `HH:MM`, serta E2E interaktif (60/60 lulus). Lihat [INDEPENDENT_FINAL_AUDIT.md](INDEPENDENT_FINAL_AUDIT.md).

---

## 6. Known Limitations dalam Pengujian

- Pengujian perangkat lunak tidak memvalidasi kebenaran medis/klinis; diperlukan audit dokter dan ahli gizi sebelum rilis publik.
- Pengujian visual Chrome (desktop & mobile) dan build Docker lokal tertahan oleh blocker lingkungan host (remote debugging dialog Chrome & Docker Desktop tidak aktif) dan didokumentasikan secara transparan di [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).
