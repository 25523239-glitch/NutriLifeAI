"""Evaluasi model pada data uji: accuracy, precision, recall, F1, dan confusion matrix.

Contoh:
    python train/evaluate_model.py --data dataset --out models
Menulis models/metrics.json dan models/confusion_matrix.png (ditampilkan di halaman 'Tentang').
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tensorflow as tf
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, precision_recall_fscore_support

IMG = 224


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="dataset")
    ap.add_argument("--out", default="models")
    ap.add_argument("--batch", type=int, default=32)
    args = ap.parse_args()
    out = Path(args.out)

    labels = json.loads((out / "labels.json").read_text(encoding="utf-8"))
    model = tf.keras.models.load_model(out / "food_mobilenetv2.keras", compile=False)
    test_ds = tf.keras.utils.image_dataset_from_directory(
        Path(args.data) / "test", image_size=(IMG, IMG), batch_size=args.batch, label_mode="int", shuffle=False, class_names=labels
    )

    y_true = np.concatenate([y.numpy() for _, y in test_ds])
    y_pred = np.argmax(model.predict(test_ds, verbose=0), axis=1)

    acc = accuracy_score(y_true, y_pred)
    p, r, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    report = classification_report(y_true, y_pred, labels=range(len(labels)), target_names=labels, output_dict=True, zero_division=0)
    per_class = {k: v for k, v in report.items() if k in labels}

    metrics = {
        "accuracy": float(acc),
        "precision_macro": float(p),
        "recall_macro": float(r),
        "f1_macro": float(f1),
        "n_test": int(len(y_true)),
        "classes": labels,
        "per_class": per_class,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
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

    print(f"Accuracy {acc:.3f} | Precision {p:.3f} | Recall {r:.3f} | F1 {f1:.3f} ({len(y_true)} gambar uji)")
    print(classification_report(y_true, y_pred, labels=range(len(labels)), target_names=labels, zero_division=0))


if __name__ == "__main__":
    main()
