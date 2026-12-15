# TEST REPORT - NUTRILIFE AI v2.0

**Tanggal Pengujian:** 2026-12-15  
**Environment:** Windows 11 (`Windows-11-10.0.26300-SP0`), Python `3.14.0`, Pytest `9.2.0`, Streamlit `1.68.0`, SciPy `1.18.1`, Pandas `3.0.6`, fpdf2 `2.8.8`.

---

## 1. Ringkasan Eksekusi Automated Tests (Pytest + Streamlit AppTest)

| Kategori Status | Jumlah | Rincian |
|---|---:|---|
| **Passed** | **61** | `tests/test_app.py` (24 passed: seluruh 21 halaman + Login + Dark Mode + Admin RBAC + Planner->Tracker), `tests/test_core.py` (14 passed), `tests/test_comprehensive.py` (18 passed), `tests/test_coverage_boost.py` (5 passed) |
| **Failed** | **0** | Seluruh bug yang ditemukan selama pengujian telah diperbaiki beserta regression tests |
| **Skipped** | **0** | Tidak ada test yang di-skip atau dihapus |
| **Blocked (Eksternal)** | **3** | (1) Live training/evaluasi TensorFlow CNN (Python 3.14 tidak didukung TF & tidak ada dataset berlisensi), (2) Live Chrome screenshot QA (`chrome_devtools` MCP timeout pada dialog *"Allow remote debugging?"*), (3) Live Docker build lokal (Docker Desktop engine tidak aktif di host) |

---

## 2. Pengukuran Code Coverage Aktual (`nutrilife/` Business Logic)

Diukur menggunakan instrumen eksekusi nyata (`trace` + `ast` pada `nutrilife/`) terhadap 37 unit/integration/security/property tests:

| Modul | Executable Stmts | Executed | Coverage |
|---|---:|---:|---:|
| `config.py` | 48 | 48 | **100.0%** |
| `exceptions.py` | 0 | 0 | **100.0%** |
| `fitness.py` | 68 | 68 | **100.0%** |
| `grocery.py` | 72 | 71 | **98.6%** |
| `logging_util.py` | 31 | 30 | **96.8%** |
| `health.py` | 311 | 299 | **96.1%** |
| `migrations.py` | 96 | 92 | **95.8%** |
| `reports.py` | 150 | 143 | **95.3%** |
| `planner.py` | 323 | 305 | **94.4%** |
| `rules.py` | 205 | 193 | **94.1%** |
| `recommender.py` | 172 | 159 | **92.4%** |
| `reminders.py` | 52 | 47 | **90.4%** |
| `foods.py` | 257 | 232 | **90.3%** |
| `auth.py` | 126 | 113 | **89.7%** |
| `db.py` | 614 | 543 | **88.4%** |
| `wearables.py` | 111 | 97 | **87.4%** |
| `recipes.py` | 77 | 66 | **85.7%** |
| `timeutil.py` | 20 | 17 | **85.0%** |
| `assistant.py` | 147 | 119 | **81.0%** |
| `barcode_ocr.py` | 131 | 78 | **59.5%** (cabang jaringan live OFF & pyzbar/tesseract opsional) |
| `classifier.py` | 144 | 78 | **54.2%** (cabang inferensi TF tidak aktif pada Python 3.14) |
| **TOTAL CORE (`nutrilife/`)** | **3.155** | **2.798** | **88.7%** |

Target coverage >= 85% untuk business logic utama **TERPENUHI (88,7%)**, dengan modul klinis/keselamatan kritis di atas 94% (`health.py` 96,1%, `rules.py` 94,1%, `planner.py` 94,4%, `migrations.py` 95,8%, `reports.py` 95,3%).

---

## 3. Verifikasi Startup & Benchmark Performa

Diukur melalui `scripts/benchmark.py` dan live health probe Streamlit (`/_stcore/health`):

| Operasi | Baseline (v1.0) | Setelah Upgrade (v2.0) | Catatan |
|---|---:|---:|---|
| Startup Streamlit (`/_stcore/health`) | 2,54 s | **2,53 s** | Tanpa regresi meski 21 halaman & 239 makanan |
| Load katalog makanan (cached, 239 entri) | - | **1,77 ms** | `lru_cache` katalog bawaan |
| Fuzzy search (`'nasgor'`) | - | **42,40 ms** | Termasuk sinonim & typo tolerance |
| Safety Engine evaluasi hidangan gabungan | - | **13,98 ms** | 4 status, alergi, kondisi & kumulatif |
| Hybrid Recommender (top 8) | - | **23,82 ms** | Safety gate -> hybrid scoring |
| MILP Smart Planner (7 hari) | - | **262,05 ms** | Deviasi energi rata-rata **2,0%** |
| MILP Smart Planner (30 hari) | - | **932,57 ms** | Deviasi energi rata-rata **2,1%** |
| Health Report + Ekspor PDF (7 hari + grafik) | - | **98,29 ms** | `fpdf2` + Matplotlib |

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

---

## 6. Known Limitations dalam Pengujian

- Pengujian perangkat lunak tidak memvalidasi kebenaran medis/klinis; diperlukan audit dokter dan ahli gizi sebelum rilis publik.
- Pengujian visual Chrome (desktop & mobile) dan build Docker lokal tertahan oleh blocker lingkungan host (remote debugging dialog Chrome & Docker Desktop tidak aktif) dan didokumentasikan secara transparan di [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).
