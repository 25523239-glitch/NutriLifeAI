"""Personalized Recipe Generator.

Aturan kejujuran & keselamatan:
- Seluruh angka gizi resep DIHITUNG 100% dari bahan pada Nutrition Data Engine (`foods.py`),
  TIDAK PERNAH dikarang.
- Seluruh kombinasi bahan resep divalidasi melalui Nutrition Safety Engine (`rules.evaluate`).
- Mendukung substitusi bahan aman (alergi/halal/vegan/anggaran), filter waktu masak & peralatan.
"""
from __future__ import annotations

import math
from typing import Any

from .foods import get_food
from .recommender import _effective_price, _safe_for_user
from .rules import evaluate

# Template resep rumahan Indonesia berbasis ID bahan terverifikasi di foods.csv
RECIPE_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "tpl_bowl_ayam_brokoli",
        "name": "Bowl Nasi Merah, Dada Ayam Panggang & Brokoli",
        "prep_minutes": 25,
        "equipment": ["kompor", "rice_cooker"],
        "ingredients": [("nasi_merah", 1.0), ("dada_ayam_panggang", 1.0), ("brokoli_kukus", 1.0)],
        "steps": [
            "Masak beras merah menggunakan rice cooker hingga matang pulen.",
            "Lumuri dada ayam dengan bawang putih cincang, lada, dan sedikit garam, lalu panggang 6-8 menit per sisi.",
            "Kukus brokoli 4-5 menit agar tetap renyah dan menjaga vitamin C.",
            "Sajikan hangat dalam satu mangkuk seimbang.",
        ],
    },
    {
        "id": "tpl_tumis_tempe_tahu_bayam",
        "name": "Menu Nabati Hemat: Nasi Merah, Tempe Kukus, Tahu & Sayur Bayam",
        "prep_minutes": 20,
        "equipment": ["kompor", "rice_cooker"],
        "ingredients": [("nasi_merah", 1.0), ("tempe_kukus", 1.0), ("tahu_kukus", 1.0), ("sayur_bayam", 1.0)],
        "steps": [
            "Kukus potongan tempe dan tahu dengan sedikit bawang putih dan ketumbar selama 12 menit.",
            "Didihkan air bersama bawang merah dan temu kunci, masukkan bayam 2 menit hingga layu segar.",
            "Sajikan bersama nasi merah hangat.",
        ],
    },
    {
        "id": "tpl_oat_pisang_yogurt",
        "name": "Overnight Oats Pisang, Yogurt & Biji Chia (Tanpa Masak)",
        "prep_minutes": 10,
        "equipment": ["tanpa_masak"],
        "ingredients": [("oatmeal", 1.0), ("yogurt_plain", 1.0), ("pisang", 1.0), ("biji_chia", 1.0)],
        "steps": [
            "Campurkan oat, yogurt plain, dan biji chia dalam wadah tertutup.",
            "Simpan di kulkas minimal 2 jam atau semalaman (atau seduh oat air hangat untuk versi cepat).",
            "Tambahkan irisan pisang segar sebelum disantap.",
        ],
    },
    {
        "id": "tpl_telur_orak_arik_tomat",
        "name": "Orak-Arik Telur, Tahu & Tomat Cepat (Anak Kos)",
        "prep_minutes": 15,
        "equipment": ["kompor"],
        "ingredients": [("nasi_putih", 1.0), ("telur_dadar", 1.5), ("tahu_kukus", 1.0), ("tomat_segar", 1.0)],
        "steps": [
            "Hancurkan tahu putih dan potong dadu tomat segar.",
            "Tumis bawang putih dengan 1 sdt minyak, masukkan tahu dan kocokan telur lalu orak-arik matang.",
            "Masukkan tomat di akhir agar tetap segar; sajikan dengan nasi hangat.",
        ],
    },
    {
        "id": "tpl_ikan_kembung_buncis",
        "name": "Ikan Kembung Kukus Jahe, Tumis Buncis & Kentang Rebus",
        "prep_minutes": 30,
        "equipment": ["kompor"],
        "ingredients": [("kentang_rebus", 1.0), ("ikan_kembung_kukus", 1.0), ("tumis_buncis", 1.0)],
        "steps": [
            "Bersihkan ikan kembung, beri perasan jeruk nipis, irisan jahe, dan serai lalu kukus 15 menit.",
            "Rebus kentang berkulit hingga empuk.",
            "Tumis buncis dan wortel dengan bawang putih dan sedikit minyak selama 4 menit.",
        ],
    },
    {
        "id": "tpl_smoothie_vegan_energi",
        "name": "Smoothie Energi Pisang, Susu Kedelai & Biji Chia",
        "prep_minutes": 5,
        "equipment": ["blender", "tanpa_masak"],
        "ingredients": [("pisang", 1.0), ("susu_kedelai_tawar", 1.0), ("biji_chia", 1.0)],
        "steps": [
            "Masukkan pisang matang, susu kedelai tanpa gula, dan biji chia ke dalam blender.",
            "Haluskan 30-45 detik hingga lembut; tambahkan es batu bila suka.",
            "Sajikan segera sebagai sarapan cepat atau camilan pra-latihan.",
        ],
    },
    {
        "id": "tpl_airfryer_tempe_ubi",
        "name": "Ubi Rebus, Tempe Panggang Air Fryer & Lalapan Segar",
        "prep_minutes": 20,
        "equipment": ["air_fryer", "kompor"],
        "ingredients": [("ubi_rebus", 1.0), ("tempe_panggang_airfryer", 1.25), ("lalapan_segar", 1.0), ("alpukat", 0.5)],
        "steps": [
            "Marinasi potongan tempe dengan bawang putih dan ketumbar lalu panggang di air fryer 180C selama 12 menit.",
            "Rebus/kukus ubi jalar hingga empuk.",
            "Sajikan bersama lalapan segar dan irisan alpukat sebagai sumber lemak sehat.",
        ],
    },
    {
        "id": "tpl_nasi_tuna_pakcoy",
        "name": "Nasi Merah Tuna Kukus & Tumis Pakcoy Bawang Putih",
        "prep_minutes": 20,
        "equipment": ["kompor", "rice_cooker"],
        "ingredients": [("nasi_merah", 1.0), ("ikan_tuna_kukus", 1.0), ("tumis_pakcoy", 1.0)],
        "steps": [
            "Kukus fillet tuna dengan jahe dan sedikit jeruk nipis selama 12 menit lalu suwir kasar.",
            "Tumis pakcoy cepat dengan bawang putih selama 2-3 menit agar tetap renyah.",
            "Sajikan di atas nasi merah hangat.",
        ],
    },
    {
        "id": "tpl_salad_kacang_merah_quinoa",
        "name": "Salad Hangat Quinoa, Kacang Merah, Brokoli & Alpukat (Bebas Alergen Umum)",
        "prep_minutes": 25,
        "equipment": ["kompor"],
        "ingredients": [("quinoa_matang", 1.0), ("kacang_merah_rebus", 1.0), ("brokoli_kukus", 1.0), ("alpukat", 0.5)],
        "steps": [
            "Bilas quinoa dan rebus dengan air 2:1 selama 15 menit hingga mekar.",
            "Campurkan quinoa hangat bersama kacang merah rebus, brokoli kukus, dan potongan alpukat.",
            "Tambahkan perasan jeruk nipis dan lada hitam sesuai selera.",
        ],
    },
]

# Peta substitusi bahan aman untuk intoleransi/alergi/preferensi
SAFE_SUBSTITUTIONS: dict[str, list[str]] = {
    "nasi_putih": ["nasi_merah", "kentang_rebus", "ubi_rebus", "quinoa_matang"],
    "nasi_merah": ["quinoa_matang", "kentang_rebus", "ubi_rebus", "nasi_putih"],
    "dada_ayam_panggang": ["tempe_kukus", "tahu_kukus", "ikan_kembung_kukus", "kacang_merah_rebus"],
    "ikan_kembung_kukus": ["dada_ayam_panggang", "tempe_kukus", "kacang_merah_rebus"],
    "ikan_tuna_kukus": ["dada_ayam_panggang", "tempe_kukus", "kacang_merah_rebus"],
    "telur_dadar": ["tahu_kukus", "tempe_kukus", "kacang_merah_rebus"],
    "tempe_kukus": ["kacang_merah_rebus", "dada_ayam_panggang", "telur_rebus"],
    "tahu_kukus": ["kacang_merah_rebus", "putih_telur_rebus", "dada_ayam_rebus"],
    "yogurt_plain": ["susu_kedelai_tawar", "susu_oat_tawar", "susu_almond_tawar"],
    "susu_kedelai_tawar": ["susu_oat_tawar", "susu_almond_tawar", "susu_lowfat"],
    "oatmeal": ["ubi_rebus", "quinoa_matang", "nasi_merah"],
}


def _resolve_safe_ingredient(
    food_id: str,
    profile: dict,
    *,
    user_id: int | None = None,
    strict_allergen: bool = False,
) -> tuple[dict | None, str | None]:
    """Kembalikan bahan asli jika aman, atau substitusi aman pertama beserta catatan penggantian."""
    try:
        orig = get_food(food_id, user_id=user_id)
    except KeyError:
        return None, None
    if _safe_for_user(orig, profile, strict_allergen=strict_allergen):
        return orig, None
    for sub_id in SAFE_SUBSTITUTIONS.get(food_id, []):
        try:
            cand = get_food(sub_id, user_id=user_id)
        except KeyError:
            continue
        if _safe_for_user(cand, profile, strict_allergen=strict_allergen):
            return cand, f"{orig['name']} diganti {cand['name']} sesuai profil keamanan Anda"
    return None, None


def generate_recipes(
    profile: dict,
    targets: dict,
    *,
    user_id: int | None = None,
    available_ingredients: list[str] | None = None,
    max_minutes: int = 45,
    max_budget_per_serving: int | None = None,
    servings: int = 1,
    equipment: list[str] | None = None,
    strict_allergen: bool = False,
    user_prices: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Hasilkan daftar resep personal dengan nutrisi terhitung dari DB & lolos Safety Engine."""
    servings = max(1, min(int(servings), 10))
    avail = [a.strip().lower() for a in (available_ingredients or profile.get("available_ingredients") or []) if a.strip()]
    user_equip = set(equipment or profile.get("cooking_equipment") or [])

    results: list[dict[str, Any]] = []
    for tpl in RECIPE_TEMPLATES:
        if tpl["prep_minutes"] > max_minutes:
            continue
        if user_equip and set(tpl["equipment"]).isdisjoint(user_equip) and "tanpa_masak" not in tpl["equipment"]:
            continue

        resolved_parts: list[tuple[dict, float]] = []
        sub_notes: list[str] = []
        ok = True
        for fid, mult in tpl["ingredients"]:
            food_item, note = _resolve_safe_ingredient(fid, profile, user_id=user_id, strict_allergen=strict_allergen)
            if food_item is None:
                ok = False
                break
            resolved_parts.append((food_item, mult))
            if note:
                sub_notes.append(note)
        if not ok or not resolved_parts:
            continue

        # Evaluasi kombinasi lengkap per 1 porsi lewat Nutrition Safety Engine
        ev = evaluate(resolved_parts, profile, targets, "makan_siang", strict_allergen=strict_allergen)
        if ev["verdict"] == "tidak_sesuai" or ev["hard_blocked"]:
            continue

        costs = []
        ing_rows = []
        matched_avail = 0
        for f, m in resolved_parts:
            p = _effective_price(f, user_prices)
            if p is not None:
                costs.append(int(round(p * m)))
            grams_total = round(float(f["portion_g"]) * m * servings, 1)
            ing_rows.append({
                "food_id": f["id"],
                "food_name": f["name"],
                "portion_mult": round(m * servings, 2),
                "grams": grams_total,
                "portion_desc": f["portion_desc"],
            })
            if avail and any(a in f["name"].lower() or a in f.get("ingredients", "").lower() for a in avail):
                matched_avail += 1

        est_cost_serving = sum(costs) if costs else None
        if max_budget_per_serving and est_cost_serving and est_cost_serving > max_budget_per_serving:
            continue

        alt_suggestions = []
        for f, _ in resolved_parts:
            subs = [s for s in SAFE_SUBSTITUTIONS.get(f["id"], []) if s != f["id"]]
            if subs:
                try:
                    sub_food = get_food(subs[0], user_id=user_id)
                    if _safe_for_user(sub_food, profile, strict_allergen=strict_allergen):
                        alt_suggestions.append(f"{f['name']} dapat diganti {sub_food['name']}")
                except KeyError:
                    pass

        results.append({
            "id": tpl["id"],
            "name": tpl["name"],
            "servings": servings,
            "prep_minutes": tpl["prep_minutes"],
            "equipment": ", ".join(tpl["equipment"]),
            "ingredients": ing_rows,
            "parts_per_serving": resolved_parts,
            "steps": tpl["steps"],
            "nutrition_per_serving": ev["nutrients"],
            "assessment": ev,
            "allergens": ev["allergens"],
            "may_contain": ev["may_contain"],
            "estimated_cost_per_serving_idr": est_cost_serving,
            "estimated_total_cost_idr": est_cost_serving * servings if est_cost_serving is not None else None,
            "substitutions_applied": sub_notes,
            "alternative_ingredients": alt_suggestions[:3],
            "available_matches": matched_avail,
            "ref_per_serving": ",".join(f"{f['id']}:{m:g}" for f, m in resolved_parts),
        })

    # Urutkan berdasar kecocokan bahan tersedia, lalu skor keamanan gizi
    results.sort(key=lambda r: (r["available_matches"], r["assessment"]["score"]), reverse=True)
    return results


def build_custom_recipe(
    name: str,
    ingredient_pairs: list[tuple[str, float]],
    servings: int,
    steps: list[str],
    profile: dict,
    targets: dict,
    *,
    user_id: int | None = None,
    prep_minutes: int = 20,
    equipment: str = "kompor",
    strict_allergen: bool = True,
) -> dict[str, Any]:
    """Bangun resep kustom pengguna: gizi per porsi dihitung murni dari database bahan."""
    servings = max(1, int(servings))
    parts_per_serving: list[tuple[dict, float]] = []
    ing_rows = []
    costs = []
    for fid, total_mult in ingredient_pairs:
        f = get_food(fid, user_id=user_id)
        per_serv_mult = float(total_mult) / servings
        parts_per_serving.append((f, per_serv_mult))
        ing_rows.append({
            "food_id": f["id"],
            "food_name": f["name"],
            "portion_mult": round(float(total_mult), 2),
            "grams": round(float(f["portion_g"]) * float(total_mult), 1),
        })
        p = f.get("price_idr")
        if p is not None and not (isinstance(p, float) and math.isnan(p)):
            costs.append(int(round(float(p) * float(total_mult))))

    ev = evaluate(parts_per_serving, profile, targets, "makan_siang", strict_allergen=strict_allergen)
    return {
        "name": name.strip(),
        "servings": servings,
        "prep_minutes": prep_minutes,
        "equipment": equipment,
        "ingredients": ing_rows,
        "steps": [s.strip() for s in steps if s.strip()],
        "nutrition_per_serving": ev["nutrients"],
        "assessment": ev,
        "allergens": ev["allergens"],
        "estimated_total_cost_idr": sum(costs) if costs else None,
        "parts_per_serving": parts_per_serving,
    }
