"""Evaluasi model klasifikasi makanan pada test set terpisah:
accuracy, precision/recall/F1 (macro & weighted), top-3 accuracy, per-class report,
confusion matrix PNG, benchmark inference latency, serta opsional uji gambar OOD/eksternal.

Contoh:
    python train/evaluate_model.py --data dataset --out models
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tensorflow as tf
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, precision_recall_fscore_support

IMG = 224


def top_k_accuracy(y_true: np.ndarray, probs: np.ndarray, k: int = 3) -> float:
    k_eff = min(k, probs.shape[1])
    top_k = np.argsort(probs, axis=1)[:, -k_eff:]
    hits = [y_true[i] in top_k[i] for i in range(len(y_true))]
    return float(np.mean(hits))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="dataset")
    ap.add_argument("--out", default="models")
    ap.add_argument("--ood-dir", default="", help="Opsional: folder gambar di luar dataset untuk uji confidence OOD")
    ap.add_argument("--batch", type=int, default=32)
    args = ap.parse_args()
    out = Path(args.out)

    labels = json.loads((out / "labels.json").read_text(encoding="utf-8"))
    model = tf.keras.models.load_model(out / "food_mobilenetv2.keras", compile=False)
    test_ds = tf.keras.utils.image_dataset_from_directory(
        Path(args.data) / "test",
        image_size=(IMG, IMG),
        batch_size=args.batch,
        label_mode="int",
        shuffle=False,
        class_names=labels,
    )

    y_true = np.concatenate([y.numpy() for _, y in test_ds])
    t0 = time.perf_counter()
    probs = model.predict(test_ds, verbose=0)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    y_pred = np.argmax(probs, axis=1)

    acc = accuracy_score(y_true, y_pred)
    p_mac, r_mac, f1_mac, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    p_w, r_w, f1_w, _ = precision_recall_fscore_support(y_true, y_pred, average="weighted", zero_division=0)
    top3 = top_k_accuracy(y_true, probs, k=3)
    report = classification_report(y_true, y_pred, labels=range(len(labels)), target_names=labels, output_dict=True, zero_division=0)
    per_class = {k: v for k, v in report.items() if k in labels}

    ood_summary = None
    if args.ood_dir and Path(args.ood_dir).exists():
        ood_imgs = list(Path(args.ood_dir).glob("*.*"))
        if ood_imgs:
            from PIL import Image, ImageOps

            confs = []
            for p in ood_imgs:
                try:
                    im = ImageOps.fit(Image.open(p).convert("RGB"), (IMG, IMG))
                    pr = model.predict(np.asarray(im, dtype="float32")[None, ...], verbose=0)[0]
                    confs.append(float(np.max(pr)))
                except Exception as exc:
                    logging.warning("Skipping unreadable OOD image %s: %s", p.name, exc)
            if confs:
                ood_summary = {
                    "n_ood": len(confs),
                    "mean_max_confidence": float(np.mean(confs)),
                    "rejected_below_50pct": float(np.mean([c < 0.50 for c in confs])),
                }

    metrics = {
        "accuracy": float(acc),
        "top3_accuracy": float(top3),
        "precision_macro": float(p_mac),
        "recall_macro": float(r_mac),
        "f1_macro": float(f1_mac),
        "precision_weighted": float(p_w),
        "recall_weighted": float(r_w),
        "f1_weighted": float(f1_w),
        "n_test": int(len(y_true)),
        "latency_ms_per_image": round(elapsed_ms / max(len(y_true), 1), 2),
        "classes": labels,
        "per_class": per_class,
        "ood_evaluation": ood_summary,
        "evaluated_at": datetime.now(UTC).isoformat(),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    cm = confusion_matrix(y_true, y_pred, labels=range(len(labels)))
    fig, ax = plt.subplots(figsize=(max(6, len(labels) * 0.6), max(5, len(labels) * 0.55)))
    im = ax.imshow(cm, cmap="Greens")
    ax.set_xticks(range(len(labels)), labels, rotation=60, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlabel("Prediksi")
    ax.set_ylabel("Label sebenarnya")
    for i in range(len(labels)):
        for j in range(len(labels)):
            if cm[i, j]:
                ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=8, color="white" if cm[i, j] > cm.max() / 2 else "black")
    fig.colorbar(im)
    fig.tight_layout()
    fig.savefig(out / "confusion_matrix.png", dpi=150)

    print(
        f"Accuracy {acc:.3f} | Top-3 {top3:.3f} | Macro F1 {f1_mac:.3f} | Weighted F1 {f1_w:.3f} | "
        f"Latency {metrics['latency_ms_per_image']} ms/img ({len(y_true)} gambar uji)"
    )


if __name__ == "__main__":
    main()
