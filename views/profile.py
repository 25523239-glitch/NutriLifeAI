import streamlit as st

from nutrilife import db, ui
from nutrilife.config import ACTIVITY_LEVELS, CONDITIONS, GOALS, SEXES
from nutrilife.foods import allergen_labels
from nutrilife.health import analyze_health, bmi, bmi_category
from nutrilife.timeutil import today

u = ui.user()
st.title("Profil Kesehatan")
st.caption("Data ini dipakai untuk menghitung kebutuhan gizi dan menyesuaikan peringatan serta rekomendasi.")

p = ui.profile()
allergens = allergen_labels()

with st.form("profile_form"):
    st.subheader("Data tubuh")
    c = st.columns(4)
    age = c[0].number_input("Usia (tahun)", 10, 100, int(p["age"]))
    sex = c[1].selectbox("Jenis kelamin", SEXES, index=SEXES.index(p["sex"]))
    height = c[2].number_input("Tinggi (cm)", 120.0, 230.0, float(p["height_cm"]), step=0.5)
    weight = c[3].number_input("Berat (kg)", 30.0, 250.0, float(p["weight_kg"]), step=0.1)
    activity = st.selectbox(
        "Tingkat aktivitas fisik", list(ACTIVITY_LEVELS), index=list(ACTIVITY_LEVELS).index(p["activity"]),
        format_func=lambda k: ACTIVITY_LEVELS[k][0],
    )
    gym_days = st.slider("Jadwal gym per minggu (hari)", 0, 7, int(p["gym_days"]))

    st.subheader("Tujuan")
    goals = st.multiselect("Pilih satu atau lebih tujuan", list(GOALS), default=p["goals"], format_func=GOALS.get)

    st.subheader("Alergi, kondisi, dan preferensi")
    allergies = st.multiselect("Alergi makanan", list(allergens), default=p["allergies"], format_func=allergens.get)
    conditions = st.multiselect("Kondisi kesehatan (yang sudah didiagnosis dokter)", list(CONDITIONS), default=p["conditions"], format_func=CONDITIONS.get)
    vegetarian = st.checkbox("Saya vegetarian (tanpa daging, ikan, dan seafood)", value=p["vegetarian"])

    st.subheader("Data kesehatan opsional")
    st.caption("Isi 0 bila tidak diketahui. Data ini hanya dipakai untuk ringkasan faktor risiko, bukan diagnosis.")
    c = st.columns(4)
    systolic = c[0].number_input("Tekanan darah sistolik (mmHg)", 0, 260, int(p["systolic"] or 0))
    diastolic = c[1].number_input("Tekanan darah diastolik (mmHg)", 0, 160, int(p["diastolic"] or 0))
    glucose = c[2].number_input("Gula darah puasa (mg/dL)", 0, 600, int(p["glucose"] or 0))
    cholesterol = c[3].number_input("Kolesterol total (mg/dL)", 0, 600, int(p["cholesterol"] or 0))

    submitted = st.form_submit_button("Simpan profil", type="primary", icon=":material/save:")

if submitted:
    if not goals:
        st.error("Pilih minimal satu tujuan.")
    else:
        data = {
            "age": age, "sex": sex, "height_cm": height, "weight_kg": weight, "activity": activity,
            "goals": goals, "allergies": allergies, "conditions": conditions, "vegetarian": vegetarian,
            "gym_days": gym_days, "systolic": systolic or None, "diastolic": diastolic or None,
            "glucose": glucose or None, "cholesterol": cholesterol or None,
        }
        db.save_profile(u["id"], data)
        db.upsert_daily(u["id"], today().isoformat(), weight_kg=weight)
        st.success("Profil tersimpan.", icon=":material/check_circle:")
        p = data

st.divider()
tg = ui.targets(p)
value = bmi(p["weight_kg"], p["height_cm"])
st.subheader("Ringkasan")
c = st.columns(4)
c[0].metric("IMT", value, bmi_category(value), delta_color="off")
c[1].metric("Target kalori", f"{tg['calories']} kkal")
c[2].metric("Target protein", f"{tg['protein_g']} g")
c[3].metric("Target air", f"{tg['water_ml']} ml")
for note in tg["notes"]:
    st.info(note)
for f in analyze_health(p)[:2]:
    st.caption(f"{f['title']}: {f['detail']}")
