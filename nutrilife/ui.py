"""Komponen UI bersama untuk halaman Streamlit."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from . import db, recommender, rules  # noqa: E402
from .config import MEALS  # noqa: E402
from .foods import NUTRIENT_LABELS, NUTRIENTS, allergen_labels, get_food  # noqa: E402
from .health import daily_targets  # noqa: E402
from .timeutil import iso, today  # noqa: E402

PRIMARY = "#2E7D5B"
LEVEL_ICON = {"ok": ":material/check_circle:", "info": ":material/info:", "warn": ":material/warning:", "danger": ":material/dangerous:"}


# ----------------------------------------------------------------- sesi
def user() -> dict:
    return st.session_state["user"]


def profile() -> dict:
    return db.get_profile(user()["id"])


def targets(prof: dict | None = None) -> dict:
    return daily_targets(prof or profile())


def require_profile() -> bool:
    """Tampilkan ajakan melengkapi profil bila belum ada. True bila profil tersedia."""
    if db.has_profile(user()["id"]):
        return True
    st.info("Lengkapi **Profil Kesehatan** terlebih dahulu agar analisis dan rekomendasi sesuai kondisi Anda.", icon=":material/person:")
    if st.button("Buka Profil", type="primary", icon=":material/arrow_forward:"):
        st.switch_page("views/profile.py")
    return False


# ------------------------------------------------------------ tampilan
def assessment_box(ev: dict) -> None:
    box = {"sesuai": st.success, "perhatikan": st.warning, "tidak_sesuai": st.error}[ev["verdict"]]
    icon = {"sesuai": ":material/check_circle:", "perhatikan": ":material/warning:", "tidak_sesuai": ":material/block:"}[ev["verdict"]]
    box(f"**{ev['label']}**", icon=icon)
    for f in ev["findings"]:
        st.markdown(f"{LEVEL_ICON[f['level']]} {f['text']}")


def allergen_caption(food_like: dict) -> None:
    labels = allergen_labels()
    if food_like["allergens"]:
        st.caption("Alergen dalam komposisi: " + ", ".join(labels.get(a, a) for a in food_like["allergens"]))
    if food_like["may_contain"]:
        st.caption("Mungkin mengandung: " + ", ".join(labels.get(a, a) for a in food_like["may_contain"]))


def nutrient_table(nutrients: dict) -> pd.DataFrame:
    return pd.DataFrame({"Zat gizi": [NUTRIENT_LABELS[n] for n in NUTRIENTS], "Jumlah": [nutrients[n] for n in NUTRIENTS]})


def macro_metrics(nutrients: dict) -> None:
    cols = st.columns(4)
    cols[0].metric("Kalori", f"{nutrients['calories']:.0f} kkal")
    cols[1].metric("Protein", f"{nutrients['protein']:.1f} g")
    cols[2].metric("Karbohidrat", f"{nutrients['carbs']:.1f} g")
    cols[3].metric("Lemak", f"{nutrients['fat']:.1f} g")


def nutrient_chart(nutrients: dict, tg: dict) -> None:
    """Bar horizontal: persentase tiap zat gizi terhadap target/batas harian."""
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
    pct = [100 * r[1] / r[2] if r[2] else 0 for r in refs]
    colors = [("#C0392B" if (r[3] and p > 50) else "#E0A030" if (r[3] and p > 30) else PRIMARY) for r, p in zip(refs, pct)]
    fig, ax = plt.subplots(figsize=(6, 3.4))
    ax.barh(labels[::-1], pct[::-1], color=colors[::-1])
    ax.axvline(100, color="#888", linestyle="--", linewidth=1)
    for y, p in enumerate(pct[::-1]):
        ax.text(p + 1, y, f"{p:.0f}%", va="center", fontsize=8)
    ax.set_xlim(0, max(110, max(pct) + 15))
    ax.set_xlabel("% dari target / batas harian")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)


def log_form(food: dict, portion: float, key: str, default_meal: str = "makan_siang", source: str = "search") -> None:
    c1, c2, c3 = st.columns([2, 2, 1], vertical_alignment="bottom")
    meal = c1.selectbox("Waktu makan", list(MEALS), index=list(MEALS).index(default_meal), format_func=MEALS.get, key=f"{key}_meal")
    when = c2.date_input("Tanggal", value=today(), key=f"{key}_date")
    if c3.button("Catat", key=f"{key}_btn", type="primary", icon=":material/add:", width="stretch"):
        db.add_food_log(user()["id"], iso(when), meal, food, portion, source)
        st.toast(f"{food['name']} dicatat ke {MEALS[meal].lower()}.", icon=":material/check:")


def food_detail(food: dict, key: str, default_meal: str = "makan_siang", source: str = "search") -> None:
    """Kartu lengkap: nutrisi, kesesuaian, pencatatan, dan alternatif."""
    prof = profile()
    tg = targets(prof)
    st.subheader(food["name"])
    st.caption(f"{food['category']} | porsi standar: {food['portion_desc']}")
    portion = st.number_input("Jumlah porsi", min_value=0.25, max_value=10.0, value=1.0, step=0.25, key=f"{key}_portion")

    ev = rules.evaluate([(food, portion)], prof, tg, default_meal)
    left, right = st.columns([1, 1])
    with left:
        macro_metrics(ev["nutrients"])
        st.dataframe(nutrient_table(ev["nutrients"]), hide_index=True, width="stretch")
        allergen_caption(food)
    with right:
        nutrient_chart(ev["nutrients"], tg)

    st.markdown("##### Kesesuaian dengan profil Anda")
    assessment_box(ev)
    st.caption("Informasi alergi berdasarkan data komposisi umum. Selalu periksa label bahan atau tanyakan penjual.")

    log_form(food, portion, key, default_meal, source)

    with st.expander("Alternatif yang lebih sesuai"):
        alts = recommender.alternatives(food["id"], prof, tg, default_meal, top_n=5)
        if not alts:
            st.write("Belum ada alternatif yang lebih baik di database.")
        for a in alts:
            f = a["food"]
            st.markdown(f"**{f['name']}** ({f['portion_desc']}): {f['calories']:.0f} kkal, protein {f['protein']:g} g, natrium {f['sodium_mg']:.0f} mg")


def food_by_id(food_id: str) -> dict:
    return get_food(food_id)
