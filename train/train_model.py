"""Pelatihan model klasifikasi makanan Indonesia dengan transfer learning & fine-tuning.

Mendukung arsitektur:
- MobileNetV2 (default, ringan untuk CPU/mobile)
- EfficientNetB0 (alternatif akurasi lebih tinggi jika dataset memadai)

Keluaran di folder --out (default: models/):
- food_mobilenetv2.keras : model terbaik berdasarkan val_loss
- labels.json            : daftar kelas terurut
- history.json           : riwayat pelatihan
- model_meta.json        : versi, konfigurasi, checksum SHA-256, dan suhu kalibrasi

Membutuhkan Python 3.10-3.12 dan `pip install -r requirements-ml.txt`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import tensorflow as tf

IMG = 224


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load(split_dir: Path, batch: int, shuffle: bool, seed: int):
    return tf.keras.utils.image_dataset_from_directory(
        split_dir, image_size=(IMG, IMG), batch_size=batch, label_mode="int", shuffle=shuffle, seed=seed
    )


def build(n_classes: int, arch: str = "mobilenetv2") -> tuple[tf.keras.Model, tf.keras.Model]:
    inputs = tf.keras.Input(shape=(IMG, IMG, 3), name="image_0_255")
    x = tf.keras.Sequential(
        [
            tf.keras.layers.RandomFlip("horizontal"),
            tf.keras.layers.RandomRotation(0.08),
            tf.keras.layers.RandomZoom(0.15),
            tf.keras.layers.RandomContrast(0.15),
        ],
        name="augmentation",
    )(inputs)
    if arch == "efficientnet_b0":
        x = tf.keras.applications.efficientnet.preprocess_input(x)
        base = tf.keras.applications.EfficientNetB0(input_shape=(IMG, IMG, 3), include_top=False, weights="imagenet")
        name = "nutrilife_efficientnet_b0"
    else:
        x = tf.keras.applications.mobilenet_v2.preprocess_input(x)
        base = tf.keras.applications.MobileNetV2(input_shape=(IMG, IMG, 3), include_top=False, weights="imagenet")
        name = "nutrilife_mobilenetv2"

    base.trainable = False
    x = base(x, training=False)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.3)(x)
    outputs = tf.keras.layers.Dense(n_classes, activation="softmax")(x)
    return tf.keras.Model(inputs, outputs, name=name), base


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="dataset")
    ap.add_argument("--out", default="models")
    ap.add_argument("--arch", choices=["mobilenetv2", "efficientnet_b0"], default="mobilenetv2")
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--fine-tune-epochs", type=int, default=10)
    ap.add_argument("--fine-tune-layers", type=int, default=40)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--version", default="2.0.0")
    args = ap.parse_args()

    tf.keras.utils.set_random_seed(args.seed)
    data, out = Path(args.data), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    model_file = out / "food_mobilenetv2.keras"

    train_ds = load(data / "train", args.batch, True, args.seed)
    val_ds = load(data / "val", args.batch, False, args.seed)
    class_names = train_ds.class_names
    print("Kelas:", class_names)

    counts = Counter()
    for _, y in train_ds.unbatch():
        counts[int(y)] += 1
    total = sum(counts.values())
    class_weight = {i: total / (len(class_names) * max(counts[i], 1)) for i in range(len(class_names))}

    train_ds = train_ds.prefetch(tf.data.AUTOTUNE)
    val_ds = val_ds.prefetch(tf.data.AUTOTUNE)
    model, base = build(len(class_names), arch=args.arch)

    callbacks = [
        tf.keras.callbacks.ModelCheckpoint(str(model_file), monitor="val_loss", save_best_only=True),
        tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=4, restore_best_weights=True),
        tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.3, patience=2, min_lr=1e-7),
    ]

    model.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    h1 = model.fit(train_ds, validation_data=val_ds, epochs=args.epochs, class_weight=class_weight, callbacks=callbacks)
    history = {k: [float(v) for v in vals] for k, vals in h1.history.items()}

    if args.fine_tune_epochs > 0:
        base.trainable = True
        for layer in base.layers[: -args.fine_tune_layers]:
            layer.trainable = False
        for layer in base.layers:
            if isinstance(layer, tf.keras.layers.BatchNormalization):
                layer.trainable = False
        model.compile(optimizer=tf.keras.optimizers.Adam(1e-5), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
        h2 = model.fit(
            train_ds,
            validation_data=val_ds,
            epochs=args.epochs + args.fine_tune_epochs,
            initial_epoch=len(h1.epoch),
            class_weight=class_weight,
            callbacks=callbacks,
        )
        for k, vals in h2.history.items():
            history.setdefault(k, []).extend(float(v) for v in vals)

    model.save(model_file)
    (out / "labels.json").write_text(json.dumps(class_names, indent=2), encoding="utf-8")
    (out / "history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")

    meta = {
        "version": args.version,
        "status": "trained",
        "architecture": args.arch,
        "classes_count": len(class_names),
        "train_samples": int(total),
        "class_distribution_train": {class_names[i]: int(counts[i]) for i in range(len(class_names))},
        "training_config": vars(args),
        "temperature": 1.0,
        "checksum_sha256": file_sha256(model_file),
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    (out / "model_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Model disimpan di {out}. Lanjutkan evaluasi: python train/evaluate_model.py --data {data} --out {out}")


if __name__ == "__main__":
    main()
