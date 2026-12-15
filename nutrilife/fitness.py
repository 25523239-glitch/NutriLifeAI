"""Gym & Fitness Nutrition Engine:
- Pencegahan double counting antara TDEE (yang sudah memuat faktor aktivitas) dan latihan tercatat
- Skrining keamanan medis sebelum menyarankan latihan intensitas tinggi
- Generator rencana latihan terstruktur (set, repetisi, beban/RPE, waktu istirahat, hari pemulihan)
- Panduan nutrisi pra-latihan, saat latihan, pasca-latihan, dan hidrasi berbasis berat badan
"""
from __future__ import annotations

from typing import Any

from .config import ACTIVITY_LEVELS, ACTIVITY_TYPES, COMPLEX_MEDICAL_CONDITIONS, INTENSITY_FACTORS, LEGACY_ACTIVITY_MAP
from .health import bmr, estimate_burn


def resolve_met(activity_name: str) -> float:
    canonical = LEGACY_ACTIVITY_MAP.get(activity_name, activity_name)
    return float(ACTIVITY_TYPES.get(canonical, 4.0))


def medical_exercise_screening(profile: dict) -> dict[str, Any]:
    """Skrining keamanan olahraga berdasarkan kondisi medis yang dilaporkan pengguna."""
    conditions = set(profile.get("conditions") or [])
    s = profile.get("systolic") or 0
    d = profile.get("diastolic") or 0
    flags: list[str] = []
    high_risk = False

    if s >= 160 or d >= 100:
        high_risk = True
        flags.append(
            f"Tekanan darah tercatat tinggi ({s}/{d} mmHg). Hindari latihan beban berat atau HIIT "
            "hingga tekanan darah terkontrol dan mendapat izin dokter."
        )
    if "penyakit_jantung" in conditions:
        high_risk = True
        flags.append("Riwayat penyakit jantung membutuhkan izin dan panduan intensitas latihan langsung dari dokter.")
    if "hamil" in conditions:
        high_risk = True
        flags.append("Kehamilan membutuhkan penyesuaian olahraga khusus prenatal bersama dokter kandungan.")
    if "ginjal_kronis" in conditions:
        high_risk = True
        flags.append("Penyakit ginjal kronis memerlukan pemantauan intensitas latihan dan cairan bersama dokter.")
    if "hipertensi" in conditions and not high_risk:
        flags.append("Hipertensi: hindari menahan napas (Valsalva maneuver) saat angkat beban; prioritaskan intensitas sedang.")
    if "diabetes" in conditions:
        flags.append("Diabetes: pantau gula darah sebelum/sesudah olahraga dan siapkan karbohidrat cepat bila risiko hipoglikemia.")

    return {
        "cleared_for_high_intensity": not high_risk,
        "risk_level": "tinggi" if high_risk else ("perhatian" if flags else "normal"),
        "advisories": flags,
    }


def energy_accounting(profile: dict, targets: dict, logged_activities: list[dict]) -> dict[str, Any]:
    """Hitung pengeluaran energi harian TANPA double counting antara TDEE dan aktivitas tercatat.

    Penjelasan metodologis:
    - TDEE sudah memasukkan faktor aktivitas dasar pengguna (`activity`).
    - Aktivitas yang dicatat memiliki estimasi total burn (MET * BB * jam), di mana 1 MET adalah
      energi istirahat (BMR) yang sudah masuk dalam TDEE.
    - Tambahan energi bersih di atas istirahat = (MET - 1) * BB * jam, dan dibandingkan terhadap
      komponen aktivitas yang sudah ada dalam TDEE agar pengguna tidak menghitung ganda.
    """
    w = float(targets.get("weight_used_kg") or profile.get("weight_kg") or 65.0)
    bmr_val = float(targets.get("bmr") or bmr(profile, weight_override=w))
    tdee_val = float(targets.get("tdee") or targets["maintenance"])
    baseline_activity_allowance = max(0.0, tdee_val - bmr_val * 1.2)

    gross_burn = sum(float(a.get("kcal_burned") or 0.0) for a in logged_activities)
    total_minutes = sum(float(a.get("minutes") or 0.0) for a in logged_activities)
    # Kurangi komponen istirahat (1 MET ~ BMR/1440 per menit) agar tidak ganda dengan BMR
    rest_during_exercise = (bmr_val / 1440.0) * total_minutes
    net_exercise_burn = max(0.0, gross_burn - rest_during_exercise)
    # Surplus di atas aktivitas yang sudah terhitung di faktor TDEE
    incremental_above_tdee = max(0.0, net_exercise_burn - baseline_activity_allowance)

    return {
        "gross_logged_kcal": round(gross_burn),
        "net_exercise_kcal": round(net_exercise_burn),
        "tdee_baseline_activity_kcal": round(baseline_activity_allowance),
        "incremental_above_tdee_kcal": round(incremental_above_tdee),
        "total_minutes": round(total_minutes),
        "adjusted_daily_energy_estimate": round(targets["calories"] + incremental_above_tdee),
        "is_estimate": True,
        "explanation": (
            "Angka pembakaran adalah estimasi kasar berbasis MET. Karena target kalori harian (TDEE) "
            "sudah memperhitungkan tingkat aktivitas rutin Anda, hanya selisih di atas cadangan aktivitas "
            "TDEE yang dihitung sebagai tambahan energi hari latihan untuk mencegah double counting."
        ),
    }


def workout_nutrition_guide(profile: dict, targets: dict) -> dict[str, Any]:
    """Panduan nutrisi pra/saat/pasca latihan dan hidrasi berdasarkan berat badan dan tujuan."""
    w = float(targets.get("weight_used_kg") or profile.get("weight_kg") or 65.0)
    losing = "turun_bb" in (profile.get("goals") or [])
    post_protein = round(min(max(0.3 * w, 20.0), 40.0))
    pre_carbs = round(0.8 * w if losing else 1.0 * w)
    pre_protein = round(0.25 * w)
    post_carbs_low = round(0.5 * w)
    post_carbs_high = round(0.8 * w if losing else 1.0 * w)

    return {
        "pre_workout": f"1-3 jam sebelum latihan: karbohidrat ~{pre_carbs} g + protein ~{pre_protein} g, rendah lemak & serat agar nyaman di lambung.",
        "intra_workout": "Selama latihan (>60 menit): air 150-250 ml setiap 15-20 menit; pertimbangkan elektrolit/karbohidrat cepat hanya pada sesi berat >60 menit.",
        "post_workout": f"Dalam 2 jam sesudah latihan: protein ~{post_protein} g + karbohidrat {post_carbs_low}-{post_carbs_high} g untuk pemulihan glikogen dan otot.",
        "hydration_pre_ml": f"{round(5 * w)}-{round(7 * w)} ml (2-4 jam sebelum latihan)",
        "hydration_post_note": "Ganti 1,25-1,5 liter cairan per kg berat badan yang hilang melalui keringat.",
    }


def generate_workout_plan(profile: dict) -> dict[str, Any]:
    """Hasilkan jadwal latihan mingguan sesuai pengalaman, alat, tujuan, dan skrining medis."""
    screen = medical_exercise_screening(profile)
    exp = profile.get("experience_level") or "pemula"
    equip = profile.get("workout_equipment") or "tanpa_alat"
    fgoal = profile.get("fitness_goal") or "kebugaran_umum"
    days = max(1, min(int(profile.get("gym_days") or 3), 6))

    if not screen["cleared_for_high_intensity"]:
        return {
            "mode": "medical_caution",
            "screening": screen,
            "summary": "Mode latihan dibatasi pada aktivitas ringan dan pemulihan sampai Anda mendapat izin dokter.",
            "sessions": [
                {
                    "day": "Hari 1, 3, 5",
                    "focus": "Aktivitas aerobik ringan terkontrol",
                    "exercises": [
                        {"name": "Jalan santai permukaan datar", "sets": 1, "reps": "15-20 menit", "rest": "-", "notes": "Intensitas ringan, hentikan segera jika pusing/sesak"},
                        {"name": "Peregangan mobilitas sendi", "sets": 1, "reps": "10 menit", "rest": "-", "notes": "Napas teratur tanpa menahan napas"},
                    ],
                },
                {
                    "day": "Hari 2, 4, 6, 7",
                    "focus": "Istirahat & pemulihan",
                    "exercises": [{"name": "Pemulihan penuh / napas relaksasi", "sets": 1, "reps": "10 menit", "rest": "-", "notes": "Pantau tekanan darah / gejala"}],
                },
            ],
        }

    sets_default = 3 if exp == "pemula" else (4 if exp == "menengah" else 4)
    reps_main = "6-8" if fgoal == "kekuatan" else ("8-12" if fgoal == "hipertrofi" else "10-15")
    rest_main = "90-120 dtk" if fgoal == "kekuatan" else "60-90 dtk"

    if equip == "tanpa_alat":
        bank = {
            "upper": [
                ("Push-up (lutut/standar)", sets_default, reps_main, rest_main),
                ("Inverted row / door towel row", sets_default, "8-12", "60 dtk"),
                ("Pike push-up / shoulder tap", 3, "10-12", "60 dtk"),
                ("Plank stabilisasi core", 3, "30-45 dtk", "45 dtk"),
            ],
            "lower": [
                ("Bodyweight squat", sets_default, "12-15", "60 dtk"),
                ("Reverse lunge bergantian", 3, "10/kaki", "60 dtk"),
                ("Glute bridge", 3, "12-15", "45 dtk"),
                ("Calf raise berdiri", 3, "15-20", "45 dtk"),
            ],
            "cardio": [
                ("Jalan cepat / jogging ringan", 1, "25-30 menit", "-"),
                ("Jumping jack / step jack ringan", 3, "45 dtk", "30 dtk"),
            ],
        }
    elif equip == "dumbbell":
        bank = {
            "upper": [
                ("Dumbbell floor/bench press", sets_default, reps_main, rest_main),
                ("One-arm dumbbell row", sets_default, reps_main, rest_main),
                ("Dumbbell overhead press", 3, "8-12", "60 dtk"),
                ("Dumbbell bicep curl & triceps extension", 3, "10-12", "45 dtk"),
            ],
            "lower": [
                ("Goblet squat", sets_default, reps_main, rest_main),
                ("Dumbbell Romanian deadlift", sets_default, "8-12", "75 dtk"),
                ("Dumbbell walking/static lunge", 3, "10/kaki", "60 dtk"),
                ("Plank / dead bug", 3, "40 dtk", "45 dtk"),
            ],
            "cardio": [
                ("Kardio zona 2 (jalan cepat / sepeda)", 1, "30 menit", "-"),
                ("Mobilitas bahu & pinggul", 1, "10 menit", "-"),
            ],
        }
    else:
        bank = {
            "upper": [
                ("Barbell / Dumbbell Bench Press", sets_default, reps_main, rest_main),
                ("Lat Pulldown / Seated Cable Row", sets_default, reps_main, rest_main),
                ("Overhead Shoulder Press", 3, "8-12", "75 dtk"),
                ("Face Pull / Rear Delt", 3, "12-15", "45 dtk"),
            ],
            "lower": [
                ("Squat / Leg Press", sets_default, reps_main, rest_main),
                ("Romanian Deadlift / Hamstring Curl", sets_default, "8-12", "90 dtk"),
                ("Bulgarian Split Squat", 3, "10/kaki", "60 dtk"),
                ("Cable Crunch / Plank", 3, "12-15", "45 dtk"),
            ],
            "cardio": [
                ("Incline treadmill walk / elliptical", 1, "25-35 menit", "-"),
                ("Peregangan & pendinginan", 1, "10 menit", "-"),
            ],
        }

    sessions = []
    pattern = ["upper", "lower", "cardio", "upper", "lower", "cardio"]
    labels = {"upper": "Kekuatan Tubuh Atas & Core", "lower": "Kekuatan Tubuh Bawah & Core", "cardio": "Kardio & Pemulihan Aktif"}
    for i in range(days):
        kind = pattern[i % len(pattern)]
        sessions.append({
            "day": f"Sesi {i + 1}",
            "focus": labels[kind],
            "exercises": [
                {"name": nm, "sets": st, "reps": rp, "rest": rst, "notes": "Jaga teknik & kontrol tempo"}
                for nm, st, rp, rst in bank[kind]
            ],
        })
    sessions.append({
        "day": f"Sisa {7 - days} hari/minggu",
        "focus": "Hari pemulihan (rest day)",
        "exercises": [{"name": "Tidur cukup, hidrasi, dan jalan santai ringan", "sets": 1, "reps": "Sesuai kenyamanan", "rest": "-", "notes": "Pemulihan penting bagi pertumbuhan otot"}],
    })

    return {
        "mode": "standard",
        "screening": screen,
        "summary": f"Program {days} sesi/minggu ({exp}, alat: {equip}, tujuan: {fgoal}).",
        "sessions": sessions,
    }


def calculate_activity_burn(activity: str, weight_kg: float, minutes: float, intensity: str = "sedang") -> int:
    met = resolve_met(activity)
    factor = INTENSITY_FACTORS.get(intensity, INTENSITY_FACTORS["sedang"])[1]
    return estimate_burn(met, weight_kg, minutes, intensity_factor=factor)
