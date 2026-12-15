"""Persiapan dataset gambar makanan tervalidasi:
- Verifikasi integritas gambar & resolusi minimum
- Deteksi duplikat eksak (SHA-256) lintas seluruh kelas (mencegah data leakage!)
- Deteksi near-duplicate menggunakan perceptual difference hash (dHash 64-bit)
- Stratified split train / val / test (default 70/15/15) secara reprodusibel
- Generasi dataset_manifest.json untuk audit & DATASET_CARD.md

Contoh:
    python train/prepare_dataset.py --src data_raw --dst dataset --license "CC-BY-4.0 / lihat sumber"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nutrilife.foods import load_foods  # noqa: E402

EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MIN_PER_CLASS = 30
MIN_DIM = 96


def compute_dhash(img: Image.Image, hash_size: int = 8) -> int:
    """64-bit perceptual difference hash untuk mendeteksi near-duplicate antar gambar."""
    gray = ImageOps.exif_transpose(img).convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    val = 0
    for bit in diff.flatten():
        val = (val << 1) | int(bit)
    return val


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def inspect_image(path: Path) -> tuple[bool, int | None, str]:
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            w, h = im.size
            if w < MIN_DIM or h < MIN_DIM:
                return False, None, "too_small"
            dhash = compute_dhash(im)
        return True, dhash, "ok"
    except Exception:  # noqa: BLE001
        return False, None, "corrupt"


def main() -> None:
    ap = argparse.ArgumentParser(description="Bersihkan, deduplikasi, dan bagi dataset gambar makanan NutriLife AI.")
    ap.add_argument("--src", default="data_raw")
    ap.add_argument("--dst", default="dataset")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--train", type=float, default=0.70)
    ap.add_argument("--val", type=float, default=0.15)
    ap.add_argument("--near-dup-threshold", type=int, default=4, help="Hamming distance dHash <= threshold dianggap near-duplicate")
    ap.add_argument("--source-name", default="Unknown - WAJIB isi sumber dataset berlisensi")
    ap.add_argument("--license", default="WAJIB verifikasi lisensi sebelum pelatihan")
    args = ap.parse_args()

    src, dst = Path(args.src), Path(args.dst)
    if not src.exists():
        raise SystemExit(f"Folder sumber tidak ditemukan: {src}")

    known = set(load_foods(include_db=False)["ml_class"]) - {""}
    rng = np.random.default_rng(args.seed)
    if dst.exists():
        shutil.rmtree(dst)

    # Global hash sets mencegah kebocoran gambar identik/hampir identik antar split maupun antar kelas
    global_sha: set[str] = set()
    global_dhashes: list[int] = []
    summary = []

    for class_dir in sorted(p for p in src.iterdir() if p.is_dir()):
        if class_dir.name not in known:
            print(f"[lewati] '{class_dir.name}' belum terdaftar pada kolom ml_class di foods.csv")
            continue
        files: list[Path] = []
        exact_dup = near_dup = bad = 0
        for f in sorted(class_dir.rglob("*")):
            if f.suffix.lower() not in EXTS:
                continue
            raw = f.read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            if sha in global_sha:
                exact_dup += 1
                continue
            ok, dhash, _reason = inspect_image(f)
            if not ok or dhash is None:
                bad += 1
                continue
            if any(hamming_distance(dhash, prev) <= args.near_dup_threshold for prev in global_dhashes):
                near_dup += 1
                continue
            global_sha.add(sha)
            global_dhashes.append(dhash)
            files.append(f)

        if len(files) < MIN_PER_CLASS:
            print(f"[peringatan] kelas '{class_dir.name}' hanya {len(files)} gambar valid (disarankan >= {MIN_PER_CLASS})")
        if files:
            order = rng.permutation(len(files))
            files = [files[int(idx)] for idx in order]
        n_train = int(len(files) * args.train)
        n_val = int(len(files) * args.val)
        splits = {
            "train": files[:n_train],
            "val": files[n_train : n_train + n_val],
            "test": files[n_train + n_val :],
        }
        for split_name, items in splits.items():
            out = dst / split_name / class_dir.name
            out.mkdir(parents=True, exist_ok=True)
            for i, f in enumerate(items):
                shutil.copy2(f, out / f"{i:05d}{f.suffix.lower()}")
        summary.append({
            "class": class_dir.name,
            "valid": len(files),
            "exact_duplicates": exact_dup,
            "near_duplicates": near_dup,
            "corrupt_or_small": bad,
            "splits": {k: len(v) for k, v in splits.items()},
        })

    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "source_name": args.source_name,
        "license": args.license,
        "seed": args.seed,
        "split_ratio": {"train": args.train, "val": args.val, "test": round(1 - args.train - args.val, 4)},
        "near_dup_threshold": args.near_dup_threshold,
        "classes": summary,
        "missing_ml_classes": sorted(known - {s["class"] for s in summary}),
    }
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"\n{'kelas':<18}{'valid':>7}{'dup':>6}{'near':>6}{'rusak':>7}  train/val/test")
    for s in summary:
        sp = s["splits"]
        print(f"{s['class']:<18}{s['valid']:>7}{s['exact_duplicates']:>6}{s['near_duplicates']:>6}{s['corrupt_or_small']:>7}  {sp['train']}/{sp['val']}/{sp['test']}")
    if manifest["missing_ml_classes"]:
        print("\nKelas di foods.csv yang belum ada datanya:", ", ".join(manifest["missing_ml_classes"]))


if __name__ == "__main__":
    main()
