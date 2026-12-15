"""Account Settings & Security: ubah akun, ganti kata sandi, 2FA TOTP, recovery code, manajemen sesi, privasi & hapus akun."""
from __future__ import annotations

import json

import streamlit as st

from nutrilife import auth, db, design_system, ui
from nutrilife.exceptions import AuthError, ValidationError
from nutrilife.timeutil import fmt_datetime_local

design_system.render_page_header(
    "Pengaturan Akun & Keamanan",
    "Kelola informasi akun, kata sandi, autentikasi dua faktor (TOTP 2FA), kode pemulihan, sesi aktif, persetujuan data, dan penghapusan akun.",
)

u = ui.user()
u_db = db.get_user(u["id"]) or u
prefs = ui.preferences()

tab_info, tab_sec, tab_sess, tab_data = st.tabs([
    "Informasi & Preferensi",
    "Kata Sandi, 2FA & Recovery",
    "Sesi Aktif & Persetujuan",
    "Ekspor & Hapus Akun",
])

with tab_info:
    with st.form("acct_info"):
        dname = st.text_input("Nama tampilan", value=u_db.get("display_name") or "")
        email = st.text_input("Alamat email (opsional)", value=u_db.get("email") or "")
        strict_alg = st.checkbox(
            "Mode alergen ketat (blokir juga potensi kontaminasi silang dari rekomendasi otomatis)",
            value=bool(prefs.get("strict_allergen_mode", True)),
        )
        if st.form_submit_button("Simpan Pengaturan Akun", type="primary", icon=":material/save:"):
            try:
                updated = db.update_account_info(u["id"], dname, email or None)
                st.session_state["user"]["display_name"] = updated["display_name"]
                st.session_state["user"]["email"] = updated["email"]
                db.save_preferences(u["id"], strict_allergen_mode=strict_alg)
                st.success("Pengaturan akun diperbarui.")
                st.rerun()
            except ValidationError as exc:
                st.error(str(exc))

with tab_sec:
    st.subheader("Ubah Kata Sandi")
    with st.form("chg_pw", clear_on_submit=True):
        old_pw = st.text_input("Kata sandi saat ini", type="password")
        new_pw = st.text_input("Kata sandi baru (min. 8 karakter, huruf + angka)", type="password")
        new_pw2 = st.text_input("Ulangi kata sandi baru", type="password")
        if st.form_submit_button("Perbarui Kata Sandi", type="primary", icon=":material/password:"):
            try:
                new_tok = db.change_password(u["id"], old_pw, new_pw, new_pw2, rotate_session=True)
                if new_tok:
                    st.session_state["user"] = {**u, "session_token": new_tok}
                st.success("Kata sandi berhasil diubah. Seluruh sesi di perangkat lain telah dicabut dan sesi aktif Anda telah dirotasi dengan aman.")
            except (AuthError, ValidationError) as exc:
                st.error(str(exc))

    st.divider()
    st.subheader("Autentikasi Dua Faktor (TOTP 2FA)")
    if u_db.get("totp_enabled"):
        st.success("2FA TOTP sedang **AKTIF** pada akun Anda.", icon=":material/verified_user:")
        with st.form("disable_2fa"):
            pw_dis = st.text_input("Masukkan kata sandi Anda untuk menonaktifkan 2FA", type="password")
            if st.form_submit_button("Nonaktifkan 2FA"):
                try:
                    db.disable_totp(u["id"], pw_dis)
                    st.session_state["user"]["totp_enabled"] = False
                    st.success("2FA dinonaktifkan.")
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))
    else:
        st.caption("Gunakan aplikasi autentikator standar RFC 6238 (Google Authenticator, Authy, Bitwarden, Microsoft Authenticator).")
        if "pending_totp_secret" not in st.session_state:
            if st.button("Siapkan Kunci 2FA TOTP", icon=":material/security:"):
                st.session_state["pending_totp_secret"] = auth.generate_totp_secret()
                st.rerun()
        else:
            sec = st.session_state["pending_totp_secret"]
            uri = auth.totp_uri(sec, u["username"])
            st.code(f"Secret Base32: {sec}\nOTPAuth URI:   {uri}")
            with st.form("verify_2fa"):
                code_in = st.text_input("Masukkan kode 6 digit dari aplikasi autentikator Anda", max_chars=6)
                if st.form_submit_button("Verifikasi & Aktifkan 2FA", type="primary"):
                    try:
                        db.enable_totp(u["id"], sec, code_in)
                        st.session_state.pop("pending_totp_secret", None)
                        st.session_state["user"]["totp_enabled"] = True
                        st.success("2FA berhasil diaktifkan!")
                        st.rerun()
                    except AuthError as exc:
                        st.error(str(exc))

    st.divider()
    st.subheader("Kode Pemulihan Akun (Recovery Codes)")
    with st.form("regen_rec"):
        pw_rec = st.text_input("Masukkan kata sandi Anda untuk menerbitkan ulang 6 kode pemulihan", type="password")
        if st.form_submit_button("Buat Ulang Kode Pemulihan"):
            try:
                codes = db.regenerate_recovery_codes(u["id"], pw_rec)
                st.warning("Kode lama tidak berlaku lagi. Simpan kode baru berikut di tempat aman:")
                st.code("\n".join(codes))
            except AuthError as exc:
                st.error(str(exc))

with tab_sess:
    st.subheader("Sesi Login Aktif")
    sess_rows = db.list_active_sessions(u["id"])
    st.caption(f"Jumlah sesi aktif saat ini: {len(sess_rows)}")
    for s_row in sess_rows[:10]:
        st.markdown(f"- Sesi #{s_row['id']} | dibuat {fmt_datetime_local(s_row['created_at'], prefs.get('timezone'))} | kedaluwarsa {fmt_datetime_local(s_row['expires_at'], prefs.get('timezone'))}")
    if st.button("Keluar dari Semua Perangkat / Cabut Semua Sesi", icon=":material/logout:"):
        db.revoke_session(u["id"], session_token=None)
        st.session_state.clear()
        st.rerun()

    st.divider()
    st.subheader("Catatan Persetujuan Data (Consent Records)")
    for c_rec in db.get_consents(u["id"])[:15]:
        st.markdown(f"- `{c_rec['consent_type']}` | status: **{'Disetujui' if c_rec['granted'] else 'Dicabut'}** | versi kebijakan {c_rec['policy_version']} | {fmt_datetime_local(c_rec['created_at'], prefs.get('timezone'))}")

with tab_data:
    st.subheader("Ekspor Seluruh Data Pribadi (Portabilitas Data)")
    st.download_button(
        "Unduh Seluruh Data Akun Saya (JSON)",
        data=json.dumps(db.export_user_data(u["id"]), indent=2, ensure_ascii=False, default=str),
        file_name=f"nutrilife_data_{u['username']}.json",
        mime="application/json",
        type="primary",
        icon=":material/download:",
    )

    st.divider()
    st.subheader("Hapus Akun Permanen")
    st.error("Tindakan ini menghapus permanen seluruh profil, catatan makanan, pengukuran kesehatan, resep, dan rencana Anda. Re-autentikasi kata sandi diwajibkan.")
    with st.form("del_acct_form"):
        c_user = st.text_input("Ketik username Anda untuk konfirmasi")
        c_pw = st.text_input("Masukkan kata sandi Anda (re-autentikasi wajib)", type="password")
        if st.form_submit_button("Hapus Akun Saya Secara Permanen", icon=":material/delete_forever:"):
            if c_user.strip().lower() != u["username"]:
                st.error("Konfirmasi username tidak sesuai.")
            else:
                try:
                    db.delete_user(u["id"], require_password=c_pw)
                    st.session_state.clear()
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))
