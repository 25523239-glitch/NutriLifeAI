"""Hybrid Personalized Food Recommendation System.

Urutan eksekusi (Safety-First):
1. Hard Safety Filtering: alergi, kontaminasi silang (mode ketat), vegan/vegetarian, halal,
   pantangan kustom, item disembunyikan, dan pelanggaran `hard_blocked` / `tidak_sesuai`.
   Feedback pengguna TIDAK PERNAH dapat menimpa aturan keamanan.
2. Hybrid Scoring: skor keamanan gizi + kecocokan sisa kebutuhan harian / konteks olahraga
   + tujuan kesehatan + anggaran + kecocokan bahan tersedia + pembelajaran preferensi
   (like/dislike/favorit) + penalti pengulangan (variasi menu).
3. Explainability: setiap rekomendasi menyertakan alasan yang jelas bagi pengguna.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from .config import DEFAULT_MEAL_SHARE, MEAL_SHARE
from .foods import NUTRIENTS, load_foods
from .rules import evaluate


def _safe_for_user(
    food: dict,
    profile: dict,
    *,
    strict_allergen: bool = False,
) -> bool:
    user_allergies = set(profile.get("allergies") or [])
    if user_allergies & set(food.get("allergens") or []):
        return False
    if strict_allergen and (user_allergies & set(food.get("may_contain") or [])):
        return False
    if profile.get("vegan") and not food.get("vegan", False):
        return False
    if profile.get("vegetarian") and not food.get("vegetarian", False):
        return False
    if profile.get("halal_only") and food.get("halal_status") not in ("halal_umum", "halal_terverifikasi"):
        return False
    restrictions = [str(r).strip().lower() for r in (profile.get("restrictions") or []) if str(r).strip()]
    if restrictions:
        hay = f"{food.get('name', '')} {food.get('ingredients', '')}".lower()
        if any(kw in hay for kw in restrictions):
            return False
    return True


def _effective_price(food: dict, user_prices: dict[str, int] | None = None) -> int | None:
    if user_prices and food["id"] in user_prices:
        return int(user_prices[food["id"]])
    p = food.get("price_idr")
    return int(p) if p is not None and not (isinstance(p, float) and np.isnan(p)) else None


def _goal_and_context_score(
    food: dict,
    profile: dict,
    targets: dict,
    meal: str | None,
    *,
    remaining_nutrients: dict[str, float] | None = None,
    context: str | None = None,
    max_budget_idr: int | None = None,
    user_prices: dict[str, int] | None = None,
    available_ingredients: list[str] | None = None,
    feedback: dict[str, str] | None = None,
    favorites: set[str] | None = None,
    recent_ids: list[str] | None = None,
) -> tuple[float, list[str]]:
    goals = set(profile.get("goals") or [])
    conditions = set(profile.get("conditions") or [])
    share = MEAL_SHARE.get(meal, DEFAULT_MEAL_SHARE)
    allot = targets["calories"] * share
    if remaining_nutrients and remaining_nutrients.get("calories", 0) > 100:
        allot = min(allot, max(remaining_nutrients["calories"], 150.0))

    kcal = float(food["calories"])
    prot = float(food["protein"])
    carbs = float(food["carbs"])
    fat = float(food["fat"])
    fiber = float(food["fiber"])
    sugar = float(food["sugar"])
    reasons: list[str] = []

    fit = max(0.0, 1.0 - abs(kcal - 0.75 * allot) / max(allot, 1.0))
    score = 35.0 * fit
    if fit >= 0.65:
        reasons.append(f"Kalori ({kcal:.0f} kkal) proporsional dengan jatah waktu makan (~{allot:.0f} kkal)")

    protein_density = prot / max(kcal, 1.0) * 100.0
    if goals & {"otot", "naik_bb"}:
        score += min(protein_density, 18.0) * 1.8
        if prot >= 18:
            reasons.append(f"Tinggi protein ({prot:.1f} g) mendukung pemulihan dan massa otot")
    if "turun_bb" in goals or "obesitas" in conditions:
        score += min(protein_density, 18.0) * 1.3 + min(fiber, 8.0) * 2.4
        score -= max(0.0, fat - 12.0) * 1.0
        if fiber >= 4:
            reasons.append(f"Kaya serat ({fiber:.1f} g) membantu kenyang lebih lama")
    if "naik_bb" in goals:
        score += min(kcal / max(allot, 1.0), 1.2) * 10.0
    if goals & {"bugar", "pola_sehat", "pantau_nutrisi", "jaga_kesehatan"}:
        score += min(fiber, 8.0) * 1.8 - sugar * 0.35

    # Sisa protein harian
    if remaining_nutrients and remaining_nutrients.get("protein", 0) >= 25 and prot >= 15:
        score += 8.0
        reasons.append("Membantu menutup sisa kebutuhan protein hari ini")

    # Konteks olahraga khusus
    if context == "pre_workout":
        if carbs >= 20 and fat <= 9 and kcal <= 420:
            score += 22.0
            reasons.append(f"Karbohidrat mudah cerna ({carbs:.0f} g) dengan lemak rendah cocok 1-3 jam sebelum latihan")
        else:
            score -= 18.0
    elif context == "post_workout":
        if prot >= 15:
            score += 24.0
            reasons.append(f"Protein {prot:.1f} g mendukung pemulihan otot pasca latihan")
        else:
            score -= 20.0

    # Anggaran
    price = _effective_price(food, user_prices)
    if max_budget_idr is not None and price is not None:
        if price <= max_budget_idr:
            score += 8.0
            reasons.append(f"Sesuai anggaran (estimasi Rp {price:,})")
        else:
            score -= 18.0

    # Kecocokan bahan yang tersedia di rumah
    avail = [a.strip().lower() for a in (available_ingredients or []) if a.strip()]
    if avail:
        ing_text = f"{food.get('name', '')} {food.get('ingredients', '')}".lower()
        hits = [a for a in avail if a in ing_text]
        if hits:
            score += min(len(hits) * 8.0, 20.0)
            reasons.append(f"Memanfaatkan bahan tersedia: {', '.join(hits[:3])}")

    # Pembelajaran preferensi (tidak pernah menimpa hard safety!)
    fid = food["id"]
    if favorites and fid in favorites:
        score += 9.0
        reasons.append("Termasuk daftar makanan favorit Anda")
    if feedback and fid in feedback:
        fb = feedback[fid]
        if fb == "like":
            score += 10.0
            reasons.append("Sesuai preferensi yang Anda sukai")
        elif fb == "dislike":
            score -= 22.0
        elif fb == "too_expensive":
            score -= 16.0
        elif fb == "unavailable":
            score -= 20.0

    # Variasi menu (kurangi skor bila baru saja dikonsumsi)
    if recent_ids and fid in recent_ids[:5]:
        score -= 8.0

    if not reasons:
        reasons.append(f"Lolos seluruh filter keamanan profil ({food['category']})")
    return score, reasons[:3]


def recommend(
    profile: dict,
    targets: dict,
    meal: str | None = None,
    top_n: int = 8,
    exclude_ids: set[str] | None = None,
    *,
    user_id: int | None = None,
    strict_allergen: bool = False,
    daily_consumed: dict[str, float] | None = None,
    context: str | None = None,
    max_budget_idr: int | None = None,
    user_prices: dict[str, int] | None = None,
    available_ingredients: list[str] | None = None,
    feedback: dict[str, str] | None = None,
    favorites: set[str] | None = None,
    recent_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Daftar rekomendasi makanan personal yang aman dan dapat dijelaskan."""
    exclude_ids = set(exclude_ids or set())
    if feedback:
        exclude_ids.update(fid for fid, fb in feedback.items() if fb == "hide")

    remaining = None
    if daily_consumed:
        remaining = {
            "calories": max(0.0, targets["calories"] - float(daily_consumed.get("calories") or 0)),
            "protein": max(0.0, targets["protein_g"] - float(daily_consumed.get("protein") or 0)),
        }

    out: list[dict[str, Any]] = []
    df = load_foods(user_id=user_id)
    for fid, row in df.iterrows():
        food = row.to_dict()
        # Exclude pure raw condiments/oils from standalone meal recommendations
        if food["category"] == "Bahan makanan" and meal in ("sarapan", "makan_siang", "makan_malam"):
            continue
        if fid in exclude_ids:
            continue
        # STAGE 1: Hard safety filtering FIRST
        if not _safe_for_user(food, profile, strict_allergen=strict_allergen):
            continue
        if meal and meal not in food["meals"]:
            continue
        assessment = evaluate(
            [(food, 1.0)],
            profile,
            targets,
            meal,
            daily_consumed=daily_consumed,
            strict_allergen=strict_allergen,
        )
        if assessment["verdict"] == "tidak_sesuai" or assessment["hard_blocked"]:
            continue
        if strict_allergen and assessment["verdict"] == "tidak_dapat_dipastikan":
            continue

        # Budget hard filter when explicitly requested
        price = _effective_price(food, user_prices)
        if max_budget_idr is not None and price is not None and price > max_budget_idr * 1.25:
            continue

        # STAGE 2: Hybrid personalized scoring + explanation
        g_score, reasons = _goal_and_context_score(
            food,
            profile,
            targets,
            meal,
            remaining_nutrients=remaining,
            context=context,
            max_budget_idr=max_budget_idr,
            user_prices=user_prices,
            available_ingredients=available_ingredients or profile.get("available_ingredients"),
            feedback=feedback,
            favorites=favorites,
            recent_ids=recent_ids,
        )
        total_score = assessment["score"] * 0.55 + g_score
        out.append({
            "food": food,
            "assessment": assessment,
            "score": round(total_score, 1),
            "reasons": reasons,
            "effective_price_idr": price,
        })

    out.sort(key=lambda r: r["score"], reverse=True)
    return out[:top_n]


def _vector(food: dict) -> np.ndarray:
    return np.array([float(food[n]) for n in NUTRIENTS], dtype=np.float64)


def alternatives(
    food_id: str,
    profile: dict,
    targets: dict,
    meal: str | None = None,
    top_n: int = 5,
    *,
    user_id: int | None = None,
    strict_allergen: bool = False,
) -> list[dict[str, Any]]:
    """Alternatif makanan yang mirip peran & profil gizinya tetapi lebih aman dan sesuai."""
    df = load_foods(user_id=user_id)
    if food_id not in df.index:
        return []
    base = df.loc[food_id].to_dict()
    base_eval = evaluate([(base, 1.0)], profile, targets, meal, strict_allergen=strict_allergen)

    mat = np.vstack([_vector(r.to_dict()) for _, r in df.iterrows()])
    scale = mat.max(axis=0)
    scale[scale == 0] = 1.0
    base_vec = _vector(base) / scale

    out: list[dict[str, Any]] = []
    for fid, row in df.iterrows():
        if fid == food_id:
            continue
        food = row.to_dict()
        if not _safe_for_user(food, profile, strict_allergen=strict_allergen):
            continue
        if set(food["meals"]).isdisjoint(base["meals"]):
            continue
        ev = evaluate([(food, 1.0)], profile, targets, meal, strict_allergen=strict_allergen)
        if ev["verdict"] == "tidak_sesuai" or ev["hard_blocked"]:
            continue
        if ev["score"] < base_eval["score"]:
            continue
        vec = _vector(food) / scale
        sim = float(np.dot(base_vec, vec) / (np.linalg.norm(base_vec) * np.linalg.norm(vec) + 1e-9))
        same_cat = 0.15 if food["category"] == base["category"] else 0.0
        why = []
        if ev["score"] > base_eval["score"]:
            why.append(f"Skor kesesuaian lebih baik ({ev['score']} vs {base_eval['score']})")
        if food["sodium_mg"] < base["sodium_mg"] - 100:
            why.append(f"Natrium lebih rendah ({food['sodium_mg']:.0f} mg)")
        if food["sat_fat"] < base["sat_fat"] - 1.5:
            why.append(f"Lemak jenuh lebih rendah ({food['sat_fat']:.1f} g)")
        if food["sugar"] < base["sugar"] - 3:
            why.append(f"Gula lebih rendah ({food['sugar']:.1f} g)")
        if food["protein"] > base["protein"] + 3:
            why.append(f"Protein lebih tinggi ({food['protein']:.1f} g)")
        if not why:
            why.append("Profil gizi sebanding dan aman untuk profil Anda")
        out.append({
            "food": food,
            "assessment": ev,
            "score": round(100.0 * (0.45 * sim + same_cat + 0.40 * ev["score"] / 100.0), 1),
            "reasons": why[:2],
        })
    out.sort(key=lambda r: r["score"], reverse=True)
    return out[:top_n]
