"""Smart Grocery List & Budget Meal Planning Utilities.

Menggabungkan bahan dari meal planner & resep tersimpan, mengonversi satuan (g->kg, ml->L),
mengelompokkan menurut kategori belanja, menerapkan harga kustom pengguna bila tersedia,
dan mengekspor ke CSV/TXT/JSON dengan catatan transparan bahwa estimasi harga adalah referensi.
"""
from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from typing import Any

from .foods import get_food
from .planner import parse_ref
from .recommender import _effective_price

AISLE_MAP = {
    "Makanan pokok": "Karbohidrat & Biji-bijian",
    "Lauk hewani": "Protein Hewani & Ikan",
    "Lauk nabati": "Protein Nabati (Tahu/Tempe/Kacang)",
    "Sayuran": "Sayuran Segar",
    "Buah": "Buah Segar",
    "Minuman": "Minuman & Susu",
    "Camilan": "Camilan & Kacang",
    "Makanan kemasan": "Produk Kemasan",
    "Bahan makanan": "Bumbu & Bahan Dasar",
    "Makanan tradisional": "Menu Siap / Bahan Masakan",
    "Makanan sehat": "Menu Sehat / Bahan Masakan",
    "Makanan modern": "Menu Modern / Bahan Masakan",
    "Makanan restoran": "Menu Restoran / Luar",
    "Resep": "Paket Bahan Resep",
}

STORE_MAP = {
    "Sayuran Segar": "Pasar Tradisional / Tukang Sayur",
    "Buah Segar": "Pasar Buah / Supermarket",
    "Protein Hewani & Ikan": "Pasar Tradisional / Supermarket",
    "Protein Nabati (Tahu/Tempe/Kacang)": "Pasar Tradisional",
    "Produk Kemasan": "Minimarket / Supermarket",
    "Minuman & Susu": "Minimarket / Supermarket",
}


def format_quantity_unit(grams: float, is_liquid: bool = False) -> tuple[float, str]:
    if is_liquid:
        if grams >= 1000:
            return round(grams / 1000.0, 2), "L"
        return round(grams, 0), "ml"
    if grams >= 1000:
        return round(grams / 1000.0, 2), "kg"
    return round(grams, 0), "g"


def build_grocery_from_plan(
    plan_items: list[dict],
    *,
    user_id: int | None = None,
    user_prices: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Agregasi seluruh bahan/makanan dari item planner menjadi daftar belanja rapi."""
    agg: dict[str, dict[str, Any]] = {}
    for item in plan_items:
        ref = item.get("ref") or ""
        if not ref:
            continue
        for food, mult in parse_ref(ref, user_id=user_id):
            fid = food["id"]
            if fid not in agg:
                aisle = AISLE_MAP.get(food["category"], "Lainnya")
                agg[fid] = {
                    "food_id": fid,
                    "item_name": food["name"],
                    "category": aisle,
                    "store_hint": STORE_MAP.get(aisle, "Pasar / Supermarket"),
                    "total_grams": 0.0,
                    "total_portions": 0.0,
                    "is_liquid": "ml" in str(food.get("portion_desc", "")).lower(),
                    "unit_price": _effective_price(food, user_prices),
                }
            agg[fid]["total_grams"] += float(food.get("portion_g") or 100.0) * float(mult)
            agg[fid]["total_portions"] += float(mult)

    out: list[dict[str, Any]] = []
    for entry in sorted(agg.values(), key=lambda x: (x["category"], x["item_name"])):
        qty, unit = format_quantity_unit(entry["total_grams"], is_liquid=entry["is_liquid"])
        est_price = int(round(entry["unit_price"] * entry["total_portions"])) if entry["unit_price"] is not None else None
        out.append({
            "food_id": entry["food_id"],
            "item_name": f"{entry['item_name']} ({entry['total_portions']:.1f} porsi)",
            "category": entry["category"],
            "quantity": qty,
            "unit": unit,
            "estimated_price_idr": est_price,
            "store_hint": entry["store_hint"],
        })
    return out


def build_grocery_from_recipes(
    recipes: list[dict],
    *,
    user_id: int | None = None,
    user_prices: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    agg: dict[str, dict[str, Any]] = {}
    for rec in recipes:
        for ing in rec.get("ingredients") or []:
            fid = ing["food_id"]
            try:
                food = get_food(fid, user_id=user_id)
            except KeyError:
                continue
            if fid not in agg:
                aisle = AISLE_MAP.get(food["category"], "Lainnya")
                agg[fid] = {
                    "food_id": fid,
                    "item_name": food["name"],
                    "category": aisle,
                    "store_hint": STORE_MAP.get(aisle, "Pasar / Supermarket"),
                    "total_grams": 0.0,
                    "total_portions": 0.0,
                    "is_liquid": "ml" in str(food.get("portion_desc", "")).lower(),
                    "unit_price": _effective_price(food, user_prices),
                }
            agg[fid]["total_grams"] += float(ing["grams"])
            agg[fid]["total_portions"] += float(ing["portion_mult"])

    out: list[dict[str, Any]] = []
    for entry in sorted(agg.values(), key=lambda x: (x["category"], x["item_name"])):
        qty, unit = format_quantity_unit(entry["total_grams"], is_liquid=entry["is_liquid"])
        est_price = int(round(entry["unit_price"] * entry["total_portions"])) if entry["unit_price"] is not None else None
        out.append({
            "food_id": entry["food_id"],
            "item_name": entry["item_name"],
            "category": entry["category"],
            "quantity": qty,
            "unit": unit,
            "estimated_price_idr": est_price,
            "store_hint": entry["store_hint"],
        })
    return out


def export_grocery_csv(items: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Kategori", "Item", "Jumlah", "Satuan", "Estimasi Harga (Rp)", "Lokasi Belanja", "Status"])
    for it in items:
        writer.writerow([
            it.get("category", ""),
            it.get("item_name", ""),
            it.get("quantity", 1),
            it.get("unit", ""),
            it.get("estimated_price_idr") if it.get("estimated_price_idr") is not None else "",
            it.get("store_hint", ""),
            "Selesai" if it.get("checked") else "Belum",
        ])
    return buf.getvalue()


def export_grocery_text(title: str, items: list[dict]) -> str:
    lines = [f"DAFTAR BELANJA: {title}", "=" * 40]
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_cat[it.get("category", "Lainnya")].append(it)
    total = 0
    for cat in sorted(by_cat):
        lines.append(f"\n[{cat}]")
        for it in by_cat[cat]:
            mark = "[x]" if it.get("checked") else "[ ]"
            p = it.get("estimated_price_idr")
            p_txt = f" (~Rp {int(p):,})" if p is not None else ""
            if p is not None:
                total += int(p)
            lines.append(f"  {mark} {it['item_name']} - {it['quantity']:g} {it['unit']}{p_txt}")
    lines.append("\n" + "-" * 40)
    lines.append(f"Estimasi total: Rp {total:,} (referensi estimasi, bukan harga pasar real-time)")
    return "\n".join(lines)


def budget_meal_prep_tips(daily_budget_idr: int) -> list[str]:
    tips = [
        "Masak sumber karbohidrat (nasi merah/putih, ubi, atau kentang) sekaligus untuk 2-3 hari guna menghemat gas dan waktu.",
        "Kombinasikan protein ekonomis tinggi gizi: telur ayam, tempe kukus, tahu putih, ikan kembung, dan kacang hijau/merah.",
        "Manfaatkan sisa sayuran (wortel, kol, buncis, daun bawang) menjadi sup bening atau orak-arik tahu telur keesokan harinya.",
        "Beli buah musiman lokal (pisang, pepaya, jambu biji, semangka) yang padat vitamin C dan jauh lebih terjangkau.",
    ]
    if daily_budget_idr <= 30000:
        tips.insert(0, "Dengan anggaran <= Rp 30.000/hari, memprioritaskan masak mandiri (telur, tempe, tahu, sayur bening) jauh lebih ekonomis dan rendah natrium dibanding makanan siap saji.")
    return tips
