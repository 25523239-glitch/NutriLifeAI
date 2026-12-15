"""Entry point utama NutriLife AI: autentikasi aman, manajemen sesi, tema Light/Dark, dan navigasi."""
from __future__ import annotations

import base64
import logging

import streamlit as st

from nutrilife import auth, db, design_system, logging_util, reminders, ui
from nutrilife.config import APP_NAME, APP_TAGLINE, APP_VERSION, DISCLAIMER
from nutrilife.exceptions import AuthError, ValidationError

_LOGGER = logging_util.get_logger("nutrilife.app")

st.set_page_config(
    page_title=APP_NAME,
    page_icon=":material/nutrition:",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def _init() -> bool:
    db.init_db()
    return True


_init()

# Terapkan tema aktif (Light default, sinkron dengan preferensi pengguna bila login)
active_theme = ui.current_theme()
design_system.inject_theme(active_theme)


def auth_screen() -> None:
    left, right = st.columns([1.25, 1.15], gap="large")
    with left:
        design_system.render_page_header(
            APP_NAME,
            f"{APP_TAGLINE}. Dibangun di atas basis data gizi terverifikasi, mesin keselamatan alergi dan kondisi klinis, serta optimasi rencana makan personal.",
        )
        st.markdown(
            """
            <div class="nl-card">
                <div class="nl-card-title">Apa yang dapat Anda lakukan di NutriLife AI</div>
                <div class="nl-card-sub">
                    <ul style="margin:8px 0 0 18px;padding:0;line-height:1.65">
                        <li><strong>Profil & Kalkulasi Tervalidasi:</strong> IMT Kemenkes RI, BMR/TDEE, proteksi otomatis usia remaja dan kondisi khusus.</li>
                        <li><strong>Cek Keselamatan Nutrisi:</strong> Deteksi alergi, potensi kontaminasi silang, natrium, gula, dan lemak jenuh pada hidangan gabungan.</li>
                        <li><strong>Planner Teroptimasi MILP:</strong> Rencana makan mingguan dan bulanan menyesuaikan target energi, anggaran Rupiah, dan daftar belanja otomatis.</li>
                        <li><strong>AI Scanner, Barcode/Label & Asisten Nutrisi:</strong> Pencatatan cepat terhubung ke tracker, grafik progres, dan laporan PDF konsultasi.</li>
                    </ul>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.caption(DISCLAIMER)

    with right:
        # Tampilkan kode pemulihan satu kali setelah registrasi baru
        if st.session_state.get("new_recovery_codes"):
            st.success("Akun berhasil dibuat! Simpan 6 kode pemulihan berikut di tempat aman (hanya ditampilkan sekali):", icon=":material/key:")
            st.code("\n".join(st.session_state["new_recovery_codes"]))
            if st.button("Saya sudah menyimpan kode pemulihan, masuk ke aplikasi", type="primary", width="stretch"):
                st.session_state.pop("new_recovery_codes", None)
                st.rerun()
            return

        tab_in, tab_up, tab_reset = st.tabs(["Masuk", "Daftar", "Lupa Kata Sandi"])

        with tab_in:
            need_2fa = st.session_state.get("login_need_2fa", False)
            with st.form("login"):
                username = st.text_input("Username", placeholder="huruf kecil, mis. budi_santoso")
                password = st.text_input("Kata sandi", type="password")
                totp_code = ""
                if need_2fa:
                    totp_code = st.text_input("Kode Autentikasi 2FA (6 digit)", max_chars=6, placeholder="123456")
                if st.form_submit_button("Masuk ke Akun", type="primary", width="stretch"):
                    try:
                        user_obj = db.login(username, password, totp_code=totp_code or None)
                        st.session_state.pop("login_need_2fa", None)
                        st.session_state["user"] = user_obj
                        prefs = db.get_preferences(user_obj["id"])
                        st.session_state["theme"] = prefs.get("theme", "light")
                        st.rerun()
                    except AuthError as exc:
                        if str(exc) == "2FA_REQUIRED":
                            st.session_state["login_need_2fa"] = True
                            st.info("Akun ini mengaktifkan 2FA. Masukkan kode 6 digit dari aplikasi autentikator Anda.")
                            st.rerun()
                        else:
                            st.error(str(exc))

        with tab_up:
            with st.form("register"):
                name = st.text_input("Nama tampilan", placeholder="Nama panggilan Anda")
                username = st.text_input("Username", help="3-30 karakter: huruf kecil, angka, titik, atau garis bawah", key="reg_user")
                email = st.text_input("Email (opsional)", placeholder="nama@domain.com", key="reg_email")
                password = st.text_input("Kata sandi", type="password", help="Minimal 8 karakter, kombinasi huruf dan angka", key="reg_pw")
                confirm = st.text_input("Ulangi kata sandi", type="password")
                consent = st.checkbox(
                    "Saya menyetujui penyimpanan data profil, kesehatan, dan aktivitas saya sesuai Kebijakan Privasi dan menyadari aplikasi ini bersifat edukatif (bukan pengganti dokter)."
                )
                if st.form_submit_button("Buat Akun NutriLife", type="primary", width="stretch"):
                    err = auth.validate_registration(username.strip().lower(), password, confirm, email=email or None)
                    if err:
                        st.error(err)
                    elif not consent:
                        st.error("Persetujuan penggunaan data diperlukan untuk membuat akun.")
                    else:
                        try:
                            uid, recovery_codes = db.create_user(
                                username, name, password, email=email or None, return_recovery=True
                            )
                            st.session_state["user"] = db.login(username, password)
                            st.session_state["new_recovery_codes"] = recovery_codes
                            st.rerun()
                        except (AuthError, ValidationError) as exc:
                            st.error(str(exc))

        with tab_reset:
            st.caption("Pemulihan akun membutuhkan salah satu kode pemulihan yang Anda simpan saat mendaftar.")
            with st.form("req_reset"):
                r_user = st.text_input("Username akun", key="rst_u")
                r_code = st.text_input("Kode pemulihan (format XXXX-XXXX)", key="rst_c")
                if st.form_submit_button("Verifikasi Kode Pemulihan", width="stretch"):
                    try:
                        tok = db.request_password_reset_with_recovery(r_user, r_code)
                        st.session_state["reset_token_active"] = tok
                        st.success("Kode pemulihan terverifikasi. Masukkan kata sandi baru Anda di bawah (berlaku 30 menit).")
                    except AuthError as exc:
                        st.error(str(exc))

            if st.session_state.get("reset_token_active"):
                with st.form("complete_reset"):
                    new_pw = st.text_input("Kata sandi baru", type="password")
                    new_pw2 = st.text_input("Konfirmasi kata sandi baru", type="password")
                    if st.form_submit_button("Simpan Kata Sandi Baru", type="primary", width="stretch"):
                        try:
                            db.complete_password_reset(st.session_state["reset_token_active"], new_pw, new_pw2)
                            st.session_state.pop("reset_token_active", None)
                            st.success("Kata sandi berhasil diperbarui. Silakan masuk di tab Masuk.")
                        except (AuthError, ValidationError) as exc:
                            st.error(str(exc))


# Gate autentikasi & verifikasi kedaluwarsa sesi
if "user" not in st.session_state:
    auth_screen()
    st.stop()

cur_user = st.session_state["user"]
if not db.verify_session(cur_user["id"], cur_user.get("session_token")):
    st.session_state.clear()
    st.warning("Sesi Anda telah berakhir atau dicabut. Silakan masuk kembali.")
    auth_screen()
    st.stop()

if st.session_state.get("new_recovery_codes"):
    auth_screen()
    st.stop()

pages = {
    "Utama": [
        st.Page("views/dashboard.py", title="Beranda", icon=":material/home:", default=True),
        st.Page("views/profile.py", title="Profil Kesehatan", icon=":material/person:"),
    ],
    "Makanan & Nutrisi": [
        st.Page("views/scanner.py", title="AI Food Scanner", icon=":material/photo_camera:"),
        st.Page("views/barcode_scanner.py", title="Barcode & Label Gizi", icon=":material/qr_code_scanner:"),
        st.Page("views/search.py", title="Cari & Bandingkan", icon=":material/search:"),
        st.Page("views/checker.py", title="Cek Keselamatan", icon=":material/rule:"),
        st.Page("views/recommend.py", title="Rekomendasi Personal", icon=":material/restaurant_menu:"),
        st.Page("views/recipes.py", title="Generator Resep", icon=":material/menu_book:"),
    ],
    "Perencanaan & Belanja": [
        st.Page("views/planner.py", title="Smart Planner", icon=":material/calendar_month:"),
        st.Page("views/budget_planner.py", title="Budget Meal Planner", icon=":material/payments:"),
        st.Page("views/grocery.py", title="Daftar Belanja", icon=":material/shopping_cart:"),
    ],
    "Kesehatan & Kebugaran": [
        st.Page("views/health_analysis.py", title="Analisis Kesehatan", icon=":material/monitor_heart:"),
        st.Page("views/gym.py", title="Gym & Fitness", icon=":material/fitness_center:"),
        st.Page("views/tracker.py", title="Tracker & Progres", icon=":material/show_chart:"),
        st.Page("views/wearables.py", title="Wearable & Import", icon=":material/watch:"),
    ],
    "Asisten & Laporan": [
        st.Page("views/assistant.py", title="AI Nutrition Assistant", icon=":material/forum:"),
        st.Page("views/reports.py", title="Laporan & Ekspor", icon=":material/summarize:"),
        st.Page("views/reminders.py", title="Pengingat & Jadwal", icon=":material/notifications:"),
    ],
    "Akun & Privasi": [
        st.Page("views/account.py", title="Pengaturan Akun", icon=":material/manage_accounts:"),
        st.Page("views/about.py", title="Tentang, Model & Privasi", icon=":material/info:"),
    ],
}

if cur_user.get("role") == "admin":
    pages["Administrasi"] = [
        st.Page("views/admin.py", title="Admin Dashboard", icon=":material/admin_panel_settings:"),
    ]

nav = st.navigation(pages)

with st.sidebar:
    prof_sb = db.get_profile(cur_user["id"]) if db.has_profile(cur_user["id"]) else {}
    if prof_sb.get("photo_b64"):
        try:
            st.image(base64.b64decode(prof_sb["photo_b64"]), width=64)
        except Exception as exc:
            logging_util.log_event(_LOGGER, logging.WARNING, "Failed to render profile avatar", error=type(exc).__name__)
    st.markdown(f"**{cur_user['display_name']}**")
    role_badge = " (Admin)" if cur_user.get("role") == "admin" else ""
    st.caption(f"@{cur_user['username']}{role_badge}  |  v{APP_VERSION}")

    # Toggle Light / Dark Mode tersimpan ke preferensi pengguna
    is_dark = active_theme == "dark"
    dark_toggled = st.toggle("Mode Gelap", value=is_dark, key="sidebar_dark_mode")
    if dark_toggled != is_dark:
        new_theme = "dark" if dark_toggled else "light"
        st.session_state["theme"] = new_theme
        db.save_preferences(cur_user["id"], theme=new_theme)
        st.rerun()

    # Tampilkan ringkasan pengingat aktif di sidebar (non-intrusif)
    user_prefs = db.get_preferences(cur_user["id"])
    rem_eval = reminders.evaluate_reminders(db.get_reminders(cur_user["id"]), user_prefs)
    if rem_eval["active_alerts"]:
        st.info(f"{len(rem_eval['active_alerts'])} pengingat aktif hari ini.", icon=":material/notifications_active:")

    if st.button("Keluar", icon=":material/logout:", width="stretch"):
        db.revoke_session(cur_user["id"], cur_user.get("session_token"))
        st.session_state.clear()
        st.rerun()

nav.run()
