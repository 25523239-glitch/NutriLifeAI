"""Menyiapkan dataset gambar makanan: validasi, hapus duplikat, lalu bagi 70/15/15.

Struktur masukan (satu folder per kelas, nama folder = kolom `ml_class` di nutrilife/data/foods.csv):
    data_raw/
        nasi_goreng/*.jpg
        rendang/*.jpg
        ...
Keluaran:
    dataset/{train,val,test}/<kelas>/*.jpg

Contoh:
    python train/prepare_dataset.py --src data_raw --dst dataset
"""
from __future__ import annotations

import argparse
import hashlib
import random
import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nutrilife.foods import load_foods  # noqa: E402

EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MIN_PER_CLASS = 30


def valid_image(path: Path) -> bool:
    try:
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:  # noqa: BLE001
        return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data_raw")
    ap.add_argument("--dst", default="dataset")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--train", type=float, default=0.70)
    ap.add_argument("--val", type=float, default=0.15)
    args = ap.parse_args()

    src, dst = Path(args.src), Path(args.dst)
    known = set(load_foods()["ml_class"]) - {""}
    rng = random.Random(args.seed)
    if dst.exists():
        shutil.rmtree(dst)

    summary = []
    for class_dir in sorted(p for p in src.iterdir() if p.is_dir()):
        if class_dir.name not in known:
            print(f"[lewati] '{class_dir.name}' tidak ada di foods.csv (kolom ml_class)")
            continue
        seen: set[str] = set()
        files: list[Path] = []
        dup = bad = 0
        for f in sorted(class_dir.rglob("*")):
            if f.suffix.lower() not in EXTS:
                continue
            if not valid_image(f):
                bad += 1
                continue
            digest = hashlib.md5(f.read_bytes()).hexdigest()
            if digest in seen:
                dup += 1
                continue
            seen.add(digest)
            files.append(f)
        if len(files) < MIN_PER_CLASS:
            print(f"[peringatan] kelas '{class_dir.name}' hanya {len(files)} gambar valid (disarankan >= {MIN_PER_CLASS})")
        rng.shuffle(files)
        n_train = int(len(files) * args.train)
        n_val = int(len(files) * args.val)
        splits = {"train": files[:n_train], "val": files[n_train:n_train + n_val], "test": files[n_train + n_val:]}
        for name, items in splits.items():
            out = dst / name / class_dir.name
            out.mkdir(parents=True, exist_ok=True)
            for i, f in enumerate(items):
                shutil.copy2(f, out / f"{i:05d}{f.suffix.lower()}")
        summary.append((class_dir.name, len(files), dup, bad, {k: len(v) for k, v in splits.items()}))

    print(f"\n{'kelas':<16}{'valid':>7}{'duplikat':>10}{'rusak':>7}  train/val/test")
    for name, n, dup, bad, sp in summary:
        print(f"{name:<16}{n:>7}{dup:>10}{bad:>7}  {sp['train']}/{sp['val']}/{sp['test']}")
    missing = sorted(known - {s[0] for s in summary})
    if missing:
        print("\nKelas di foods.csv yang belum ada datanya:", ", ".join(missing))


if __name__ == "__main__":
    main()
