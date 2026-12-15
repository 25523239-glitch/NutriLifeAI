"""Barcode & Nutrition Label OCR Scanner.

Mendukung:
1. Pencarian barcode pada katalog terverifikasi lokal + Open Food Facts API v2 (dengan fallback offline aman).
2. Dekode barcode dari gambar bila `pyzbar` terpasang (opsional).
3. Ekstraksi & normalisasi label Informasi Nilai Gizi (Bahasa Indonesia & Inggris):
   - Konversi satuan otomatis: kJ -> kkal (÷ 4.184), g garam -> mg natrium (× 393), g natrium -> mg (× 1000).
   - Pembedaan nilai per sajian vs per 100 g/ml.
   - OCR gambar bila `pytesseract` + binary Tesseract tersedia, plus parser teks label langsung.
   - Menghitung skor confidence ekstraksi dan WAJIB menyediakan koreksi manual sebelum disimpan.
"""
from __future__ import annotations

import re
from typing import Any

import requests
from PIL import Image

from .config import APP_NAME, APP_VERSION, OPENFOODFACTS_ENABLED
from .foods import allergen_labels, food_by_barcode

try:
    from pyzbar.pyzbar import decode as _pyzbar_decode
except Exception:  # pragma: no cover - optional native lib
    _pyzbar_decode = None

try:
    import pytesseract as _pytesseract
except Exception:  # pragma: no cover - optional native binary
    _pytesseract = None

_ALLERGEN_HINTS = {
    "kacang": ("kacang tanah", "peanut", "groundnut"),
    "kacang_pohon": ("almond", "mede", "cashew", "kenari", "walnut", "hazelnut", "pistachio"),
    "susu": ("susu", "milk", "whey", "laktosa", "lactose", "keju", "cheese", "mentega", "butter", "krim", "cream"),
    "telur": ("telur", "egg", "albumin"),
    "seafood": ("ikan", "fish", "udang", "shrimp", "cumi", "squid", "kerang", "tuna", "sarden", "salmon", "tenggiri"),
    "kedelai": ("kedelai", "soy", "soya", "lesitin kedelai", "kecap", "tahu", "tempe"),
    "gandum": ("gandum", "wheat", "terigu", "gluten", "barley", "oat", "rye"),
    "wijen": ("wijen", "sesame"),
}


def capabilities() -> dict[str, bool]:
    ocr_ready = False
    if _pytesseract is not None:
        try:
            _pytesseract.get_tesseract_version()
            ocr_ready = True
        except Exception:
            ocr_ready = False
    return {
        "image_barcode_decode": _pyzbar_decode is not None,
        "image_ocr": ocr_ready,
        "openfoodfacts_enabled": OPENFOODFACTS_ENABLED,
    }


def decode_barcode_from_image(image: Image.Image) -> list[str]:
    if _pyzbar_decode is None:
        return []
    codes = []
    for obj in _pyzbar_decode(image):
        val = obj.data.decode("utf-8", errors="ignore").strip()
        if val:
            codes.append(val)
    return codes


def ocr_image_to_text(image: Image.Image) -> tuple[str | None, str | None]:
    """Ekstrak teks dari foto label nilai gizi memakai Tesseract bila tersedia."""
    if _pytesseract is None:
        return None, "Library pytesseract/Tesseract OCR belum terpasang di host ini. Tempel teks label atau isi formulir koreksi manual."
    try:
        text = _pytesseract.image_to_string(image, lang="ind+eng")
        return text, None
    except Exception as exc:  # noqa: BLE001
        return None, f"OCR gambar gagal dijalankan ({exc}). Gunakan input teks label atau formulir koreksi manual."


def lookup_barcode(barcode: str, user_id: int | None = None, allow_network: bool = True) -> dict[str, Any]:
    """Cari produk berdasarkan barcode: cek katalog lokal dahulu, lalu Open Food Facts API v2."""
    clean = "".join(ch for ch in str(barcode) if ch.isdigit())
    if len(clean) < 6 or len(clean) > 18:
        return {"found": False, "source": "none", "error": "Barcode harus terdiri dari 6-18 digit angka.", "product": None}

    local = food_by_barcode(clean, user_id=user_id)
    if local:
        return {"found": True, "source": "local_catalog", "error": None, "product": local}

    if not (OPENFOODFACTS_ENABLED and allow_network):
        return {
            "found": False,
            "source": "local_only",
            "error": "Barcode tidak ditemukan di katalog lokal (pencarian jaringan dinonaktifkan).",
            "product": None,
        }

    url = f"https://world.openfoodfacts.org/api/v2/product/{clean}.json"
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": f"{APP_NAME}/{APP_VERSION} (education-health-app)"},
            timeout=8,
        )
        if resp.status_code == 404:
            return {"found": False, "source": "openfoodfacts", "error": "Produk tidak ditemukan di Open Food Facts.", "product": None}
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") != 1 or not payload.get("product"):
            return {"found": False, "source": "openfoodfacts", "error": "Produk belum terdaftar di Open Food Facts.", "product": None}
        p = payload["product"]
        nutr = p.get("nutriments") or {}
        serving_g = float(p.get("serving_quantity") or 100.0)
        use_serving = "energy-kcal_serving" in nutr
        suf = "_serving" if use_serving else "_100g"
        factor = 1.0 if use_serving else (serving_g / 100.0)

        def _val(key: str) -> float:
            raw = nutr.get(f"{key}{suf}")
            if raw is None and suf == "_serving":
                raw = nutr.get(f"{key}_100g")
                return round(float(raw or 0.0) * (serving_g / 100.0), 2)
            return round(float(raw or 0.0) * factor, 2)

        sodium_mg = _val("sodium") * 1000.0
        if sodium_mg == 0 and nutr.get(f"salt{suf}"):
            sodium_mg = round(float(nutr[f"salt{suf}"]) * 393.0 * factor, 1)

        ingredients = str(p.get("ingredients_text_id") or p.get("ingredients_text") or "")
        detected_allergens = detect_allergens_from_text(ingredients + " " + str(p.get("allergens") or ""))

        product = {
            "id": f"barcode_{clean}",
            "name": str(p.get("product_name") or f"Produk {clean}").strip(),
            "category": "Makanan kemasan",
            "portion_desc": str(p.get("serving_size") or f"{serving_g:g} g"),
            "portion_g": serving_g,
            "calories": _val("energy-kcal"),
            "carbs": _val("carbohydrates"),
            "protein": _val("proteins"),
            "fat": _val("fat"),
            "sat_fat": _val("saturated-fat"),
            "sugar": _val("sugars"),
            "sodium_mg": round(sodium_mg, 1),
            "fiber": _val("fiber"),
            "ingredients": ingredients,
            "allergens": detected_allergens,
            "may_contain": [],
            "vegetarian": False,
            "vegan": False,
            "halal_status": "tidak_diketahui",
            "meals": ["camilan", "sarapan", "makan_siang"],
            "barcode": clean,
            "data_source": "Open Food Facts (harus diverifikasi pengguna)",
            "confidence_level": "user_reported",
        }
        return {"found": True, "source": "openfoodfacts", "error": None, "product": product}
    except requests.RequestException as exc:
        return {
            "found": False,
            "source": "openfoodfacts_error",
            "error": f"Tidak dapat menghubungi Open Food Facts (offline/gangguan jaringan): {exc}",
            "product": None,
        }


def detect_allergens_from_text(text: str) -> list[str]:
    low = (text or "").lower()
    hits = [code for code, hints in _ALLERGEN_HINTS.items() if any(h in low for h in hints)]
    valid = set(allergen_labels())
    return sorted(h for h in hits if h in valid)


def _num(match: re.Match | None) -> float | None:
    if not match:
        return None
    raw = match.group(1).replace(",", ".").strip()
    try:
        return float(raw)
    except ValueError:
        return None


def parse_nutrition_label(raw_text: str, *, basis: str = "per_sajian") -> dict[str, Any]:
    """Parse teks Informasi Nilai Gizi (Indonesia/Inggris), normalisasi satuan, dan hitung confidence.

    `basis`: 'per_sajian' atau 'per_100g'.
    """
    text = raw_text or ""
    low = text.lower()
    warnings: list[str] = []

    # Takaran saji & jumlah sajian
    m_serv = re.search(r"(?:takaran\s+saji|serving\s+size)[^\d]*(\d+(?:[.,]\d+)?)\s*(g|gr|gram|ml)", low)
    serving_g = _num(m_serv) or 100.0
    m_cnt = re.search(r"(?:sajian\s+per\s+kemasan|servings?\s+per\s+container)[^\d]*(\d+(?:[.,]\d+)?)", low)
    servings_per_pack = _num(m_cnt) or 1.0

    # Energi (kkal atau kJ)
    m_kcal = re.search(r"(?:energi\s+total|energi|energy|kalori|calories)[^\d\n]{0,25}(\d+(?:[.,]\d+)?)\s*(kkal|kcal|kj)", low)
    calories = None
    if m_kcal:
        val = float(m_kcal.group(1).replace(",", "."))
        unit = m_kcal.group(2)
        calories = round(val / 4.184, 1) if unit == "kj" else round(val, 1)
    else:
        m_kcal_bare = re.search(r"(?:energi\s+total|calories|kalori)[^\d\n]{0,18}(\d+(?:[.,]\d+)?)", low)
        calories = _num(m_kcal_bare)

    def _extract_g(pattern: str) -> float | None:
        m = re.search(pattern, low)
        if not m:
            return None
        v = float(m.group(1).replace(",", "."))
        unit = m.group(2) if m.lastindex and m.lastindex >= 2 else "g"
        if unit == "mg":
            return round(v / 1000.0, 2)
        return round(v, 2)

    protein = _extract_g(r"(?:protein)[^\d\n]{0,20}(\d+(?:[.,]\d+)?)\s*(mg|g|gr)")
    carbs = _extract_g(r"(?:karbohidrat\s+total|karbohidrat|total\s+carbohydrate|carbohydrate)[^\d\n]{0,20}(\d+(?:[.,]\d+)?)\s*(mg|g|gr)")
    fat = _extract_g(r"(?:lemak\s+total|total\s+fat|lemak)[^\d\n]{0,20}(\d+(?:[.,]\d+)?)\s*(mg|g|gr)")
    sat_fat = _extract_g(r"(?:lemak\s+jenuh|saturated\s+fat)[^\d\n]{0,20}(\d+(?:[.,]\d+)?)\s*(mg|g|gr)")
    sugar = _extract_g(r"(?:gula\s+total|gula|sugars?)[^\d\n]{0,20}(\d+(?:[.,]\d+)?)\s*(mg|g|gr)")
    fiber = _extract_g(r"(?:serat\s+pangan|serat|dietary\s+fiber|fiber)[^\d\n]{0,20}(\d+(?:[.,]\d+)?)\s*(mg|g|gr)")

    # Natrium (mg/g) atau Garam (g -> *393 mg natrium)
    sodium_mg = None
    m_sod = re.search(r"(?:natrium|sodium|garam\s*\(natrium\))[^\d\n]{0,20}(\d+(?:[.,]\d+)?)\s*(mg|g|gr)", low)
    if m_sod:
        v = float(m_sod.group(1).replace(",", "."))
        sodium_mg = round(v * 1000.0, 1) if m_sod.group(2) in ("g", "gr") else round(v, 1)
    else:
        m_salt = re.search(r"(?:garam|salt)[^\d\n]{0,15}(\d+(?:[.,]\d+)?)\s*(mg|g|gr)", low)
        if m_salt:
            v = float(m_salt.group(1).replace(",", "."))
            sodium_mg = round((v if m_salt.group(2) in ("g", "gr") else v / 1000.0) * 393.0, 1)
            warnings.append("Natrium dikonversi dari nilai garam (1 g garam ~= 393 mg natrium).")

    # Komposisi & alergen
    m_ing = re.search(r"(?:komposisi|ingredients)\s*[:\-]\s*(.+)", text, re.I | re.S)
    ingredients = m_ing.group(1).strip()[:500] if m_ing else ""
    allergens = detect_allergens_from_text(ingredients + " " + text)

    # Normalisasi jika basis input adalah per_100g -> simpan juga nilai per sajian
    scale = (serving_g / 100.0) if (basis == "per_100g" and serving_g > 0) else 1.0
    def _sc(v: float | None) -> float:
        return round(v * scale, 2) if v is not None else 0.0

    extracted_core = [calories, protein, carbs, fat, sat_fat, sugar, sodium_mg]
    found_count = sum(1 for x in extracted_core if x is not None)
    confidence = round(min(0.95, found_count / len(extracted_core)), 2)

    cal_val = _sc(calories)
    prot_val = _sc(protein)
    carb_val = _sc(carbs)
    fat_val = _sc(fat)
    if cal_val > 0 and (prot_val or carb_val or fat_val):
        est = carb_val * 4 + prot_val * 4 + fat_val * 9
        if abs(cal_val - est) / cal_val > 0.25:
            warnings.append(f"Energi terbaca ({cal_val:.0f} kkal) berbeda cukup jauh dari hitungan makro ({est:.0f} kkal). Mohon periksa kembali label.")
            confidence = round(max(0.2, confidence - 0.2), 2)

    if found_count < 4:
        warnings.append("Sebagian kolom gizi belum terbaca otomatis. Koreksi manual wajib dilakukan sebelum menyimpan.")

    return {
        "serving_g": serving_g,
        "servings_per_pack": servings_per_pack,
        "basis_input": basis,
        "nutrients_per_serving": {
            "calories": cal_val,
            "protein": prot_val,
            "carbs": carb_val,
            "fat": fat_val,
            "sat_fat": _sc(sat_fat),
            "sugar": _sc(sugar),
            "sodium_mg": _sc(sodium_mg),
            "fiber": _sc(fiber),
        },
        "ingredients": ingredients,
        "allergens": allergens,
        "confidence": confidence,
        "warnings": warnings,
    }
