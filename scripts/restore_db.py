"""Skrip pemulihan (restore) database SQLite NutriLife AI dari file backup terverifikasi."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nutrilife import db, migrations


def main() -> None:
    ap = argparse.ArgumentParser(description="Pulihkan database SQLite NutriLife AI dari file backup.")
    ap.add_argument("backup_file", help="Path file backup .db")
    ap.add_argument("--target", default=str(db.DB_PATH), help="Path database tujuan")
    args = ap.parse_args()

    restored = migrations.restore_database(Path(args.backup_file), Path(args.target))
    print(f"Database berhasil dipulihkan ke: {restored}")


if __name__ == "__main__":
    main()
