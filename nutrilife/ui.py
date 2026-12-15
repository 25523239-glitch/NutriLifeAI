"""Komponen UI bersama & sumber kebenaran sesi untuk halaman Streamlit NutriLife AI."""
from __future__ import annotations

import logging

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from . import db, design_system, logging_util, recommender, rules  # noqa: E402
from .config import MEALS  # noqa: E402
from .foods import NUTRIENT_LABELS, NUTRIENTS, OPTIONAL_NUTRIENTS, allergen_labels, per_100g  # noqa: E402
from .health import daily_targets  # noqa: E402
from .timeutil import iso, today  # noqa: E402

_LOGGER = logging_util.get_logger("nutrilife.ui")

PRIMARY = "#047857"
LEVEL_ICON = {
    "ok": ":material/check_circle:",
    "info": ":material/info:",
    "warn": ":material/warning:",
    "danger": ":material/dangerous:",
}


# ----------------------------------------------------------------- sesi & konteks terpusat
def user() -> dict:
    return st.session_state["user"]


def preferences() -> dict:
    uid = user()["id"]
    prefs = db.get_preferences(uid)
    return prefs


def current_theme() -> str:
    if "theme" in st.session_state:
        return st.session_state["theme"]
    if "user" in st.session_state:
        t = preferences().get("theme", "light")
        st.session_state["theme"] = t
        return t
    return "light"


def is_imperial(prefs: dict | None = None) -> bool:
    p = prefs if prefs is not None else (preferences() if "user" in st.session_state else {})
    return str(p.get("units", "")).startswith("Imperial")


def fmt_weight(kg: float | None, prefs: dict | None = None) -> str:
    if kg is None:
        return "Tidak tersedia"
    if is_imperial(prefs):
        return f"{float(kg) * 2.20462:.1f} lb"
    return f"{float(kg):g} kg"


def fmt_weight_delta(delta_kg: float | None, prefs: dict | None = None) -> str:
    if delta_kg is None:
        return "Tidak tersedia"
    if is_imperial(prefs):
        return f"{float(delta_kg) * 2.20462:+.1f} lb"
    return f"{float(delta_kg):+.1f} kg"


def fmt_height(cm: float | None, prefs: dict | None = None) -> str:
    if cm is None:
        return "Tidak tersedia"
    if is_imperial(prefs):
        total_in = float(cm) / 2.54
        ft = int(total_in // 12)
        inch = round(total_in % 12, 1)
        return f"{ft}'{inch:g}\""
    return f"{float(cm):g} cm"


def fmt_water(ml: float | None, prefs: dict | None = None) -> str:
    if ml is None:
        return "Belum dicatat"
    if is_imperial(prefs):
        return f"{float(ml) / 29.5735:.1f} fl oz"
    return f"{int(round(float(ml)))} ml"


def user_today():
    tz_name = preferences().get("timezone") if "user" in st.session_state else None
    return today(tz_name)


def profile() -> dict:
    return db.get_profile(user()["id"])


def targets(prof: dict | None = None) -> dict:
    """Satu sumber kebenaran target gizi harian: menggabungkan profil + berat badan tracker terhaluskan."""
    uid = user()["id"]
    p = prof or profile()
    recent_w = db.recent_weights(uid, limit=7)
    tg = daily_targets(p, recent_tracker_weights=recent_w)
    # Catat snapshot target untuk hari ini jika profil sudah dibuat
    if db.has_profile(uid):
        try:
            db.save_target_snapshot(uid, iso(user_today()), tg, weight_used_kg=tg.get("weight_used_kg"))
        except Exception as exc:
            logging_util.log_event(_LOGGER, logging.DEBUG, "Could not persist target snapshot", error=type(exc).__name__)
    return tg


def today_consumed(log_date: str | None = None) -> dict[str, float]:
    uid = user()["id"]
    day = log_date or iso(user_today())
    logs = db.get_food_logs(uid, day, day)
    return {
        k: round(sum(float(entry.get(k) or 0.0) for entry in logs), 1)
        for k in ("calories", "protein", "carbs", "fat", "sodium_mg", "sugar", "sat_fat", "fiber")
    }


def require_profile() -> bool:
    """Tampilkan ajakan melengkapi profil bila belum ada. True bila profil tersedia."""
    if db.has_profile(user()["id"]):
        return True
    design_system.render_empty_state(
        "Profil kesehatan Anda belum dilengkapi",
        "Data usia, tinggi, berat badan, alergi, dan tujuan diperlukan agar perhitungan gizi serta filter keamanan akurat.",
        "Klik tombol di bawah untuk menyelesaikan onboarding profil kesehatan.",
    )
    if st.button("Lengkapi Profil Sekarang", type="primary", icon=":material/arrow_forward:"):
        st.switch_page("views/profile.py")
    return False


# ------------------------------------------------------------ komponen tampilan
def assessment_box(ev: dict) -> None:
    box_map = {
        "sesuai": st.success,
        "perhatikan": st.warning,
        "tidak_sesuai": st.error,
        "tidak_dapat_dipastikan": st.warning,
    }
    icon_map = {
        "sesuai": ":material/check_circle:",
        "perhatikan": ":material/warning:",
        "tidak_sesuai": ":material/block:",
        "tidak_dapat_dipastikan": ":material/help:",
    }
    verdict = ev["verdict"]
    box_map.get(verdict, st.info)(f"**{ev['label']}** (Skor kesesuaian: {ev['score']}/100)", icon=icon_map.get(verdict, ":material/info:"))
    for f in ev["findings"]:
        ref = f" _({f['rule_ref']})_" if f.get("rule_ref") else ""
        st.markdown(f"{LEVEL_ICON.get(f['level'], ':material/info:')} {f['text']}{ref}")
    if ev.get("portion_recommendation"):
        st.info(ev["portion_recommendation"], icon=":material/tune:")
    for hw in ev.get("health_warnings") or []:
        st.warning(hw, icon=":material/health_and_safety:")
    meta_parts = [f"Ketidakpastian data: **{ev.get('uncertainty_level', 'rendah')}**"]
    if ev.get("rule_references"):
        meta_parts.append("Referensi: " + "; ".join(ev["rule_references"][:3]))
    st.caption(" | ".join(meta_parts))


def allergen_caption(food_like: dict) -> None:
    labels = allergen_labels()
    if food_like.get("allergens"):
        st.caption("Alergen diketahui: " + ", ".join(labels.get(a, a) for a in food_like["allergens"]))
    if food_like.get("may_contain"):
        st.caption("Potensi kontaminasi silang: " + ", ".join(labels.get(a, a) for a in food_like["may_contain"]))
    if not food_like.get("allergens") and not food_like.get("may_contain"):
        st.caption("Tidak ada alergen utama tercatat di basis data. Tetap verifikasi label kemasan atau penjual.")


def nutrient_table(nutrients: dict, food: dict | None = None, mult: float = 1.0) -> pd.DataFrame:
    rows = [{"Zat gizi": NUTRIENT_LABELS[n], "Jumlah": f"{nutrients[n]:g}"} for n in NUTRIENTS]
    if food is not None:
        for opt in OPTIONAL_NUTRIENTS:
            val = food.get(opt)
            if val is not None and not (isinstance(val, float) and pd.isna(val)):
                rows.append({"Zat gizi": NUTRIENT_LABELS[opt], "Jumlah": f"{round(float(val) * mult, 1):g}"})
            else:
                rows.append({"Zat gizi": NUTRIENT_LABELS[opt], "Jumlah": "Tidak diketahui"})
    return pd.DataFrame(rows)


def macro_metrics(nutrients: dict) -> None:
    cols = st.columns(4)
    cols[0].metric("Kalori", f"{nutrients['calories']:.0f} kkal")
    cols[1].metric("Protein", f"{nutrients['protein']:.1f} g")
    cols[2].metric("Karbohidrat", f"{nutrients['carbs']:.1f} g")
    cols[3].metric("Lemak", f"{nutrients['fat']:.1f} g")


def nutrient_chart(nutrients: dict, tg: dict) -> None:
    """Bar horizontal persentase tiap zat gizi terhadap target/batas harian."""
    tk = design_system.get_tokens(current_theme())
    refs = [
        ("Kalori", nutrients["calories"], tg["calories"], False),
        ("Protein", nutrients["protein"], tg["protein_g"], False),
        ("Karbohidrat", nutrients["carbs"], tg["carbs_g"], False),
        ("Lemak", nutrients["fat"], tg["fat_g"], False),
        ("Serat", nutrients["fiber"], tg["fiber_min_g"], False),
        ("Lemak jenuh", nutrients["sat_fat"], tg["sat_fat_max_g"], True),
        ("Gula", nutrients["sugar"], tg["sugar_max_g"], True),
        ("Natrium", nutrients["sodium_mg"], tg["sodium_max_mg"], True),
    ]
    labels = [r[0] for r in refs]
    pct = [100.0 * r[1] / r[2] if r[2] else 0.0 for r in refs]
    colors = [
        (tk["danger_fg"] if (r[3] and p > 50) else tk["warn_fg"] if (r[3] and p > 30) else tk["chart_primary"])
        for r, p in zip(refs, pct, strict=True)
    ]
    fig, ax = plt.subplots(figsize=(6, 3.4))
    fig.patch.set_facecolor(tk["surface"])
    ax.set_facecolor(tk["surface"])
    ax.barh(labels[::-1], pct[::-1], color=colors[::-1])
    ax.axvline(100, color=tk["chart_muted"], linestyle="--", linewidth=1)
    for y, p in enumerate(pct[::-1]):
        ax.text(p + 1.5, y, f"{p:.0f}%", va="center", fontsize=8.5, color=tk["text"])
    ax.set_xlim(0, max(115, max(pct) + 18))
    ax.set_xlabel("% dari target / batas harian", color=tk["muted"])
    ax.tick_params(colors=tk["text"], labelsize=8.5)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines["left"].set_color(tk["border"])
    ax.spines["bottom"].set_color(tk["border"])
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)


def log_form(food: dict, portion: float, key: str, default_meal: str = "makan_siang", source: str = "search") -> None:
    c1, c2, c3 = st.columns([2, 2, 1], vertical_alignment="bottom")
    meal = c1.selectbox("Waktu makan", list(MEALS), index=list(MEALS).index(default_meal), format_func=MEALS.get, key=f"{key}_meal")
    when = c2.date_input("Tanggal", value=user_today(), key=f"{key}_date")
    if c3.button("Catat", key=f"{key}_btn", type="primary", icon=":material/add:", width="stretch"):
        db.add_food_log(user()["id"], iso(when), meal, food, portion, source)
        st.toast(f"{food['name']} dicatat ke {MEALS[meal].lower()}.", icon=":material/check:")


def food_detail(food: dict, key: str, default_meal: str = "makan_siang", source: str = "search") -> None:
    """Kartu lengkap: profil gizi per porsi & per 100g, sumber data, favorit, safety engine, pencatatan, dan alternatif."""
    uid = user()["id"]
    prof = profile()
    tg = targets(prof)
    prefs = preferences()
    strict = bool(prefs.get("strict_allergen_mode", True))
    favs = db.get_favorites(uid)
    is_fav = food["id"] in favs

    h1, h2 = st.columns([5, 1], vertical_alignment="center")
    with h1:
        st.subheader(food["name"])
        badges = [food["category"], f"Porsi standar: {food['portion_desc']}"]
        if food.get("halal_status") == "halal_terverifikasi":
            badges.append("Halal terverifikasi")
        elif food.get("halal_status") == "halal_umum":
            badges.append("Umumnya halal")
        if food.get("vegan"):
            badges.append("Vegan")
        elif food.get("vegetarian"):
            badges.append("Vegetarian")
        raw_price = food.get("price_idr")
        if raw_price is not None and not pd.isna(raw_price) and float(raw_price) > 0:
            badges.append(f"Est. Rp {int(round(float(raw_price))):,}")
        st.caption(" | ".join(badges))
        if food.get("description"):
            st.write(food["description"])
    with h2:
        fav_label = "Favorit" if is_fav else "Simpan Favorit"
        fav_icon = ":material/favorite:" if is_fav else ":material/favorite_border:"
        if st.button(fav_label, key=f"{key}_fav", icon=fav_icon, width="stretch"):
            db.toggle_favorite(uid, food["id"])
            st.rerun()

    c_p, c_mode = st.columns([1.2, 2], vertical_alignment="bottom")
    portion = c_p.number_input("Jumlah porsi", min_value=0.25, max_value=10.0, value=1.0, step=0.25, key=f"{key}_portion")
    show_100g = c_mode.toggle("Tampilkan normalisasi per 100 g/ml", value=False, key=f"{key}_100g")

    consumed = today_consumed()
    ev = rules.evaluate([(food, portion)], prof, tg, default_meal, daily_consumed=consumed, strict_allergen=strict)
    display_nutrients = per_100g(food) if show_100g else ev["nutrients"]
    mult_for_table = (100.0 / float(food.get("portion_g") or 100.0)) if show_100g else portion

    left, right = st.columns([1, 1])
    with left:
        macro_metrics(display_nutrients)
        st.dataframe(nutrient_table(display_nutrients, food=food, mult=mult_for_table), hide_index=True, width="stretch")
        allergen_caption(food)
        if food.get("ingredients"):
            st.caption(f"Komposisi utama: {food['ingredients'].replace(';', ', ')}")
        st.caption(
            f"Sumber data: {food.get('data_source', 'TKPI/USDA')} "
            f"(tingkat keyakinan: {food.get('confidence_level', 'verified_reference')}, "
            f"verifikasi: {food.get('verified_date') or 'belum terverifikasi'})"
        )
    with right:
        nutrient_chart(ev["nutrients"], tg)

    st.markdown("##### Evaluasi Keselamatan & Kesesuaian Profil")
    assessment_box(ev)

    log_form(food, portion, key, default_meal, source)

    with st.expander("Alternatif yang lebih sesuai"):
        alts = recommender.alternatives(food["id"], prof, tg, default_meal, top_n=5, user_id=uid, strict_allergen=strict)
        if not alts:
            st.write("Belum ada alternatif yang lebih sesuai di database.")
        for a in alts:
            f = a["food"]
            why = f" ({'; '.join(a.get('reasons') or [])})" if a.get("reasons") else ""
            st.markdown(
                f"- **{f['name']}** ({f['portion_desc']}): {f['calories']:.0f} kkal, "
                f"protein {f['protein']:g} g, natrium {f['sodium_mg']:.0f} mg{why}"
            )
