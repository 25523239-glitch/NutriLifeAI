"""Konfigurasi terpusat, konstanta domain, dan utilitas i18n NutriLife AI."""
from __future__ import annotations

import os
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
BASE_DIR = PKG_DIR.parent
DATA_DIR = PKG_DIR / "data"
STATIC_DIR = BASE_DIR / "static"

MODELS_DIR = Path(os.getenv("NUTRILIFE_MODEL_DIR", BASE_DIR / "models"))
DB_PATH = Path(os.getenv("NUTRILIFE_DB_PATH", BASE_DIR / "data_store" / "nutrilife.db"))
BACKUP_DIR = Path(os.getenv("NUTRILIFE_BACKUP_DIR", BASE_DIR / "data_store" / "backups"))

APP_NAME = "NutriLife AI"
APP_VERSION = "2.0.0"
APP_TAGLINE = "Asisten nutrisi, kesehatan, kebugaran, dan gaya hidup personal"
ENVIRONMENT = os.getenv("NUTRILIFE_ENV", "development").lower()

DEFAULT_TIMEZONE = os.getenv("NUTRILIFE_TZ", "Asia/Jakarta")
SUPPORTED_TIMEZONES = [
    "Asia/Jakarta",
    "Asia/Makassar",
    "Asia/Jayapura",
    "Asia/Singapore",
    "Asia/Kuala_Lumpur",
    "UTC",
]

SESSION_TTL_HOURS = int(os.getenv("NUTRILIFE_SESSION_TTL_HOURS", "24"))
RESET_TOKEN_TTL_MINUTES = int(os.getenv("NUTRILIFE_RESET_TTL_MINUTES", "30"))
MAX_UPLOAD_MB = float(os.getenv("NUTRILIFE_MAX_UPLOAD_MB", "8"))

# Konfigurasi AI Assistant (API key HANYA dari environment variable)
AI_PROVIDER = os.getenv("NUTRILIFE_AI_PROVIDER", "local").lower()
AI_MODEL = os.getenv("NUTRILIFE_AI_MODEL", "")
AI_BASE_URL = os.getenv("NUTRILIFE_AI_BASE_URL", "")
OPENFOODFACTS_ENABLED = os.getenv("NUTRILIFE_OPENFOODFACTS_ENABLED", "1") == "1"

IMG_SIZE = 224
MIN_CONFIDENCE = 0.50
LOW_CONFIDENCE_WARN = 0.65

GOALS = {
    "jaga_kesehatan": "Menjaga kesehatan secara menyeluruh",
    "jaga_bb": "Menjaga berat badan ideal",
    "turun_bb": "Menurunkan berat badan secara aman",
    "naik_bb": "Menaikkan berat badan secara aman",
    "otot": "Membangun massa otot",
    "pola_sehat": "Menjaga pola makan seimbang",
    "bugar": "Meningkatkan kebugaran tubuh",
    "hindari_alergi": "Menghindari makanan penyebab alergi",
    "kondisi_kesehatan": "Mengelola asupan sesuai kondisi kesehatan",
    "pantau_nutrisi": "Memantau nutrisi harian",
}

FITNESS_GOALS = {
    "kebugaran_umum": "Kebugaran & stamina umum",
    "hipertrofi": "Membangun massa otot (hipertrofi)",
    "kekuatan": "Meningkatkan kekuatan (strength)",
    "fat_loss": "Pembakaran lemak & komposisi tubuh",
    "daya_tahan": "Daya tahan kardio (endurance)",
    "fleksibilitas": "Fleksibilitas & pemulihan aktif",
}

CONDITIONS = {
    "diabetes": "Diabetes melitus",
    "prediabetes": "Prediabetes / resistensi insulin",
    "hipertensi": "Hipertensi (tekanan darah tinggi)",
    "kolesterol": "Dislipidemia / kolesterol tinggi",
    "obesitas": "Obesitas",
    "asam_urat": "Asam urat (hiperurisemia)",
    "gerd": "GERD / asam lambung sensitif",
    "ginjal_kronis": "Penyakit ginjal kronis (butuh pengawasan dokter)",
    "penyakit_jantung": "Penyakit jantung / kardiovaskular (butuh pengawasan dokter)",
    "hamil": "Sedang hamil (butuh pendampingan tenaga kesehatan)",
    "menyusui": "Sedang menyusui (butuh pendampingan tenaga kesehatan)",
}

COMPLEX_MEDICAL_CONDITIONS = {"ginjal_kronis", "penyakit_jantung", "hamil", "menyusui"}

INTOLERANCES = {
    "laktosa": "Intoleransi laktosa (susu hewani)",
    "gluten": "Sensitivitas gluten / gandum",
    "kafein": "Sensitif kafein (kopi/teh pekat)",
    "pedas": "Sensitif makanan pedas",
    "tinggi_fodmap": "Sensitif FODMAP / gas lambung",
}

COOKING_SKILLS = {
    "pemula": "Pemula (rebus, tumis sederhana, siap saji)",
    "menengah": "Menengah (masakan rumahan harian)",
    "mahir": "Mahir (berbagai teknik & meal prep)",
}

COOKING_EQUIPMENT = {
    "kompor": "Kompor",
    "rice_cooker": "Rice cooker / magic com",
    "air_fryer": "Air fryer",
    "oven": "Oven / toaster",
    "blender": "Blender",
    "microwave": "Microwave",
    "tanpa_masak": "Tanpa alat masak (anak kos / siap santap)",
}

EXPERIENCE_LEVELS = {
    "pemula": "Pemula (< 6 bulan latihan rutin)",
    "menengah": "Menengah (6-24 bulan latihan rutin)",
    "lanjut": "Lanjut (> 24 bulan latihan rutin)",
}

WORKOUT_EQUIPMENT = {
    "tanpa_alat": "Tanpa alat (bodyweight)",
    "dumbbell": "Dumbbell / resistance band di rumah",
    "gym_lengkap": "Akses gym lengkap",
}

ACTIVITY_LEVELS = {
    "sedentari": ("Sedentari (jarang olahraga, kerja duduk)", 1.2),
    "ringan": ("Ringan (olahraga 1-3 hari/minggu)", 1.375),
    "sedang": ("Sedang (olahraga 3-5 hari/minggu)", 1.55),
    "berat": ("Berat (olahraga 6-7 hari/minggu)", 1.725),
    "sangat_berat": ("Sangat berat (latihan intensif / kerja fisik)", 1.9),
}

SEXES = ["Laki-laki", "Perempuan"]
UNITS = ["Metrik (kg, cm, ml)", "Imperial (lb, in, oz)"]

MEALS = {
    "sarapan": "Sarapan",
    "makan_siang": "Makan siang",
    "makan_malam": "Makan malam",
    "camilan": "Camilan",
}

MEAL_SHARE = {"sarapan": 0.25, "makan_siang": 0.35, "makan_malam": 0.30, "camilan": 0.10}
DEFAULT_MEAL_SHARE = 0.35

# MET (Compendium of Physical Activities, Ainsworth et al. 2011) - nilai estimasi.
ACTIVITY_TYPES = {
    "Jalan kaki santai": 3.0,
    "Jalan cepat": 4.3,
    "Lari (jogging)": 7.5,
    "Lari cepat": 9.8,
    "Bersepeda santai": 5.8,
    "Bersepeda sedang": 7.5,
    "Renang": 6.0,
    "Yoga / peregangan": 2.5,
    "Strength training (gym)": 5.0,
    "Cardio (treadmill/elliptical)": 7.0,
    "Bodyweight training": 4.5,
    "Senam / aerobik": 6.5,
    "Aktivitas lainnya": 4.0,
}

# Alias untuk kompatibilitas backward dengan log lama
LEGACY_ACTIVITY_MAP = {
    "Jalan santai": "Jalan kaki santai",
    "Lari": "Lari (jogging)",
    "Bersepeda": "Bersepeda sedang",
    "Latihan beban (gym)": "Strength training (gym)",
    "Kardio (gym)": "Cardio (treadmill/elliptical)",
    "Olahraga lain": "Aktivitas lainnya",
}

INTENSITY_FACTORS = {
    "ringan": ("Ringan (RPE 3-4)", 0.85),
    "sedang": ("Sedang (RPE 5-7)", 1.0),
    "tinggi": ("Tinggi (RPE 8-9)", 1.2),
}

GLUCOSE_CONTEXTS = {
    "puasa": "Gula darah puasa (8-12 jam tanpa makan)",
    "2_jam_pp": "Gula darah 2 jam setelah makan (2JPP)",
    "sewaktu": "Gula darah sewaktu",
}

MOOD_OPTIONS = {
    "sangat_baik": "Sangat baik",
    "baik": "Baik",
    "netral": "Netral",
    "lelah": "Lelah",
    "stres": "Stres / tertekan",
}

FOOD_CATEGORIES = [
    "Makanan pokok",
    "Lauk hewani",
    "Lauk nabati",
    "Sayuran",
    "Buah",
    "Minuman",
    "Camilan",
    "Makanan tradisional",
    "Makanan modern",
    "Makanan restoran",
    "Makanan kemasan",
    "Makanan sehat",
    "Bahan makanan",
    "Resep",
]

DISCLAIMER = (
    "NutriLife AI adalah aplikasi edukasi nutrisi, kebugaran, dan gaya hidup sehat, bukan pengganti "
    "dokter atau ahli gizi. Aplikasi tidak mendiagnosis penyakit, tidak meresepkan obat, dan tidak "
    "menjamin keamanan alergi maupun ketepatan kalori hanya dari foto. Selalu verifikasi komposisi "
    "pada label bahan dan ikuti anjuran tenaga kesehatan untuk kondisi medis khusus."
)

DATA_NOTE = (
    "Nilai gizi pada katalog bawaan disusun sebagai estimasi terverifikasi per porsi standar dan per 100 g "
    "mengacu pada Tabel Komposisi Pangan Indonesia (TKPI Kemenkes RI) dan USDA FoodData Central. "
    "Kandungan aktual dapat berbeda menurut resep, bahan, merek, dan cara pengolahan. "
    "Estimasi harga dalam Rupiah (IDR) merupakan referensi umum, bukan harga pasar real-time."
)

# Fondasi i18n (Bahasa Indonesia default, siap diperluas ke Bahasa Inggris)
I18N: dict[str, dict[str, str]] = {
    "id": {
        "welcome": "Halo",
        "logout": "Keluar",
        "save": "Simpan",
        "cancel": "Batal",
        "no_data": "Belum ada data",
        "disclaimer_short": "Edukasi nutrisi, bukan diagnosis medis.",
    },
    "en": {
        "welcome": "Hello",
        "logout": "Sign out",
        "save": "Save",
        "cancel": "Cancel",
        "no_data": "No data yet",
        "disclaimer_short": "Nutrition education, not medical diagnosis.",
    },
}


def t(key: str, lang: str = "id") -> str:
    return I18N.get(lang, I18N["id"]).get(key, I18N["id"].get(key, key))
