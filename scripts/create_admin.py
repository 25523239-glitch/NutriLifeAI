"""Skrip CLI aman untuk membuat atau mempromosikan akun admin tanpa password default lemah."""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nutrilife import auth, db


def main() -> None:
    ap = argparse.ArgumentParser(description="Buat akun admin NutriLife AI secara aman.")
    ap.add_argument("--username", required=True)
    ap.add_argument("--name", default="Administrator")
    ap.add_argument("--email", default="")
    args = ap.parse_args()

    db.init_db()
    pw = getpass.getpass("Kata sandi admin (min 8 karakter, huruf+angka): ")
    pw2 = getpass.getpass("Ulangi kata sandi admin: ")
    err = auth.validate_registration(args.username.strip().lower(), pw, pw2, email=args.email or None)
    if err:
        raise SystemExit(f"Validasi gagal: {err}")
    uid, codes = db.create_user(args.username, args.name, pw, email=args.email or None, role="admin", return_recovery=True)
    print(f"Akun admin #{uid} (@{args.username}) berhasil dibuat.")
    print("Simpan kode pemulihan berikut di secret manager (ditampilkan sekali):")
    for c in codes:
        print(" ", c)


if __name__ == "__main__":
    main()
