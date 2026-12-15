"""Wearable & Health Platform Integration Hub: arsitektur jujur berbasis consent, import file resmi, deduplikasi, dan revoke access."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from nutrilife import db, design_system, ui, wearables
from nutrilife.exceptions import ValidationError

design_system.render_page_header(
    "Integrasi Wearable & Platform Kesehatan",
    "Hubungkan data langkah, tidur, detak jantung, berat badan, dan energi aktif melalui mekanisme persetujuan eksplisit serta impor file resmi tanpa integrasi palsu.",
)

if not ui.require_profile():
    st.stop()

u = ui.user()
conns = {c["provider"]: c for c in db.get_wearable_connections(u["id"])}

st.info(
    "Transparansi Arsitektur: Apple Health (HealthKit) dan Android Health Connect memerlukan aplikasi mobile native, "
    "sedangkan sinkronisasi live Fitbit/Garmin memerlukan kredensial OAuth2 terdaftar. Pada aplikasi web ini, Anda dapat "
    "mengimpor langsung file ekspor resmi (`export.xml` Apple Health, atau JSON/CSV dari Health Connect, Fitbit, dan Garmin) "
    "dengan deduplikasi otomatis dan kontrol pencabutan akses penuh.",
    icon=":material/info:",
)

tab_conn, tab_import, tab_hist = st.tabs(["Status Platform & Izin", "Impor Data Resmi", "Riwayat Data Terimpor"])

with tab_conn:
    for pid, meta in wearables.PLATFORMS.items():
        cur = conns.get(pid)
        active = bool(cur and cur["status"] != "revoked")
        with st.container(border=True):
            c1, c2 = st.columns([3.5, 1.5], vertical_alignment="center")
            status_txt = f"Aktif (mode impor file) | Sinkronisasi terakhir: {cur['last_sync_at'][:16] if cur and cur.get('last_sync_at') else 'Belum pernah'}" if active else "Belum terhubung / dicabut"
            c1.markdown(f"**{meta['name']}**  \nStatus: _{status_txt}_")
            c1.caption(f"Live API: {meta['live_api_status']}  \nDukungan web saat ini: {meta['supported_import']}")

            if active:
                if c2.button("Cabut Akses (Revoke)", key=f"rev_{pid}", icon=":material/link_off:", width="stretch"):
                    db.revoke_wearable_connection(u["id"], pid)
                    db.record_consent(u["id"], f"wearable_{pid}", False)
                    st.toast(f"Akses {meta['name']} dicabut.", icon=":material/check:")
                    st.rerun()
            else:
                scopes = st.multiselect(
                    f"Izin data (scopes) untuk {meta['name']}",
                    meta["scopes"],
                    default=["steps", "sleep_hours", "weight_kg"],
                    key=f"sc_{pid}",
                )
                consent_ok = st.checkbox(f"Saya menyetujui impor data terpilih dari {meta['name']} ke akun NutriLife saya.", key=f"cs_{pid}")
                if c2.button("Aktifkan Koneksi", key=f"con_{pid}", type="primary", disabled=not consent_ok, width="stretch"):
                    db.upsert_wearable_connection(u["id"], pid, scopes, status="connected_import")
                    db.record_consent(u["id"], f"wearable_{pid}", True)
                    st.toast(f"{meta['name']} siap menerima impor data.", icon=":material/check:")
                    st.rerun()

with tab_import:
    active_providers = [pid for pid, c in conns.items() if c["status"] != "revoked"]
    if not active_providers:
        design_system.render_empty_state(
            "Belum ada platform wearable yang diaktifkan",
            "Persetujuan (consent) dan ruang lingkup izin wajib diberikan sebelum mengimpor data wearable.",
            "Aktifkan minimal satu platform di tab 'Status Platform & Izin'.",
        )
    else:
        sel_p = st.selectbox("Pilih platform sumber", active_providers, format_func=lambda k: wearables.PLATFORMS[k]["name"])
        scopes = conns[sel_p]["scopes"]
        st.caption("Izin aktif: " + ", ".join(scopes))
        sync_daily = st.checkbox("Sinkronkan langkah, tidur, dan berat badan ke Daily Tracker otomatis", value=True)
        up = st.file_uploader("Unggah file ekspor resmi (XML Apple Health / CSV / JSON)", type=["xml", "csv", "json"])
        if up is not None and st.button("Proses & Impor Data (Dengan Deduplikasi)", type="primary", icon=":material/upload:"):
            raw = up.getvalue()
            ext = up.name.lower().rsplit(".", 1)[-1]
            try:
                if ext == "xml":
                    recs = wearables.parse_apple_health_xml(raw)
                elif ext == "csv":
                    recs = wearables.parse_wearable_csv(raw.decode("utf-8-sig"), sel_p)
                else:
                    recs = wearables.parse_wearable_json(raw.decode("utf-8-sig"), sel_p)

                recs = [r for r in recs if r["metric_type"] in set(scopes)]
                if not recs:
                    st.warning("Tidak ditemukan baris metrik yang cocok dengan izin aktif Anda.")
                else:
                    ins, skp = db.insert_wearable_records(u["id"], sel_p, recs)
                    synced_days = wearables.sync_records_to_daily_metrics(u["id"], recs, scopes) if sync_daily else 0
                    st.success(
                        f"Impor selesai: **{ins} record baru** ditambahkan, **{skp} duplikat dilewati**, "
                        f"**{synced_days} hari** disinkronkan ke Daily Tracker.",
                        icon=":material/check_circle:",
                    )
            except (ValidationError, UnicodeDecodeError) as exc:
                st.error(str(exc))

with tab_hist:
    hist = db.get_wearable_imports(u["id"], limit=100)
    if not hist:
        st.caption("Belum ada data wearable terimpor.")
    else:
        st.dataframe(pd.DataFrame(hist)[["log_date", "provider", "metric_type", "value", "unit", "imported_at"]], hide_index=True, width="stretch")
