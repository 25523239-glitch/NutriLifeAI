import streamlit as st

from nutrilife import auth, db
from nutrilife.config import APP_NAME, APP_TAGLINE, DISCLAIMER

st.set_page_config(page_title=APP_NAME, page_icon=":material/nutrition:", layout="wide", initial_sidebar_state="expanded")


@st.cache_resource
def _init() -> bool:
    db.init_db()
    return True


_init()


def auth_screen() -> None:
    left, mid, right = st.columns([1, 1.4, 1])
    with mid:
        st.title(APP_NAME)
        st.markdown(APP_TAGLINE + ". Kenali makanan lewat foto, cek kesesuaiannya dengan alergi dan kondisi kesehatan, lalu atur jadwal makan dan gaya hidup Anda.")
        tab_in, tab_up = st.tabs(["Masuk", "Daftar"])
        with tab_in:
            with st.form("login"):
                username = st.text_input("Username")
                password = st.text_input("Kata sandi", type="password")
                if st.form_submit_button("Masuk", type="primary", width="stretch"):
                    try:
                        st.session_state["user"] = db.login(username, password)
                        st.rerun()
                    except db.AuthError as exc:
                        st.error(str(exc))
        with tab_up:
            with st.form("register"):
                name = st.text_input("Nama panggilan")
                username = st.text_input("Username", help="Huruf kecil, angka, titik, atau garis bawah (3-30 karakter)", key="reg_user")
                password = st.text_input("Kata sandi", type="password", help="Minimal 8 karakter", key="reg_pw")
                confirm = st.text_input("Ulangi kata sandi", type="password")
                consent = st.checkbox("Saya setuju data profil, kesehatan, dan aktivitas saya disimpan untuk keperluan fitur aplikasi ini.")
                if st.form_submit_button("Buat akun", type="primary", width="stretch"):
                    err = auth.validate_registration(username.strip().lower(), password, confirm)
                    if err:
                        st.error(err)
                    elif not consent:
                        st.error("Persetujuan penggunaan data diperlukan untuk membuat akun.")
                    else:
                        try:
                            db.create_user(username, name, password)
                            st.session_state["user"] = db.login(username, password)
                            st.rerun()
                        except db.AuthError as exc:
                            st.error(str(exc))
        st.caption(DISCLAIMER)


if "user" not in st.session_state:
    auth_screen()
    st.stop()

pages = {
    "Utama": [
        st.Page("views/dashboard.py", title="Beranda", icon=":material/home:", default=True),
        st.Page("views/profile.py", title="Profil Kesehatan", icon=":material/person:"),
    ],
    "Makanan": [
        st.Page("views/scanner.py", title="AI Food Scanner", icon=":material/photo_camera:"),
        st.Page("views/search.py", title="Cari Makanan", icon=":material/search:"),
        st.Page("views/checker.py", title="Cek Kesesuaian", icon=":material/rule:"),
        st.Page("views/recommend.py", title="Rekomendasi", icon=":material/restaurant_menu:"),
    ],
    "Kesehatan & Gaya Hidup": [
        st.Page("views/health_analysis.py", title="Analisis Kesehatan", icon=":material/monitor_heart:"),
        st.Page("views/gym.py", title="Gym & Fitness", icon=":material/fitness_center:"),
        st.Page("views/planner.py", title="Planner", icon=":material/calendar_month:"),
        st.Page("views/tracker.py", title="Tracker & Progres", icon=":material/show_chart:"),
    ],
    "Lainnya": [st.Page("views/about.py", title="Tentang & Privasi", icon=":material/info:")],
}
nav = st.navigation(pages)

with st.sidebar:
    st.markdown(f"**{st.session_state['user']['display_name']}**")
    st.caption(f"@{st.session_state['user']['username']}")
    if st.button("Keluar", icon=":material/logout:", width="stretch"):
        st.session_state.clear()
        st.rerun()

nav.run()
