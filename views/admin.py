"""Admin Dashboard dengan Role-Based Access Control (RBAC) & prinsip Least Privilege.

PENTING:
- Hanya pengguna dengan role 'admin' yang dapat mengakses halaman ini.
- Admin TIDAK memiliki akses ke data kesehatan pribadi pengguna (catatan makan/medis pribadi);
  hanya statistik agregat anonim, manajemen katalog makanan, moderasi, backup, dan audit log.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, ui
from nutrilife.classifier import load_metrics, load_model_metadata
from nutrilife.config import BACKUP_DIR, FOOD_CATEGORIES
from nutrilife.exceptions import AuthorizationError, ValidationError
from nutrilife.foods import (
    allergen_labels,
    export_catalog_csv,
    import_foods_from_csv,
    load_foods,
    validate_food_record,
)

u = ui.user()
if u.get("role") != "admin":
    st.error("Akses ditolak: halaman ini hanya untuk administrator berwenang.", icon=":material/block:")
    st.stop()

design_system.render_page_header(
    "Admin Dashboard (RBAC)",
    "Tata kelola katalog nutrisi, moderasi makanan kustom, manajemen pengguna sesuai kewenangan, kesehatan sistem, backup, dan log audit.",
)

stats = db.admin_aggregate_stats(u["role"])
c = st.columns(5)
c[0].metric("Total Pengguna", stats["total_users"], f"{stats['active_users']} aktif", delta_color="off")
c[1].metric("Profil Terisi", stats["profiles_completed"])
c[2].metric("Total Log Makanan", stats["total_food_logs"])
c[3].metric("Antrean Moderasi", stats["pending_moderation"])
c[4].metric("Versi Skema DB", f"v{stats['schema_version']}")

tab_foods, tab_mod, tab_users, tab_sys, tab_logs = st.tabs([
    "Katalog Makanan & Impor",
    "Moderasi Custom Food",
    "Pengguna (RBAC)",
    "Sistem, Model & Backup",
    "Audit & Error Logs",
])

with tab_foods:
    st.subheader("Kelola Database Makanan Global")
    df_all = load_foods(user_id=None)
    st.caption(f"Total makanan global aktif: {len(df_all)} entri | Kategori: {df_all['category'].nunique()} | Alergen terdaftar: {len(allergen_labels())}")
    st.download_button(
        "Ekspor Seluruh Katalog (CSV)",
        data=export_catalog_csv(user_id=None),
        file_name="nutrilife_catalog_export.csv",
        mime="text/csv",
        icon=":material/download:",
    )

    with st.expander("Impor Massal Makanan (CSV tervalidasi & deduplikasi)"):
        up_csv = st.file_uploader("Unggah file CSV makanan", type=["csv"], key="admin_csv")
        if up_csv is not None and st.button("Validasi & Impor ke Katalog Global", type="primary"):
            res = import_foods_from_csv(up_csv.getvalue().decode("utf-8-sig"), owner_user_id=None)
            st.success(f"Diimpor: {res['imported']} | Duplikat dilewati: {res['duplicates_skipped']} | Ditolak: {len(res['rejected'])}")
            if res["rejected"]:
                st.dataframe(pd.DataFrame(res["rejected"]), hide_index=True, width="stretch")
            db.log_audit(u["id"], "admin_import_foods", actor_role="admin", metadata={"imported": res["imported"]})

    with st.expander("Tambah / Perbarui Satu Entri Makanan Global"):
        all_alg = allergen_labels()
        with st.form("admin_food_form", clear_on_submit=True):
            a1, a2, a3 = st.columns([1.2, 2, 1.5])
            fid = a1.text_input("ID unik*", placeholder="mis. soto_tangkar")
            fname = a2.text_input("Nama Indonesia*")
            fcat = a3.selectbox("Kategori", FOOD_CATEGORIES)
            b1, b2, b3, b4, b5 = st.columns(5)
            fpg = b1.number_input("Porsi (g)", 1.0, 2000.0, 150.0)
            fcal = b2.number_input("Kalori (kkal)", 0.0, 3000.0, 200.0)
            fcarb = b3.number_input("Karbo (g)", 0.0, 400.0, 20.0)
            fprot = b4.number_input("Protein (g)", 0.0, 200.0, 12.0)
            ffat = b5.number_input("Lemak (g)", 0.0, 200.0, 8.0)
            d1, d2, d3, d4, d5 = st.columns(5)
            fsat = d1.number_input("Lemak jenuh (g)", 0.0, 100.0, 2.0)
            fsug = d2.number_input("Gula (g)", 0.0, 200.0, 2.0)
            fsod = d3.number_input("Natrium (mg)", 0.0, 10000.0, 200.0)
            ffib = d4.number_input("Serat (g)", 0.0, 100.0, 2.0)
            fprice = d5.number_input("Est. harga (Rp, 0=kosong)", 0, 500000, 0, step=1000)
            fing = st.text_input("Bahan penyusun utama*", placeholder="mis. daging sapi, santan, kunyit")
            falg = st.multiselect("Alergen yang diketahui", list(all_alg), format_func=all_alg.get)
            h1, h2, h3 = st.columns(3)
            fhalal = h1.selectbox("Status halal", ["tidak_diketahui", "halal_umum", "halal_terverifikasi", "non_halal"])
            fveg = h2.checkbox("Vegetarian")
            fvegan = h3.checkbox("Vegan")
            fsrc = st.text_input("Sumber referensi*", value="TKPI Kemenkes RI")
            if st.form_submit_button("Simpan ke Katalog Global", type="primary"):
                rec = {
                    "id": fid, "name": fname, "category": fcat, "portion_desc": f"1 porsi ({fpg:g} g)",
                    "portion_g": fpg, "calories": fcal, "carbs": fcarb, "protein": fprot, "fat": ffat,
                    "sat_fat": fsat, "sugar": fsug, "sodium_mg": fsod, "fiber": ffib,
                    "ingredients": fing.strip(), "allergens": falg, "may_contain": [],
                    "halal_status": fhalal, "vegetarian": fveg or fvegan, "vegan": fvegan,
                    "price_idr": int(fprice) if fprice > 0 else None,
                    "data_source": fsrc, "confidence_level": "verified_reference",
                }
                errs = validate_food_record(rec)
                if errs:
                    for e in errs:
                        st.error(e)
                else:
                    db.upsert_food_item(rec, owner_user_id=None)
                    db.log_audit(u["id"], "admin_upsert_food", actor_role="admin", target_type="food_item", target_id=fid)
                    st.success(f"Entri '{fname}' tersimpan di katalog global.")

with tab_mod:
    st.subheader("Moderasi Makanan Kustom yang Diajukan Pengguna")
    db_foods = db.get_db_food_items(include_pending_all=True)
    pending = [f for f in db_foods if f.get("is_shared") and f.get("moderation_status") == "pending"]
    if not pending:
        st.caption("Tidak ada antrean moderasi makanan kustom.")
    for pf in pending:
        with st.container(border=True):
            mc1, mc2, mc3 = st.columns([4, 1, 1], vertical_alignment="center")
            mc1.markdown(f"**{pf['name']}** ({pf['category']}) | {pf['calories']} kkal | P {pf['protein']}g | K {pf['carbs']}g | L {pf['fat']}g")
            mc1.caption(f"Bahan: {pf.get('ingredients') or 'kosong'} | Alergen: {pf.get('allergens') or '-'}")
            if mc2.button("Setujui", key=f"mod_ok_{pf['id']}", type="primary", width="stretch"):
                db.moderate_food_item(pf["id"], "approved", u["id"], actor_role=u["role"])
                st.rerun()
            if mc3.button("Tolak", key=f"mod_no_{pf['id']}", width="stretch"):
                db.moderate_food_item(pf["id"], "rejected", u["id"], actor_role=u["role"])
                st.rerun()

with tab_users:
    st.subheader("Daftar Akun Pengguna (Tanpa Data Kesehatan Pribadi)")
    users = db.admin_list_users(u["role"])
    st.dataframe(pd.DataFrame(users), hide_index=True, width="stretch")
    target_uid = st.selectbox("Pilih akun untuk ubah status/role", [x["id"] for x in users], format_func=lambda i: next(f"#{x['id']} @{x['username']} ({x['role']})" for x in users if x["id"] == i))
    uc1, uc2, uc3 = st.columns(3)
    new_role = uc1.selectbox("Role", ["user", "admin"])
    new_active = uc2.selectbox("Status akun", [True, False], format_func=lambda b: "Aktif" if b else "Nonaktif")
    if uc3.button("Terapkan Perubahan", type="primary", width="stretch"):
        try:
            db.admin_set_user_status(u["id"], u["role"], target_uid, is_active=new_active, role=new_role)
            st.success("Status pengguna diperbarui.")
            st.rerun()
        except (AuthorizationError, ValidationError) as exc:
            st.error(str(exc))

with tab_sys:
    st.subheader("Kesehatan Sistem, Model AI & Backup Database")
    meta = load_model_metadata()
    metrics = load_metrics()
    st.json({"db_path": str(db.DB_PATH), "schema_version": stats["schema_version"], "model_metadata": meta, "has_metrics": bool(metrics)})
    if st.button("Buat Backup Database Sekarang", type="primary", icon=":material/backup:"):
        bpath = db.create_backup("admin")
        db.log_audit(u["id"], "admin_backup_db", actor_role="admin", target_id=bpath.name)
        st.success(f"Backup terverifikasi berhasil dibuat: `{bpath.name}`")
    if BACKUP_DIR.exists():
        bfiles = sorted(BACKUP_DIR.glob("*.db"), reverse=True)[:10]
        if bfiles:
            st.markdown("**Daftar Backup Terakhir**")
            for bf in bfiles:
                st.caption(f"- {bf.name} ({bf.stat().st_size // 1024} KB)")

with tab_logs:
    l1, l2 = st.tabs(["Audit Logs", "Error Logs"])
    with l1:
        alogs = db.get_audit_logs(limit=100, actor_role=u["role"])
        st.dataframe(pd.DataFrame(alogs) if alogs else pd.DataFrame([{"info": "Belum ada audit log"}]), hide_index=True, width="stretch")
    with l2:
        elogs = db.get_error_logs(limit=100, actor_role=u["role"])
        st.dataframe(pd.DataFrame(elogs) if elogs else pd.DataFrame([{"info": "Tidak ada error tercatat"}]), hide_index=True, width="stretch")
