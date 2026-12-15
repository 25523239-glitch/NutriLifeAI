"""Nutrition Safety Engine terpusat.

Mengevaluasi satu makanan maupun hidangan gabungan terhadap:
- Alergi (blokir keras) & potensi kontaminasi silang (may_contain)
- Ketidaklengkapan metadata bahan/alergen (tidak pernah menganggap aman secara default)
- Intoleransi, halal, vegetarian, vegan, dan pantangan kustom pengguna
- Kondisi kesehatan (hipertensi, diabetes/prediabetes, kolesterol, obesitas, asam urat, GERD, ginjal kronis)
- Total konsumsi harian kumulatif (`daily_consumed`) bila tersedia
- Porsi, waktu makan, dan ketidakpastian data gizi
"""
from __future__ import annotations

from typing import Any

from .config import DEFAULT_MEAL_SHARE, INTOLERANCES, MEAL_SHARE
from .foods import NUTRIENTS, allergen_labels

VERDICTS = {
    "sesuai": "Relatif sesuai berdasarkan data yang tersedia",
    "perhatikan": "Perlu perhatian",
    "tidak_sesuai": "Tidak sesuai",
    "tidak_dapat_dipastikan": "Tidak dapat dipastikan (informasi bahan/alergen belum lengkap)",
}

WARN_RATIO = 1.0      # melebihi jatah satu waktu makan
DANGER_RATIO = 1.7    # jauh melebihi jatah satu waktu makan

_HIGH_PURINE_KEYWORDS = ("jeroan", "ati", "ampela", "udang", "cumi", "kerang", "sarden", "emping", "bebek", "daging sapi", "rendang", "rawon")
_GERD_TRIGGER_KEYWORDS = ("kopi", "sambal", "pedas", "goreng", "cokelat", "soda", "jeruk", "tomat", "asam")
_CAFFEINE_KEYWORDS = ("kopi", "teh", "matcha", "espresso", "latte", "cappuccino", "cokelat")
_LACTOSE_ALLERGENS = {"susu"}
_GLUTEN_ALLERGENS = {"gandum"}


def combine(items: list[tuple[dict, float]]) -> dict:
    """Gabungkan beberapa makanan (food, pengali porsi) menjadi satu hidangan terukur."""
    total = {n: 0.0 for n in NUTRIENTS}
    added_sugar_sum = 0.0
    has_added_sugar = False
    allergens: set[str] = set()
    may_contain: set[str] = set()
    vegetarian = True
    vegan = True
    halal_statuses: set[str] = set()
    ingredients_parts: list[str] = []
    missing_ingredients = False
    low_confidence_data = False
    names: list[str] = []

    for food, mult in items:
        m = max(0.0, float(mult))
        for n in NUTRIENTS:
            total[n] += float(food.get(n) or 0.0) * m
        if food.get("added_sugar") is not None:
            added_sugar_sum += float(food["added_sugar"]) * m
            has_added_sugar = True
        allergens.update(food.get("allergens") or [])
        may_contain.update(food.get("may_contain") or [])
        vegetarian = vegetarian and bool(food.get("vegetarian", False))
        vegan = vegan and bool(food.get("vegan", False))
        halal_statuses.add(str(food.get("halal_status") or "tidak_diketahui"))
        ing = str(food.get("ingredients") or "").strip()
        if ing:
            ingredients_parts.append(ing.lower())
        else:
            missing_ingredients = True
        if str(food.get("confidence_level") or "") in ("user_reported", "incomplete", "estimated_ocr"):
            low_confidence_data = True
        names.append(str(food.get("name") or "").lower())

    total = {k: round(v, 1) for k, v in total.items()}
    return {
        "nutrients": total,
        "added_sugar": round(added_sugar_sum, 1) if has_added_sugar else None,
        "allergens": sorted(allergens),
        "may_contain": sorted(may_contain - allergens),
        "vegetarian": vegetarian,
        "vegan": vegan,
        "halal_statuses": sorted(halal_statuses),
        "ingredients_text": " ".join(ingredients_parts + names),
        "missing_ingredients": missing_ingredients,
        "low_confidence_data": low_confidence_data,
    }


def _f(level: str, text: str, rule_ref: str = "") -> dict:
    return {"level": level, "text": text, "rule_ref": rule_ref}


def evaluate(
    items: list[tuple[dict, float]],
    profile: dict,
    targets: dict,
    meal: str | None = None,
    *,
    daily_consumed: dict[str, float] | None = None,
    strict_allergen: bool = False,
) -> dict[str, Any]:
    """Evaluasi menyeluruh satu makanan atau hidangan gabungan.

    Mengembalikan:
      verdict, label, findings, score, nutrients, allergens, may_contain, kcal_allotment,
      nutrients_to_watch, rule_references, uncertainty_level, portion_recommendation,
      health_warnings, hard_blocked.
    """
    if not items:
        return {
            "verdict": "tidak_dapat_dipastikan",
            "label": VERDICTS["tidak_dapat_dipastikan"],
            "findings": [_f("warn", "Tidak ada makanan yang dipilih untuk dievaluasi.")],
            "score": 0,
            "nutrients": {n: 0.0 for n in NUTRIENTS},
            "allergens": [],
            "may_contain": [],
            "kcal_allotment": 0,
            "nutrients_to_watch": [],
            "rule_references": [],
            "uncertainty_level": "tinggi",
            "portion_recommendation": "",
            "health_warnings": [],
            "hard_blocked": False,
        }

    dish = combine(items)
    n = dish["nutrients"]
    share = MEAL_SHARE.get(meal, DEFAULT_MEAL_SHARE)
    labels = allergen_labels()
    conditions = set(profile.get("conditions") or [])
    goals = set(profile.get("goals") or [])
    user_allergies = set(profile.get("allergies") or [])
    user_intolerances = set(profile.get("intolerances") or [])
    user_restrictions = [str(r).strip().lower() for r in (profile.get("restrictions") or []) if str(r).strip()]

    findings: list[dict] = []
    watch: list[str] = []
    refs: set[str] = set()
    health_warnings: list[str] = []
    hard_blocked = False
    uncertain = False

    # 1. Alergi & kontaminasi silang (prioritas keselamatan tertinggi)
    hit = sorted(user_allergies & set(dish["allergens"]))
    for a in hit:
        hard_blocked = True
        findings.append(
            _f(
                "danger",
                f"ALERGEN TERDETEKSI: mengandung {labels.get(a, a).lower()}. Hindari makanan ini dan jangan konsumsi.",
                "BPOM / Codex Alimentarius Allergen Labeling",
            )
        )
        refs.add("Codex Alimentarius / BPOM Pelabelan Alergen")

    maybe = sorted(user_allergies & set(dish["may_contain"]))
    for a in maybe:
        if strict_allergen:
            hard_blocked = True
        findings.append(
            _f(
                "warn",
                f"Berpotensi mengandung {labels.get(a, a).lower()} (kontaminasi silang / variasi resep). "
                "Aplikasi tidak menjamin keamanan alergi; pastikan langsung lewat label atau pembuat makanan.",
                "BPOM Precautionary Allergen Guidance",
            )
        )
        refs.add("BPOM Panduan Kontaminasi Silang Alergen")

    if user_allergies and dish["missing_ingredients"] and not hit:
        uncertain = True
        findings.append(
            _f(
                "warn",
                "Informasi komposisi bahan makanan ini belum lengkap. Jangan menganggap aman bagi alergi Anda sebelum memverifikasi label asli.",
                "Prinsip Kehati-hatian Alergen",
            )
        )
    elif user_allergies and not hit and not maybe:
        findings.append(
            _f(
                "ok",
                "Tidak tercatat alergen profil Anda pada data komposisi saat ini. Tetap verifikasi lewat label atau penjual (aplikasi tidak menjamin bebas alergen).",
                "Verifikasi Mandiri Alergen",
            )
        )

    # 2. Intoleransi makanan
    if "laktosa" in user_intolerances and (_LACTOSE_ALLERGENS & set(dish["allergens"])):
        findings.append(_f("warn", f"Mengandung produk susu ({INTOLERANCES['laktosa']}). Pertimbangkan alternatif bebas laktosa.", "Panduan Intoleransi Laktosa"))
    if "gluten" in user_intolerances and (_GLUTEN_ALLERGENS & set(dish["allergens"])):
        findings.append(_f("warn", f"Mengandung gandum/gluten ({INTOLERANCES['gluten']}).", "Panduan Sensitivitas Gluten"))
    if "kafein" in user_intolerances and any(k in dish["ingredients_text"] for k in _CAFFEINE_KEYWORDS):
        findings.append(_f("warn", "Berpotensi mengandung kafein; perhatikan porsi sesuai toleransi Anda.", "Sensitivitas Kafein"))

    # 3. Preferensi halal, vegan, vegetarian, dan pantangan kustom
    if profile.get("halal_only"):
        if "non_halal" in dish["halal_statuses"]:
            hard_blocked = True
            findings.append(_f("danger", "Tidak sesuai preferensi halal Anda.", "Preferensi Halal"))
        elif "tidak_diketahui" in dish["halal_statuses"]:
            uncertain = True
            findings.append(_f("warn", "Status halal belum terverifikasi pada data makanan ini. Periksa sertifikasi halal resmi.", "Preferensi Halal"))

    if profile.get("vegan") and not dish["vegan"]:
        hard_blocked = True
        findings.append(_f("danger", "Mengandung bahan hewani atau turunannya, tidak sesuai pola makan vegan.", "Preferensi Vegan"))
    elif profile.get("vegetarian") and not dish["vegetarian"]:
        findings.append(_f("warn", "Mengandung bahan hewani (daging/ikan/seafood), tidak sesuai preferensi vegetarian.", "Preferensi Vegetarian"))

    for kw in user_restrictions:
        if kw and kw in dish["ingredients_text"]:
            hard_blocked = True
            findings.append(_f("danger", f"Mengandung bahan pantangan pribadi Anda: '{kw}'.", "Pantangan Pengguna"))

    # 4. Hipertensi / natrium
    sodium_allot = targets["sodium_max_mg"] * share
    if "hipertensi" in conditions or "ginjal_kronis" in conditions or "penyakit_jantung" in conditions:
        refs.add("WHO Sodium Guideline (2012) & Kemenkes RI GGL")
        if n["sodium_mg"] > sodium_allot * DANGER_RATIO:
            findings.append(
                _f("danger", f"Natrium sangat tinggi ({n['sodium_mg']:.0f} mg) untuk kondisi Anda; jatah satu waktu makan sekitar {sodium_allot:.0f} mg.", "WHO / AHA Sodium")
            )
            watch.append(f"Natrium ({n['sodium_mg']:.0f} mg)")
        elif n["sodium_mg"] > sodium_allot * WARN_RATIO:
            findings.append(
                _f("warn", f"Natrium cukup tinggi ({n['sodium_mg']:.0f} mg); jatah satu waktu makan sekitar {sodium_allot:.0f} mg.", "WHO / AHA Sodium")
            )
            watch.append(f"Natrium ({n['sodium_mg']:.0f} mg)")
    elif n["sodium_mg"] > 0.5 * targets["sodium_max_mg"]:
        findings.append(_f("info", f"Natrium tinggi ({n['sodium_mg']:.0f} mg), lebih dari separuh batas harian ({targets['sodium_max_mg']} mg).", "WHO Sodium"))
        watch.append(f"Natrium ({n['sodium_mg']:.0f} mg)")

    # 5. Kolesterol / lemak jenuh
    sat_allot = targets["sat_fat_max_g"] * share
    if "kolesterol" in conditions or "penyakit_jantung" in conditions:
        refs.add("AHA / PERKI Saturated Fat <= 7% Total Energy")
        if n["sat_fat"] > sat_allot * DANGER_RATIO:
            findings.append(_f("danger", f"Lemak jenuh sangat tinggi ({n['sat_fat']:.1f} g) untuk kolesterol/jantung; jatah sekitar {sat_allot:.1f} g.", "AHA / PERKI"))
            watch.append(f"Lemak jenuh ({n['sat_fat']:.1f} g)")
        elif n["sat_fat"] > sat_allot * WARN_RATIO:
            findings.append(_f("warn", f"Lemak jenuh cukup tinggi ({n['sat_fat']:.1f} g); jatah sekitar {sat_allot:.1f} g.", "AHA / PERKI"))
            watch.append(f"Lemak jenuh ({n['sat_fat']:.1f} g)")
    elif n["sat_fat"] > 0.5 * targets["sat_fat_max_g"]:
        findings.append(_f("info", f"Lemak jenuh tinggi ({n['sat_fat']:.1f} g).", "WHO Saturated Fat"))
        watch.append(f"Lemak jenuh ({n['sat_fat']:.1f} g)")

    # 6. Diabetes / gula (bedakan gula tambahan bila tersedia) & karbohidrat
    sugar_allot = targets["sugar_max_g"] * share
    sugar_eval_val = dish["added_sugar"] if dish["added_sugar"] is not None else n["sugar"]
    sugar_label = "Gula tambahan" if dish["added_sugar"] is not None else "Gula total"
    if "diabetes" in conditions or "prediabetes" in conditions:
        refs.add("WHO Free Sugars (2015) & PERKENI 2021")
        if sugar_eval_val > sugar_allot * DANGER_RATIO or n["sugar"] > sugar_allot * DANGER_RATIO * 1.4:
            findings.append(
                _f("danger", f"{sugar_label} sangat tinggi ({sugar_eval_val:.1f} g; gula total {n['sugar']:.1f} g) untuk diabetes; jatah sekitar {sugar_allot:.0f} g.", "PERKENI / WHO")
            )
            watch.append(f"{sugar_label} ({sugar_eval_val:.1f} g)")
        elif sugar_eval_val > sugar_allot * WARN_RATIO:
            findings.append(
                _f("warn", f"{sugar_label} cukup tinggi ({sugar_eval_val:.1f} g); jatah sekitar {sugar_allot:.0f} g.", "PERKENI / WHO")
            )
            watch.append(f"{sugar_label} ({sugar_eval_val:.1f} g)")
        if n["carbs"] > 75:
            findings.append(_f("danger", f"Karbohidrat sangat tinggi ({n['carbs']:.0f} g) untuk satu waktu makan.", "PERKENI 2021"))
            watch.append(f"Karbohidrat ({n['carbs']:.0f} g)")
        elif n["carbs"] > 60:
            findings.append(_f("warn", f"Karbohidrat tinggi ({n['carbs']:.0f} g); pertimbangkan mengurangi porsi karbohidrat.", "PERKENI 2021"))
            watch.append(f"Karbohidrat ({n['carbs']:.0f} g)")
    elif n["sugar"] > targets["sugar_max_g"] * 0.6:
        findings.append(_f("info", f"Gula total tinggi ({n['sugar']:.1f} g), mendekati batas harian ({targets['sugar_max_g']} g).", "WHO Free Sugars"))
        watch.append(f"Gula ({n['sugar']:.1f} g)")

    # 7. Kondisi tambahan: asam urat, GERD, ginjal kronis
    if "asam_urat" in conditions and any(k in dish["ingredients_text"] for k in _HIGH_PURINE_KEYWORDS):
        findings.append(_f("warn", "Bahan berpotensi mengandung purin sedang-tinggi; batasi porsi untuk penderita asam urat.", "Panduan Diet Rendah Purin"))
        refs.add("Panduan Diet Rendah Purin (Kemenkes RI)")
    if "gerd" in conditions and any(k in dish["ingredients_text"] for k in _GERD_TRIGGER_KEYWORDS):
        findings.append(_f("warn", "Makanan berpotensi memicu refluks asam lambung (berlemak/digoreng/asam/kafein/pedas). Perhatikan toleransi lambung.", "Panduan Diet GERD"))
        refs.add("ACG / Panduan Nutrisi GERD")
    if "ginjal_kronis" in conditions and n["protein"] > targets["protein_g"] * share * 1.5:
        findings.append(_f("warn", f"Protein ({n['protein']:.1f} g) cukup tinggi bagi diet ginjal kronis; sesuaikan dengan anjuran dokter/ahli gizi.", "KDIGO Nutrition Guideline"))
        refs.add("KDIGO CKD Nutrition Guideline")

    # 8. Evaluasi total konsumsi harian kumulatif (jika daily_consumed diberikan)
    if daily_consumed:
        proj_cal = float(daily_consumed.get("calories") or 0) + n["calories"]
        proj_sod = float(daily_consumed.get("sodium_mg") or 0) + n["sodium_mg"]
        proj_sug = float(daily_consumed.get("sugar") or 0) + n["sugar"]
        proj_sat = float(daily_consumed.get("sat_fat") or 0) + n["sat_fat"]
        if proj_sod > targets["sodium_max_mg"]:
            findings.append(_f("warn", f"Jika dikonsumsi, total natrium hari ini menjadi {proj_sod:.0f} mg (melebihi batas {targets['sodium_max_mg']} mg).", "Batas Kumulatif Harian"))
        if proj_sug > targets["sugar_max_g"]:
            findings.append(_f("warn", f"Jika dikonsumsi, total gula hari ini menjadi {proj_sug:.1f} g (melebihi batas {targets['sugar_max_g']} g).", "Batas Kumulatif Harian"))
        if proj_sat > targets["sat_fat_max_g"]:
            findings.append(_f("warn", f"Jika dikonsumsi, total lemak jenuh hari ini menjadi {proj_sat:.1f} g (melebihi batas {targets['sat_fat_max_g']} g).", "Batas Kumulatif Harian"))
        if proj_cal > targets["calories"] * 1.15 and ("turun_bb" in goals or "obesitas" in conditions):
            findings.append(_f("warn", f"Total kalori hari ini akan menjadi {proj_cal:.0f} kkal (di atas target {targets['calories']} kkal).", "Batas Kumulatif Harian"))

    # 9. Kalori & protein terhadap tujuan
    kcal_allot = targets["calories"] * share
    ratio = n["calories"] / kcal_allot if kcal_allot else 0.0
    if "turun_bb" in goals or "obesitas" in conditions:
        if ratio > 1.4:
            findings.append(_f("danger", f"Kalori {n['calories']:.0f} kkal jauh di atas jatah ({kcal_allot:.0f} kkal) untuk target penurunan berat badan.", "Target Energi Harian"))
            watch.append(f"Kalori ({n['calories']:.0f} kkal)")
        elif ratio > 1.0:
            findings.append(_f("warn", f"Kalori {n['calories']:.0f} kkal melebihi jatah ({kcal_allot:.0f} kkal) untuk target penurunan berat badan.", "Target Energi Harian"))
            watch.append(f"Kalori ({n['calories']:.0f} kkal)")
        else:
            findings.append(_f("ok", f"Kalori {n['calories']:.0f} kkal masih dalam jatah ({kcal_allot:.0f} kkal).", "Target Energi Harian"))
    if "naik_bb" in goals and ratio < 0.5:
        findings.append(_f("info", f"Kalori rendah ({n['calories']:.0f} kkal) untuk target menaikkan berat badan; tambahkan pendamping bergizi.", "Target Energi Harian"))

    protein_allot = targets["protein_g"] * share
    if "otot" in goals or "naik_bb" in goals:
        if n["protein"] >= 0.8 * protein_allot:
            findings.append(_f("ok", f"Protein {n['protein']:.1f} g mendukung target otot (jatah sekitar {protein_allot:.0f} g).", "Target Protein"))
        elif n["protein"] < 0.4 * protein_allot:
            findings.append(_f("warn", f"Protein rendah ({n['protein']:.1f} g) untuk target otot; tambahkan sumber protein (jatah sekitar {protein_allot:.0f} g).", "Target Protein"))
        else:
            findings.append(_f("info", f"Protein {n['protein']:.1f} g; dapat ditambah pendamping protein (jatah sekitar {protein_allot:.0f} g).", "Target Protein"))

    if n["fiber"] >= 5:
        findings.append(_f("ok", f"Serat baik ({n['fiber']:.1f} g) mendukung kesehatan pencernaan dan rasa kenyang.", "AKG Serat"))
    if n["protein"] >= 20:
        findings.append(_f("ok", f"Sumber protein tinggi ({n['protein']:.1f} g).", "AKG Protein"))

    # Rekomendasi porsi bila melebihi jatah tetapi tidak hard-blocked
    portion_rec = ""
    if not hard_blocked and kcal_allot > 0 and n["calories"] > kcal_allot * 1.15:
        suggested = max(0.5, round((kcal_allot / n["calories"]) * 4) / 4)
        portion_rec = f"Pertimbangkan porsi sekitar {suggested:g}x agar mendekati jatah ~{kcal_allot:.0f} kkal."

    levels = [f["level"] for f in findings]
    if "danger" in levels:
        verdict = "tidak_sesuai"
    elif uncertain and "warn" in levels and not any(f["level"] == "ok" for f in findings):
        verdict = "tidak_dapat_dipastikan"
    elif uncertain and dish["missing_ingredients"] and user_allergies:
        verdict = "tidak_dapat_dipastikan"
    elif "warn" in levels:
        verdict = "perhatikan"
    else:
        verdict = "sesuai"

    if targets.get("safety_mode") in ("pediatric_education", "clinical_caution"):
        health_warnings.append("Profil Anda berada pada mode kehati-hatian klinis/edukasi. Verifikasi anjuran porsi dengan tenaga kesehatan.")

    uncertainty = "tinggi" if (uncertain or dish["low_confidence_data"]) else ("sedang" if dish["missing_ingredients"] else "rendah")
    score = max(0, 100 - 45 * levels.count("danger") - 15 * levels.count("warn") - 3 * levels.count("info"))

    return {
        "verdict": verdict,
        "label": VERDICTS[verdict],
        "findings": findings,
        "score": score,
        "nutrients": n,
        "added_sugar": dish["added_sugar"],
        "allergens": dish["allergens"],
        "may_contain": dish["may_contain"],
        "kcal_allotment": round(kcal_allot),
        "nutrients_to_watch": watch,
        "rule_references": sorted(refs) or ["Kemenkes RI PMK 28/2019 (AKG) & WHO Nutrition Guidelines"],
        "uncertainty_level": uncertainty,
        "portion_recommendation": portion_rec,
        "health_warnings": health_warnings,
        "hard_blocked": hard_blocked,
    }
