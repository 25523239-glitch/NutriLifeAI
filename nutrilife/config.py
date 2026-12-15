"""Konfigurasi dan konstanta NutriLife AI."""
from __future__ import annotations

import os
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
BASE_DIR = PKG_DIR.parent
DATA_DIR = PKG_DIR / "data"

MODELS_DIR = Path(os.getenv("NUTRILIFE_MODEL_DIR", BASE_DIR / "models"))
DB_PATH = Path(os.getenv("NUTRILIFE_DB_PATH", BASE_DIR / "data_store" / "nutrilife.db"))

APP_NAME = "NutriLife AI"
APP_TAGLINE = "Asisten nutrisi, kesehatan, dan gaya hidup yang personal"

IMG_SIZE = 224
MIN_CONFIDENCE = 0.50

GOALS = {
    "turun_bb": "Menurunkan berat badan",
    "naik_bb": "Menaikkan berat badan",
    "otot": "Membangun otot melalui gym",
    "bugar": "Menjaga kebugaran tubuh",
    "pola_sehat": "Mengatur pola makan sehat",
    "hindari_alergi": "Menghindari makanan penyebab alergi",
    "kondisi_kesehatan": "Mengatur makanan karena kondisi kesehatan",
    "pantau_nutrisi": "Memantau nutrisi makanan sehari-hari",
}

CONDITIONS = {
    "diabetes": "Diabetes",
    "hipertensi": "Hipertensi",
    "kolesterol": "Kolesterol tinggi",
    "obesitas": "Obesitas",
}

ACTIVITY_LEVELS = {
    "sedentari": ("Sedentari (jarang olahraga)", 1.2),
    "ringan": ("Ringan (olahraga 1-3 hari/minggu)", 1.375),
    "sedang": ("Sedang (olahraga 3-5 hari/minggu)", 1.55),
    "berat": ("Berat (olahraga 6-7 hari/minggu)", 1.725),
    "sangat_berat": ("Sangat berat (latihan intensif / kerja fisik)", 1.9),
}

SEXES = ["Laki-laki", "Perempuan"]

MEALS = {
    "sarapan": "Sarapan",
    "makan_siang": "Makan siang",
    "makan_malam": "Makan malam",
    "camilan": "Camilan",
}

# Pembagian kebutuhan harian per waktu makan.
MEAL_SHARE = {"sarapan": 0.25, "makan_siang": 0.35, "makan_malam": 0.30, "camilan": 0.10}
DEFAULT_MEAL_SHARE = 0.35

# MET (Compendium of Physical Activities) - nilai pendekatan.
ACTIVITY_TYPES = {
    "Jalan santai": 3.0,
    "Jalan cepat": 4.3,
    "Lari": 9.0,
    "Bersepeda": 7.0,
    "Renang": 6.0,
    "Latihan beban (gym)": 5.0,
    "Kardio (gym)": 7.0,
    "Yoga / peregangan": 2.5,
    "Senam / aerobik": 6.5,
    "Olahraga lain": 5.0,
}

DISCLAIMER = (
    "NutriLife AI adalah aplikasi edukasi nutrisi dan gaya hidup sehat, bukan pengganti dokter atau "
    "ahli gizi. Aplikasi tidak memberikan diagnosis penyakit dan tidak menjamin keamanan makanan "
    "hanya dari gambar. Informasi alergi harus diverifikasi lewat komposisi dan label bahan. "
    "Pengguna dengan kondisi medis khusus wajib mengikuti anjuran tenaga kesehatan."
)

DATA_NOTE = (
    "Nilai gizi pada database bawaan adalah estimasi per porsi standar (mengacu pada rentang TKPI "
    "Kemenkes dan USDA FoodData Central) dan dapat berbeda dengan makanan yang sebenarnya, "
    "tergantung resep, ukuran porsi, dan cara memasak."
)
