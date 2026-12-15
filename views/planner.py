import calendar
from datetime import timedelta

import pandas as pd
import streamlit as st

from nutrilife import db, ui
from nutrilife.config import MEALS
from nutrilife.foods import get_food
from nutrilife.planner import CATEGORY_LABELS, generate_plan
from nutrilife.timeutil import DAY_NAMES, MONTH_NAMES, fmt_date, iso, today, week_start

st.title("Planner Mingguan & Bulanan")
st.caption("Jadwal makan, gym, olahraga, air, tidur, dan kebiasaan sehat. Dibuat otomatis dari profil Anda dan bisa diubah.")

if not ui.require_profile():
    st.stop()

u = ui.user()
prof = ui.profile()
tg = ui.targets(prof)

with st.expander("Buat rencana otomatis", expanded=not db.get_plan_items(u["id"], iso(today()), iso(today() + timedelta(days=30)))):
    c = st.columns([2, 2, 1], vertical_alignment="bottom")
    start = c[0].date_input("Mulai tanggal", value=today(), key="plan_start")
    span = c[1].selectbox("Durasi", [7, 14, 30], format_func=lambda d: {7: "1 minggu", 14: "2 minggu", 30: "1 bulan (30 hari)"}[d])
    if c[2].button("Buat rencana", type="primary", icon=":material/auto_awesome:", width="stretch"):
        items = generate_plan(prof, tg, start, span)
        db.replace_auto_plan(u["id"], iso(start), iso(start + timedelta(days=span - 1)), items)
        st.toast(f"{len(items)} item rencana dibuat.", icon=":material/check:")
        st.rerun()
    st.caption("Membuat ulang rencana akan mengganti item otomatis pada rentang tanggal tersebut. Item yang Anda tambahkan sendiri tidak terhapus.")

tab_week, tab_month, tab_add = st.tabs(["Mingguan", "Bulanan", "Tambah kegiatan"])


def render_item(item: dict) -> None:
    c = st.columns([6, 1, 1], vertical_alignment="center")
    label = f"{item['plan_time'] or '--:--'} | {CATEGORY_LABELS.get(item['category'], item['category'])}: {item['title']}"
    checked = c[0].checkbox(label, value=bool(item["done"]), key=f"pl_{item['id']}", help=item["detail"] or None)
    if checked != bool(item["done"]):
        db.set_plan_done(u["id"], item["id"], checked)
        st.rerun()
    if item["category"] in MEALS and item["ref"]:
        if c[1].button("Catat", key=f"pl_log_{item['id']}", help="Catat sebagai sudah dimakan", icon=":material/add:"):
            for part in item["ref"].split(","):
                fid, mult = part.split(":")
                db.add_food_log(u["id"], item["plan_date"], item["category"], get_food(fid), float(mult), "planner")
            db.set_plan_done(u["id"], item["id"], True)
            st.toast("Makanan dicatat ke tracker.", icon=":material/check:")
            st.rerun()
    if c[2].button("", key=f"pl_del_{item['id']}", icon=":material/delete:", help="Hapus item"):
        db.delete_plan_item(u["id"], item["id"])
        st.rerun()
    if item["detail"]:
        st.caption(item["detail"])


with tab_week:
    ref = st.date_input("Pilih tanggal dalam minggu yang ingin dilihat", value=today(), key="week_ref")
    ws = week_start(ref)
    st.markdown(f"**Minggu {ws.day} {MONTH_NAMES[ws.month - 1]} - {(ws + timedelta(days=6)).day} {MONTH_NAMES[(ws + timedelta(days=6)).month - 1]} {ws.year}**")
    items = db.get_plan_items(u["id"], iso(ws), iso(ws + timedelta(days=6)))
    if not items:
        st.info("Belum ada rencana pada minggu ini. Gunakan 'Buat rencana otomatis' di atas.")
    for i in range(7):
        day = ws + timedelta(days=i)
        day_items = [x for x in items if x["plan_date"] == iso(day)]
        done = sum(x["done"] for x in day_items)
        title = f"{fmt_date(day)}" + (f"  ({done}/{len(day_items)} selesai)" if day_items else "")
        with st.expander(title, expanded=(day == today())):
            if not day_items:
                st.write("Tidak ada kegiatan.")
            for it in day_items:
                render_item(it)

with tab_month:
    c = st.columns(2)
    year = c[0].number_input("Tahun", 2024, 2100, today().year)
    month = c[1].selectbox("Bulan", range(1, 13), index=today().month - 1, format_func=lambda m: MONTH_NAMES[m - 1])
    first = today().replace(year=int(year), month=int(month), day=1)
    last_day = calendar.monthrange(first.year, first.month)[1]
    items = db.get_plan_items(u["id"], iso(first), iso(first.replace(day=last_day)))
    if not items:
        st.info("Belum ada rencana pada bulan ini.")
    else:
        stats = {}
        for it in items:
            s = stats.setdefault(it["plan_date"], [0, 0])
            s[0] += it["done"]
            s[1] += 1
        total_done = sum(s[0] for s in stats.values())
        total = sum(s[1] for s in stats.values())
        m = st.columns(3)
        m[0].metric("Item rencana", total)
        m[1].metric("Selesai", total_done)
        m[2].metric("Kepatuhan", f"{total_done / total:.0%}")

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
                    row[DAY_NAMES[idx][:3]] = f"{dnum}  |  {s[0]}/{s[1]}" if s else f"{dnum}"
            table.append(row)
        st.markdown("Tanggal | selesai/total kegiatan")
        st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")

        by_cat = {}
        for it in items:
            b = by_cat.setdefault(CATEGORY_LABELS.get(it["category"], it["category"]), [0, 0])
            b[0] += it["done"]
            b[1] += 1
        chart = pd.DataFrame({"Selesai (%)": {k: 100 * v[0] / v[1] for k, v in by_cat.items()}})
        st.markdown("**Kepatuhan per kategori**")
        st.bar_chart(chart, horizontal=True)

with tab_add:
    with st.form("add_plan", clear_on_submit=True):
        c = st.columns(3)
        d = c[0].date_input("Tanggal", value=today())
        cat = c[1].selectbox("Kategori", list(CATEGORY_LABELS), format_func=CATEGORY_LABELS.get, index=list(CATEGORY_LABELS).index("lainnya"))
        t = c[2].time_input("Jam", value=None)
        title = st.text_input("Kegiatan")
        detail = st.text_input("Keterangan (opsional)")
        if st.form_submit_button("Tambahkan", type="primary", icon=":material/add:"):
            if not title.strip():
                st.error("Nama kegiatan wajib diisi.")
            else:
                db.add_plan_item(u["id"], iso(d), cat, title.strip(), detail.strip(), t.strftime("%H:%M") if t else "")
                st.toast("Kegiatan ditambahkan.", icon=":material/check:")
