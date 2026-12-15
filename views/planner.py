"""Smart Weekly & Monthly Planner berbasis MILP dengan idempotency, lock, swap, edit porsi, copy, dan grocery sync."""
from __future__ import annotations

import calendar
from datetime import timedelta

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, grocery, ui
from nutrilife.config import MEALS
from nutrilife.health import profile_signature
from nutrilife.planner import CATEGORY_LABELS, format_meal_item, generate_plan_with_report, parse_ref, swap_meal_options
from nutrilife.timeutil import DAY_NAMES, MONTH_NAMES, fmt_date, iso, week_start

design_system.render_page_header(
    "Smart Weekly & Monthly Planner",
    "Optimasi rencana makan berbasis MILP yang memprioritaskan keselamatan nutrisi, menjaga deviasi energi <= 10% bila feasible, serta terhubung ke Daftar Belanja dan Tracker.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
tg = ui.targets(prof)
prefs = ui.preferences()
strict = bool(prefs.get("strict_allergen_mode", True))
today_d = ui.user_today()
cur_sig = profile_signature(prof)
user_prices = db.get_user_food_prices(u["id"])
feedback = db.get_food_feedback(u["id"])

existing_upcoming = db.get_plan_items(u["id"], iso(today_d), iso(today_d + timedelta(days=30)))
stale = any(it.get("source") == "auto" and it.get("profile_hash") and it["profile_hash"] != cur_sig for it in existing_upcoming)
if stale:
    st.warning(
        "Profil kesehatan Anda berubah sejak rencana terakhir dibuat. Pertimbangkan membuat ulang rencana otomatis "
        "(item manual dan item terkunci tidak akan dihapus).",
        icon=":material/sync_problem:",
    )

with st.expander("Buat / Optimasi Rencana Otomatis (MILP)", expanded=not existing_upcoming):
    c = st.columns([1.8, 1.5, 1.5, 1.3], vertical_alignment="bottom")
    start = c[0].date_input("Mulai tanggal", value=today_d, key="plan_start")
    span = c[1].selectbox("Durasi", [1, 7, 14, 30], index=1, format_func=lambda d: {1: "1 hari (harian)", 7: "1 minggu (7 hari)", 14: "2 minggu (14 hari)", 30: "1 bulan (30 hari)"}[d])
    budget_opt = c[2].number_input("Anggaran/hari (Rp, 0=profil/bebas)", 0, 500000, int(prof.get("budget_daily_idr") or 0), step=5000)
    if c[3].button("Buat rencana", type="primary", icon=":material/auto_awesome:", width="stretch"):
        with st.spinner("Mengoptimasi kombinasi menu dan porsi..."):
            out = generate_plan_with_report(
                prof,
                tg,
                start,
                span,
                user_id=u["id"],
                strict_allergen=strict,
                budget_daily_idr=int(budget_opt) if budget_opt > 0 else None,
                user_prices=user_prices,
                feedback=feedback,
            )
            db.replace_auto_plan(
                u["id"],
                iso(start),
                iso(start + timedelta(days=span - 1)),
                out["items"],
                profile_hash=cur_sig,
            )
            st.session_state["last_plan_report"] = out["report"]
        st.toast(f"{len(out['items'])} item rencana dibuat.", icon=":material/check:")
        st.rerun()
    st.caption("Item manual dan item yang Anda kunci (Lock) tetap dipertahankan saat regenerasi.")

# Laporan kelayakan hasil optimasi terakhir
rep = st.session_state.get("last_plan_report")
if rep:
    if rep["feasible"]:
        st.success(
            f"Optimasi feasible untuk {rep['days']} hari | Deviasi energi rata-rata: **{rep['avg_calorie_dev_pct']}%** dari target {tg['calories']} kkal "
            f"| Estimasi biaya total: **Rp {rep['estimated_total_cost_idr']:,}** (referensi).",
            icon=":material/verified:",
        )
    else:
        st.warning(
            "Sebagian constraint tidak dapat dipenuhi sekaligus tanpa melanggar keselamatan nutrisi. "
            "Batas keselamatan tetap diprioritaskan:",
            icon=":material/warning:",
        )
        for uc in rep.get("unmet_constraints") or []:
            st.markdown(f"- {uc}")
        for sg in rep.get("safe_suggestions") or []:
            st.caption(f"Saran aman: {sg}")

tab_day, tab_week, tab_month, tab_add = st.tabs(["Harian", "Mingguan", "Bulanan & Kepatuhan", "Tambah Manual"])

_swap_pool_cache: dict[str, list[dict]] = {}


def _get_swaps(meal: str, current_ref: str) -> list[dict]:
    if meal not in _swap_pool_cache:
        _swap_pool_cache[meal] = swap_meal_options(
            meal, prof, tg, current_ref="", user_id=u["id"], strict_allergen=strict, limit=8
        )
    return [opt for opt in _swap_pool_cache[meal] if opt["ref"] != current_ref][:6]


def render_item(item: dict, scope: str = "wk") -> None:
    is_meal = item["category"] in MEALS and bool(item.get("ref"))
    already_logged = bool(item.get("logged_at"))
    locked = bool(item.get("locked"))
    kpref = f"pl_{scope}_{item['id']}"

    c = st.columns([5.2, 1.3, 0.9, 0.9], vertical_alignment="center")
    lock_tag = "[Terkunci] " if locked else ""
    label = f"{lock_tag}{item['plan_time'] or '--:--'} | {CATEGORY_LABELS.get(item['category'], item['category'])}: {item['title']}"
    checked = c[0].checkbox(label, value=bool(item["done"]), key=f"{kpref}_chk", help=item["detail"] or None)
    if checked != bool(item["done"]):
        db.set_plan_done(u["id"], item["id"], checked)
        st.rerun()

    if is_meal:
        if already_logged:
            c[1].caption("Tercatat")
        elif c[1].button("Catat", key=f"{kpref}_log", help="Catat sekali (idempoten) ke Food Diary", icon=":material/add:"):
            parts = parse_ref(item["ref"], user_id=u["id"])
            ok = db.log_plan_meal_idempotent(u["id"], item["id"], parts)
            if ok:
                st.toast("Menu dicatat ke Food Diary.", icon=":material/check:")
            else:
                st.info("Menu ini sudah pernah dicatat.")
            st.rerun()
    if c[2].button("", key=f"{kpref}_lock", icon=":material/lock:" if locked else ":material/lock_open:", help="Kunci/buka item agar tidak tertimpa saat regenerasi"):
        db.update_plan_item(u["id"], item["id"], locked=not locked)
        st.rerun()
    if c[3].button("", key=f"{kpref}_del", icon=":material/delete:", help="Hapus item"):
        db.delete_plan_item(u["id"], item["id"])
        st.rerun()

    if item["detail"]:
        st.caption(item["detail"])

    if is_meal:
        with st.expander(f"Ubah porsi / Ganti menu / Salin ({item['title'][:32]})", expanded=False):
            ac1, ac2, ac3 = st.columns([1.2, 2.2, 1.5], vertical_alignment="bottom")
            scale = ac1.number_input("Skala porsi", 0.5, 2.5, 1.0, 0.25, key=f"{kpref}_sc")
            if ac1.button("Terapkan porsi", key=f"{kpref}_apply_sc"):
                parts = [(f, round(m * scale, 2)) for f, m in parse_ref(item["ref"], user_id=u["id"])]
                recalc = format_meal_item(item["category"], parts, prof, tg, item["plan_time"] or "12:00", user_prices=user_prices)
                db.update_plan_item(
                    u["id"], item["id"], title=recalc["title"], detail=recalc["detail"],
                    ref=recalc["ref"], estimated_cost_idr=recalc["estimated_cost_idr"],
                )
                st.toast("Porsi diperbarui & nutrisi dievaluasi ulang.", icon=":material/check:")
                st.rerun()

            swaps = _get_swaps(item["category"], item["ref"])
            if swaps:
                sw_idx = ac2.selectbox("Ganti dengan menu aman lain", range(len(swaps)), format_func=lambda i: f"{swaps[i]['title']} ({swaps[i]['nutrients']['calories']:.0f} kkal)", key=f"{kpref}_sw")
                if ac2.button("Ganti Menu", key=f"{kpref}_apply_sw"):
                    chosen = swaps[sw_idx]
                    db.update_plan_item(
                        u["id"], item["id"], title=chosen["title"], detail=chosen["detail"],
                        ref=chosen["ref"], estimated_cost_idr=chosen["estimated_cost_idr"],
                    )
                    st.toast("Menu diganti & nutrisi dievaluasi ulang.", icon=":material/check:")
                    st.rerun()

            copy_d = ac3.date_input("Salin ke tanggal", value=today_d + timedelta(days=1), key=f"{kpref}_cp")
            if ac3.button("Salin Menu", key=f"{kpref}_apply_cp"):
                db.add_plan_item(
                    u["id"], iso(copy_d), item["category"], item["title"],
                    item["detail"], item["plan_time"] or "", item["ref"] or "", item.get("estimated_cost_idr"),
                )
                st.toast(f"Menu disalin ke {iso(copy_d)}.", icon=":material/check:")


with tab_day:
    day_pick = st.date_input("Tanggal", value=today_d, key="day_pick")
    d_items = db.get_plan_items(u["id"], iso(day_pick), iso(day_pick))
    if not d_items:
        st.info("Belum ada rencana pada tanggal ini.")
    else:
        for it in d_items:
            render_item(it, scope="day")

with tab_week:
    ref = st.date_input("Pilih tanggal dalam minggu", value=today_d, key="week_ref")
    ws = week_start(ref)
    we = ws + timedelta(days=6)
    hw1, hw2 = st.columns([3, 1.5], vertical_alignment="center")
    hw1.markdown(f"**Minggu {ws.day} {MONTH_NAMES[ws.month - 1]} - {we.day} {MONTH_NAMES[we.month - 1]} {ws.year}**")
    items = db.get_plan_items(u["id"], iso(ws), iso(we))
    if items and hw2.button("Buat Daftar Belanja Minggu Ini", icon=":material/shopping_cart:", width="stretch"):
        g_items = grocery.build_grocery_from_plan(items, user_id=u["id"], user_prices=user_prices)
        if g_items:
            db.create_grocery_list(u["id"], f"Belanja Minggu {iso(ws)}", g_items, iso(ws), iso(we))
            st.toast("Daftar belanja berhasil dibuat! Buka halaman Daftar Belanja.", icon=":material/check:")
    if not items:
        st.info("Belum ada rencana pada minggu ini. Gunakan 'Buat rencana' di atas.")
    for i in range(7):
        day = ws + timedelta(days=i)
        day_items = [x for x in items if x["plan_date"] == iso(day)]
        done = sum(x["done"] for x in day_items)
        est_day_cost = sum(int(x["estimated_cost_idr"] or 0) for x in day_items if x.get("estimated_cost_idr"))
        cost_str = f" | ~Rp {est_day_cost:,}" if est_day_cost else ""
        title = f"{fmt_date(day)}" + (f"  ({done}/{len(day_items)} selesai{cost_str})" if day_items else "")
        with st.expander(title, expanded=(day == today_d)):
            if not day_items:
                st.write("Tidak ada kegiatan.")
            for it in day_items:
                render_item(it)

with tab_month:
    c = st.columns(2)
    year = c[0].number_input("Tahun", 2024, 2100, today_d.year)
    month = c[1].selectbox("Bulan", range(1, 13), index=today_d.month - 1, format_func=lambda m: MONTH_NAMES[m - 1])
    first = today_d.replace(year=int(year), month=int(month), day=1)
    last_day = calendar.monthrange(first.year, first.month)[1]
    items = db.get_plan_items(u["id"], iso(first), iso(first.replace(day=last_day)))
    if not items:
        st.info("Belum ada rencana pada bulan ini.")
    else:
        stats: dict[str, list[int]] = {}
        for it in items:
            s = stats.setdefault(it["plan_date"], [0, 0])
            s[0] += it["done"]
            s[1] += 1
        total_done = sum(s[0] for s in stats.values())
        total = sum(s[1] for s in stats.values())
        est_month_cost = sum(int(it["estimated_cost_idr"] or 0) for it in items if it.get("estimated_cost_idr"))
        m = st.columns(4)
        m[0].metric("Total item", total)
        m[1].metric("Selesai", total_done)
        m[2].metric("Kepatuhan", f"{total_done / max(total, 1):.0%}")
        m[3].metric("Estimasi biaya bulan", f"Rp {est_month_cost:,}" if est_month_cost else "-")

        weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(first.year, first.month)
        table = []
        for wk in weeks:
            row = {}
            for idx, dnum in enumerate(wk):
                if dnum == 0:
                    row[DAY_NAMES[idx][:3]] = ""
                else:
                    d_iso = first.replace(day=dnum).isoformat()
                    s = stats.get(d_iso)
                    row[DAY_NAMES[idx][:3]] = f"{dnum} | {s[0]}/{s[1]}" if s else f"{dnum}"
            table.append(row)
        st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")

        by_cat: dict[str, list[int]] = {}
        for it in items:
            b = by_cat.setdefault(CATEGORY_LABELS.get(it["category"], it["category"]), [0, 0])
            b[0] += it["done"]
            b[1] += 1
        chart = pd.DataFrame({"Selesai (%)": {k: 100 * v[0] / v[1] for k, v in by_cat.items()}})
        st.bar_chart(chart, horizontal=True)

with tab_add:
    with st.form("add_plan", clear_on_submit=True):
        c = st.columns(3)
        d = c[0].date_input("Tanggal", value=today_d)
        cat = c[1].selectbox("Kategori", list(CATEGORY_LABELS), format_func=CATEGORY_LABELS.get, index=list(CATEGORY_LABELS).index("lainnya"))
        t = c[2].time_input("Jam", value=None)
        title = st.text_input("Kegiatan*")
        detail = st.text_input("Keterangan (opsional)")
        if st.form_submit_button("Tambahkan ke Rencana", type="primary", icon=":material/add:"):
            if not title.strip():
                st.error("Nama kegiatan wajib diisi.")
            else:
                db.add_plan_item(u["id"], iso(d), cat, title.strip(), detail.strip(), t.strftime("%H:%M") if t else "")
                st.toast("Kegiatan manual ditambahkan.", icon=":material/check:")
                st.rerun()
