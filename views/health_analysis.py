import streamlit as st

from nutrilife import ui
from nutrilife.config import ACTIVITY_LEVELS, CONDITIONS, DISCLAIMER, GOALS
from nutrilife.health import analyze_health, bmi, bmi_category, bmr, ideal_weight_range, tdee

st.title("Analisis Kesehatan")
st.caption("Pemetaan data Anda terhadap rentang acuan umum. Ini bukan diagnosis.")

if not ui.require_profile():
    st.stop()

p = ui.profile()
tg = ui.targets(p)

value = bmi(p["weight_kg"], p["height_cm"])
low, high = ideal_weight_range(p["height_cm"])
c = st.columns(4)
c[0].metric("IMT", value, bmi_category(value), delta_color="off")
c[1].metric("Rentang berat ideal", f"{low} - {high} kg")
c[2].metric("BMR", f"{bmr(p):.0f} kkal")
c[3].metric("Kebutuhan energi (TDEE)", f"{tdee(p):.0f} kkal")

st.subheader("Faktor risiko")
icons = {"ok": ":material/check_circle:", "info": ":material/info:", "warn": ":material/warning:", "danger": ":material/dangerous:"}
boxes = {"ok": st.success, "info": st.info, "warn": st.warning, "danger": st.error}
for f in analyze_health(p):
    boxes[f["level"]](f"**{f['title']}**  \n{f['detail']}", icon=icons[f["level"]])
if not (p["systolic"] or p["glucose"] or p["cholesterol"]):
    st.caption("Isi tekanan darah, gula darah, atau kolesterol di Profil untuk analisis yang lebih lengkap.")

st.subheader("Target gizi harian Anda")
rows = {
    "Kalori": f"{tg['calories']} kkal",
    "Protein": f"{tg['protein_g']} g",
    "Karbohidrat": f"{tg['carbs_g']} g",
    "Lemak": f"{tg['fat_g']} g",
    "Serat (minimal)": f"{tg['fiber_min_g']} g",
    "Lemak jenuh (maks.)": f"{tg['sat_fat_max_g']} g",
    "Gula (maks.)": f"{tg['sugar_max_g']} g",
    "Natrium (maks.)": f"{tg['sodium_max_mg']} mg",
    "Air minum": f"{tg['water_ml']} ml",
    "Tidur": f"{tg['sleep_hours']:g} jam",
}
st.table({"Zat gizi": list(rows), "Target": list(rows.values())})
for n in tg["notes"]:
    st.info(n)

with st.expander("Bagaimana angka ini dihitung?"):
    st.markdown(
        "- **IMT**: berat (kg) dibagi tinggi (m) kuadrat; kategori mengikuti ambang Kemenkes RI.\n"
        "- **BMR**: rumus Mifflin-St Jeor. **TDEE** = BMR x faktor aktivitas.\n"
        "- **Kalori target**: TDEE disesuaikan tujuan (turun -500, naik +400, otot +250 kkal; batas minimal 1.200/1.500 kkal).\n"
        "- **Protein**: 0,9-1,8 g/kg tergantung tujuan. **Lemak** 27% kalori. **Lemak jenuh** maks. 10% kalori (7% bila kolesterol tinggi).\n"
        "- **Gula** maks. 10% kalori (maks. 25 g bila diabetes). **Natrium** maks. 2.000 mg (1.500 mg bila hipertensi).\n"
        "- **Air**: 35 ml/kg (+500 ml bila ada jadwal gym)."
    )
st.caption(DISCLAIMER)
