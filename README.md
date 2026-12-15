# NutriLife AI v2.0

Aplikasi web asisten nutrisi, kesehatan, kebugaran, dan gaya hidup personal berbasis **Python + Streamlit + SQLite (dengan skema produksi PostgreSQL)**, optimasi menu **MILP (SciPy HiGHS)**, **Nutrition Safety Engine**, **Hybrid Recommendation System**, dan pipeline klasifikasi makanan **MobileNetV2 / EfficientNetB0**.

> **Disclaimer Medis:** NutriLife AI adalah alat edukasi nutrisi dan manajemen gaya hidup sehat, **bukan pengganti dokter atau ahli gizi**. Aplikasi tidak mendiagnosis penyakit, tidak meresepkan obat, dan tidak menjamin keamanan alergi hanya dari foto. Lihat [MEDICAL_DISCLAIMER.md](MEDICAL_DISCLAIMER.md).

---

## Fitur Utama (21 Halaman Terintegrasi)

| Kategori | Fitur | Halaman |
|---|---|---|
| **Utama** | Smart Dashboard (progress ring SVG, tren BB, jadwal, rekomendasi sisa target) | `views/dashboard.py` |
| | Personal Health Profile (onboarding, validasi konflik, proteksi <18 th & kondisi khusus, riwayat) | `views/profile.py` |
| **Makanan & Nutrisi** | AI Food Scanner (validasi keamanan file/EXIF, Top-3 CNN bila terlatih, fallback manual & multi-komponen) | `views/scanner.py` |
| | Barcode & Label Nilai Gizi Scanner (katalog lokal + Open Food Facts + parser normalisasi kJ/g/mg) | `views/barcode_scanner.py` |
| | Food Search & Comparator (fuzzy/typo, sinonim ID, 239 makanan, filter, favorit, custom food) | `views/search.py` |
| | Food Risk & Suitability Checker (evaluasi tunggal/gabungan/kumulatif harian, 4 status jujur) | `views/checker.py` |
| | Hybrid Personalized Recommender (safety-first, pra/pasca olahraga, anggaran, bahan, feedback) | `views/recommend.py` |
| | Personalized Recipe Generator (gizi 100% dihitung dari DB bahan & lolos safety engine) | `views/recipes.py` |
| **Perencanaan & Belanja** | Smart Weekly & Monthly Planner (optimasi MILP deviasi energi <=10%, lock, swap, idempotent log) | `views/planner.py` |
| | Budget Meal Planner (Rupiah harian/mingguan/bulanan, harga lokal kustom, meal prep) | `views/budget_planner.py` |
| | Smart Grocery List (agregasi otomatis, konversi g->kg/ml->L, checklist, ekspor CSV/teks) | `views/grocery.py` |
| **Kesehatan & Kebugaran** | Health Analysis (IMT Kemenkes, tensi, gula darah + konteks, lipid HDL/LDL/TG, arahan darurat) | `views/health_analysis.py` |
| | Gym & Fitness Nutrition (skrining medis, anti-double-counting TDEE, log set/rep/beban) | `views/gym.py` |
| | Daily Lifestyle Tracker & Progress (tanpa koersi 0 pada hari kosong, grafik 1/7/30/90/365/kustom) | `views/tracker.py` |
| | Wearable & Platform Import Hub (Apple Health XML XXE-safe, CSV/JSON, consent, deduplikasi, revoke) | `views/wearables.py` |
| **Asisten & Laporan** | AI Nutrition Assistant (RAG lokal terverifikasi + provider LLM opsional, anti-injection, konfirmasi aksi) | `views/assistant.py` |
| | Health Report & Export (PDF siap konsultasi, CSV, JSON, Excel `.xls`) | `views/reports.py` |
| | Smart Reminder & Notification Center (zona waktu IANA, quiet hours, snooze, opt-in/out) | `views/reminders.py` |
| **Akun & Admin** | Pengaturan Akun & Keamanan (`scrypt`/PBKDF2 compat, TOTP 2FA, recovery codes, sesi, hapus akun) | `views/account.py` |
| | Tentang, Model AI & Privasi (metrik model aktual, kebijakan privasi, ekspor data JSON) | `views/about.py` |
| | Admin Dashboard RBAC (least privilege, manajemen katalog, moderasi, backup, audit & error logs) | `views/admin.py` |

---

## Menjalankan Secara Lokal

```bash
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

Membuat akun admin (tanpa password default lemah):
```bash
python scripts/create_admin.py --username admin --name "Admin NutriLife"
```

Menjalankan seluruh automated tests:
```bash
pytest -v
```

---

## Status Model AI Pengenalan Makanan

Repositori menyediakan pipeline lengkap di `train/` (`prepare_dataset.py` dengan SHA-256 + perceptual dHash near-duplicate removal, `train_model.py` MobileNetV2/EfficientNetB0, `evaluate_model.py` dengan Top-3, Macro/Weighted F1, latency, dan OOD evaluation). Namun, artefak bobot terlatih (`models/food_mobilenetv2.keras`) belum disertakan karena menunggu dataset gambar makanan Indonesia berlisensi sah dan lingkungan Python 3.10-3.12 (TensorFlow belum mendukung Python 3.14). Tanpa model terlatih, **AI Food Scanner** otomatis berjalan jujur dalam mode fallback manual dan piring multi-komponen. Lihat [TRAINING_GUIDE.md](TRAINING_GUIDE.md) dan [MODEL_CARD.md](MODEL_CARD.md).

---

## Database Makanan Tervalidasi

`nutrilife/data/foods.csv` berisi **239 entri makanan Indonesia & pangan sehari-hari** lintas **14 kategori** (mencakup 15 kelas target AI scanner) yang mengacu pada rentang **TKPI Kemenkes RI** dan **USDA FoodData Central**, lulus validasi Atwater dan integritas alergen. Lihat [DATA_SOURCES.md](DATA_SOURCES.md) dan [NUTRITION_REFERENCES.md](NUTRITION_REFERENCES.md).

---

## Deployment & Dokumentasi Lengkap

- Docker: `docker compose up --build -d` (data persisten di volume `nutrilife_data:/data`).
- Dokumentasi lengkap: [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md), [SECURITY.md](SECURITY.md), [PRIVACY_POLICY.md](PRIVACY_POLICY.md), [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md), [USER_GUIDE.md](USER_GUIDE.md), [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md), [TEST_REPORT.md](TEST_REPORT.md), [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md), [FINAL_COMPLETION_REPORT.md](FINAL_COMPLETION_REPORT.md).
