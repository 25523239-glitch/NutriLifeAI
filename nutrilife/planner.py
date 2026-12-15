"""Smart Weekly & Monthly Planner berbasis Optimasi MILP (scipy.optimize.milp).

Fitur & jaminan:
- Keselamatan nutrisi (alergi, halal, vegan/vegetarian, batas natrium/lemak jenuh/gula)
  SELALU diprioritaskan di atas pencapaian target kalori.
- Optimasi porsi & kombinasi makanan menargetkan deviasi energi <= 10% dari target harian
  bila solusi feasible untuk profil dewasa.
- Menjaga variasi menu antarhari agar makanan tidak berulang berlebihan.
- Mendukung batasan anggaran harian Rupiah (Budget Meal Planner).
- Bila kombinasi tidak feasible, TIDAK memaksakan menu berisiko atau menyembunyikan defisit;
  melaporkan constraint yang tidak terpenuhi dan menyarankan penyesuaian aman.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from typing import Any

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from .config import MEALS
from .foods import get_food, load_foods
from .recommender import _effective_price, _safe_for_user
from .rules import evaluate

DEFAULT_MEAL_TIMES = {"sarapan": "07:00", "makan_siang": "12:30", "camilan": "16:00", "makan_malam": "19:00"}

GYM_PATTERNS = {
    1: [2],
    2: [1, 4],
    3: [0, 2, 4],
    4: [0, 1, 3, 4],
    5: [0, 1, 2, 3, 4],
    6: [0, 1, 2, 3, 4, 5],
    7: [0, 1, 2, 3, 4, 5, 6],
}

MUSCLE_SPLIT = [
    "Push: dada, bahu, triceps",
    "Pull: punggung, biceps",
    "Legs: kaki dan core",
    "Upper body & core",
]

HABITS = [
    "Jalan kaki 10 menit setelah makan siang",
    "Ganti satu minuman manis dengan air putih",
    "Tambahkan satu porsi sayur segar pada makan malam",
    "Peregangan 10 menit sebelum tidur",
    "Kurangi layar gawai 30 menit sebelum tidur",
    "Siapkan bahan/bekal menu untuk besok",
    "Makan perlahan dan berhenti saat merasa cukup",
    "Pilih buah segar utuh sebagai camilan",
    "Baca label informasi nilai gizi: cek gula dan natrium",
]

CATEGORY_LABELS = {
    **MEALS,
    "gym": "Gym",
    "olahraga": "Olahraga",
    "air": "Air minum",
    "tidur": "Tidur",
    "kebiasaan": "Kebiasaan sehat",
    "lainnya": "Lainnya",
}


def parse_ref(ref: str, user_id: int | None = None) -> list[tuple[dict, float]]:
    """Urai string ref 'food_id:mult,food_id2:mult2' menjadi daftar (food_dict, multiplier)."""
    parts: list[tuple[dict, float]] = []
    if not ref:
        return parts
    for token in ref.split(","):
        token = token.strip()
        if not token or ":" not in token:
            continue
        fid, mult_s = token.split(":", 1)
        try:
            parts.append((get_food(fid.strip(), user_id=user_id), float(mult_s)))
        except (KeyError, ValueError):
            continue
    return parts


def format_meal_item(
    meal: str,
    parts: list[tuple[dict, float]],
    profile: dict,
    targets: dict,
    meal_time: str,
    user_prices: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Hitung ulang nutrisi, evaluasi keamanan, dan estimasi biaya untuk satu slot makan."""
    ev = evaluate(parts, profile, targets, meal)
    n = ev["nutrients"]
    title = " + ".join(f["name"] if abs(m - 1.0) < 1e-6 else f"{f['name']} (x{m:g})" for f, m in parts)
    costs = []
    for f, m in parts:
        p = _effective_price(f, user_prices)
        if p is not None:
            costs.append(int(round(p * m)))
    est_cost = sum(costs) if costs else None
    cost_txt = f" | Est. Rp {est_cost:,}" if est_cost is not None else ""
    detail = f"{n['calories']:.0f} kkal | P {n['protein']:.0f} g | K {n['carbs']:.0f} g | L {n['fat']:.0f} g | Na {n['sodium_mg']:.0f} mg{cost_txt}"
    return {
        "category": meal,
        "title": title,
        "detail": detail,
        "time": meal_time,
        "ref": ",".join(f"{f['id']}:{m:g}" for f, m in parts),
        "nutrients": n,
        "verdict": ev["verdict"],
        "estimated_cost_idr": est_cost,
        "food_ids": [f["id"] for f, _ in parts],
    }


def _build_safe_candidates(
    profile: dict,
    targets: dict,
    *,
    user_id: int | None = None,
    strict_allergen: bool = False,
    user_prices: dict[str, int] | None = None,
    feedback: dict[str, str] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Bangun pool kandidat menu aman per waktu makan (lolos safety engine sebelum optimasi)."""
    df = load_foods(user_id=user_id)
    hidden = {fid for fid, fb in (feedback or {}).items() if fb == "hide"}
    safe_foods: list[dict] = []
    for fid, row in df.iterrows():
        if fid in hidden:
            continue
        f = row.to_dict()
        if f["category"] == "Bahan makanan":
            continue
        if _safe_for_user(f, profile, strict_allergen=strict_allergen):
            safe_foods.append(f)

    # Identifikasi karbohidrat & sayuran pendamping yang aman
    conditions = set(profile.get("conditions") or [])
    goals = set(profile.get("goals") or [])
    prefer_complex = bool(conditions & {"diabetes", "prediabetes", "obesitas"} or "turun_bb" in goals)
    carb_pref_order = (
        ["nasi_merah", "nasi_hitam", "kentang_rebus", "ubi_rebus", "quinoa_matang", "nasi_putih"]
        if prefer_complex
        else ["nasi_putih", "nasi_merah", "kentang_rebus", "ubi_rebus", "lontong"]
    )
    safe_by_id = {f["id"]: f for f in safe_foods}
    safe_carbs = [safe_by_id[cid] for cid in carb_pref_order if cid in safe_by_id]
    safe_vegs = [
        f for f in safe_foods
        if f["category"] == "Sayuran" and f["calories"] <= 160
        and evaluate([(f, 1.0)], profile, targets, "makan_siang", strict_allergen=strict_allergen)["verdict"] != "tidak_sesuai"
    ]

    meal_times = profile.get("meal_schedule") or DEFAULT_MEAL_TIMES
    pools: dict[str, list[dict[str, Any]]] = {m: [] for m in ("sarapan", "makan_siang", "camilan", "makan_malam")}

    def _try_add(meal: str, parts: list[tuple[dict, float]]) -> None:
        ev = evaluate(parts, profile, targets, meal, strict_allergen=strict_allergen)
        if ev["verdict"] == "tidak_sesuai" or ev["hard_blocked"]:
            return
        if strict_allergen and ev["verdict"] == "tidak_dapat_dipastikan":
            return
        n = ev["nutrients"]
        if n["calories"] < 40:
            return
        costs = [_effective_price(f, user_prices) for f, _ in parts]
        est_cost = sum(int(round(c * m)) for c, (_, m) in zip(costs, parts, strict=True) if c is not None) if all(c is not None for c in costs) else None
        fb_bonus = 0.0
        for f, _ in parts:
            fb = (feedback or {}).get(f["id"])
            if fb == "like":
                fb_bonus += 0.15
            elif fb in ("dislike", "too_expensive", "unavailable"):
                fb_bonus -= 0.35
        pools[meal].append({
            "meal": meal,
            "parts": parts,
            "key": ",".join(f"{f['id']}:{m:g}" for f, m in parts),
            "main_id": parts[0][0]["id"],
            "food_ids": tuple(f["id"] for f, _ in parts),
            "nutrients": n,
            "score": ev["score"],
            "cost": est_cost if est_cost is not None else 15000,
            "fb_bonus": fb_bonus,
            "time": meal_times.get(meal, DEFAULT_MEAL_TIMES[meal]),
        })

    for f in safe_foods:
        meals = f["meals"]
        # 1. Sarapan: porsi tunggal 1.0/1.5/2.0, plus pasangan seimbang (karbo + protein + buah)
        if "sarapan" in meals:
            for mult in (1.0, 1.5):
                _try_add("sarapan", [(f, mult)])
            if f["category"] in ("Makanan pokok", "Makanan sehat", "Resep", "Makanan tradisional"):
                for p_id in ("telur_rebus", "tempe_kukus", "yogurt_plain", "susu_lowfat", "susu_kedelai_tawar"):
                    if p_id in safe_by_id and p_id != f["id"]:
                        _try_add("sarapan", [(f, 1.0), (safe_by_id[p_id], 1.0)])
                        _try_add("sarapan", [(f, 1.5), (safe_by_id[p_id], 1.5)])
                        if "pisang" in safe_by_id and f["id"] != "pisang":
                            _try_add("sarapan", [(f, 1.0), (safe_by_id[p_id], 1.0), (safe_by_id["pisang"], 1.0)])
                        break

        # 2. Camilan: porsi 1.0/1.5/2.0 plus kombinasi buah + protein/kacang/yogurt untuk target kalori tinggi
        if "camilan" in meals and f["category"] in ("Buah", "Camilan", "Minuman", "Makanan sehat", "Resep", "Lauk nabati", "Lauk hewani", "Makanan kemasan"):
            _try_add("camilan", [(f, 1.0)])
            if f["calories"] <= 200:
                _try_add("camilan", [(f, 1.5)])
            if f["calories"] <= 140:
                _try_add("camilan", [(f, 2.0)])
            if f["category"] == "Buah":
                for pair_id in ("yogurt_plain", "greek_yogurt_lowfat", "kacang_almond", "kacang_rebus", "susu_kedelai_tawar", "telur_rebus", "edamame_rebus"):
                    if pair_id in safe_by_id:
                        _try_add("camilan", [(f, 1.0), (safe_by_id[pair_id], 1.0)])
                        break

        # 3. Makan siang & makan malam: hidangan lengkap (0.75-2.0) ATAU lauk + karbo + sayur dengan ragam porsi
        for main_meal in ("makan_siang", "makan_malam"):
            if main_meal not in meals:
                continue
            if f["category"] in ("Resep", "Makanan tradisional", "Makanan modern", "Makanan sehat", "Makanan restoran"):
                for mult in (0.75, 1.0, 1.25, 1.5, 1.75):
                    _try_add(main_meal, [(f, mult)])
            elif f["category"] in ("Lauk hewani", "Lauk nabati") and safe_carbs:
                carb = safe_carbs[0]
                veg = safe_vegs[len(pools[main_meal]) % len(safe_vegs)] if safe_vegs else None
                for l_mult, c_mult in ((1.0, 1.0), (1.25, 1.0), (1.0, 1.5), (1.5, 1.5), (1.5, 2.0), (2.0, 1.5)):
                    parts = [(f, l_mult), (carb, c_mult)]
                    if veg:
                        parts.append((veg, 1.0))
                    _try_add(main_meal, parts)
                if len(safe_carbs) > 1:
                    for l_mult, c_mult in ((1.0, 1.0), (1.5, 1.5)):
                        parts = [(f, l_mult), (safe_carbs[1], c_mult)]
                        if veg:
                            parts.append((veg, 1.0))
                        _try_add(main_meal, parts)

    # Deduplikasi & ambil representasi seimbang dari rentang kalori rendah, sedang, dan tinggi (maks 65/slot)
    for meal in pools:
        seen = set()
        uniq = []
        for c in sorted(pools[meal], key=lambda x: (x["score"] + x["fb_bonus"] * 20, x["nutrients"]["protein"]), reverse=True):
            if c["key"] not in seen:
                seen.add(c["key"])
                uniq.append(c)
        if len(uniq) > 65:
            by_cal = sorted(uniq, key=lambda x: x["nutrients"]["calories"])
            # Ambil 20 teratas berdasar skor + 45 sampel merata sepanjang spektrum kalori (rendah -> tinggi)
            top_score = uniq[:20]
            top_keys = {x["key"] for x in top_score}
            step = max(1, len(by_cal) // 45)
            spread = [x for x in by_cal[::step] if x["key"] not in top_keys][:45]
            # Pastikan kandidat kalori tertinggi ikut masuk agar target tinggi (2500+ kkal) feasible
            highest = [x for x in by_cal[-10:] if x["key"] not in top_keys and x["key"] not in {s["key"] for s in spread}]
            pools[meal] = (top_score + spread + highest)[:70]
        else:
            pools[meal] = uniq
    return pools


def _solve_day_milp(
    pools: dict[str, list[dict[str, Any]]],
    targets: dict,
    recent_usage: Counter,
    *,
    budget_daily_idr: int | None = None,
    strict_safety: bool = True,
) -> tuple[dict[str, dict[str, Any]] | None, dict[str, Any]]:
    """Selesaikan pemilihan menu 1 hari memakai Mixed-Integer Linear Programming (HiGHS)."""
    active_meals = [m for m in ("sarapan", "makan_siang", "camilan", "makan_malam") if pools[m]]
    if not active_meals:
        return None, {"feasible": False, "reason": "Tidak ada makanan yang lolos filter keamanan."}

    options: list[dict[str, Any]] = []
    slot_indices: dict[str, list[int]] = {m: [] for m in active_meals}
    for m in active_meals:
        for cand in pools[m]:
            slot_indices[m].append(len(options))
            options.append(cand)

    n_opt = len(options)
    n_slack = 8
    n_vars = n_opt + n_slack
    idx_cal_pos = n_opt + 0
    idx_cal_neg = n_opt + 1
    idx_prot_neg = n_opt + 2
    idx_fib_neg = n_opt + 3
    idx_sod_pos = n_opt + 4
    idx_sat_pos = n_opt + 5
    idx_sug_pos = n_opt + 6
    idx_bud_pos = n_opt + 7

    cal_t = max(float(targets["calories"]), 800.0)
    prot_t = max(float(targets["protein_g"]), 30.0)
    fib_t = max(float(targets["fiber_min_g"]), 12.0)
    sod_max = max(float(targets["sodium_max_mg"]), 800.0)
    sat_max = max(float(targets["sat_fat_max_g"]), 8.0)
    sug_max = max(float(targets["sugar_max_g"]), 15.0)

    c = np.zeros(n_vars, dtype=np.float64)
    for i, opt in enumerate(options):
        # Penalti pengulangan terbatas (sliding window 3 hari) sehingga tidak pernah mengorbankan target energi
        rep_pen = min(2.0, 0.75 * recent_usage[opt["main_id"]] + 0.2 * sum(recent_usage[fid] for fid in opt["food_ids"]))
        qual_bonus = (opt["score"] / 100.0) * 0.4 + opt["fb_bonus"]
        c[i] = rep_pen - qual_bonus

    # Prioritas bobot: Keamanan (500) >> Target Kalori (65) > Protein (25) > Serat (8) > Variasi (<=2)
    c[idx_cal_pos] = 65.0 / cal_t
    c[idx_cal_neg] = 65.0 / cal_t
    c[idx_prot_neg] = 25.0 / prot_t
    c[idx_fib_neg] = 8.0 / fib_t
    c[idx_sod_pos] = 500.0 / sod_max
    c[idx_sat_pos] = 500.0 / sat_max
    c[idx_sug_pos] = 500.0 / sug_max
    c[idx_bud_pos] = (200.0 / max(float(budget_daily_idr), 10000.0)) if budget_daily_idr else 0.0

    integrality = np.zeros(n_vars, dtype=int)
    integrality[:n_opt] = 1

    lb = np.zeros(n_vars, dtype=np.float64)
    ub = np.full(n_vars, np.inf, dtype=np.float64)
    ub[:n_opt] = 1.0
    if strict_safety:
        ub[idx_sod_pos] = 0.0
        ub[idx_sat_pos] = 0.0
        ub[idx_sug_pos] = 0.0
    if not budget_daily_idr:
        ub[idx_bud_pos] = 0.0

    rows = []
    lhs = []
    rhs = []

    # 1. Tepat 1 menu per waktu makan
    for m in active_meals:
        r = np.zeros(n_vars, dtype=np.float64)
        for idx in slot_indices[m]:
            r[idx] = 1.0
        rows.append(r)
        lhs.append(1.0)
        rhs.append(1.0)

    # 2. Kalori: sum(cal) - s_cal_pos + s_cal_neg == cal_t
    r = np.zeros(n_vars, dtype=np.float64)
    for i, opt in enumerate(options):
        r[i] = opt["nutrients"]["calories"]
    r[idx_cal_pos] = -1.0
    r[idx_cal_neg] = 1.0
    rows.append(r)
    lhs.append(cal_t)
    rhs.append(cal_t)

    # 3. Protein: sum(prot) + s_prot_neg >= 0.85 * prot_t
    r = np.zeros(n_vars, dtype=np.float64)
    for i, opt in enumerate(options):
        r[i] = opt["nutrients"]["protein"]
    r[idx_prot_neg] = 1.0
    rows.append(r)
    lhs.append(0.85 * prot_t)
    rhs.append(np.inf)

    # 4. Serat: sum(fib) + s_fib_neg >= 0.70 * fib_t
    r = np.zeros(n_vars, dtype=np.float64)
    for i, opt in enumerate(options):
        r[i] = opt["nutrients"]["fiber"]
    r[idx_fib_neg] = 1.0
    rows.append(r)
    lhs.append(0.70 * fib_t)
    rhs.append(np.inf)

    # 5. Batas keamanan natrium, lemak jenuh, gula
    for key, limit, s_idx in (
        ("sodium_mg", sod_max, idx_sod_pos),
        ("sat_fat", sat_max, idx_sat_pos),
        ("sugar", sug_max, idx_sug_pos),
    ):
        r = np.zeros(n_vars, dtype=np.float64)
        for i, opt in enumerate(options):
            r[i] = opt["nutrients"][key]
        r[s_idx] = -1.0
        rows.append(r)
        lhs.append(-np.inf)
        rhs.append(limit)

    # 6. Anggaran harian bila ditentukan
    if budget_daily_idr:
        r = np.zeros(n_vars, dtype=np.float64)
        for i, opt in enumerate(options):
            r[i] = float(opt["cost"])
        r[idx_bud_pos] = -1.0
        rows.append(r)
        lhs.append(-np.inf)
        rhs.append(float(budget_daily_idr))

    res = milp(
        c=c,
        integrality=integrality,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(np.vstack(rows), lhs, rhs),
    )

    if not res.success or res.x is None:
        if strict_safety:
            # Coba mode relaksasi terkontrol (tetap laporkan constraint tak terpenuhi!)
            return _solve_day_milp(pools, targets, recent_usage, budget_daily_idr=budget_daily_idr, strict_safety=False)
        return None, {"feasible": False, "reason": "Solver tidak menemukan kombinasi menu yang memenuhi seluruh batasan."}

    chosen: dict[str, dict[str, Any]] = {}
    for m in active_meals:
        best_i = max(slot_indices[m], key=lambda idx: res.x[idx])
        chosen[m] = options[best_i]

    totals = {
        k: round(sum(ch["nutrients"][k] for ch in chosen.values()), 1)
        for k in ("calories", "protein", "carbs", "fat", "sat_fat", "sugar", "sodium_mg", "fiber")
    }
    total_cost = sum(int(ch["cost"]) for ch in chosen.values())
    cal_dev_pct = abs(totals["calories"] - cal_t) / cal_t * 100.0
    unmet: list[str] = []
    if totals["sodium_mg"] > sod_max + 1:
        unmet.append(f"Natrium harian ({totals['sodium_mg']:.0f} mg) melebihi batas {sod_max:.0f} mg")
    if totals["sat_fat"] > sat_max + 0.5:
        unmet.append(f"Lemak jenuh ({totals['sat_fat']:.1f} g) melebihi batas {sat_max:.1f} g")
    if totals["sugar"] > sug_max + 1:
        unmet.append(f"Gula harian ({totals['sugar']:.1f} g) melebihi batas {sug_max:.0f} g")
    if budget_daily_idr and total_cost > budget_daily_idr:
        unmet.append(f"Estimasi biaya (Rp {total_cost:,}) melebihi anggaran Rp {budget_daily_idr:,}/hari")
    if cal_dev_pct > 10.5:
        unmet.append(f"Deviasi energi {cal_dev_pct:.1f}% dari target {cal_t:.0f} kkal (aktual {totals['calories']:.0f} kkal)")

    return chosen, {
        "feasible": len(unmet) == 0,
        "strict_safety_met": strict_safety,
        "totals": totals,
        "cost_idr": total_cost,
        "calorie_dev_pct": round(cal_dev_pct, 1),
        "unmet": unmet,
    }


def generate_plan_with_report(
    profile: dict,
    targets: dict,
    start: date,
    days: int = 7,
    *,
    user_id: int | None = None,
    strict_allergen: bool = False,
    budget_daily_idr: int | None = None,
    user_prices: dict[str, int] | None = None,
    feedback: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Hasilkan rencana makan & gaya hidup teroptimasi beserta laporan kelayakan (feasibility)."""
    goals = set(profile.get("goals") or [])
    gym_days = int(profile.get("gym_days") or 0)
    gym_weekdays = set(GYM_PATTERNS.get(min(max(gym_days, 0), 7), []))
    budget = budget_daily_idr if budget_daily_idr is not None else profile.get("budget_daily_idr")
    workout_time = profile.get("workout_time") or "17:30"
    bedtime = profile.get("sleep_bedtime") or "22:30"
    waketime = profile.get("sleep_waketime") or "06:00"

    pools = _build_safe_candidates(
        profile,
        targets,
        user_id=user_id,
        strict_allergen=strict_allergen,
        user_prices=user_prices,
        feedback=feedback,
    )

    items: list[dict[str, Any]] = []
    daily_reports: list[dict[str, Any]] = []
    unmet_all: list[str] = []
    recent_window: list[list[str]] = []
    gym_counter = 0

    for d in range(days):
        day = start + timedelta(days=d)
        iso_d = day.isoformat()

        recent_counter = Counter(fid for day_fids in recent_window[-3:] for fid in day_fids)
        chosen, day_info = _solve_day_milp(pools, targets, recent_counter, budget_daily_idr=budget)
        day_info["date"] = iso_d
        daily_reports.append(day_info)

        day_fids_used: list[str] = []
        if chosen:
            for meal in ("sarapan", "makan_siang", "camilan", "makan_malam"):
                opt = chosen.get(meal)
                if not opt:
                    continue
                day_fids_used.append(opt["main_id"])
                day_fids_used.extend(opt["food_ids"])
                formatted = format_meal_item(meal, opt["parts"], profile, targets, opt["time"], user_prices=user_prices)
                items.append({
                    "date": iso_d,
                    "category": meal,
                    "title": formatted["title"],
                    "detail": formatted["detail"],
                    "time": formatted["time"],
                    "ref": formatted["ref"],
                    "estimated_cost_idr": formatted["estimated_cost_idr"],
                })
        recent_window.append(day_fids_used)
        for u in day_info.get("unmet") or []:
            if u not in unmet_all:
                unmet_all.append(u)

        # Jadwal olahraga, air, tidur, kebiasaan
        wd = day.weekday()
        if wd in gym_weekdays:
            if "otot" in goals:
                focus = MUSCLE_SPLIT[gym_counter % len(MUSCLE_SPLIT)]
                detail = f"Latihan beban: {focus}. Target protein 20-35 g dalam 2 jam sesudah latihan."
            else:
                detail = "Latihan kekuatan seluruh tubuh + kardio ringan 15 menit. Cukupi hidrasi."
            gym_counter += 1
            items.append({"date": iso_d, "category": "gym", "title": "Latihan gym", "detail": detail, "time": workout_time, "ref": ""})
        elif wd == 6:
            items.append({"date": iso_d, "category": "olahraga", "title": "Peregangan / pemulihan aktif 15 menit", "detail": "Hari pemulihan aktif.", "time": "07:30", "ref": ""})
        elif wd in (1, 3, 5) or profile.get("activity") == "sedentari":
            items.append({"date": iso_d, "category": "olahraga", "title": "Jalan cepat 30 menit", "detail": "Intensitas sedang; estimasi pembakaran dihitung di modul Fitness.", "time": "06:30", "ref": ""})

        items.append({
            "date": iso_d,
            "category": "air",
            "title": f"Minum air {targets['water_ml'] / 1000:.1f} liter",
            "detail": "Bagi merata sekitar 250 ml setiap 2 jam.",
            "time": "08:00",
            "ref": "",
        })
        hours = targets["sleep_hours"]
        items.append({
            "date": iso_d,
            "category": "tidur",
            "title": f"Tidur {hours:g} jam",
            "detail": f"Jadwal target: tidur {bedtime}, bangun {waketime}.",
            "time": bedtime,
            "ref": "",
        })
        items.append({
            "date": iso_d,
            "category": "kebiasaan",
            "title": HABITS[(d + start.toordinal()) % len(HABITS)],
            "detail": "",
            "time": "",
            "ref": "",
        })

    # Rekomendasi penyesuaian aman jika tidak sepenuhnya feasible
    suggestions: list[str] = []
    if unmet_all:
        if budget and any("anggaran" in u.lower() for u in unmet_all):
            suggestions.append("Pertimbangkan menaikkan anggaran harian atau menambahkan bahan lokal ekonomis (telur, tempe, tahu, sayur bening) di menu kustom.")
        if any("deviasi energi" in u.lower() for u in unmet_all):
            suggestions.append("Tambahkan makanan kustom sesuai preferensi Anda atau sesuaikan porsi camilan agar target kalori lebih mudah tercapai tanpa melanggar batas aman.")
        if any("natrium" in u.lower() or "gula" in u.lower() or "lemak jenuh" in u.lower() for u in unmet_all):
            suggestions.append("Kombinasi batasan klinis sangat ketat; konsultasikan penyusunan menu terapeutik dengan ahli gizi.")

    valid_days = [r for r in daily_reports if "calorie_dev_pct" in r]
    avg_dev = round(sum(r["calorie_dev_pct"] for r in valid_days) / len(valid_days), 1) if valid_days else None
    total_cost = sum(int(r.get("cost_idr") or 0) for r in valid_days)

    return {
        "items": items,
        "report": {
            "feasible": len(unmet_all) == 0 and all(r.get("feasible", False) for r in daily_reports),
            "days": days,
            "avg_calorie_dev_pct": avg_dev,
            "estimated_total_cost_idr": total_cost,
            "daily_reports": daily_reports,
            "unmet_constraints": unmet_all,
            "safe_suggestions": suggestions,
            "candidate_counts": {m: len(v) for m, v in pools.items()},
        },
    }


def generate_plan(profile: dict, targets: dict, start: date, days: int = 7, **kwargs) -> list[dict]:
    """Wrapper kompatibel mundur yang langsung mengembalikan daftar item rencana."""
    return generate_plan_with_report(profile, targets, start, days, **kwargs)["items"]


def swap_meal_options(
    meal: str,
    profile: dict,
    targets: dict,
    current_ref: str = "",
    *,
    user_id: int | None = None,
    strict_allergen: bool = False,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Berikan opsi pengganti menu yang aman untuk slot waktu makan tertentu."""
    pools = _build_safe_candidates(profile, targets, user_id=user_id, strict_allergen=strict_allergen)
    meal_times = profile.get("meal_schedule") or DEFAULT_MEAL_TIMES
    out = []
    for opt in pools.get(meal, []):
        if opt["key"] == current_ref:
            continue
        out.append(format_meal_item(meal, opt["parts"], profile, targets, meal_times.get(meal, DEFAULT_MEAL_TIMES[meal])))
        if len(out) >= limit:
            break
    return out
