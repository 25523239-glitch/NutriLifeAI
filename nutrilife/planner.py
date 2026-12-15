"""Pembuat rencana harian/mingguan/bulanan: makan, gym, olahraga, air, tidur, kebiasaan sehat."""
from __future__ import annotations

from datetime import date, timedelta

from .config import MEALS
from .foods import get_food, load_foods
from .recommender import recommend
from .rules import evaluate

MEAL_TIMES = {"sarapan": "07:00", "makan_siang": "12:30", "camilan": "16:00", "makan_malam": "19:00"}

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
]

HABITS = [
    "Jalan kaki 10 menit setelah makan siang",
    "Ganti satu minuman manis dengan air putih",
    "Tambahkan satu porsi sayur pada makan malam",
    "Peregangan 10 menit sebelum tidur",
    "Kurangi layar gawai 30 menit sebelum tidur",
    "Siapkan bekal/menu untuk besok",
    "Makan perlahan, berhenti saat 80% kenyang",
    "Pilih buah segar sebagai camilan",
    "Baca label kemasan: periksa gula dan natrium",
]


def _pick_vegetable(profile: dict, targets: dict, offset: int) -> dict | None:
    df = load_foods()
    options = []
    for _, row in df[df["category"] == "Sayur"].iterrows():
        f = row.to_dict()
        if set(profile.get("allergies") or []) & set(f["allergens"]):
            continue
        if evaluate([(f, 1.0)], profile, targets, "makan_siang")["verdict"] == "tidak_sesuai":
            continue
        options.append(f)
    return options[offset % len(options)] if options else None


def _build_meal(meal: str, rec: dict, profile: dict, targets: dict, day_idx: int) -> dict:
    main = rec["food"]
    parts = [(main, 1.0)]
    if main["category"] == "Lauk" and meal in ("makan_siang", "makan_malam"):
        goals = set(profile.get("goals") or [])
        conditions = set(profile.get("conditions") or [])
        carb_id = "nasi_merah" if ("diabetes" in conditions or "turun_bb" in goals) else "nasi_putih"
        carb_mult = 1.5 if goals & {"otot", "naik_bb"} else 1.0
        parts.append((get_food(carb_id), carb_mult))
        veg = _pick_vegetable(profile, targets, day_idx)
        if veg:
            parts.append((veg, 1.0))
    ev = evaluate(parts, profile, targets, meal)
    n = ev["nutrients"]
    title = " + ".join(f["name"] if m == 1.0 else f"{f['name']} (x{m:g})" for f, m in parts)
    return {
        "category": meal,
        "title": title,
        "detail": f"{n['calories']:.0f} kkal | P {n['protein']:.0f} g | K {n['carbs']:.0f} g | L {n['fat']:.0f} g",
        "time": MEAL_TIMES[meal],
        "ref": ",".join(f"{f['id']}:{m:g}" for f, m in parts),
    }


def generate_plan(profile: dict, targets: dict, start: date, days: int = 7) -> list[dict]:
    goals = set(profile.get("goals") or [])
    gym_days = int(profile.get("gym_days") or 0)
    gym_weekdays = set(GYM_PATTERNS.get(min(gym_days, 7), []))

    pools = {m: recommend(profile, targets, meal=m, top_n=12) for m in MEALS}
    items: list[dict] = []
    gym_counter = 0
    for d in range(days):
        day = start + timedelta(days=d)
        iso = day.isoformat()
        used: set[str] = set()
        for meal in ("sarapan", "makan_siang", "camilan", "makan_malam"):
            pool = pools[meal]
            if not pool:
                continue
            for k in range(len(pool)):
                rec = pool[(d * 2 + k) % len(pool)]
                if rec["food"]["id"] not in used:
                    break
            used.add(rec["food"]["id"])
            items.append({"date": iso, **_build_meal(meal, rec, profile, targets, d)})

        wd = day.weekday()
        if wd in gym_weekdays:
            if "otot" in goals:
                focus = MUSCLE_SPLIT[gym_counter % len(MUSCLE_SPLIT)]
                detail = f"Latihan beban: {focus}. Protein 20-30 g dalam 2 jam setelah latihan."
            else:
                detail = "Latihan beban seluruh tubuh + kardio 15 menit. Cukup minum sebelum, saat, dan sesudah latihan."
            gym_counter += 1
            items.append({"date": iso, "category": "gym", "title": "Latihan gym", "detail": detail, "time": "17:30", "ref": ""})
        elif wd == 6:
            items.append({"date": iso, "category": "olahraga", "title": "Peregangan / yoga ringan 15 menit", "detail": "Hari pemulihan aktif.", "time": "07:30", "ref": ""})
        elif wd in (1, 3, 5) or profile.get("activity") == "sedentari":
            items.append({"date": iso, "category": "olahraga", "title": "Jalan cepat 30 menit", "detail": "Intensitas sedang; Anda masih bisa berbicara namun tidak bernyanyi.", "time": "06:00", "ref": ""})

        items.append({"date": iso, "category": "air", "title": f"Minum air {targets['water_ml'] / 1000:.1f} liter", "detail": "Bagi merata: sekitar 1 gelas (250 ml) setiap 2 jam.", "time": "08:00", "ref": ""})
        hours = targets["sleep_hours"]
        items.append({"date": iso, "category": "tidur", "title": f"Tidur {hours:g} jam", "detail": "Tidur 22:30, bangun sekitar 06:00 (sesuaikan jadwal Anda).", "time": "22:30", "ref": ""})
        items.append({"date": iso, "category": "kebiasaan", "title": HABITS[(d + start.toordinal()) % len(HABITS)], "detail": "", "time": "", "ref": ""})
    return items


CATEGORY_LABELS = {
    **MEALS,
    "gym": "Gym",
    "olahraga": "Olahraga",
    "air": "Air minum",
    "tidur": "Tidur",
    "kebiasaan": "Kebiasaan sehat",
    "lainnya": "Lainnya",
}
