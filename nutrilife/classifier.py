"""Inferensi klasifikasi makanan (MobileNetV2 transfer learning).

Model dilatih lewat `train/train_model.py` dan disimpan di folder `models/`:
  - food_mobilenetv2.keras : model Keras (preprocessing MobileNetV2 sudah ada di dalam model)
  - labels.json            : daftar kelas berurutan sesuai output model
TensorFlow bersifat opsional: bila model/TensorFlow tidak ada, aplikasi memakai mode pilih manual.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageOps

from .config import IMG_SIZE, MIN_CONFIDENCE, MODELS_DIR
from .foods import food_for_ml_class

MODEL_PATH = MODELS_DIR / "food_mobilenetv2.keras"
LABELS_PATH = MODELS_DIR / "labels.json"
METRICS_PATH = MODELS_DIR / "metrics.json"


@dataclass
class Prediction:
    label: str
    confidence: float
    food: dict | None


class FoodClassifier:
    def __init__(self) -> None:
        self.model = None
        self.labels: list[str] = []
        self.error: str | None = None
        self._load()

    def _load(self) -> None:
        if not MODEL_PATH.exists() or not LABELS_PATH.exists():
            self.error = "Model belum dilatih. Jalankan train/train_model.py lalu letakkan hasilnya di folder models/."
            return
        try:
            import tensorflow as tf  # impor lambat; hanya bila model tersedia
        except ImportError:
            self.error = "TensorFlow belum terpasang di lingkungan ini (pip install -r requirements-ml.txt)."
            return
        try:
            self.model = tf.keras.models.load_model(MODEL_PATH, compile=False)
            self.labels = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - tampilkan pesan apa pun ke pengguna
            self.error = f"Gagal memuat model: {exc}"
            self.model = None

    @property
    def available(self) -> bool:
        return self.model is not None

    @staticmethod
    def preprocess(image: Image.Image) -> np.ndarray:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image = ImageOps.fit(image, (IMG_SIZE, IMG_SIZE), Image.Resampling.LANCZOS)
        return np.asarray(image, dtype="float32")[None, ...]

    def predict(self, image: Image.Image, top_k: int = 3) -> list[Prediction]:
        if not self.available:
            raise RuntimeError(self.error or "Model tidak tersedia")
        probs = self.model.predict(self.preprocess(image), verbose=0)[0]
        order = np.argsort(probs)[::-1][:top_k]
        return [Prediction(self.labels[i], float(probs[i]), food_for_ml_class(self.labels[i])) for i in order]


def load_metrics() -> dict | None:
    if METRICS_PATH.exists():
        return json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    return None


def is_confident(pred: Prediction) -> bool:
    return pred.confidence >= MIN_CONFIDENCE
