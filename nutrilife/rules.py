"""Rule-based nutrition system: memeriksa kesesuaian makanan/hidangan terhadap profil pengguna."""
from __future__ import annotations

from .config import DEFAULT_MEAL_SHARE, MEAL_SHARE
from .foods import NUTRIENTS, allergen_labels

VERDICTS = {
    "sesuai": "Sesuai dengan kebutuhan Anda",
    "perhatikan": "Perlu memperhatikan porsi atau kandungan tertentu",
    "tidak_sesuai": "Tidak sesuai dengan batasan atau pantangan Anda",
}

WARN_RATIO = 1.0      # melebihi jatah per waktu makan
DANGER_RATIO = 1.7    # jauh melebihi jatah per waktu makan


def combine(items: list[tuple[dict, float]]) -> dict:
    """Gabungkan beberapa makanan (food, pengali porsi) menjadi satu hidangan."""
    total = {n: 0.0 for n in NUTRIENTS}
    allergens: set[str] = set()
    may_contain: set[str] = set()
    vegetarian = True
    for food, mult in items:
        for n in NUTRIENTS:
            total[n] += float(food[n]) * mult
        allergens.update(food["allergens"])
        may_contain.update(food["may_contain"])
        vegetarian = vegetarian and bool(food["vegetarian"])
    total = {k: round(v, 1) for k, v in total.items()}
    return {
        "nutrients": total,
        "allergens": sorted(allergens),
        "may_contain": sorted(may_contain - allergens),
        "vegetarian": vegetarian,
    }


def _f(level: str, text: str) -> dict:
    return {"level": level, "text": text}


def evaluate(items: list[tuple[dict, float]], profile: dict, targets: dict, meal: str | None = None) -> dict:
    """Mengembalikan {verdict, label, findings, score, nutrients, ...}.

    Ambang dihitung sebagai jatah per waktu makan dari target harian (`targets`)."""
    dish = combine(items)
    n = dish["nutrients"]
    share = MEAL_SHARE.get(meal, DEFAULT_MEAL_SHARE)
    labels = allergen_labels()
    conditions = set(profile.get("conditions") or [])
    goals = set(profile.get("goals") or [])
    user_allergies = set(profile.get("allergies") or [])
    findings: list[dict] = []

    # Alergi
    hit = sorted(user_allergies & set(dish["allergens"]))
    for a in hit:
        findings.append(_f("danger", f"ALERGEN TERDETEKSI: mengandung {labels.get(a, a).lower()}. Hindari makanan ini."))
    maybe = sorted(user_allergies & set(dish["may_contain"]))
    for a in maybe:
        findings.append(_f("warn", f"Berpotensi mengandung {labels.get(a, a).lower()} (komposisi bervariasi / kontaminasi silang). Pastikan lewat label atau penjual."))
    if user_allergies and not hit and not maybe:
        findings.append(_f("ok", "Tidak ada alergen profil Anda pada data komposisi. Tetap verifikasi lewat label bahan."))

    # Preferensi
    if profile.get("vegetarian") and not dish["vegetarian"]:
        findings.append(_f("warn", "Mengandung bahan hewani, tidak sesuai preferensi vegetarian."))

    # Hipertensi / natrium
    sodium_allot = targets["sodium_max_mg"] * share
    if "hipertensi" in conditions:
        if n["sodium_mg"] > sodium_allot * DANGER_RATIO:
            findings.append(_f("danger", f"Natrium sangat tinggi ({n['sodium_mg']:.0f} mg) untuk hipertensi; jatah satu waktu makan sekitar {sodium_allot:.0f} mg."))
        elif n["sodium_mg"] > sodium_allot * WARN_RATIO:
            findings.append(_f("warn", f"Natrium cukup tinggi ({n['sodium_mg']:.0f} mg); jatah satu waktu makan sekitar {sodium_allot:.0f} mg."))
    elif n["sodium_mg"] > 0.5 * targets["sodium_max_mg"]:
        findings.append(_f("info", f"Natrium tinggi ({n['sodium_mg']:.0f} mg), lebih dari separuh batas harian."))

    # Kolesterol / lemak jenuh
    sat_allot = targets["sat_fat_max_g"] * share
    if "kolesterol" in conditions:
        if n["sat_fat"] > sat_allot * DANGER_RATIO:
            findings.append(_f("danger", f"Lemak jenuh sangat tinggi ({n['sat_fat']:.1f} g) untuk kolesterol tinggi; jatah sekitar {sat_allot:.1f} g."))
        elif n["sat_fat"] > sat_allot * WARN_RATIO:
            findings.append(_f("warn", f"Lemak jenuh cukup tinggi ({n['sat_fat']:.1f} g); jatah sekitar {sat_allot:.1f} g."))
    elif n["sat_fat"] > 0.5 * targets["sat_fat_max_g"]:
        findings.append(_f("info", f"Lemak jenuh tinggi ({n['sat_fat']:.1f} g)."))

    # Diabetes / gula & karbohidrat
    sugar_allot = targets["sugar_max_g"] * share
    if "diabetes" in conditions:
        if n["sugar"] > sugar_allot * DANGER_RATIO:
            findings.append(_f("danger", f"Gula sangat tinggi ({n['sugar']:.0f} g) untuk diabetes; jatah sekitar {sugar_allot:.0f} g."))
        elif n["sugar"] > sugar_allot * WARN_RATIO:
            findings.append(_f("warn", f"Gula cukup tinggi ({n['sugar']:.0f} g); jatah sekitar {sugar_allot:.0f} g."))
        if n["carbs"] > 75:
            findings.append(_f("danger", f"Karbohidrat sangat tinggi ({n['carbs']:.0f} g) untuk satu waktu makan."))
        elif n["carbs"] > 60:
            findings.append(_f("warn", f"Karbohidrat tinggi ({n['carbs']:.0f} g); pertimbangkan mengurangi porsi nasi/mie."))
    elif n["sugar"] > targets["sugar_max_g"] * 0.6:
        findings.append(_f("info", f"Gula tinggi ({n['sugar']:.0f} g), mendekati batas harian."))

    # Kalori vs tujuan
    kcal_allot = targets["calories"] * share
    ratio = n["calories"] / kcal_allot if kcal_allot else 0
    if goals & {"turun_bb"} or "obesitas" in conditions:
        if ratio > 1.4:
            findings.append(_f("danger", f"Kalori {n['calories']:.0f} kkal jauh di atas jatah ({kcal_allot:.0f} kkal) untuk target penurunan berat badan."))
        elif ratio > 1.0:
            findings.append(_f("warn", f"Kalori {n['calories']:.0f} kkal melebihi jatah ({kcal_allot:.0f} kkal) untuk target penurunan berat badan."))
        else:
            findings.append(_f("ok", f"Kalori {n['calories']:.0f} kkal masih dalam jatah ({kcal_allot:.0f} kkal)."))
    if "naik_bb" in goals and ratio < 0.5:
        findings.append(_f("info", f"Kalori rendah ({n['calories']:.0f} kkal) untuk target menaikkan berat badan; tambahkan pendamping."))

    # Protein untuk otot
    protein_allot = targets["protein_g"] * share
    if "otot" in goals or "naik_bb" in goals:
        if n["protein"] >= 0.8 * protein_allot:
            findings.append(_f("ok", f"Protein {n['protein']:.0f} g mendukung target otot (jatah sekitar {protein_allot:.0f} g)."))
        elif n["protein"] < 0.4 * protein_allot:
            findings.append(_f("warn", f"Protein rendah ({n['protein']:.0f} g) untuk target otot; tambahkan lauk protein (jatah sekitar {protein_allot:.0f} g)."))
        else:
            findings.append(_f("info", f"Protein {n['protein']:.0f} g; masih bisa ditambah (jatah sekitar {protein_allot:.0f} g)."))

    # Nilai positif umum
    if n["fiber"] >= 5:
        findings.append(_f("ok", f"Serat tinggi ({n['fiber']:.1f} g)."))
    if n["protein"] >= 20:
        findings.append(_f("ok", f"Sumber protein baik ({n['protein']:.0f} g)."))

    levels = [f["level"] for f in findings]
    if "danger" in levels:
        verdict = "tidak_sesuai"
    elif "warn" in levels:
        verdict = "perhatikan"
    else:
        verdict = "sesuai"
    score = max(0, 100 - 45 * levels.count("danger") - 15 * levels.count("warn") - 3 * levels.count("info"))

    return {
        "verdict": verdict,
        "label": VERDICTS[verdict],
        "findings": findings,
        "score": score,
        "nutrients": n,
        "allergens": dish["allergens"],
        "may_contain": dish["may_contain"],
        "kcal_allotment": round(kcal_allot),
    }
