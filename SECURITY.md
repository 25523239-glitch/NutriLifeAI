# SECURITY POLICY & HARDENING - NUTRILIFE AI

## 1. Kontrol Keamanan yang Diimplementasikan

1. **Autentikasi & Kredensial (`nutrilife/auth.py`, `nutrilife/db.py`):**
   - Hashing kata sandi memory-hard (`scrypt` bawaan, dukungan opsional `Argon2id` via `argon2-cffi`, serta kompatibilitas mundur `PBKDF2-HMAC-SHA256` dengan auto-rehash transparan saat login).
   - Validasi kekuatan kata sandi (minimal 8 karakter, kombinasi huruf & angka, pemblokiran kata sandi umum).
   - Verifikasi constant-time (`hmac.compare_digest`) dan dummy hashing untuk mencegah *timing attack* / *account enumeration*.
   - Perlindungan brute-force dengan penguncian bertingkat (*exponential backoff lockout*: 5, 10, 20, hingga 60 menit setelah 5 gagal berturut-turut).
   - Autentikasi Dua Faktor (2FA) TOTP standar RFC 6238 dan 6 kode pemulihan ter-hash (satu kali pakai).
   - Reset kata sandi WAJIB membuktikan kepemilikan akun via kode pemulihan; token reset bertenggat 30 menit dan satu kali pakai.
   - Re-autentikasi kata sandi diwajibkan untuk tindakan sensitif (ganti kata sandi, menonaktifkan 2FA, regenerasi recovery code, penghapusan akun).
2. **Otorisasi & Isolasi Data:**
   - Seluruh query pembacaan, pembaruan, dan penghapusan menggunakan klausa `WHERE user_id = ?` (perlindungan IDOR).
   - Admin Dashboard dilindungi Role-Based Access Control (RBAC `role == 'admin'`) dengan prinsip *least privilege* (admin tidak diberi akses membaca catatan medis/makan pribadi pengguna).
   - Tidak ada akun admin dengan password default lemah; pembuatan admin dilakukan melalui `scripts/create_admin.py` secara interaktif.
3. **Perlindungan Injeksi, XSS, XXE & File Upload:**
   - Seluruh query SQL menggunakan *parameterized queries* (`?`).
   - Seluruh teks pengguna yang dirender pada HTML kustom di-escape menggunakan `html.escape`.
   - XSRF protection Streamlit aktif (`enableXsrfProtection = true`).
   - Impor XML Apple Health menggunakan `defusedxml` untuk memblokir serangan XXE & XML bomb.
   - Upload gambar memvalidasi ukuran file, magic bytes (JPEG/PNG/WEBP), integritas decode Pillow, dan batas piksel (`Image.MAX_IMAGE_PIXELS = 25_000_000`) untuk mencegah decompression bomb.
4. **Keamanan AI Assistant:**
   - Deteksi *prompt injection* dan pemblokiran permintaan diagnosis/resep obat.
   - Rate limiting per pengguna (20 permintaan/menit).
   - API key eksternal HANYA dibaca dari environment variable (`NUTRILIFE_AI_API_KEY`), tidak pernah disimpan di source code.
   - Setiap aksi pengubahan data membutuhkan konfirmasi eksplisit pengguna.
5. **Privasi Log & Secret Management:**
   - `nutrilife/logging_util.py` melakukan redaksi otomatis untuk kata sandi, token, API key, serta indikator kesehatan sensitif (tekanan darah, gula darah, kolesterol, berat badan, alergi, kondisi).

---

## 2. Prosedur Penanganan Insiden Keamanan (Incident Response)

1. **Identifikasi & Penahanan:** Tinjau `audit_logs` dan `error_logs`; cabut sesi aktif akun terdampak (`revoke_session`) atau nonaktifkan akun sementara melalui Admin Dashboard.
2. **Investigasi & Pemulihan:** Buat backup forensik database (`scripts/backup_db.py`), rotasi API key / secret pada environment deployment, dan pulihkan database bila terjadi korupsi data (`scripts/restore_db.py`).
3. **Pemberitahuan:** Apabila terjadi insiden pelanggaran data pribadi sensitif pada deployment produksi, lakukan pemberitahuan kepada pengguna terdampak dan otoritas berwenang sesuai ketentuan hukum yang berlaku (termasuk tenggat UU PDP Indonesia).
4. **Pelaporan Kerentanan:** Laporkan temuan keamanan secara privat kepada pengelola repositori, bukan melalui isu publik.
