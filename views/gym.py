import streamlit as st

from nutrilife import db, recommender, ui
from nutrilife.config import ACTIVITY_TYPES
from nutrilife.health import estimate_burn
from nutrilife.timeutil import iso, today

st.title("Gym & Fitness Nutrition")
st.caption("Kebutuhan gizi untuk hari latihan, pengaturan waktu makan sebelum/sesudah latihan, dan pencatatan aktivitas.")

if not ui.require_profile():
    st.stop()

p = ui.profile()
tg = ui.targets(p)
w = p["weight_kg"]
losing = "turun_bb" in p["goals"]

st.subheader("Target hari latihan")
extra = 100 if losing else 200
c = st.columns(4)
c[0].metric("Kalori", f"{tg['calories'] + extra} kkal", f"+{extra} dari hari biasa", delta_color="off")
c[1].metric("Protein", f"{tg['protein_g']} g", f"{tg['protein_g'] / w:.1f} g/kg", delta_color="off")
c[2].metric("Karbohidrat", f"{tg['carbs_g']} g")
c[3].metric("Air", f"{tg['water_ml']} ml")
if p["gym_days"] == 0:
    st.info("Jadwal gym di profil masih 0 hari. Atur di Profil agar planner menyertakan sesi latihan.")

st.subheader("Waktu makan di sekitar latihan")
post_protein = min(max(0.3 * w, 20), 40)
st.table(
    {
        "Waktu": ["1-3 jam sebelum", "Selama latihan (> 60 menit)", "Dalam 2 jam sesudah"],
        "Anjuran": [
            f"Karbohidrat ~{w:.0f} g (1 g/kg) + protein ~{0.25 * w:.0f} g, rendah lemak dan serat",
            "Air 150-250 ml tiap 15-20 menit; tambahkan karbohidrat cepat bila sesi panjang",
            f"Protein ~{post_protein:.0f} g (0,3 g/kg) + karbohidrat {0.5 * w:.0f}-{w:.0f} g" + ("; batasi karbohidrat bila fokus defisit kalori" if losing else ""),
        ],
    }
)
st.caption(f"Cairan: minum sekitar {5 * w:.0f}-{7 * w:.0f} ml (5-7 ml/kg) 2-4 jam sebelum latihan. Sesudah latihan, ganti 1,25-1,5 L per kg berat badan yang hilang saat berkeringat.")

allowed = recommender.recommend(p, tg, meal=None, top_n=200)
pre = [r for r in allowed if r["food"]["carbs"] >= 20 and r["food"]["fat"] <= 8 and r["food"]["calories"] <= 400][:5]
post = [r for r in allowed if r["food"]["protein"] >= 15][:5]
c1, c2 = st.columns(2)
with c1:
    st.markdown("**Ide makanan pra-latihan**")
    for r in pre or []:
        f = r["food"]
        st.markdown(f"- {f['name']}: {f['calories']:.0f} kkal, karbo {f['carbs']:g} g")
    if not pre:
        st.caption("Tidak ada pilihan yang lolos filter profil Anda.")
with c2:
    st.markdown("**Ide makanan pasca-latihan**")
    for r in post or []:
        f = r["food"]
        st.markdown(f"- {f['name']}: protein {f['protein']:g} g, {f['calories']:.0f} kkal")
    if not post:
        st.caption("Tidak ada pilihan yang lolos filter profil Anda.")

st.divider()
st.subheader("Catat latihan")
with st.form("activity_form", clear_on_submit=True):
    c = st.columns([2, 1, 1])
    act = c[0].selectbox("Jenis aktivitas", list(ACTIVITY_TYPES))
    minutes = c[1].number_input("Durasi (menit)", 5, 480, 45, step=5)
    day = c[2].date_input("Tanggal", value=today())
    notes = st.text_input("Catatan (opsional)", placeholder="mis. latihan dada, 4 set")
    kcal = estimate_burn(ACTIVITY_TYPES[act], w, minutes)
    st.caption(f"Estimasi pembakaran: sekitar {kcal} kkal (MET {ACTIVITY_TYPES[act]}, berat {w:g} kg). Angka ini perkiraan kasar.")
    if st.form_submit_button("Simpan aktivitas", type="primary", icon=":material/fitness_center:"):
        db.add_activity(ui.user()["id"], iso(day), act, minutes, kcal, notes)
        st.toast("Aktivitas tersimpan.", icon=":material/check:")
