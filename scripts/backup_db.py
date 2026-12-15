"""Skrip backup database SQLite NutriLife AI secara aman & terverifikasi integritasnya."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nutrilife import db, migrations


def main() -> None:
    ap = argparse.ArgumentParser(description="Buat backup terverifikasi database SQLite NutriLife AI.")
    ap.add_argument("--src", default=str(db.DB_PATH), help="Path database sumber")
    ap.add_argument("--dst", default="", help="Path file backup tujuan (opsional)")
    ap.add_argument("--label", default="cli", help="Label nama file backup")
    args = ap.parse_args()

    src = Path(args.src)
    if args.dst:
        out = migrations.backup_database(src, Path(args.dst))
    else:
        db.DB_PATH = src
        out = db.create_backup(args.label)
    print(f"Backup sukses & terverifikasi integritasnya: {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
