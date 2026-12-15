"""CLI migrasi skema database NutriLife AI (upgrade / rollback / status)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nutrilife import db, migrations


def main() -> None:
    ap = argparse.ArgumentParser(description="Kelola migrasi database NutriLife AI.")
    ap.add_argument("action", choices=["status", "upgrade", "rollback"])
    ap.add_argument("--target-version", type=int, default=1, help="Target versi untuk rollback")
    args = ap.parse_args()

    if args.action == "status":
        print(f"DB Path: {db.DB_PATH} | Versi skema aktif: v{db.schema_version()} (terbaru: v{migrations.LATEST_VERSION})")
    elif args.action == "upgrade":
        applied = db.init_db()
        print("Migrasi diterapkan:" if applied else "Skema sudah versi terbaru.", applied)
    elif args.action == "rollback":
        with db.connect() as conn:
            rolled = migrations.rollback_to(conn, args.target_version)
        print("Migrasi di-rollback:", rolled)


if __name__ == "__main__":
    main()
