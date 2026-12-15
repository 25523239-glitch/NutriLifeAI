# DEPLOYMENT GUIDE - NUTRILIFE AI

## 1. Pilihan Lingkungan Deployment

### Opsi A - Docker dengan Penyimpanan Persisten (Direkomendasikan untuk Produksi)

Cocok untuk VPS, Railway, Render, Fly.io, atau cloud container yang mendukung *persistent volume*:

```bash
cp .env.example .env
# Edit .env: set NUTRILIFE_ENV=production dan variabel opsional (AI API key bila digunakan)
docker compose up --build -d
```

- Health check otomatis memeriksa `http://localhost:8501/_stcore/health`.
- Startup script (`scripts/start.sh`) otomatis menjalankan `python scripts/migrate_db.py upgrade` sebelum memulai server.
- Database tersimpan pada volume persisten `/data/nutrilife.db` dan backup pada `/data/backups/`.
- Untuk mengaktifkan TensorFlow ML pada image Docker (setelah model terlatih tersedia di `models/`):
  ```bash
  WITH_ML=1 docker compose up --build -d
  ```

### Opsi B - Streamlit Community Cloud (Hanya untuk Demo)

1. Hubungkan repositori GitHub di https://share.streamlit.io dengan entry point `app.py` dan Python `3.11`.
2. **Peringatan Penting:** Penyimpanan filesystem Streamlit Community Cloud **bersifat sementara (ephemeral)** dan dapat tereset saat redeploy/restart. Jangan gunakan untuk menyimpan data pengguna produksi jangka panjang tanpa database eksternal persisten (PostgreSQL).

### Opsi C - Skala Produksi Multi-Instance (PostgreSQL)

Untuk trafik konkurensi tinggi, siapkan PostgreSQL terkelola dan terapkan skema referensi pada [docs/postgres_schema.sql](docs/postgres_schema.sql). Pasang reverse proxy HTTPS (Nginx/Caddy/Cloudflare) untuk enkripsi in-transit TLS 1.2+.

## 2. Operasional Backup & Restore

```bash
# Backup terjadwal (mis. cron harian)
python scripts/backup_db.py --label daily

# Restore dari backup terverifikasi
python scripts/restore_db.py data_store/backups/nutrilife_daily_YYYYMMDD_HHMMSS.db
```

## 3. Environment Separation

Gunakan variabel `NUTRILIFE_ENV` (`development`, `testing`, `staging`, `production`) dan pisahkan file database serta secret manager antar lingkungan. Jangan pernah mengekspos secret pada CI logs maupun source code.
