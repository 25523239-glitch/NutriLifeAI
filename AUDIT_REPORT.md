# AUDIT REPORT - NUTRILIFE AI

**Tanggal Audit:** 2026-12-15  
**Baseline Commit:** `13f619a` (`main`, ditandai sebagai tag `baseline-v1`)  
**Lingkungan Audit:** Windows 11, Python 3.14.0, Streamlit 1.68.0, Pandas 3.0.6, NumPy 2.5.3, SciPy 1.18.1, Scikit-learn 1.9.1, Matplotlib 3.11.2, Pillow 12.3.0, fpdf2 2.8.8, Pytest 9.2.0.

---

## 1. Ringkasan Eksekutif

Aplikasi baseline NutriLife AI memiliki fondasi modular yang rapi (`app.py`, 11 halaman di `views/`, 11 modul inti di `nutrilife/`, 3 skrip training di `train/`, dan 27 automated tests). Aplikasi berhasil berjalan pada port lokal (`/_stcore/health` merespons `ok` dalam 2,54 detik) dan seluruh 27 baseline tests lulus saat dijalankan via `python -m pytest`.

Namun, audit menyeluruh menemukan sejumlah bug logika kritis, celah keamanan, keterbatasan data nutrisi, tidak adanya optimasi meal planner, ketiadaan model AI terlatih, tidak terintegrasinya berat badan tracker ke target gizi, koersi data kosong menjadi nol pada grafik, serta belum tersedianya sebagian besar fitur lanjutan dan tata kelola produksi.

---

## 2. Hasil Baseline Run & Testing

| Pemeriksaan | Perintah | Hasil | Catatan |
|---|---|---|---|
| Pytest langsung | `pytest -v` | **FAIL (2 collection errors)** | `ModuleNotFoundError: No module named 'nutrilife'` karena belum ada konfigurasi `pythonpath` |
| Pytest modul | `python -m pytest -v` | **PASS (27/27 dalam 14,96s)** | Semua 27 test baseline lulus |
| Startup Aplikasi | `streamlit run app.py` + health check | **PASS (2,54s)** | `/_stcore/health` mengembalikan `ok` |
| Model AI | Cek direktori `models/` | **BELUM TERLATIH** | Hanya berisi `.gitkeep`; TensorFlow tidak mendukung Python 3.14 |

---

## 3. Daftar Temuan Audit Detail

### A. Temuan Kritis & Tinggi (Critical / High)

| ID | Kategori | File & Baris | Risiko | Masalah & Cara Reproduksi | Solusi |
|---|---|---|---|---|---|
| AUD-01 | Health Logic | `nutrilife/health.py:62-67` | **CRITICAL** | Bug tujuan ganda `turun_bb` + `otot`: `adjust -= 500` lalu `adjust += -250`, menghasilkan defisit ekstrem **-750 kkal/hari**. Reproduksi: panggil `daily_targets({"goals": ["turun_bb", "otot"], ...})`. | Pisahkan logika rekomposisi tubuh menjadi defisit aman (-250 hingga -300 kkal) dan tambahkan validator konflik tujuan. |
| AUD-02 | Clinical Safety | `nutrilife/health.py:51-76`, `views/profile.py:19` | **CRITICAL** | Rumus Mifflin-St Jeor dewasa dan defisit -500 kkal diterapkan langsung pada usia 10-17 tahun. Tidak ada mode perlindungan untuk remaja, kehamilan, menyusui, berat kurang + target turun BB, atau kondisi medis kompleks. | Implementasikan guard mode aman: nonaktifkan target defisit agresif untuk <18 tahun, hamil/menyusui, atau IMT <18,5 dengan tujuan turun BB; arahkan ke tenaga kesehatan. |
| AUD-03 | Nutrition Math | `nutrilife/health.py:88-89` | **HIGH** | `carbs_kcal = max(calories - protein*4 - fat_kcal, 0.35*calories)` membuat total energi makronutrien (`P*4 + C*4 + F*9`) melampaui target kalori >10-20% pada pengguna bertubuh besar dengan tujuan `otot`. | Seimbangkan alokasi lemak (20-35% kalori) dan karbohidrat agar total energi makro konsisten dengan target kalori dalam toleransi pembulatan. |
| AUD-04 | Meal Planner | `nutrilife/planner.py:55-100` | **HIGH** | Planner memilih 1 makanan dengan porsi tetap (1,0/1,5) tanpa optimasi: total kalori harian sering meleset 30-50% dari target, `evaluate()` dipanggil hanya untuk hitung nutrisi tanpa memblokir kombinasi `tidak_sesuai` atau total harian berlebih natrium/gula/lemak jenuh. | Bangun optimizer meal plan berbasis MILP (`scipy.optimize.milp`) + constraint solver dengan prioritas keselamatan nutrisi, target ±10% kalori bila feasible, variasi menu, dan pelaporan infeasibility eksplisit. |
| AUD-05 | Data Integrity | `views/planner.py:45-51` | **HIGH** | Tombol "Catat" pada item planner tidak memiliki proteksi idempotency: mengklik ulang mencatat makanan yang sama berkali-kali ke `food_logs`. | Tambah kolom `plan_item_id` (unique partial index / cek idempotency) dan `logged_at` agar pencatatan planner tidak pernah terduplikasi. |
| AUD-06 | Security / Auth | `nutrilife/auth.py`, `nutrilife/db.py:125-143`, `views/about.py:50` | **HIGH** | Tidak ada fitur lupa/reset kata sandi, ganti kata sandi, manajemen/kedaluwarsa sesi, 2FA, validasi kompleksitas password, audit log, maupun re-autentikasi kata sandi saat menghapus akun. Lockout reset `failed_count` ke 0 setelah kunci aktif. | Tingkatkan ke hashing memory-hard (`scrypt` + kompatibilitas mundur PBKDF2 + upgrade otomatis), tambah TOTP 2FA, reset token aman, sesi dengan expiry, exponential lockout, audit log, dan re-autentikasi untuk hapus akun. |
| AUD-07 | AI Scanner | `nutrilife/classifier.py`, `views/scanner.py` | **HIGH** | Belum ada model terlatih di `models/`. Python 3.14 tidak didukung TensorFlow. `views/scanner.py` belum memvalidasi magic bytes, ukuran file eksplisit, proteksi decompression bomb, deteksi gambar non-makanan/confidence rendah, serta pencatatan multi-komponen piring. | Perkuat validasi file/gambar, deteksi orientasi & kualitas gambar, dukung antarmuka multi-makanan manual, tingkatkan pipeline training (`train/`), dan dokumentasikan blocker TensorFlow/Python 3.14 serta dataset berlisensi secara transparan. |
| AUD-08 | System Integration | `nutrilife/db.py:240`, `nutrilife/health.py`, `views/tracker.py` | **HIGH** | `db.latest_weight()` adalah dead code yang tidak pernah dipanggil; perubahan berat badan di tracker tidak memengaruhi target gizi. Perubahan profil mengubah evaluasi data historis secara retroaktif karena tidak ada `target_history`. | Integrasikan berat badan terhaluskan (rolling median) dari tracker ke perhitungan target dan simpan `target_history` berdasarkan tanggal efektif. |

### B. Temuan Menengah (Medium)

| ID | Kategori | File & Baris | Risiko | Masalah & Cara Reproduksi | Solusi |
|---|---|---|---|---|---|
| AUD-09 | Data Accuracy | `views/tracker.py:133,165,168,172` | **MEDIUM** | Grafik menggunakan `.reindex(index, fill_value=0)` dan `.fillna(0)` sehingga hari tanpa catatan diubah menjadi nilai 0 (seolah-olah minum 0 ml / tidur 0 jam). | Pertahankan `NaN` untuk hari tanpa data agar grafik dan rata-rata membedakan data kosong dari nilai nol. |
| AUD-10 | Energy Accounting | `views/gym.py:20-22` | **MEDIUM** | Menambahkan +100/+200 kkal langsung di atas TDEE (yang sudah memasukkan faktor aktivitas) berisiko double counting pengeluaran energi. | Hitung TDEE baseline vs pengeluaran aktivitas tercatat secara transparan dan beri label estimasi pada pembakaran kalori. |
| AUD-11 | Food Database | `nutrilife/data/foods.csv`, `README.md:79` | **MEDIUM** | README menulis 45 makanan, aktual hanya 43 entri. Skema miskin metadata (tanpa sumber data, tanggal verifikasi, halal/vegan, per 100g, mikronutrien, harga referensi, bahan penyusun, pembedaan nol vs tidak diketahui). | Perluas ke 120+ makanan Indonesia terverifikasi berbasis rentang TKPI Kemenkes RI & USDA, perbaiki README, bedakan `null` vs `0`, dan bangun Nutrition Data Engine lengkap dengan custom food & import/export. |
| AUD-12 | Safety Engine | `nutrilife/rules.py` | **MEDIUM** | Belum ada status `tidak_dapat_dipastikan` untuk data bahan/alergen tidak lengkap, belum memeriksa total konsumsi harian berjalan, intoleransi, halal/vegan/pantangan, serta belum menyertakan referensi aturan & rekomendasi porsi. | Upgrade menjadi centralized Nutrition Safety Engine dengan 4 verdict jujur, evaluasi kumulatif harian, ketidakpastian data, dan referensi aturan eksplisit. |
| AUD-13 | Recommendation | `nutrilife/recommender.py` | **MEDIUM** | Belum memperhitungkan sisa kebutuhan harian, feedback pengguna, favorit, anggaran, ketersediaan bahan, variasi riwayat konsumsi, serta tidak menyediakan penjelasan terstruktur. | Bangun hybrid recommender (hard safety gate -> content + nutritional fit + budget + ingredients + preference learning + variety + penjelasan). |
| AUD-14 | Search & Discovery | `nutrilife/foods.py`, `views/search.py` | **MEDIUM** | Pencarian hanya substring sederhana tanpa fuzzy/typo tolerance, sinonim, filter multi-kriteria, sorting, pagination, riwayat pencarian, favorit, maupun pembandingan makanan. | Implementasikan fuzzy search, sinonim bahasa Indonesia, filter lengkap, sorting, pagination, favorit, riwayat, dan komparator makanan. |
| AUD-15 | Database Architecture | `nutrilife/db.py` | **MEDIUM** | Tidak ada sistem migrasi berversi, rollback, backup/restore, maupun tabel untuk pengukuran kesehatan historis, resep, daftar belanja, pengingat, wearable, AI chat, RBAC admin, consent, dan audit logs. | Tambah `nutrilife/migrations.py` berversi dengan backup/restore dan perluas skema secara additive tanpa menghapus data lama. |
| AUD-16 | Testing Setup | `tests/`, root repo | **MEDIUM** | `pytest` gagal tanpa `python -m pytest`. Cakupan test terbatas pada 27 test dasar (tidak mencakup edge cases klinis, keamanan, idempotency, migrasi, atau UI mobile/browser). | Tambah `pyproject.toml` (`pythonpath = ["."]`) dan perluas test suite ke >100 pengujian (unit, integrasi, keamanan, properti, AppTest, browser). |

### C. Temuan Rendah & Kelengkapan Fitur (Low / Feature Gaps)

| ID | Kategori | File & Baris | Risiko | Masalah | Solusi |
|---|---|---|---|---|---|
| AUD-17 | Code Hygiene | `views/health_analysis.py:4`, `views/scanner.py:7-8`, `nutrilife/foods.py:76`, `nutrilife/ui.py:142` | **LOW** | Import tidak terpakai dan beberapa fungsi helper dead code. | Bersihkan import/dead code dan tambahkan konfigurasi Ruff di CI. |
| AUD-18 | Timezone | `nutrilife/timeutil.py:7-8` | **LOW** | Menggunakan offset jam statis (`NUTRILIFE_TZ_OFFSET`), bukan IANA timezone per pengguna (`Asia/Jakarta`, `Asia/Makassar`, `Asia/Jayapura`, dll.). | Gunakan `zoneinfo.ZoneInfo` dengan default `Asia/Jakarta` dan dukungan preferensi zona waktu per pengguna. |
| AUD-19 | Advanced Modules | Seluruh project | **MEDIUM** | Fitur lanjutan belum ada: AI Nutrition Assistant, Barcode/OCR Label Scanner, Recipe Generator, Smart Grocery List, Budget Meal Planner, Smart Reminder, Wearable Integration Hub, Health Report PDF/CSV/JSON/Excel, Admin Dashboard RBAC, Dark/Light Theme, Onboarding, dan Dokumentasi Produksi lengkap. | Implementasikan seluruh modul secara nyata, terintegrasi ke satu sumber data, tanpa placeholder palsu. |

---

## 4. Lingkungan & Blocker Eksternal yang Teridentifikasi Sejak Awal

1. **TensorFlow & Dataset Gambar Berlisensi:** Host berjalan pada Python 3.14.0 (TensorFlow saat ini mendukung Python 3.10-3.12), dan workspace belum memuat dataset gambar makanan berlisensi. Pipeline training & evaluasi di `train/` akan diperkuat penuh dan diverifikasi, namun model tidak akan dilatih dengan data palsu/sintetis untuk mengklaim akurasi makanan nyata. Status model dilaporkan transparan sebagai belum terlatih sampai dataset legal & lingkungan Python 3.11/GPU tersedia.
2. **Integrasi Wearable Native (Apple Health / Health Connect / Fitbit / Garmin OAuth):** Akses API live membutuhkan kredensial OAuth / aplikasi native mobile. Aplikasi menyediakan arsitektur integrasi nyata dengan import file resmi (Apple Health XML, Health Connect/Fitbit/Garmin JSON/CSV), consent, deduplikasi, dan revoke access tanpa integrasi palsu.
3. **Validasi Klinis & Legal:** Pengujian perangkat lunak tidak menggantikan tinjauan dokter, ahli gizi, maupun konsultan hukum UU PDP sebelum rilis publik.
