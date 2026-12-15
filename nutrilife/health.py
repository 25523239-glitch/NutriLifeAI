"""Perhitungan kesehatan: BMI, BMR, TDEE, target gizi harian, dan analisis faktor risiko."""
from __future__ import annotations

from .config import ACTIVITY_LEVELS

DEFAULT_PROFILE = {
    "age": 25,
    "sex": "Laki-laki",
    "height_cm": 170.0,
    "weight_kg": 65.0,
    "activity": "ringan",
    "goals": ["pola_sehat"],
    "allergies": [],
    "conditions": [],
    "vegetarian": False,
    "gym_days": 0,
    "systolic": None,
    "diastolic": None,
    "glucose": None,
    "cholesterol": None,
}


def bmi(weight_kg: float, height_cm: float) -> float:
    h = height_cm / 100.0
    return round(weight_kg / (h * h), 1) if h > 0 else 0.0


def bmi_category(value: float) -> str:
    """Klasifikasi IMT mengacu pada ambang Kemenkes RI."""
    if value < 18.5:
        return "Kurus"
    if value <= 25.0:
        return "Normal"
    if value <= 27.0:
        return "Gemuk (kelebihan berat badan)"
    return "Obesitas"


def bmr(profile: dict) -> float:
    """Mifflin-St Jeor."""
    base = 10 * profile["weight_kg"] + 6.25 * profile["height_cm"] - 5 * profile["age"]
    return base + (5 if profile["sex"] == "Laki-laki" else -161)


def tdee(profile: dict) -> float:
    factor = ACTIVITY_LEVELS.get(profile.get("activity", "ringan"), ACTIVITY_LEVELS["ringan"])[1]
    return bmr(profile) * factor


def daily_targets(profile: dict) -> dict:
    """Target gizi harian berdasarkan profil dan tujuan. Mengembalikan angka + catatan penjelasan."""
    goals = set(profile.get("goals") or [])
    conditions = set(profile.get("conditions") or [])
    notes: list[str] = []

    maintenance = tdee(profile)
    adjust = 0
    if "turun_bb" in goals and "naik_bb" in goals:
        notes.append("Tujuan menurunkan dan menaikkan berat badan dipilih bersamaan; penyesuaian kalori diabaikan.")
    else:
        if "turun_bb" in goals:
            adjust -= 500
        if "naik_bb" in goals:
            adjust += 400
        if "otot" in goals:
            adjust += -250 if "turun_bb" in goals else 250
        if "obesitas" in conditions and "turun_bb" not in goals and "naik_bb" not in goals:
            adjust -= 400
            notes.append("Defisit kalori ringan diterapkan karena kondisi obesitas dipilih.")

    floor = 1500 if profile["sex"] == "Laki-laki" else 1200
    calories = max(maintenance + adjust, floor)
    if maintenance + adjust < floor:
        notes.append(f"Kalori dibatasi minimal {floor} kkal/hari demi keamanan.")

    protein_per_kg = 0.9
    if "bugar" in goals:
        protein_per_kg = max(protein_per_kg, 1.0)
    if "naik_bb" in goals:
        protein_per_kg = max(protein_per_kg, 1.2)
    if "turun_bb" in goals:
        protein_per_kg = max(protein_per_kg, 1.4)
    if "otot" in goals:
        protein_per_kg = max(protein_per_kg, 1.8)
    protein = protein_per_kg * profile["weight_kg"]

    fat_kcal = 0.27 * calories
    carbs_kcal = max(calories - protein * 4 - fat_kcal, 0.35 * calories)

    sat_fat_pct = 0.07 if "kolesterol" in conditions else 0.10
    sugar_max = min(0.10 * calories / 4, 50.0)
    if "diabetes" in conditions:
        sugar_max = min(sugar_max, 25.0)
    sodium_max = 1500 if "hipertensi" in conditions else 2000

    water = round((35 * profile["weight_kg"] + (500 if profile.get("gym_days", 0) > 0 else 0)) / 100) * 100

    return {
        "maintenance": round(maintenance),
        "calories": round(calories),
        "protein_g": round(protein),
        "carbs_g": round(carbs_kcal / 4),
        "fat_g": round(fat_kcal / 9),
        "sat_fat_max_g": round(sat_fat_pct * calories / 9, 1),
        "sugar_max_g": round(sugar_max),
        "sodium_max_mg": sodium_max,
        "fiber_min_g": round(14 * calories / 1000),
        "water_ml": int(water),
        "sleep_hours": 8 if profile["age"] < 18 else 7.5,
        "notes": notes,
    }


def _finding(level: str, title: str, detail: str) -> dict:
    return {"level": level, "title": title, "detail": detail}


def analyze_health(profile: dict) -> list[dict]:
    """Ringkasan faktor risiko. Bukan diagnosis; hanya pemetaan nilai terhadap rentang acuan umum."""
    out: list[dict] = []
    value = bmi(profile["weight_kg"], profile["height_cm"])
    cat = bmi_category(value)
    lvl = {"Normal": "ok", "Kurus": "warn", "Gemuk (kelebihan berat badan)": "warn"}.get(cat, "danger")
    out.append(_finding(lvl, f"IMT {value} - {cat}", "Rentang normal IMT menurut Kemenkes RI adalah 18,5 - 25,0."))

    if profile["age"] < 18:
        out.append(_finding("info", "Usia di bawah 18 tahun", "Rumus kebutuhan kalori di aplikasi ini ditujukan untuk dewasa. Konsultasikan kebutuhan gizi remaja dengan tenaga kesehatan."))

    s, d = profile.get("systolic"), profile.get("diastolic")
    if s and d:
        if s >= 140 or d >= 90:
            out.append(_finding("danger", f"Tekanan darah {s}/{d} mmHg - tinggi", "Berada pada rentang hipertensi tahap 2. Batasi natrium dan segera konsultasikan ke dokter untuk pemeriksaan."))
        elif s >= 130 or d >= 80:
            out.append(_finding("warn", f"Tekanan darah {s}/{d} mmHg - di atas normal", "Rentang hipertensi tahap 1. Kurangi garam, perbanyak sayur-buah, dan pantau rutin."))
        elif s >= 120:
            out.append(_finding("warn", f"Tekanan darah {s}/{d} mmHg - sedikit meningkat", "Pertahankan pola makan rendah garam dan aktif bergerak."))
        else:
            out.append(_finding("ok", f"Tekanan darah {s}/{d} mmHg - normal", "Pertahankan gaya hidup sehat."))

    g = profile.get("glucose")
    if g:
        if g >= 126:
            out.append(_finding("danger", f"Gula darah puasa {g} mg/dL - tinggi", "Berada pada rentang diabetes. Diperlukan pemeriksaan dan penanganan oleh dokter."))
        elif g >= 100:
            out.append(_finding("warn", f"Gula darah puasa {g} mg/dL - rentang prediabetes", "Kurangi gula tambahan dan karbohidrat olahan, serta tingkatkan aktivitas fisik."))
        else:
            out.append(_finding("ok", f"Gula darah puasa {g} mg/dL - normal", "Pertahankan pola makan seimbang."))

    c = profile.get("cholesterol")
    if c:
        if c >= 240:
            out.append(_finding("danger", f"Kolesterol total {c} mg/dL - tinggi", "Batasi lemak jenuh dan gorengan; konsultasikan ke dokter."))
        elif c >= 200:
            out.append(_finding("warn", f"Kolesterol total {c} mg/dL - batas tinggi", "Kurangi lemak jenuh, perbanyak serat larut (oat, buah, sayur)."))
        else:
            out.append(_finding("ok", f"Kolesterol total {c} mg/dL - diinginkan", "Pertahankan pola makan rendah lemak jenuh."))

    conditions = set(profile.get("conditions") or [])
    if s and d and (s >= 130 or d >= 80) and "hipertensi" not in conditions:
        out.append(_finding("info", "Saran profil", "Tekanan darah Anda di atas normal. Pertimbangkan menandai kondisi 'Hipertensi' di profil agar pengecekan makanan lebih ketat."))
    if g and g >= 100 and "diabetes" not in conditions:
        out.append(_finding("info", "Saran profil", "Gula darah Anda di atas normal. Pertimbangkan menandai kondisi 'Diabetes' di profil jika sudah didiagnosis dokter."))
    if c and c >= 200 and "kolesterol" not in conditions:
        out.append(_finding("info", "Saran profil", "Kolesterol Anda di atas ideal. Pertimbangkan menandai kondisi 'Kolesterol tinggi' di profil."))
    return out


def ideal_weight_range(height_cm: float) -> tuple[float, float]:
    h = height_cm / 100.0
    return round(18.5 * h * h, 1), round(25.0 * h * h, 1)


def estimate_burn(met: float, weight_kg: float, minutes: float) -> int:
    return round(met * weight_kg * minutes / 60.0)
