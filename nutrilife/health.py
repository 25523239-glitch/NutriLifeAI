"""Health Calculation Engine: BMI/IMT, BMR, TDEE, EER, target gizi harian tervalidasi,
smoothing berat badan, validasi konflik tujuan, dan analisis biometrik.

Referensi rumus:
- BMR dewasa: Mifflin-St Jeor (Mifflin et al., Am J Clin Nutr 1990;51:241-247).
- Estimasi kebutuhan energi remaja (<18 th): edukasi rentang AKG Kemenkes RI (PMK No. 28 Tahun 2019),
  tanpa defisit kalori agresif.
- Klasifikasi IMT Indonesia: Kemenkes RI (18,5-25,0 Normal; 25,1-27,0 Gemuk; >27,0 Obesitas).
- Batas gula & natrium: WHO Guideline (2015, 2012) & Kemenkes RI GGL.
- Tekanan darah: ACC/AHA 2017 & Konsensus InaSH.
- Gula darah: PERKENI 2021 / ADA Standards of Care.
- Profil lipid: NCEP ATP III / PERKI.
"""
from __future__ import annotations

import hashlib
import json
import math
from statistics import median
from typing import Any

from .config import ACTIVITY_LEVELS, COMPLEX_MEDICAL_CONDITIONS, DEFAULT_TIMEZONE
from .exceptions import ValidationError

DEFAULT_PROFILE: dict[str, Any] = {
    "age": 25,
    "sex": "Laki-laki",
    "height_cm": 170.0,
    "weight_kg": 65.0,
    "target_weight_kg": None,
    "activity": "ringan",
    "goals": ["pola_sehat"],
    "fitness_goal": "kebugaran_umum",
    "experience_level": "pemula",
    "workout_equipment": "tanpa_alat",
    "allergies": [],
    "intolerances": [],
    "restrictions": [],
    "food_preferences": [],
    "halal_only": False,
    "vegetarian": False,
    "vegan": False,
    "conditions": [],
    "gym_days": 0,
    "meal_schedule": {"sarapan": "07:00", "makan_siang": "12:30", "camilan": "16:00", "makan_malam": "19:00"},
    "workout_time": "17:30",
    "sleep_bedtime": "22:30",
    "sleep_waketime": "06:00",
    "budget_daily_idr": None,
    "available_ingredients": [],
    "cooking_skill": "menengah",
    "cooking_equipment": ["kompor", "rice_cooker"],
    "timezone": DEFAULT_TIMEZONE,
    "units": "Metrik (kg, cm, ml)",
    "photo_b64": "",
    "systolic": None,
    "diastolic": None,
    "glucose": None,
    "glucose_context": "puasa",
    "cholesterol": None,
    "hdl": None,
    "ldl": None,
    "triglycerides": None,
    "heart_rate": None,
    "waist_cm": None,
}

# Rentang estimasi AKG Kemenkes RI (PMK 28/2019) sebagai edukasi umum untuk usia < 18 tahun
_AKG_YOUTH_KCAL = {
    "Laki-laki": [(10, 12, 2000), (13, 15, 2400), (16, 17, 2650)],
    "Perempuan": [(10, 12, 1900), (13, 15, 2050), (16, 17, 2100)],
}


def _safe_float(val: Any, name: str, lo: float, hi: float) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Nilai {name} harus berupa angka.") from exc
    if not math.isfinite(num):
        raise ValidationError(f"Nilai {name} tidak valid (NaN/Infinity).")
    if num < lo or num > hi:
        raise ValidationError(f"Nilai {name} harus berada pada rentang {lo:g} sampai {hi:g}.")
    return num


def validate_profile_inputs(profile: dict) -> list[str]:
    """Validasi konsistensi dan batas aman input profil. Mengembalikan daftar error."""
    errors: list[str] = []
    for field, label, lo, hi in (
        ("age", "usia", 10, 110),
        ("height_cm", "tinggi badan (cm)", 100.0, 240.0),
        ("weight_kg", "berat badan (kg)", 20.0, 300.0),
    ):
        try:
            _safe_float(profile.get(field), label, lo, hi)
        except ValidationError as exc:
            errors.append(str(exc))

    tw = profile.get("target_weight_kg")
    if tw is not None and tw != 0:
        try:
            _safe_float(tw, "target berat badan (kg)", 25.0, 250.0)
        except ValidationError as exc:
            errors.append(str(exc))

    s, d = profile.get("systolic"), profile.get("diastolic")
    if s is not None and d is not None and s > 0 and d > 0:
        if d >= s:
            errors.append("Tekanan darah diastolik harus lebih rendah dari sistolik.")
    if s is not None and s > 0 and not (60 <= s <= 260):
        errors.append("Tekanan darah sistolik di luar rentang wajar (60-260 mmHg).")
    if d is not None and d > 0 and not (35 <= d <= 160):
        errors.append("Tekanan darah diastolik di luar rentang wajar (35-160 mmHg).")

    g = profile.get("glucose")
    if g is not None and g > 0 and not (30 <= g <= 600):
        errors.append("Gula darah di luar rentang wajar (30-600 mg/dL).")
    c = profile.get("cholesterol")
    if c is not None and c > 0 and not (70 <= c <= 600):
        errors.append("Kolesterol total di luar rentang wajar (70-600 mg/dL).")
    hr = profile.get("heart_rate")
    if hr is not None and hr > 0 and not (30 <= hr <= 220):
        errors.append("Detak jantung istirahat di luar rentang wajar (30-220 bpm).")
    waist = profile.get("waist_cm")
    if waist is not None and waist > 0 and not (45 <= waist <= 200):
        errors.append("Lingkar pinggang di luar rentang wajar (45-200 cm).")

    if not profile.get("goals"):
        errors.append("Pilih minimal satu tujuan kesehatan.")
    return errors


def detect_goal_conflicts(profile: dict) -> list[str]:
    """Deteksi kombinasi tujuan/kondisi yang saling bertentangan atau berisiko."""
    goals = set(profile.get("goals") or [])
    conditions = set(profile.get("conditions") or [])
    conflicts: list[str] = []

    if "turun_bb" in goals and "naik_bb" in goals:
        conflicts.append(
            "Tujuan menurunkan dan menaikkan berat badan dipilih bersamaan. "
            "Penyesuaian kalori dinetralkan ke kebutuhan pemeliharaan."
        )
    if "jaga_bb" in goals and ("turun_bb" in goals or "naik_bb" in goals):
        conflicts.append(
            "Tujuan menjaga berat badan bertentangan dengan target turun/naik berat badan. "
            "Pilih salah satu prioritas berat badan."
        )
    if "turun_bb" in goals and "otot" in goals:
        conflicts.append(
            "Menurunkan berat badan sekaligus membangun otot (rekomposisi) menggunakan defisit ringan "
            "(-250 kkal) dengan protein tinggi, bukan defisit ekstrem."
        )

    cur_bmi = bmi(float(profile.get("weight_kg") or 65), float(profile.get("height_cm") or 170))
    if "turun_bb" in goals and 0 < cur_bmi < 18.5:
        conflicts.append(
            f"IMT Anda saat ini {cur_bmi} (kategori Kurus). Defisit kalori dinonaktifkan demi keamanan; "
            "konsultasikan target berat badan dengan dokter atau ahli gizi."
        )

    tw = profile.get("target_weight_kg")
    w = float(profile.get("weight_kg") or 0)
    if tw and w:
        if "turun_bb" in goals and tw > w + 0.5:
            conflicts.append("Target berat badan lebih tinggi dari berat saat ini meski tujuan menurunkan berat badan dipilih.")
        if "naik_bb" in goals and tw < w - 0.5:
            conflicts.append("Target berat badan lebih rendah dari berat saat ini meski tujuan menaikkan berat badan dipilih.")

    age = int(profile.get("age") or 25)
    if age < 18 and "turun_bb" in goals:
        conflicts.append(
            "Usia di bawah 18 tahun: pembatasan kalori dewasa tidak diterapkan. "
            "Gunakan acuan gizi seimbang remaja dan konsultasikan ke dokter anak atau ahli gizi."
        )
    if conditions & {"hamil", "menyusui"} and "turun_bb" in goals:
        conflicts.append(
            "Defisit penurunan berat badan tidak disarankan selama kehamilan atau menyusui tanpa pengawasan dokter."
        )
    return conflicts


def profile_completeness(profile: dict) -> tuple[int, list[str]]:
    """Hitung persentase kelengkapan profil (0-100) dan daftar bagian yang belum terisi."""
    checks = [
        ("Data tubuh dasar (usia, tinggi, berat)", bool(profile.get("age") and profile.get("height_cm") and profile.get("weight_kg"))),
        ("Tingkat aktivitas & tujuan", bool(profile.get("activity") and profile.get("goals"))),
        ("Target berat badan", bool(profile.get("target_weight_kg"))),
        ("Jadwal makan & tidur", bool(profile.get("meal_schedule") and profile.get("sleep_bedtime"))),
        ("Anggaran makanan harian", bool(profile.get("budget_daily_idr"))),
        ("Kemampuan & alat memasak", bool(profile.get("cooking_skill") and profile.get("cooking_equipment"))),
        ("Data kesehatan opsional (TD/gula/kolesterol)", any(profile.get(k) for k in ("systolic", "glucose", "cholesterol"))),
        ("Preferensi kebugaran", bool(profile.get("fitness_goal") and profile.get("experience_level"))),
    ]
    done = sum(1 for _, ok in checks if ok)
    missing = [label for label, ok in checks if not ok]
    return round(100 * done / len(checks)), missing


def profile_signature(profile: dict) -> str:
    """Hash deterministik parameter profil yang memengaruhi target & rencana menu."""
    keys = [
        "age", "sex", "height_cm", "weight_kg", "activity", "goals", "allergies", "intolerances",
        "restrictions", "conditions", "halal_only", "vegetarian", "vegan", "gym_days", "budget_daily_idr",
    ]
    payload = {k: profile.get(k) for k in keys}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def smoothed_weight(profile_weight: float, recent_tracker_weights: list[tuple[str, float]] | None = None) -> tuple[float, str]:
    """Hitung berat badan acuan dengan smoothing median 7 catatan terakhir dari tracker.

    Menghindari perubahan target ekstrem akibat fluktuasi air harian (+/- 1-2 kg).
    """
    base = float(profile_weight)
    if not recent_tracker_weights:
        return base, "profil"
    valid = [w for _, w in recent_tracker_weights if math.isfinite(w) and 20.0 <= w <= 300.0]
    if not valid:
        return base, "profil"
    med = float(median(valid[:7]))
    # Batasi lonjakan perubahan sekali hitung maksimal 10% dari berat profil sebagai proteksi outlier
    if base > 0 and abs(med - base) / base > 0.25:
        return base, "profil (catatan tracker terdeteksi outlier >25%)"
    return round(med, 1), f"median {len(valid[:7])} catatan tracker terakhir"


def bmi(weight_kg: float, height_cm: float) -> float:
    if not (math.isfinite(weight_kg) and math.isfinite(height_cm)) or weight_kg <= 0 or height_cm <= 0:
        return 0.0
    h = height_cm / 100.0
    return round(weight_kg / (h * h), 1)


def bmi_category(value: float) -> str:
    """Klasifikasi IMT mengacu pada ambang Kemenkes RI."""
    if value <= 0 or not math.isfinite(value):
        return "Tidak valid"
    if value < 18.5:
        return "Kurus"
    if value <= 25.0:
        return "Normal"
    if value <= 27.0:
        return "Gemuk (kelebihan berat badan)"
    return "Obesitas"


def bmr(profile: dict, weight_override: float | None = None) -> float:
    """Mifflin-St Jeor (1990) untuk dewasa."""
    w = _safe_float(weight_override if weight_override is not None else profile["weight_kg"], "berat badan", 20.0, 300.0)
    h = _safe_float(profile["height_cm"], "tinggi badan", 100.0, 240.0)
    a = _safe_float(profile["age"], "usia", 10.0, 110.0)
    base = 10.0 * w + 6.25 * h - 5.0 * a
    result = base + (5.0 if profile.get("sex") == "Laki-laki" else -161.0)
    return max(result, 500.0)


def tdee(profile: dict, weight_override: float | None = None) -> float:
    factor = ACTIVITY_LEVELS.get(profile.get("activity", "ringan"), ACTIVITY_LEVELS["ringan"])[1]
    return bmr(profile, weight_override=weight_override) * factor


def _youth_eer(age: int, sex: str) -> float:
    brackets = _AKG_YOUTH_KCAL.get(sex, _AKG_YOUTH_KCAL["Perempuan"])
    for lo, hi, kcal in brackets:
        if lo <= age <= hi:
            return float(kcal)
    return 2100.0


def _micronutrient_refs(age: int, sex: str) -> dict[str, float]:
    """Acuan mikronutrien harian ringkas mengacu pada AKG Kemenkes RI (PMK No. 28/2019)."""
    male = sex == "Laki-laki"
    return {
        "calcium_mg": 1200.0 if (age < 19 or age >= 50) else 1000.0,
        "iron_mg": 9.0 if male else (18.0 if age < 50 else 8.0),
        "potassium_mg": 4700.0 if age >= 19 else 4000.0,
        "vitamin_c_mg": 90.0 if male else 75.0,
    }


def daily_targets(
    profile: dict,
    recent_tracker_weights: list[tuple[str, float]] | None = None,
) -> dict:
    """Hitung target gizi harian yang tervalidasi, konsisten secara energi, dan aman secara klinis."""
    goals = set(profile.get("goals") or [])
    conditions = set(profile.get("conditions") or [])
    age = int(_safe_float(profile.get("age", 25), "usia", 10, 110))
    sex = profile.get("sex", "Laki-laki")
    height_cm = _safe_float(profile.get("height_cm", 170), "tinggi badan", 100, 240)
    raw_weight = _safe_float(profile.get("weight_kg", 65), "berat badan", 20, 300)
    weight_kg, weight_src = smoothed_weight(raw_weight, recent_tracker_weights)
    cur_bmi = bmi(weight_kg, height_cm)

    notes: list[str] = []
    conflicts = detect_goal_conflicts({**profile, "weight_kg": weight_kg})
    notes.extend(conflicts)

    safety_mode = "normal"
    bmr_val = bmr(profile, weight_override=weight_kg)
    tdee_val = tdee(profile, weight_override=weight_kg)

    if age < 18:
        safety_mode = "pediatric_education"
        maintenance = _youth_eer(age, sex)
        calories = maintenance
        eer_formula = "Acuan AKG Remaja Kemenkes RI (PMK 28/2019) - mode edukasi"
        notes.append(
            "Mode edukasi remaja (<18 tahun): rumus diet dewasa dan defisit kalori dinonaktifkan. "
            "Konsultasikan kebutuhan energi pertumbuhan dengan dokter anak atau ahli gizi."
        )
    elif conditions & COMPLEX_MEDICAL_CONDITIONS:
        safety_mode = "clinical_caution"
        maintenance = tdee_val
        extra = 300.0 if "hamil" in conditions else (400.0 if "menyusui" in conditions else 0.0)
        calories = maintenance + extra
        eer_formula = "Mifflin-St Jeor (1990) - mode kehati-hatian klinis (tanpa defisit diet)"
        notes.append(
            "Kondisi medis khusus / kehamilan / menyusui terdeteksi: target dibatasi pada edukasi "
            "pemeliharaan tanpa defisit penurunan berat badan. Wajib ikuti anjuran dokter/ahli gizi."
        )
    else:
        maintenance = tdee_val
        eer_formula = "Mifflin-St Jeor (1990) x faktor aktivitas"
        adjust = 0.0
        if "turun_bb" in goals and "naik_bb" in goals:
            adjust = 0.0
        elif "turun_bb" in goals and cur_bmi < 18.5:
            adjust = 0.0
        else:
            if "turun_bb" in goals and "otot" in goals:
                # Perbaikan AUD-01: rekomposisi aman (-250 kkal), bukan -750 kkal
                adjust = -250.0
            elif "turun_bb" in goals:
                # Defisit moderat maks 20% TDEE atau 500 kkal (mana yang lebih kecil agar aman)
                adjust = -min(500.0, 0.20 * maintenance)
            elif "naik_bb" in goals:
                adjust = 400.0 if "otot" not in goals else 450.0
            elif "otot" in goals:
                adjust = 250.0
            elif "obesitas" in conditions and "jaga_bb" not in goals:
                adjust = -min(400.0, 0.18 * maintenance)
                notes.append("Defisit kalori ringan diterapkan karena kondisi obesitas dipilih.")

        floor = 1500.0 if sex == "Laki-laki" else 1200.0
        calories = max(maintenance + adjust, floor)
        if maintenance + adjust < floor:
            notes.append(f"Kalori dibatasi minimal {int(floor)} kkal/hari demi keamanan metabolisme.")

    # Berat acuan klinis untuk kebutuhan protein & cairan pada obesitas berat (IMT > 30):
    # Menggunakan Adjusted Body Weight (IBW_atas + 0.25 * kelebihan) sesuai praktik dietetika klinis
    # agar target protein tidak melonjak ekstrem pada berat badan tinggi.
    protein_weight_kg = weight_kg
    if age >= 18 and cur_bmi > 30.0:
        h_m = height_cm / 100.0
        upper_norm_w = 25.0 * h_m * h_m
        protein_weight_kg = round(upper_norm_w + 0.25 * (weight_kg - upper_norm_w), 1)
        notes.append(
            f"IMT > 30 terdeteksi: perhitungan protein dan cairan memakai berat badan terkoreksi "
            f"({protein_weight_kg:g} kg) agar tetap aman secara klinis."
        )

    # Alokasi makronutrien konsisten dengan target kalori (P*4 + C*4 + F*9 ~= calories)
    if safety_mode == "pediatric_education":
        protein_g = max(0.95 * weight_kg, 0.15 * calories / 4.0)
    elif "ginjal_kronis" in conditions:
        protein_g = 0.8 * protein_weight_kg
        notes.append("Protein dibatasi konservatif (~0,8 g/kg BB acuan) karena penyakit ginjal kronis; ikuti dosis dokter.")
    else:
        protein_per_kg = 0.9
        if "bugar" in goals or "jaga_kesehatan" in goals:
            protein_per_kg = max(protein_per_kg, 1.0)
        if "naik_bb" in goals:
            protein_per_kg = max(protein_per_kg, 1.2)
        if "turun_bb" in goals:
            protein_per_kg = max(protein_per_kg, 1.4)
        if "otot" in goals:
            protein_per_kg = max(protein_per_kg, 1.8)
        # Batasi protein agar tidak melebihi 35% total energi (AMDR)
        protein_g = min(protein_per_kg * protein_weight_kg, 0.35 * calories / 4.0)

    protein_kcal = protein_g * 4.0
    # Lemak dalam rentang AMDR 20-35% kalori (default 27%)
    fat_kcal = 0.27 * calories
    remaining_for_carbs = calories - protein_kcal - fat_kcal
    min_carbs_kcal = 0.35 * calories
    if remaining_for_carbs < min_carbs_kcal:
        # Kurangi alokasi lemak secara proporsional hingga batas bawah AMDR 20%
        needed = min_carbs_kcal - remaining_for_carbs
        fat_kcal = max(0.20 * calories, fat_kcal - needed)
        remaining_for_carbs = max(calories - protein_kcal - fat_kcal, 0.25 * calories)
        # Jika protein+fat+carbs masih melebihi kalori (kasus ekstrem), sesuaikan protein sedikit
        if protein_kcal + fat_kcal + remaining_for_carbs > calories:
            protein_kcal = max(0.15 * calories, calories - fat_kcal - remaining_for_carbs)
            protein_g = protein_kcal / 4.0

    carbs_g = round(remaining_for_carbs / 4.0)
    protein_g_round = round(protein_g)
    fat_g_round = round(fat_kcal / 9.0)
    cal_round = round(calories)
    macro_kcal_total = protein_g_round * 4 + carbs_g * 4 + fat_g_round * 9

    # Batas zat gizi kritis
    sat_fat_pct = 0.07 if ("kolesterol" in conditions or "penyakit_jantung" in conditions) else 0.10
    sugar_max = min(0.10 * calories / 4.0, 50.0)
    if "diabetes" in conditions or "prediabetes" in conditions:
        sugar_max = min(sugar_max, 25.0)
    sodium_max = 1500 if ("hipertensi" in conditions or "ginjal_kronis" in conditions or "penyakit_jantung" in conditions) else 2000

    gym_bonus = 500 if int(profile.get("gym_days") or 0) > 0 else 0
    water = round((35.0 * protein_weight_kg + gym_bonus) / 100.0) * 100
    water = max(1200, min(int(water), 5000))

    if weight_src != "profil":
        notes.append(f"Berat badan acuan: {weight_kg:g} kg ({weight_src}).")

    return {
        "bmr": round(bmr_val),
        "tdee": round(tdee_val),
        "maintenance": round(maintenance),
        "calories": cal_round,
        "protein_g": protein_g_round,
        "carbs_g": carbs_g,
        "fat_g": fat_g_round,
        "macro_kcal_total": macro_kcal_total,
        "macro_kcal_diff": macro_kcal_total - cal_round,
        "sat_fat_max_g": round(sat_fat_pct * calories / 9.0, 1),
        "sugar_max_g": round(sugar_max),
        "sodium_max_mg": sodium_max,
        "fiber_min_g": max(15, round(14.0 * calories / 1000.0)),
        "water_ml": water,
        "sleep_hours": 8.5 if age < 18 else 7.5,
        "micronutrient_refs": _micronutrient_refs(age, sex),
        "safety_mode": safety_mode,
        "eer_formula": eer_formula,
        "weight_used_kg": weight_kg,
        "weight_source": weight_src,
        "goal_conflicts": conflicts,
        "notes": notes,
        "references": [
            "Mifflin et al., Am J Clin Nutr 1990 (BMR dewasa)",
            "Kemenkes RI PMK No. 28 Tahun 2019 (AKG Indonesia & IMT)",
            "WHO Guidelines on Free Sugars (2015) & Sodium Intake (2012)",
        ],
    }


def _finding(level: str, title: str, detail: str, reference: str = "", urgent: bool = False) -> dict:
    return {"level": level, "title": title, "detail": detail, "reference": reference, "urgent": urgent}


def analyze_health(profile: dict, latest_measurement: dict | None = None) -> list[dict]:
    """Analisis indikator kesehatan terhadap rentang acuan klinis umum.
    Bukan diagnosis medis; selalu menyertakan referensi dan arahan medis bila ekstrem."""
    m = dict(profile)
    if latest_measurement:
        for k in ("weight_kg", "height_cm", "systolic", "diastolic", "glucose", "glucose_context",
                  "cholesterol_total", "hdl", "ldl", "triglycerides", "heart_rate", "waist_cm"):
            if latest_measurement.get(k) is not None:
                if k == "cholesterol_total":
                    m["cholesterol"] = latest_measurement[k]
                else:
                    m[k] = latest_measurement[k]

    out: list[dict] = []
    value = bmi(float(m.get("weight_kg") or 0), float(m.get("height_cm") or 0))
    cat = bmi_category(value)
    lvl = {"Normal": "ok", "Kurus": "warn", "Gemuk (kelebihan berat badan)": "warn"}.get(cat, "danger")
    out.append(
        _finding(
            lvl,
            f"IMT {value} ({cat})",
            "Rentang normal IMT Kemenkes RI adalah 18,5-25,0. Catatan: IMT tidak membedakan massa otot dan massa lemak.",
            reference="Kemenkes RI / P2PTM",
        )
    )

    if int(m.get("age") or 25) < 18:
        out.append(
            _finding(
                "info",
                "Usia di bawah 18 tahun",
                "Penilaian status gizi anak dan remaja idealnya memakai kurva IMT-menurut-umur (Z-score WHO/Kemenkes). Konsultasikan dengan dokter anak atau ahli gizi.",
                reference="WHO Growth Reference / Kemenkes RI",
            )
        )

    # Tekanan darah (termasuk deteksi krisis hipertensi)
    s, d = m.get("systolic"), m.get("diastolic")
    if s and d:
        if s >= 180 or d >= 120:
            out.append(
                _finding(
                    "danger",
                    f"Tekanan darah sangat tinggi: {s}/{d} mmHg (rentang krisis hipertensi)",
                    "SEGERA cari pertolongan medis atau kunjungi IGD, terutama bila disertai nyeri dada, sesak napas, pusing hebat, atau gangguan penglihatan.",
                    reference="ACC/AHA 2017 & InaSH",
                    urgent=True,
                )
            )
        elif s >= 140 or d >= 90:
            out.append(
                _finding(
                    "danger",
                    f"Tekanan darah {s}/{d} mmHg (hipertensi tahap 2)",
                    "Batasi natrium <= 1.500 mg/hari dan jadwalkan evaluasi dengan dokter. Jangan menghentikan obat resep sendiri.",
                    reference="ACC/AHA 2017 & InaSH",
                )
            )
        elif s >= 130 or d >= 80:
            out.append(
                _finding(
                    "warn",
                    f"Tekanan darah {s}/{d} mmHg (hipertensi tahap 1)",
                    "Kurangi asupan garam, perbanyak sayur dan buah tinggi kalium (jika fungsi ginjal normal), serta pantau berkala.",
                    reference="ACC/AHA 2017",
                )
            )
        elif s >= 120:
            out.append(
                _finding("warn", f"Tekanan darah {s}/{d} mmHg (meningkat)", "Pertahankan pola makan rendah garam dan aktivitas rutin.", reference="ACC/AHA 2017")
            )
        elif s < 90 or d < 60:
            out.append(
                _finding("warn", f"Tekanan darah {s}/{d} mmHg (rendah)", "Bila disertai pusing atau lemas, istirahat, cukupi cairan, dan periksa ke dokter.", reference="Acuan klinis umum")
            )
        else:
            out.append(_finding("ok", f"Tekanan darah {s}/{d} mmHg (normal)", "Pertahankan pola makan seimbang dan gaya hidup aktif.", reference="ACC/AHA 2017"))

    # Gula darah berdasarkan konteks pengukuran
    g = m.get("glucose")
    g_ctx = m.get("glucose_context") or "puasa"
    if g:
        if g < 70:
            out.append(
                _finding(
                    "danger",
                    f"Gula darah rendah ({g:g} mg/dL - rentang hipoglikemia)",
                    "Nilai di bawah 70 mg/dL memerlukan penanganan segera bila timbul gejala gemetar, keringat dingin, atau lemas. Segera cari pertolongan medis bila memburuk.",
                    reference="PERKENI 2021 / ADA",
                    urgent=True,
                )
            )
        elif g >= 300:
            out.append(
                _finding(
                    "danger",
                    f"Gula darah sangat tinggi ({g:g} mg/dL)",
                    "SEGERA periksakan ke fasilitas kesehatan untuk mencegah komplikasi hiperglikemia akut.",
                    reference="PERKENI 2021 / ADA",
                    urgent=True,
                )
            )
        elif g_ctx == "puasa":
            if g >= 126:
                out.append(_finding("danger", f"Gula darah puasa {g:g} mg/dL (rentang diabetes)", "Diperlukan konfirmasi pemeriksaan medis oleh dokter.", reference="PERKENI 2021"))
            elif g >= 100:
                out.append(_finding("warn", f"Gula darah puasa {g:g} mg/dL (rentang prediabetes)", "Kurangi gula tambahan, pilih karbohidrat kompleks tinggi serat, dan tingkatkan aktivitas.", reference="PERKENI 2021"))
            else:
                out.append(_finding("ok", f"Gula darah puasa {g:g} mg/dL (normal)", "Pertahankan pola makan seimbang.", reference="PERKENI 2021"))
        elif g_ctx == "2_jam_pp":
            if g >= 200:
                out.append(_finding("danger", f"Gula darah 2 jam pascamakan {g:g} mg/dL (tinggi)", "Berada pada rentang hiperglikemia; evaluasi bersama dokter.", reference="PERKENI 2021"))
            elif g >= 140:
                out.append(_finding("warn", f"Gula darah 2 jam pascamakan {g:g} mg/dL (toleransi terganggu)", "Perhatikan porsi karbohidrat olahan dan indeks glikemik.", reference="PERKENI 2021"))
            else:
                out.append(_finding("ok", f"Gula darah 2 jam pascamakan {g:g} mg/dL (normal)", "Respons gula darah pascamakan baik.", reference="PERKENI 2021"))
        else:
            if g >= 200:
                out.append(_finding("danger", f"Gula darah sewaktu {g:g} mg/dL (tinggi)", "Nilai >= 200 mg/dL perlu evaluasi dokter, terutama bila disertai sering haus/BAK.", reference="PERKENI 2021"))
            else:
                out.append(_finding("ok", f"Gula darah sewaktu {g:g} mg/dL (dalam batas acuan)", "Untuk evaluasi lebih akurat, catat pula gula darah puasa.", reference="PERKENI 2021"))

    # Profil Lipid
    c = m.get("cholesterol")
    if c:
        if c >= 240:
            out.append(_finding("danger", f"Kolesterol total {c:g} mg/dL (tinggi)", "Batasi lemak jenuh <= 7% kalori, hindari lemak trans, dan konsultasikan ke dokter.", reference="NCEP ATP III / PERKI"))
        elif c >= 200:
            out.append(_finding("warn", f"Kolesterol total {c:g} mg/dL (batas tinggi)", "Kurangi gorengan/santan pekat, tingkatkan serat larut (oat, sayur, buah).", reference="NCEP ATP III"))
        else:
            out.append(_finding("ok", f"Kolesterol total {c:g} mg/dL (diinginkan)", "Pertahankan pola makan rendah lemak jenuh.", reference="NCEP ATP III"))

    ldl = m.get("ldl")
    if ldl:
        if ldl >= 160:
            out.append(_finding("danger", f"LDL {ldl:g} mg/dL (tinggi)", "Diskusikan risiko kardiovaskular dengan dokter; batasi lemak jenuh.", reference="NCEP ATP III / PERKI"))
        elif ldl >= 130:
            out.append(_finding("warn", f"LDL {ldl:g} mg/dL (batas tinggi)", "Kurangi sumber lemak jenuh dan tingkatkan aktivitas aerobik.", reference="NCEP ATP III"))
        else:
            out.append(_finding("ok", f"LDL {ldl:g} mg/dL (optimal/mendekati optimal)", "Baik untuk kesehatan pembuluh darah.", reference="NCEP ATP III"))

    hdl = m.get("hdl")
    if hdl:
        min_hdl = 40 if m.get("sex") == "Laki-laki" else 50
        if hdl < min_hdl:
            out.append(_finding("warn", f"HDL {hdl:g} mg/dL (rendah)", f"Acuan HDL minimal {min_hdl} mg/dL. Olahraga aerobik dan lemak tak jenuh (ikan, alpukat) dapat membantu.", reference="NCEP ATP III"))
        else:
            out.append(_finding("ok", f"HDL {hdl:g} mg/dL (baik)", "Kadar kolesterol pelindung berada pada rentang baik.", reference="NCEP ATP III"))

    tg_val = m.get("triglycerides")
    if tg_val:
        if tg_val >= 200:
            out.append(_finding("danger", f"Trigliserida {tg_val:g} mg/dL (tinggi)", "Kurangi gula sederhana, minuman manis, dan karbohidrat olahan; konsultasikan ke dokter.", reference="NCEP ATP III"))
        elif tg_val >= 150:
            out.append(_finding("warn", f"Trigliserida {tg_val:g} mg/dL (batas tinggi)", "Perhatikan asupan gula dan tingkatkan aktivitas fisik.", reference="NCEP ATP III"))
        else:
            out.append(_finding("ok", f"Trigliserida {tg_val:g} mg/dL (normal)", "Dalam batas normal.", reference="NCEP ATP III"))

    # Lingkar pinggang (batas Asia-Pasifik WHO/Kemenkes: pria <=90 cm, wanita <=80 cm)
    waist = m.get("waist_cm")
    if waist:
        limit_w = 90 if m.get("sex") == "Laki-laki" else 80
        if waist > limit_w:
            out.append(_finding("warn", f"Lingkar pinggang {waist:g} cm (obesitas sentral)", f"Acuan Asia-Pasifik/Kemenkes: <= {limit_w} cm. Risiko kardiometabolik meningkat.", reference="Kemenkes RI / WHO Asia-Pasifik"))
        else:
            out.append(_finding("ok", f"Lingkar pinggang {waist:g} cm (normal)", f"Di bawah batas acuan {limit_w} cm.", reference="Kemenkes RI"))

    # Detak jantung istirahat
    hr = m.get("heart_rate")
    if hr:
        if hr > 100:
            out.append(_finding("warn", f"Detak jantung istirahat {hr} bpm (di atas 100 bpm)", "Bila menetap saat istirahat atau disertai sesak/berdebar, periksakan ke dokter.", reference="AHA"))
        elif hr < 50:
            out.append(_finding("info", f"Detak jantung istirahat {hr} bpm (rendah)", "Dapat normal pada atlet terlatih; bila disertai pusing, evaluasi ke dokter.", reference="AHA"))
        else:
            out.append(_finding("ok", f"Detak jantung istirahat {hr} bpm (normal)", "Rentang istirahat dewasa normal 60-100 bpm.", reference="AHA"))

    # Saran sinkronisasi profil (hanya edukasi, bukan diagnosis)
    conditions = set(m.get("conditions") or [])
    if s and d and (s >= 130 or d >= 80) and "hipertensi" not in conditions:
        out.append(_finding("info", "Saran pengaturan profil", "Tekanan darah Anda di atas normal. Jika sudah didiagnosis dokter, aktifkan kondisi 'Hipertensi' di profil agar filter natrium lebih ketat."))
    if g and g_ctx == "puasa" and g >= 100 and not (conditions & {"diabetes", "prediabetes"}):
        out.append(_finding("info", "Saran pengaturan profil", "Gula darah puasa Anda di atas normal. Pertimbangkan menandai kondisi terkait di profil setelah konfirmasi dokter."))
    if c and c >= 200 and "kolesterol" not in conditions:
        out.append(_finding("info", "Saran pengaturan profil", "Kolesterol total di atas ideal. Pertimbangkan menandai kondisi 'Kolesterol tinggi' di profil."))
    return out


def ideal_weight_range(height_cm: float) -> tuple[float, float]:
    """Rentang berat badan acuan berdasarkan IMT normal Kemenkes RI (18,5-25,0).
    Keterbatasan: tidak memperhitungkan komposisi otot, usia lanjut, atau struktur tulang."""
    if not math.isfinite(height_cm) or height_cm <= 0:
        return 0.0, 0.0
    h = height_cm / 100.0
    return round(18.5 * h * h, 1), round(25.0 * h * h, 1)


def estimate_burn(met: float, weight_kg: float, minutes: float, intensity_factor: float = 1.0) -> int:
    """Estimasi pengeluaran energi aktivitas (kkal) = MET * berat(kg) * durasi(jam) * faktor intensitas.
    Hasil selalu merupakan estimasi kasar, bukan pengukuran kalorimetri langsung."""
    if not all(math.isfinite(x) for x in (met, weight_kg, minutes, intensity_factor)):
        return 0
    if met <= 0 or weight_kg <= 0 or minutes <= 0 or intensity_factor <= 0:
        return 0
    return max(0, round(met * weight_kg * (minutes / 60.0) * intensity_factor))
