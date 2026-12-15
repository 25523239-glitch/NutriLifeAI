# DATABASE SCHEMA - NUTRILIFE AI v2.0

## 1. Arsitektur Penyimpanan & Migrasi

- **Default:** SQLite dengan `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, dan `PRAGMA busy_timeout = 15000` untuk keamanan konkurensi.
- **Migrasi Berversi:** Dikelola oleh `nutrilife/migrations.py` dan tercatat pada tabel `schema_migrations` (`v1`: baseline, `v2`: skema penuh NutriLife AI v2.0). Semua perubahan v1 -> v2 bersifat *additive* sehingga data pengguna lama tidak pernah dihapus.
- **Rollback & Backup/Restore:** Mendukung rollback aman ke v1 (`scripts/migrate_db.py rollback`), backup atomik memakai SQLite Online Backup API + `PRAGMA integrity_check` (`scripts/backup_db.py`), dan restore terverifikasi (`scripts/restore_db.py`).
- **Produksi Skala Besar (PostgreSQL):** Skema DDL referensi PostgreSQL dengan `TIMESTAMPTZ` dan `JSONB` tersedia di [docs/postgres_schema.sql](file:///c:/Users/User/OneDrive/Documents/NutriLifeAI/docs/postgres_schema.sql).
- **Zona Waktu:** Timestamp sistem (`created_at`, `logged_at`, `expires_at`) disimpan dalam ISO-8601 UTC; tanggal log harian (`log_date`, `plan_date`) menggunakan tanggal lokal sesuai preferensi zona waktu IANA pengguna (default `Asia/Jakarta`).

---

## 2. Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    users ||--o| profiles : has
    users ||--o| user_preferences : has
    users ||--o{ sessions : owns
    users ||--o{ password_resets : requests
    users ||--o{ profile_history : tracks
    users ||--o{ target_history : snapshots
    users ||--o{ health_measurements : records
    users ||--o{ food_items : creates
    users ||--o{ food_logs : logs
    users ||--o{ daily_metrics : records
    users ||--o{ activity_logs : logs
    users ||--o{ workout_logs : logs
    users ||--o{ planner_items : plans
    users ||--o{ recipes : saves
    recipes ||--o{ recipe_ingredients : contains
    users ||--o{ grocery_lists : owns
    grocery_lists ||--o{ grocery_items : contains
    users ||--o{ favorites : marks
    users ||--o{ food_feedback : rates
    users ||--o{ reminders : schedules
    reminders ||--o{ reminder_logs : triggers
    users ||--o{ wearable_connections : authorizes
    users ||--o{ wearable_imports : imports
    users ||--o{ ai_conversations : owns
    ai_conversations ||--o{ ai_messages : contains
    users ||--o{ consent_records : grants
    users ||--o{ audit_logs : generates
```

---

## 3. Daftar Tabel Utama & Constraint Kritis

| Tabel | Kunci & Indeks Utama | Fungsi & Jaminan Integritas |
|---|---|---|
| `schema_migrations` | `PK(version)` | Melacak versi migrasi skema aktif |
| `users` | `PK(id)`, `UNIQUE(username)`, `IDX(email)` | Identitas akun, hash kata sandi (`scrypt`/`argon2id`/`pbkdf2`), role RBAC (`user`/`admin`), 2FA TOTP, recovery hashes, lockout |
| `sessions` | `PK(id)`, `UNIQUE(token_hash)`, `FK(user_id)` | Manajemen sesi dengan kedaluwarsa & pencabutan |
| `password_resets` | `PK(id)`, `UNIQUE(token_hash)`, `FK(user_id)` | Token reset sandi bertenggat satu kali pakai |
| `profiles` & `profile_history` | `PK(user_id)` / `IDX(user_id, created_at)` | Profil kesehatan aktif & audit historis perubahan |
| `target_history` | `UNIQUE(user_id, effective_date)` | Snapshot target kalori/makro agar interpretasi data historis tetap konsisten |
| `health_measurements` | `IDX(user_id, log_date)` | Riwayat tekanan darah, gula darah (+konteks), lipid (HDL/LDL/TG), HR, lingkar pinggang |
| `food_items` | `PK(id)`, `IDX(owner_user_id)`, `IDX(barcode)` | Makanan kustom pengguna & penambahan katalog admin beserta status moderasi |
| `food_logs` | `IDX(user_id, log_date)`, **Partial Unique `IDX(user_id, plan_item_id)`** | Snapshot gizi saat dicatat; indeks parsial unik mencegah duplikasi log dari planner |
| `daily_metrics` | `PK(user_id, log_date)` | Air (ml), tidur (jam), berat (kg), langkah, mood, kebiasaan (NULL = tidak tersedia) |
| `activity_logs` & `workout_logs` | `IDX(user_id, log_date)` | Aktivitas kardio/MET & log beban (set, repetisi, beban, istirahat, RPE) |
| `planner_items` | `IDX(user_id, plan_date)` | Rencana makan/gaya hidup dengan dukungan `locked`, `logged_at`, `profile_hash`, estimasi biaya |
| `recipes` & `recipe_ingredients` | `FK(user_id)`, `FK(recipe_id)` | Resep tersimpan dengan komposisi berat bahan & gizi terhitung |
| `grocery_lists` & `grocery_items` | `FK(user_id)`, `FK(list_id)` | Daftar belanja terkonsolidasi & checklist |
| `favorites`, `search_history`, `food_feedback`, `user_food_prices` | `PK(user_id, food_id)` | Personalisasi pencarian, rekomendasi, dan harga lokal |
| `reminders` & `reminder_logs` | `UNIQUE(trigger_key)` | Jadwal pengingat & log pemicuan idempoten |
| `wearable_connections` & `wearable_imports` | `UNIQUE(user_id, provider, external_id)` | Otorisasi wearable, scope izin, dan deduplikasi data impor |
| `ai_conversations` & `ai_messages` | `FK(user_id)`, `FK(conversation_id)` | Riwayat diskusi AI Assistant & sitasi sumber |
| `consent_records`, `audit_logs`, `error_logs`, `model_metadata` | `IDX(created_at, user_id)` | Tata kelola privasi, keamanan, pemantauan sistem, dan checksum model |
