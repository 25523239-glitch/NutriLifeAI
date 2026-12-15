"""Akses database makanan (nutrisi, alergen, komposisi)."""
from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd

from .config import DATA_DIR

NUTRIENTS = ["calories", "carbs", "protein", "fat", "sat_fat", "sugar", "sodium_mg", "fiber"]

NUTRIENT_LABELS = {
    "calories": "Kalori (kkal)",
    "carbs": "Karbohidrat (g)",
    "protein": "Protein (g)",
    "fat": "Lemak (g)",
    "sat_fat": "Lemak jenuh (g)",
    "sugar": "Gula (g)",
    "sodium_mg": "Natrium (mg)",
    "fiber": "Serat (g)",
}


def _split(value) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)) or value == "":
        return []
    return [v.strip() for v in str(value).split(";") if v.strip()]


@lru_cache(maxsize=1)
def load_foods() -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "foods.csv", dtype={"ml_class": "string"})
    for col in ("allergens", "may_contain", "meals"):
        df[col] = df[col].apply(_split)
    df["vegetarian"] = df["vegetarian"].astype(bool)
    df["ml_class"] = df["ml_class"].fillna("")
    return df.set_index("id", drop=False)


@lru_cache(maxsize=1)
def allergen_labels() -> dict[str, str]:
    with open(DATA_DIR / "allergens.json", encoding="utf-8") as fh:
        return json.load(fh)


def get_food(food_id: str) -> dict:
    df = load_foods()
    if food_id not in df.index:
        raise KeyError(f"Makanan tidak ditemukan: {food_id}")
    return df.loc[food_id].to_dict()


def food_for_ml_class(label: str) -> dict | None:
    df = load_foods()
    hit = df[df["ml_class"] == label]
    if hit.empty:
        return None
    return hit.iloc[0].to_dict()


def search_foods(query: str = "", category: str | None = None, limit: int = 50) -> pd.DataFrame:
    df = load_foods()
    if category and category != "Semua":
        df = df[df["category"] == category]
    q = (query or "").strip().lower()
    if q:
        df = df[df["name"].str.lower().str.contains(q, regex=False) | df["id"].str.contains(q.replace(" ", "_"), regex=False)]
    return df.head(limit)


def categories() -> list[str]:
    return sorted(load_foods()["category"].unique())


def scaled_nutrients(food: dict, multiplier: float = 1.0) -> dict[str, float]:
    return {n: round(float(food[n]) * multiplier, 2) for n in NUTRIENTS}
