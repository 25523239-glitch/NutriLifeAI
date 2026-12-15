"""Sistem rekomendasi makanan (content-based + filter aturan)."""
from __future__ import annotations

import numpy as np

from .config import DEFAULT_MEAL_SHARE, MEAL_SHARE
from .foods import NUTRIENTS, load_foods
from .rules import evaluate


def _safe_for_user(food: dict, profile: dict) -> bool:
    if set(profile.get("allergies") or []) & set(food["allergens"]):
        return False
    if profile.get("vegetarian") and not food["vegetarian"]:
        return False
    return True


def _goal_score(food: dict, profile: dict, targets: dict, meal: str | None) -> float:
    goals = set(profile.get("goals") or [])
    share = MEAL_SHARE.get(meal, DEFAULT_MEAL_SHARE)
    allot = targets["calories"] * share
    kcal = float(food["calories"])
    # Makin dekat dengan jatah kalori, makin baik (porsi tunggal boleh sampai 120% jatah).
    fit = max(0.0, 1.0 - abs(kcal - 0.7 * allot) / max(allot, 1))
    score = 40 * fit

    protein_density = float(food["protein"]) / max(kcal, 1) * 100  # g per 100 kkal
    fiber = float(food["fiber"])
    if goals & {"otot", "naik_bb"}:
        score += min(protein_density, 15) * 2.0
    if "turun_bb" in goals or "obesitas" in (profile.get("conditions") or []):
        score += min(protein_density, 15) * 1.2 + min(fiber, 8) * 2.5
        score -= max(0.0, float(food["fat"]) - 12) * 1.0
    if "naik_bb" in goals:
        score += min(kcal / max(allot, 1), 1.2) * 10
    if goals & {"bugar", "pola_sehat", "pantau_nutrisi"}:
        score += min(fiber, 8) * 2.0 - float(food["sugar"]) * 0.4
    return score


def recommend(profile: dict, targets: dict, meal: str | None = None, top_n: int = 8, exclude_ids: set[str] | None = None) -> list[dict]:
    """Daftar makanan yang cocok. Setiap elemen: {food, assessment, score}."""
    exclude_ids = exclude_ids or set()
    out: list[dict] = []
    for fid, row in load_foods().iterrows():
        food = row.to_dict()
        if fid in exclude_ids or not _safe_for_user(food, profile):
            continue
        if meal and meal not in food["meals"]:
            continue
        assessment = evaluate([(food, 1.0)], profile, targets, meal)
        if assessment["verdict"] == "tidak_sesuai":
            continue
        score = assessment["score"] * 0.6 + _goal_score(food, profile, targets, meal)
        out.append({"food": food, "assessment": assessment, "score": round(score, 1)})
    out.sort(key=lambda r: r["score"], reverse=True)
    return out[:top_n]


def _vector(food: dict) -> np.ndarray:
    return np.array([float(food[n]) for n in NUTRIENTS])


def alternatives(food_id: str, profile: dict, targets: dict, meal: str | None = None, top_n: int = 5) -> list[dict]:
    """Alternatif yang mirip (profil gizi & peran makanan) namun lebih sesuai untuk pengguna."""
    df = load_foods()
    base = df.loc[food_id].to_dict()
    base_eval = evaluate([(base, 1.0)], profile, targets, meal)
    mat = np.vstack([_vector(r.to_dict()) for _, r in df.iterrows()])
    scale = mat.max(axis=0)
    scale[scale == 0] = 1
    base_vec = _vector(base) / scale
    out: list[dict] = []
    for fid, row in df.iterrows():
        if fid == food_id:
            continue
        food = row.to_dict()
        if not _safe_for_user(food, profile):
            continue
        if set(food["meals"]).isdisjoint(base["meals"]):
            continue
        ev = evaluate([(food, 1.0)], profile, targets, meal)
        if ev["verdict"] == "tidak_sesuai" or ev["score"] < base_eval["score"]:
            continue
        vec = _vector(food) / scale
        sim = float(np.dot(base_vec, vec) / (np.linalg.norm(base_vec) * np.linalg.norm(vec) + 1e-9))
        same_cat = 0.15 if food["category"] == base["category"] else 0.0
        out.append({"food": food, "assessment": ev, "score": round(100 * (0.45 * sim + same_cat + 0.4 * ev["score"] / 100), 1)})
    out.sort(key=lambda r: r["score"], reverse=True)
    return out[:top_n]
