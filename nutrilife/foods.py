"""Nutrition Data Engine: akses terpusat katalog makanan tervalidasi, custom food pengguna,
pencarian fuzzy/sinonim, filter multi-kriteria, normalisasi per-100g, validasi, deduplikasi, import/export."""
from __future__ import annotations

import csv
import io
import json
import logging
import math
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any

import pandas as pd

from .config import DATA_DIR, FOOD_CATEGORIES
from .logging_util import get_logger, log_event

_LOGGER = get_logger("nutrilife.foods")

NUTRIENTS = ["calories", "carbs", "protein", "fat", "sat_fat", "sugar", "sodium_mg", "fiber"]
OPTIONAL_NUTRIENTS = ["trans_fat", "added_sugar", "cholesterol_mg", "calcium_mg", "iron_mg", "potassium_mg", "vitamin_c_mg"]

NUTRIENT_LABELS = {
    "calories": "Kalori (kkal)",
    "carbs": "Karbohidrat (g)",
    "protein": "Protein (g)",
    "fat": "Lemak total (g)",
    "sat_fat": "Lemak jenuh (g)",
    "sugar": "Gula total (g)",
    "sodium_mg": "Natrium (mg)",
    "fiber": "Serat (g)",
    "trans_fat": "Lemak trans (g)",
    "added_sugar": "Gula tambahan (g)",
    "cholesterol_mg": "Kolesterol (mg)",
    "calcium_mg": "Kalsium (mg)",
    "iron_mg": "Zat besi (mg)",
    "potassium_mg": "Kalium (mg)",
    "vitamin_c_mg": "Vitamin C (mg)",
}

SYNONYMS: dict[str, list[str]] = {
    "telor": ["telur", "egg"],
    "telur": ["telor", "egg"],
    "mi": ["mie", "noodle", "bakmi"],
    "mie": ["mi", "noodle", "bakmi"],
    "ayam": ["chicken", "unggas"],
    "chicken": ["ayam"],
    "nasi": ["rice", "beras"],
    "rice": ["nasi", "beras"],
    "tahu": ["tofu"],
    "tofu": ["tahu"],
    "tempe": ["tempeh"],
    "ikan": ["fish", "kembung", "tuna", "salmon", "tongkol", "lele", "bandeng"],
    "fish": ["ikan"],
    "sapi": ["beef", "daging"],
    "beef": ["sapi", "daging"],
    "susu": ["milk", "uht", "kefir"],
    "milk": ["susu"],
    "pisang": ["banana"],
    "banana": ["pisang"],
    "apel": ["apple"],
    "alpukat": ["avocado"],
    "sayur": ["sayuran", "vegetable", "bayam", "brokoli", "kangkung"],
    "buah": ["fruit", "pisang", "apel", "pepaya", "mangga", "jeruk"],
    "oat": ["oatmeal", "havermut", "granola"],
    "nasgor": ["nasi goreng"],
    "burjo": ["bubur kacang hijau"],
    "gehu": ["tahu isi"],
    "bakwan": ["bala-bala", "ote-ote"],
    "kopi": ["coffee", "americano"],
    "teh": ["tea", "matcha"],
}


def _split(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if value is None or (isinstance(value, float) and pd.isna(value)) or str(value).strip() == "":
        return []
    return [v.strip() for v in str(value).split(";") if v.strip()]


def _opt_float(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, float) and (pd.isna(val) or not math.isfinite(val)):
        return None
    s = str(val).strip()
    if s == "" or s.lower() == "nan" or s.lower() == "none":
        return None
    try:
        num = float(s)
        return num if math.isfinite(num) else None
    except ValueError:
        return None


def _opt_int(val: Any) -> int | None:
    f = _opt_float(val)
    return int(round(f)) if f is not None else None


def _normalize_row(d: dict[str, Any]) -> dict[str, Any]:
    out = dict(d)
    out["id"] = str(out["id"]).strip()
    out["name"] = str(out["name"]).strip()
    out["name_en"] = str(out.get("name_en") or "").strip()
    out["aliases"] = str(out.get("aliases") or "").strip()
    out["category"] = str(out.get("category") or "Makanan sehat").strip()
    out["description"] = str(out.get("description") or "").strip()
    out["portion_desc"] = str(out.get("portion_desc") or "1 porsi (100 g)").strip()
    out["portion_g"] = float(out.get("portion_g") or 100.0)
    for n in NUTRIENTS:
        out[n] = float(out.get(n) or 0.0)
    for opt in OPTIONAL_NUTRIENTS:
        out[opt] = _opt_float(out.get(opt))
    out["ingredients"] = str(out.get("ingredients") or "").strip()
    out["allergens"] = _split(out.get("allergens"))
    out["may_contain"] = _split(out.get("may_contain"))
    out["meals"] = _split(out.get("meals")) or ["makan_siang", "makan_malam"]
    out["halal_status"] = str(out.get("halal_status") or "tidak_diketahui").strip()
    out["vegetarian"] = bool(int(out["vegetarian"])) if isinstance(out.get("vegetarian"), (int, float)) and not pd.isna(out.get("vegetarian")) else bool(out.get("vegetarian", False))
    out["vegan"] = bool(int(out["vegan"])) if isinstance(out.get("vegan"), (int, float)) and not pd.isna(out.get("vegan")) else bool(out.get("vegan", False))
    out["ml_class"] = str(out.get("ml_class") or "").strip()
    out["barcode"] = str(out.get("barcode") or "").strip()
    out["price_idr"] = _opt_int(out.get("price_idr"))
    out["data_source"] = str(out.get("data_source") or "TKPI Kemenkes RI & USDA").strip()
    out["verified_date"] = str(out.get("verified_date") or "").strip()
    out["confidence_level"] = str(out.get("confidence_level") or "verified_reference").strip()
    out["data_version"] = str(out.get("data_version") or "2.0").strip()
    out["is_user_created"] = bool(out.get("is_user_created", False))
    return out


@lru_cache(maxsize=1)
def _load_builtin_csv() -> list[dict[str, Any]]:
    df = pd.read_csv(
        DATA_DIR / "foods.csv",
        dtype={"ml_class": "string", "barcode": "string", "aliases": "string", "ingredients": "string"},
        keep_default_na=True,
    )
    records = []
    for _, row in df.iterrows():
        d = {k: (None if (isinstance(v, float) and pd.isna(v)) else v) for k, v in row.to_dict().items()}
        records.append(_normalize_row(d))
    return records


def clear_food_cache() -> None:
    _load_builtin_csv.cache_clear()


def load_foods(user_id: int | None = None, include_db: bool = True) -> pd.DataFrame:
    """Muat seluruh database makanan (katalog bawaan + katalog admin + custom food milik user_id)."""
    by_id: dict[str, dict[str, Any]] = {r["id"]: dict(r) for r in _load_builtin_csv()}
    if include_db:
        try:
            from . import db

            if db.DB_PATH.exists():
                for row in db.get_db_food_items(user_id=user_id):
                    norm = _normalize_row(row)
                    by_id[norm["id"]] = norm
        except Exception as exc:
            log_event(_LOGGER, logging.DEBUG, "Skipping DB custom food overlay", error=type(exc).__name__)
    df = pd.DataFrame(list(by_id.values()))
    if df.empty:
        return df
    return df.set_index("id", drop=False)


@lru_cache(maxsize=1)
def allergen_labels() -> dict[str, str]:
    with open(DATA_DIR / "allergens.json", encoding="utf-8") as fh:
        return json.load(fh)


def get_food(food_id: str, user_id: int | None = None) -> dict[str, Any]:
    df = load_foods(user_id=user_id)
    if food_id not in df.index:
        raise KeyError(f"Makanan tidak ditemukan: {food_id}")
    return df.loc[food_id].to_dict()


def food_for_ml_class(label: str) -> dict[str, Any] | None:
    df = load_foods(include_db=False)
    hit = df[df["ml_class"] == label]
    if hit.empty:
        return None
    return hit.iloc[0].to_dict()


def food_by_barcode(barcode: str, user_id: int | None = None) -> dict[str, Any] | None:
    code = "".join(ch for ch in str(barcode) if ch.isdigit())
    if not code:
        return None
    df = load_foods(user_id=user_id)
    hit = df[df["barcode"] == code]
    if hit.empty:
        return None
    return hit.iloc[0].to_dict()


def _expand_query_terms(query: str) -> list[str]:
    q = query.strip().lower()
    if not q:
        return []
    tokens = [t for t in q.replace("-", " ").split() if t]
    expanded = [q, *tokens]
    for tok in tokens:
        expanded.extend(SYNONYMS.get(tok, []))
    return list(dict.fromkeys(expanded))


def _fuzzy_score(query: str, terms: list[str], row: dict[str, Any]) -> float:
    name = str(row["name"]).lower()
    name_en = str(row.get("name_en") or "").lower()
    aliases = str(row.get("aliases") or "").lower()
    fid = str(row["id"]).lower().replace("_", " ")
    ingredients = str(row.get("ingredients") or "").lower()
    haystack = f"{name} {name_en} {aliases} {fid}"

    if query == name or query == fid:
        return 100.0
    if name.startswith(query):
        return 92.0
    if query in name:
        return 85.0
    if query in aliases or query in name_en:
        return 78.0

    best = 0.0
    for term in terms:
        if term in name:
            best = max(best, 75.0)
        elif term in haystack:
            best = max(best, 68.0)
        elif term in ingredients:
            best = max(best, 52.0)

    # Typo tolerance via SequenceMatcher pada nama dan setiap token kata
    ratio_full = SequenceMatcher(None, query, name).ratio() * 80.0
    best = max(best, ratio_full)
    for word in haystack.split():
        if len(word) >= 3:
            r = SequenceMatcher(None, query, word).ratio() * 76.0
            if r > best:
                best = r
    return best


def search_foods(
    query: str = "",
    category: str | None = None,
    limit: int = 50,
    *,
    user_id: int | None = None,
    max_calories: float | None = None,
    min_protein: float | None = None,
    max_price: int | None = None,
    vegetarian_only: bool = False,
    vegan_only: bool = False,
    halal_only: bool = False,
    exclude_allergens: list[str] | None = None,
    meal: str | None = None,
    favorite_ids: set[str] | None = None,
    favorites_only: bool = False,
    sort_by: str = "relevance",
    offset: int = 0,
) -> pd.DataFrame:
    """Pencarian makanan real-time dengan fuzzy matching, sinonim, filter multi-kriteria, sorting, dan pagination."""
    df = load_foods(user_id=user_id)
    if df.empty:
        return df

    if category and category != "Semua":
        df = df[df["category"] == category]
    if max_calories is not None:
        df = df[df["calories"] <= float(max_calories)]
    if min_protein is not None:
        df = df[df["protein"] >= float(min_protein)]
    if max_price is not None:
        df = df[df["price_idr"].notna() & (df["price_idr"] <= int(max_price))]
    if vegetarian_only:
        df = df[df["vegetarian"] == True]  # noqa: E712
    if vegan_only:
        df = df[df["vegan"] == True]  # noqa: E712
    if halal_only:
        df = df[df["halal_status"].isin(["halal_umum", "halal_terverifikasi"])]
    if exclude_allergens:
        ex_set = set(exclude_allergens)
        df = df[df["allergens"].apply(lambda al: ex_set.isdisjoint(al))]
    if meal and meal != "Semua":
        df = df[df["meals"].apply(lambda ms: meal in ms)]
    if favorites_only and favorite_ids is not None:
        df = df[df["id"].isin(favorite_ids)]

    q = (query or "").strip().lower()
    if q and not df.empty:
        terms = _expand_query_terms(q)
        scores = df.apply(lambda r: _fuzzy_score(q, terms, r.to_dict()), axis=1)
        df = df.assign(_score=scores)
        df = df[df["_score"] >= 46.0]
    else:
        df = df.assign(_score=100.0)

    if sort_by == "calories_asc":
        df = df.sort_values(by=["calories", "name"], ascending=[True, True])
    elif sort_by == "calories_desc":
        df = df.sort_values(by=["calories", "name"], ascending=[False, True])
    elif sort_by == "protein_desc":
        df = df.sort_values(by=["protein", "calories"], ascending=[False, True])
    elif sort_by == "sodium_asc":
        df = df.sort_values(by=["sodium_mg", "name"], ascending=[True, True])
    elif sort_by == "price_asc":
        df = df.sort_values(by=["price_idr", "name"], ascending=[True, True], na_position="last")
    elif sort_by == "name_asc":
        df = df.sort_values(by=["name"], ascending=[True])
    else:
        df = df.sort_values(by=["_score", "name"], ascending=[False, True])

    df = df.drop(columns=["_score"], errors="ignore")
    if offset > 0:
        df = df.iloc[offset : offset + limit]
    else:
        df = df.head(limit)
    return df


def categories(user_id: int | None = None) -> list[str]:
    present = set(load_foods(user_id=user_id)["category"].unique())
    ordered = [c for c in FOOD_CATEGORIES if c in present]
    extras = sorted(present - set(ordered))
    return ordered + extras


def scaled_nutrients(food: dict, multiplier: float = 1.0) -> dict[str, float | None]:
    m = max(0.0, float(multiplier))
    res: dict[str, float | None] = {n: round(float(food[n]) * m, 2) for n in NUTRIENTS}
    for opt in OPTIONAL_NUTRIENTS:
        val = food.get(opt)
        res[opt] = round(float(val) * m, 2) if val is not None and not (isinstance(val, float) and pd.isna(val)) else None
    return res


def per_100g(food: dict) -> dict[str, float | None]:
    """Normalisasi seluruh nilai gizi menjadi per 100 gram/ml."""
    g = float(food.get("portion_g") or 0)
    if g <= 0:
        return {n: None for n in NUTRIENTS + OPTIONAL_NUTRIENTS}
    factor = 100.0 / g
    return scaled_nutrients(food, factor)


def compare_foods(food_ids: list[str], user_id: int | None = None) -> pd.DataFrame:
    """Bangun tabel perbandingan nutrisi antar dua atau lebih makanan (per porsi & per 100g)."""
    rows = []
    for fid in food_ids:
        f = get_food(fid, user_id=user_id)
        p100 = per_100g(f)
        rows.append({
            "Makanan": f["name"],
            "Kategori": f["category"],
            "Porsi": f["portion_desc"],
            "Kalori (kkal)": f["calories"],
            "Kalori / 100g": p100["calories"],
            "Protein (g)": f["protein"],
            "Karbo (g)": f["carbs"],
            "Lemak (g)": f["fat"],
            "Lemak Jenuh (g)": f["sat_fat"],
            "Gula (g)": f["sugar"],
            "Serat (g)": f["fiber"],
            "Natrium (mg)": f["sodium_mg"],
            "Est. Harga (Rp)": f["price_idr"],
            "Sumber": f["data_source"],
        })
    return pd.DataFrame(rows)


def validate_food_record(record: dict[str, Any]) -> list[str]:
    """Validasi konsistensi gizi & integritas record makanan sebelum disimpan/diimpor."""
    errors: list[str] = []
    if not str(record.get("id", "")).strip():
        errors.append("ID makanan wajib diisi.")
    if not str(record.get("name", "")).strip():
        errors.append("Nama makanan wajib diisi.")
    portion_g = _opt_float(record.get("portion_g"))
    if portion_g is None or portion_g <= 0:
        errors.append("Berat porsi (gram/ml) harus > 0.")

    vals = {}
    for n in NUTRIENTS:
        v = _opt_float(record.get(n))
        if v is None or v < 0:
            errors.append(f"Nilai {n} tidak boleh negatif atau kosong.")
            vals[n] = 0.0
        else:
            vals[n] = v

    if vals["sat_fat"] > vals["fat"] + 0.5:
        errors.append("Lemak jenuh tidak boleh melebihi lemak total.")
    if vals["sugar"] > vals["carbs"] + 0.5:
        errors.append("Gula tidak boleh melebihi karbohidrat total.")
    if vals["fiber"] > vals["carbs"] + 0.5:
        errors.append("Serat tidak boleh melebihi karbohidrat total.")
    added = _opt_float(record.get("added_sugar"))
    if added is not None and added > vals["sugar"] + 0.5:
        errors.append("Gula tambahan tidak boleh melebihi gula total.")

    # Validasi Atwater (kalori vs 4*K + 4*P + 9*L, toleransi 25% untuk minuman/serat/alkohol gula)
    if vals["calories"] >= 20:
        atwater = vals["carbs"] * 4 + vals["protein"] * 4 + vals["fat"] * 9
        if abs(vals["calories"] - atwater) / vals["calories"] > 0.25:
            errors.append(
                f"Kalori ({vals['calories']:.0f}) tidak konsisten dengan makronutrien (estimasi Atwater {atwater:.0f} kkal)."
            )
    return errors


def deduplicate_foods(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Hilangkan entri duplikat berdasarkan ID atau kesamaan nama + berat porsi."""
    seen_ids: set[str] = set()
    seen_keys: set[tuple[str, float]] = set()
    unique: list[dict[str, Any]] = []
    dups = 0
    for rec in records:
        fid = str(rec.get("id", "")).strip().lower()
        key = (str(rec.get("name", "")).strip().lower(), round(float(rec.get("portion_g") or 0), 1))
        if fid in seen_ids or key in seen_keys:
            dups += 1
            continue
        seen_ids.add(fid)
        seen_keys.add(key)
        unique.append(rec)
    return unique, dups


def export_catalog_csv(user_id: int | None = None) -> str:
    df = load_foods(user_id=user_id).copy()
    for col in ("allergens", "may_contain", "meals"):
        df[col] = df[col].apply(lambda xs: ";".join(xs) if isinstance(xs, list) else str(xs))
    return df.to_csv(index=False)


def import_foods_from_csv(csv_text: str, owner_user_id: int | None = None) -> dict[str, Any]:
    """Validasi, deduplikasi, dan simpan entri makanan dari teks CSV ke database."""
    from . import db

    reader = csv.DictReader(io.StringIO(csv_text))
    raw_rows = list(reader)
    deduped, dup_count = deduplicate_foods(raw_rows)
    imported = 0
    rejected: list[dict[str, Any]] = []
    for row in deduped:
        errs = validate_food_record(row)
        if errs:
            rejected.append({"id": row.get("id", "?"), "errors": errs})
            continue
        norm = _normalize_row(row)
        db.upsert_food_item(norm, owner_user_id=owner_user_id)
        imported += 1
    return {"imported": imported, "duplicates_skipped": dup_count, "rejected": rejected}
