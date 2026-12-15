"""AI Food Scanner: validasi keamanan gambar, koreksi orientasi EXIF, pemeriksaan kualitas/non-makanan,
inferensi klasifikasi makanan (MobileNetV2 / EfficientNet Keras), serta pembacaan metadata & checksum model.

Prinsip kejujuran:
- Model hanya aktif bila artefak terlatih nyata (`food_mobilenetv2.keras` & `labels.json`)
  serta runtime TensorFlow tersedia.
- Tidak ada prediksi palsu maupun akurasi sintetis.
- Mode pilih manual & piring multi-komponen selalu tersedia sebagai fallback transparan.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import IMG_SIZE, LOW_CONFIDENCE_WARN, MAX_UPLOAD_MB, MIN_CONFIDENCE, MODELS_DIR
from .foods import food_for_ml_class
from .logging_util import get_logger, log_event

_LOGGER = get_logger("nutrilife.classifier")

# Proteksi decompression bomb (maks 25 megapiksel)
Image.MAX_IMAGE_PIXELS = 25_000_000

MODEL_PATH = MODELS_DIR / "food_mobilenetv2.keras"
LABELS_PATH = MODELS_DIR / "labels.json"
METRICS_PATH = MODELS_DIR / "metrics.json"
MODEL_META_PATH = MODELS_DIR / "model_meta.json"

ALLOWED_MAGIC: list[tuple[bytes, str]] = [
    (b"\xff\xd8\xff", "JPEG"),
    (b"\x89PNG\r\n\x1a\n", "PNG"),
    (b"RIFF", "WEBP"),
]
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


@dataclass
class Prediction:
    label: str
    confidence: float
    food: dict | None


@dataclass
class ImageCheckResult:
    ok: bool
    image: Image.Image | None
    error: str | None = None
    warnings: list[str] | None = None
    format_name: str = ""
    size_bytes: int = 0
    dimensions: tuple[int, int] = (0, 0)
    likely_non_food: bool = False


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_magic(raw: bytes) -> bool:
    if len(raw) < 12:
        return False
    for prefix, fmt in ALLOWED_MAGIC:
        if raw.startswith(prefix):
            if fmt == "WEBP":
                return raw[8:12] == b"WEBP"
            return True
    return False


def validate_and_load_image(raw_bytes: bytes, max_mb: float = MAX_UPLOAD_MB) -> ImageCheckResult:
    """Validasi ukuran file, magic bytes, integritas decode, decompression bomb,
    koreksi orientasi EXIF, dan heuristik kualitas / potensi gambar non-makanan."""
    size = len(raw_bytes)
    if size == 0:
        return ImageCheckResult(ok=False, image=None, error="File gambar kosong.")
    max_bytes = int(max_mb * 1024 * 1024)
    if size > max_bytes:
        return ImageCheckResult(
            ok=False,
            image=None,
            error=f"Ukuran file terlalu besar ({size / (1024 * 1024):.1f} MB). Batas maksimal {max_mb:g} MB.",
        )
    if not _check_magic(raw_bytes):
        return ImageCheckResult(
            ok=False,
            image=None,
            error="Format file tidak didukung atau bukan gambar JPG/PNG/WEBP yang valid.",
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            fmt = (probe.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                return ImageCheckResult(ok=False, image=None, error=f"Format gambar '{fmt}' tidak diizinkan.")
            probe.verify()
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Image.DecompressionBombError:
        return ImageCheckResult(ok=False, image=None, error="Resolusi gambar terlalu besar dan ditolak demi keamanan memori.")
    except (UnidentifiedImageError, OSError, ValueError):
        return ImageCheckResult(ok=False, image=None, error="File gambar rusak atau tidak dapat didekode.")

    w, h = img.size
    warnings: list[str] = []
    likely_non_food = False

    if w < 80 or h < 80:
        warnings.append(f"Resolusi gambar sangat rendah ({w}x{h} px); akurasi pengenalan dapat menurun.")

    # Heuristik ringan kualitas & deteksi gambar non-makanan (polos/dokumen/teks ekstrem)
    small = img.resize((64, 64), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32)
    gray = arr.mean(axis=2)
    std_luma = float(gray.std())
    mean_luma = float(gray.mean())
    sat = float((arr.max(axis=2) - arr.min(axis=2)).mean())

    if std_luma < 10.0:
        likely_non_food = True
        warnings.append("Gambar tampak terlalu polos/seragam dan kemungkinan bukan foto makanan.")
    elif mean_luma > 235.0 and sat < 12.0:
        likely_non_food = True
        warnings.append("Gambar tampak seperti latar putih/dokumen teks, bukan foto makanan.")
    elif mean_luma < 25.0:
        warnings.append("Foto terlalu gelap. Ambil ulang di tempat dengan pencahayaan lebih baik.")

    # Resize aman untuk preview & memori bila terlalu besar (>1600px)
    if max(w, h) > 1600:
        img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)

    return ImageCheckResult(
        ok=True,
        image=img,
        warnings=warnings,
        format_name=fmt,
        size_bytes=size,
        dimensions=(w, h),
        likely_non_food=likely_non_food,
    )


class FoodClassifier:
    def __init__(self, model_dir: Path | None = None) -> None:
        self.model_dir = model_dir or MODELS_DIR
        self.model = None
        self.labels: list[str] = []
        self.error: str | None = None
        self.metadata: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        model_path = self.model_dir / "food_mobilenetv2.keras"
        labels_path = self.model_dir / "labels.json"
        meta_path = self.model_dir / "model_meta.json"

        if meta_path.exists():
            try:
                self.metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                self.metadata = {}

        if not model_path.exists() or not labels_path.exists():
            self.error = (
                "Model AI belum dilatih (file `models/food_mobilenetv2.keras` belum tersedia). "
                "Gunakan panduan TRAINING_GUIDE.md untuk melatih model dengan dataset gambar makanan berlisensi, "
                "atau gunakan mode konfirmasi manual."
            )
            return

        # Verifikasi checksum jika tersedia di model_meta.json
        expected_sha = self.metadata.get("checksum_sha256")
        if expected_sha:
            actual_sha = file_sha256(model_path)
            if actual_sha != expected_sha:
                self.error = "Checksum SHA-256 model tidak cocok; pemuatan dibatalkan demi integritas."
                return

        try:
            import tensorflow as tf  # impor lambat; opsional
        except ImportError:
            self.error = (
                "Runtime TensorFlow belum terpasang pada lingkungan Python ini "
                "(TensorFlow mendukung Python 3.10-3.12; jalankan via Docker WITH_ML=1 atau venv Python 3.11)."
            )
            return

        try:
            self.model = tf.keras.models.load_model(model_path, compile=False)
            self.labels = json.loads(labels_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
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
        # Terapkan temperature scaling jika ada pada metadata kalibrasi
        temp = float(self.metadata.get("temperature", 1.0) or 1.0)
        if temp != 1.0 and temp > 0:
            logits = np.log(np.clip(probs, 1e-9, 1.0)) / temp
            exp_l = np.exp(logits - np.max(logits))
            probs = exp_l / exp_l.sum()
        order = np.argsort(probs)[::-1][:top_k]
        return [
            Prediction(self.labels[int(i)], float(probs[int(i)]), food_for_ml_class(self.labels[int(i)]))
            for i in order
        ]


def classify_confidence_status(preds: list[Prediction], likely_non_food: bool = False) -> str:
    """Klasifikasikan status hasil prediksi: confident | low_confidence | unknown | non_food."""
    if likely_non_food:
        return "non_food"
    if not preds:
        return "unknown"
    top = preds[0].confidence
    if top < 0.30:
        return "unknown"
    if top < MIN_CONFIDENCE:
        return "low_confidence"
    if top < LOW_CONFIDENCE_WARN:
        return "low_confidence"
    return "confident"


def load_metrics(model_dir: Path | None = None) -> dict | None:
    path = (model_dir or MODELS_DIR) / "metrics.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def load_model_metadata(model_dir: Path | None = None) -> dict:
    base = model_dir or MODELS_DIR
    meta_path = base / "model_meta.json"
    model_path = base / "food_mobilenetv2.keras"
    labels_path = base / "labels.json"
    meta: dict[str, Any] = {
        "status": "trained" if (model_path.exists() and labels_path.exists()) else "untrained",
        "architecture": "MobileNetV2 (transfer learning)",
        "model_file_exists": model_path.exists(),
        "labels_file_exists": labels_path.exists(),
        "classes_count": 0,
        "checksum_sha256": file_sha256(model_path) if model_path.exists() else "",
    }
    if labels_path.exists():
        try:
            meta["classes_count"] = len(json.loads(labels_path.read_text(encoding="utf-8")))
        except Exception as exc:
            log_event(_LOGGER, logging.WARNING, "Failed to parse labels.json", error=type(exc).__name__)
    if meta_path.exists():
        try:
            meta.update(json.loads(meta_path.read_text(encoding="utf-8")))
        except Exception as exc:
            log_event(_LOGGER, logging.WARNING, "Failed to parse model_meta.json", error=type(exc).__name__)
    return meta


def is_confident(pred: Prediction) -> bool:
    return pred.confidence >= MIN_CONFIDENCE
