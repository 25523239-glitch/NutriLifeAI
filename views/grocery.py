"""Smart Grocery List: agregasi otomatis dari planner/resep, konversi satuan, checklist, edit, dan ekspor."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from nutrilife import db, design_system, grocery, ui
from nutrilife.timeutil import iso

design_system.render_page_header(
    "Smart Grocery List (Daftar Belanja)",
    "Otomatis menggabungkan bahan dari Smart Planner atau Resep Tersimpan, mengelompokkan menurut kategori belanja, dan melacak estimasi pengeluaran.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
today_d = ui.user_today()
user_prices = db.get_user_food_prices(u["id"])

with st.expander("Buat Daftar Belanja Otomatis dari Planner", expanded=False):
    c1, c2, c3, c4 = st.columns([1.5, 1.5, 2, 1.3], vertical_alignment="bottom")
    g_start = c1.date_input("Dari tanggal", value=today_d, key="gr_s")
    g_end = c2.date_input("Sampai tanggal", value=today_d + timedelta(days=6), key="gr_e")
    g_title = c3.text_input("Nama daftar", value=f"Belanja {iso(g_start)} s/d {iso(g_end)}")
    if c4.button("Generate", type="primary", icon=":material/auto_awesome:", width="stretch"):
        p_items = db.get_plan_items(u["id"], iso(g_start), iso(g_end))
        built = grocery.build_grocery_from_plan(p_items, user_id=u["id"], user_prices=user_prices)
        if not built:
            st.warning("Belum ada menu makanan pada rentang tanggal tersebut di Planner.")
        else:
            db.create_grocery_list(u["id"], g_title, built, iso(g_start), iso(g_end))
            st.toast(f"Daftar belanja dengan {len(built)} item berhasil dibuat.", icon=":material/check:")
            st.rerun()

lists = db.get_grocery_lists(u["id"], limit=20)
if not lists:
    design_system.render_empty_state(
        "Belum ada daftar belanja",
        "Buat rencana makan di Smart Planner terlebih dahulu atau buat daftar kosong baru di bawah.",
        "Klik 'Buat Daftar Belanja Kosong' atau gunakan tombol Generate di atas.",
    )
    if st.button("Buat Daftar Belanja Baru (Manual)", type="primary", icon=":material/add:"):
        db.create_grocery_list(u["id"], f"Daftar Belanja {iso(today_d)}", [])
        st.rerun()
    st.stop()

list_ids = [gl["id"] for gl in lists]
l_col1, l_col2 = st.columns([4, 1], vertical_alignment="bottom")
active_id = l_col1.selectbox(
    "Pilih daftar belanja",
    list_ids,
    format_func=lambda i: next(f"{gl['title']} ({gl['created_at'][:10]})" for gl in lists if gl["id"] == i),
)
if l_col2.button("Hapus Daftar", icon=":material/delete:", width="stretch"):
    db.delete_grocery_list(u["id"], active_id)
    st.rerun()

active_meta = next(gl for gl in lists if gl["id"] == active_id)
items = db.get_grocery_items(u["id"], active_id)

# Filter kategori & toko
f1, f2 = st.columns(2)
cats = sorted({it["category"] for it in items})
stores = sorted({it.get("store_hint") or "Pasar / Supermarket" for it in items})
sel_cat = f1.selectbox("Filter kategori bahan", ["Semua"] + cats)
sel_store = f2.selectbox("Filter lokasi belanja", ["Semua"] + stores)

filtered = [
    it for it in items
    if (sel_cat == "Semua" or it["category"] == sel_cat)
    and (sel_store == "Semua" or (it.get("store_hint") or "Pasar / Supermarket") == sel_store)
]

done_cnt = sum(1 for it in items if it["checked"])
est_total = sum(int(it["estimated_price_idr"]) for it in items if it.get("estimated_price_idr") is not None)
m1, m2, m3 = st.columns(3)
m1.metric("Total item", len(items))
m2.metric("Sudah dibeli", f"{done_cnt} / {len(items)}")
m3.metric("Estimasi total (referensi)", f"Rp {est_total:,}")
st.caption("Estimasi harga menggunakan referensi umum atau harga yang Anda masukkan, bukan harga pasar real-time.")

for it in filtered:
    ic = st.columns([4.2, 1.4, 1.3, 0.7], vertical_alignment="center")
    chk = ic[0].checkbox(
        f"**{it['item_name']}** ({it['quantity']:g} {it['unit']}) - _{it['category']}_",
        value=bool(it["checked"]),
        key=f"gr_chk_{it['id']}",
    )
    if chk != bool(it["checked"]):
        db.update_grocery_item(u["id"], it["id"], checked=chk)
        st.rerun()
    ic[1].caption(it.get("store_hint") or "")
    ic[2].caption(f"~Rp {int(it['estimated_price_idr']):,}" if it.get("estimated_price_idr") is not None else "Harga belum diisi")
    if ic[3].button("", key=f"gr_del_{it['id']}", icon=":material/delete:", help="Hapus item"):
        db.delete_grocery_item(u["id"], it["id"])
        st.rerun()

if filtered:
    with st.expander("Edit kuantitas atau estimasi harga item"):
        edit_id = st.selectbox(
            "Pilih item untuk diubah",
            [it["id"] for it in filtered],
            format_func=lambda i: next(f"{x['item_name']} ({x['quantity']:g} {x['unit']})" for x in filtered if x["id"] == i),
            key="gr_edit_sel",
        )
        cur_it = next(x for x in filtered if x["id"] == edit_id)
        with st.form("edit_gr_item"):
            e1, e2 = st.columns(2)
            eqty = e1.number_input("Kuantitas baru", 0.1, 10000.0, float(cur_it["quantity"]), step=0.5)
            eprice = e2.number_input(
                "Estimasi harga baru (Rp)",
                0,
                5000000,
                int(cur_it["estimated_price_idr"] or 0),
                step=1000,
            )
            if st.form_submit_button("Simpan Perubahan Item", type="primary", icon=":material/save:"):
                db.update_grocery_item(u["id"], edit_id, quantity=eqty, estimated_price_idr=int(eprice))
                st.toast("Item belanja diperbarui.", icon=":material/check:")
                st.rerun()

with st.expander("Tambah item belanja manual"):
    with st.form("add_gr_item", clear_on_submit=True):
        a1, a2, a3, a4 = st.columns([2.2, 1.3, 1, 1])
        iname = a1.text_input("Nama bahan*")
        icat = a2.selectbox("Kategori", list(dict.fromkeys(grocery.AISLE_MAP.values())))
        iqty = a3.number_input("Jumlah", 0.1, 10000.0, 1.0)
        iunit = a4.text_input("Satuan", value="ikat")
        a5, a6 = st.columns(2)
        iprice = a5.number_input("Estimasi harga (Rp, 0=kosong)", 0, 5000000, 0, step=1000)
        istore = a6.text_input("Toko / pasar", value="Pasar Tradisional")
        if st.form_submit_button("Tambahkan Item", type="primary", icon=":material/add:"):
            if not iname.strip():
                st.error("Nama bahan wajib diisi.")
            else:
                db.add_grocery_item(u["id"], active_id, iname, icat, iqty, iunit, int(iprice) if iprice > 0 else None, istore)
                st.rerun()

st.divider()
ex1, ex2 = st.columns(2)
ex1.download_button(
    "Ekspor Daftar Belanja (CSV)",
    data=grocery.export_grocery_csv(items),
    file_name=f"daftar_belanja_{active_id}.csv",
    mime="text/csv",
    icon=":material/download:",
    width="stretch",
)
ex2.download_button(
    "Ekspor Daftar Belanja (Teks / WhatsApp)",
    data=grocery.export_grocery_text(active_meta["title"], items),
    file_name=f"daftar_belanja_{active_id}.txt",
    mime="text/plain",
    icon=":material/description:",
    width="stretch",
)
