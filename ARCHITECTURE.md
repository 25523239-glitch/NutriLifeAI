# ARCHITECTURE - NUTRILIFE AI v2.0

## 1. Gambaran Arsitektur Sistem

NutriLife AI menerapkan arsitektur modular berlapis (Layered Modular Monolith) di atas Python + Streamlit + SQLite (dengan referensi migrasi PostgreSQL) untuk menjaga satu sumber kebenaran data (*single source of truth*), mencegah duplikasi logika bisnis antarhalaman, serta memastikan isolasi ketat per akun pengguna.

```mermaid
flowchart TD
    UI["Presentation Layer (app.py + 21 Halaman views/ + design_system.py + ui.py)"]
    AUTH["Security & Auth Service (auth.py, sessions, TOTP 2FA, RBAC, logging_util.py)"]
    HEALTH["Health Calculation Engine (health.py: IMT, BMR, TDEE, EER, Safety Mode, Weight Smoothing)"]
    FOODS["Nutrition Data Engine (foods.py: 239 Foods CSV + Custom/Admin DB + Fuzzy Search)"]
    SAFETY["Nutrition Safety Engine (rules.py: Alergi, Kontaminasi Silang, Klinis, Kumulatif)"]
    REC["Hybrid Recommendation Engine (recommender.py: Safety-First + Scoring + Feedback)"]
    PLAN["MILP Meal Optimizer (planner.py: scipy.optimize.milp HiGHS + Feasibility Report)"]
    ADV["Advanced Services (classifier.py, barcode_ocr.py, assistant.py, recipes.py, grocery.py, fitness.py, reminders.py, wearables.py, reports.py)"]
    DAL["Data Access & Migrations Layer (db.py + migrations.py)"]
    DB[("SQLite WAL / PostgreSQL")]

    UI --> AUTH
    UI --> HEALTH
    UI --> FOODS
    UI --> SAFETY
    UI --> REC
    UI --> PLAN
    UI --> ADV
    REC --> SAFETY
    PLAN --> SAFETY
    PLAN --> FOODS
    ADV --> SAFETY
    ADV --> FOODS
    ADV --> HEALTH
    AUTH --> DAL
    HEALTH --> DAL
    FOODS --> DAL
    PLAN --> DAL
    ADV --> DAL
    DAL --> DB
```

---

## 2. Alur Data Utama (Data Flow & User Journey)

```mermaid
flowchart LR
    A["Registrasi & Persetujuan"] --> B["Onboarding Profil Kesehatan"]
    B --> C["Health Calculation Engine"]
    C --> D["Daily Nutrition Targets & Target History"]
    D --> E["Smart Dashboard"]
    D --> F["Nutrition Safety Engine"]
    F --> G["Hybrid Recommender"]
    F --> H["MILP Smart Planner"]
    H --> I["Smart Grocery List"]
    H -- "Idempotent Log" --> J["Food Diary & Tracker"]
    K["AI Food Scanner / Barcode / Search"] -- "Konfirmasi Wajib" --> F
    K --> J
    J -- "Smoothing BB 7 hari" --> C
    J --> E
    J --> L["Laporan Kesehatan PDF/CSV/Excel"]
```

---

## 3. Alur Pipeline AI Food Scanner

```mermaid
flowchart LR
    IMG["Kamera / Upload JPG, PNG, WEBP"] --> VAL["Validasi Ukuran, Magic Bytes, EXIF & Bomb Guard"]
    VAL --> QUAL["Deteksi Kualitas & Heuristik Non-Makanan"]
    QUAL --> CHK{"Model CNN & TF Aktif?"}
    CHK -- "Ya" --> CNN["MobileNetV2 / EfficientNetB0 + Temperature Scaling"]
    CNN --> TOP3["Top-3 + Status Confidence / Low / Unknown"]
    CHK -- "Belum Terlatih" --> MAN["Fallback Manual + Piring Multi-Komponen"]
    TOP3 --> CONF["Konfirmasi & Koreksi Porsi Wajib Pengguna"]
    MAN --> CONF
    CONF --> SAFE["Nutrition Safety Engine + Food Database"]
    SAFE --> LOG["Food Diary -> Dashboard"]
```

---

## 4. Alur Hybrid Recommendation System

```mermaid
flowchart TD
    IN["Profil + Target + Sisa Harian + Anggaran + Bahan Tersedia + Feedback"] --> S1["Stage 1: Hard Safety Gate (Alergi, Kontaminasi Silang Ketat, Vegan/Halal, Pantangan, Hidden, rules.evaluate)"]
    S1 -- "Ditolak" --> DROP["Diblokir Total (Feedback Tidak Dapat Menimpa)"]
    S1 -- "Lolos Aman" --> S2["Stage 2: Hybrid Scoring (Skor Keamanan + Kecocokan Sisa Kalori/Protein + Tujuan + Konteks Olahraga + Anggaran + Bahan + Like/Favorit - Penalti Repetisi)"]
    S2 --> OUT["Top-N Rekomendasi + Alasan Transparan"]
```

---

## 5. Keputusan Teknis & Trade-off

1. **Tetap Menggunakan Streamlit:** Mempertahankan fondasi existing sesuai prinsip tidak melakukan migrasi teknologi tanpa kebutuhan mendesak, sambil membangun design system CSS teruji (Light/Dark mode WCAG AA) di `nutrilife/design_system.py`.
2. **MILP (SciPy HiGHS) untuk Meal Planner:** Menggantikan rotasi statis dengan optimasi integer campuran sehingga mencapai deviasi energi ~2% dari target harian dalam < 300 ms (7 hari) dan < 1 detik (30 hari) sembari menempatkan batas natrium/gula/lemak jenuh sebagai constraint prioritas tertinggi.
3. **Hashing `scrypt` + Kompatibilitas Mundur PBKDF2:** Memberikan ketahanan memory-hard secara bawaan tanpa ketergantungan C-compiler Windows, disertai opsi `argon2-cffi` dan auto-rehash transparan untuk akun lama.
4. **Satu Sumber Kebenaran (`ui.targets()`):** Seluruh halaman memanggil helper yang sama untuk menghitung target berbasis berat badan terhaluskan (median 7 catatan terakhir) dan menyimpannya ke `target_history`.
