"""Personal Health Profile: multi-step onboarding, edit profil lengkap, kelengkapan, validasi konflik, dan riwayat."""
from __future__ import annotations

import base64
from io import BytesIO

import streamlit as st
from PIL import ImageOps

from nutrilife import classifier, db, design_system, reminders, ui
from nutrilife.config import (
    ACTIVITY_LEVELS,
    CONDITIONS,
    COOKING_EQUIPMENT,
    COOKING_SKILLS,
    EXPERIENCE_LEVELS,
    FITNESS_GOALS,
    GOALS,
    INTOLERANCES,
    SEXES,
    SUPPORTED_TIMEZONES,
    UNITS,
    WORKOUT_EQUIPMENT,
)
from nutrilife.foods import allergen_labels
from nutrilife.health import (
    analyze_health,
    bmi,
    bmi_category,
    detect_goal_conflicts,
    profile_completeness,
    validate_profile_inputs,
)
from nutrilife.timeutil import fmt_datetime_local, iso

u = ui.user()
design_system.render_page_header(
    "Profil Kesehatan Personal",
    "Satu sumber data profil untuk seluruh perhitungan target gizi, filter keselamatan alergi, rekomendasi, dan meal planner.",
)

p = ui.profile()
prefs = ui.preferences()
allergens = allergen_labels()
is_new = not db.has_profile(u["id"])

comp_pct, missing_parts = profile_completeness(p)
st.progress(comp_pct / 100.0, text=f"Kelengkapan profil: {comp_pct}%")
if missing_parts and not is_new:
    st.caption("Bagian opsional yang belum terisi: " + ", ".join(missing_parts[:4]))

with st.expander("Mengapa kami mengumpulkan data kesehatan sensitif?", expanded=is_new):
    st.write(
        "Data usia, jenis kelamin fisiologis, tinggi, berat badan, alergi, dan kondisi kesehatan digunakan "
        "secara lokal di akun Anda untuk: (1) menghitung kebutuhan energi/makronutrien dengan formula yang aman, "
        "(2) memblokir makanan pemicu alergi secara otomatis, dan (3) menyesuaikan batas natrium, gula, dan lemak jenuh. "
        "Data Anda tidak dibagikan ke pihak ketiga dan dapat diunduh atau dihapus permanen kapan saja di menu Akun & Privasi."
    )

# Foto profil opsional
with st.expander("Foto profil (opsional)", expanded=False):
    c_img, c_up = st.columns([1, 3], vertical_alignment="center")
    if p.get("photo_b64"):
        c_img.image(base64.b64decode(p["photo_b64"]), width=96, caption="Foto saat ini")
    photo_file = c_up.file_uploader("Unggah foto profil (JPG/PNG, maks 2 MB)", type=["jpg", "jpeg", "png"])
    if photo_file is not None:
        raw = photo_file.getvalue()
        chk = classifier.validate_and_load_image(raw, max_mb=2.0)
        if not chk.ok or chk.image is None:
            st.error(chk.error or "Foto profil tidak valid.")
        else:
            try:
                im = ImageOps.fit(chk.image, (160, 160))
                buf = BytesIO()
                im.save(buf, format="JPEG", quality=85)
                p["photo_b64"] = base64.b64encode(buf.getvalue()).decode("ascii")
                db.save_profile(u["id"], p)
                st.success("Foto profil diperbarui.")
                st.rerun()
            except Exception:
                st.error("Foto profil tidak dapat diproses.")

if is_new:
    st.info("Selamat datang! Lengkapi 3 langkah singkat berikut untuk mengaktifkan seluruh fitur NutriLife AI.", icon=":material/waving_hand:")

tab_step1, tab_step2, tab_step3, tab_hist = st.tabs([
    "1. Data Tubuh & Tujuan",
    "2. Alergi, Kondisi & Preferensi",
    "3. Jadwal, Anggaran & Medis",
    "Riwayat Perubahan",
])

with st.form("profile_form"):
    with tab_step1:
        st.subheader("Data Fisiologis & Antropometri")
        c = st.columns(5)
        age = c[0].number_input("Usia (tahun)", 10, 110, int(p["age"]))
        sex = c[1].selectbox("Parameter fisiologis", SEXES, index=SEXES.index(p["sex"]) if p["sex"] in SEXES else 0)
        height = c[2].number_input("Tinggi (cm)", 100.0, 240.0, float(p["height_cm"]), step=0.5)
        weight = c[3].number_input("Berat saat ini (kg)", 20.0, 300.0, float(p["weight_kg"]), step=0.1)
        target_weight = c[4].number_input(
            "Target berat (kg, 0=kosong)", 0.0, 250.0, float(p.get("target_weight_kg") or 0.0), step=0.5
        )

        c2 = st.columns(2)
        activity = c2[0].selectbox(
            "Tingkat aktivitas fisik",
            list(ACTIVITY_LEVELS),
            index=list(ACTIVITY_LEVELS).index(p["activity"]) if p.get("activity") in ACTIVITY_LEVELS else 1,
            format_func=lambda k: ACTIVITY_LEVELS[k][0],
        )
        gym_days = c2[1].slider("Jadwal olahraga/gym per minggu (hari)", 0, 7, int(p.get("gym_days") or 0))

        st.subheader("Tujuan Kesehatan & Kebugaran")
        goals = st.multiselect(
            "Tujuan kesehatan (pilih satu atau lebih)",
            list(GOALS),
            default=[g for g in (p.get("goals") or ["pola_sehat"]) if g in GOALS],
            format_func=GOALS.get,
        )
        cf = st.columns(3)
        fitness_goal = cf[0].selectbox(
            "Tujuan kebugaran",
            list(FITNESS_GOALS),
            index=list(FITNESS_GOALS).index(p.get("fitness_goal", "kebugaran_umum")) if p.get("fitness_goal") in FITNESS_GOALS else 0,
            format_func=FITNESS_GOALS.get,
        )
        experience_level = cf[1].selectbox(
            "Pengalaman latihan",
            list(EXPERIENCE_LEVELS),
            index=list(EXPERIENCE_LEVELS).index(p.get("experience_level", "pemula")) if p.get("experience_level") in EXPERIENCE_LEVELS else 0,
            format_func=EXPERIENCE_LEVELS.get,
        )
        workout_equipment = cf[2].selectbox(
            "Ketersediaan alat latihan",
            list(WORKOUT_EQUIPMENT),
            index=list(WORKOUT_EQUIPMENT).index(p.get("workout_equipment", "tanpa_alat")) if p.get("workout_equipment") in WORKOUT_EQUIPMENT else 0,
            format_func=WORKOUT_EQUIPMENT.get,
        )

    with tab_step2:
        st.subheader("Alergi, Intoleransi & Kondisi Kesehatan")
        allergies = st.multiselect(
            "Alergi makanan (memblokir rekomendasi otomatis)",
            list(allergens),
            default=[a for a in (p.get("allergies") or []) if a in allergens],
            format_func=allergens.get,
        )
        intolerances = st.multiselect(
            "Intoleransi / sensitivitas makanan",
            list(INTOLERANCES),
            default=[i for i in (p.get("intolerances") or []) if i in INTOLERANCES],
            format_func=INTOLERANCES.get,
        )
        conditions = st.multiselect(
            "Kondisi kesehatan (yang dilaporkan / didiagnosis dokter)",
            list(CONDITIONS),
            default=[c_k for c_k in (p.get("conditions") or []) if c_k in CONDITIONS],
            format_func=CONDITIONS.get,
        )
        restrictions_str = st.text_input(
            "Pantangan makanan pribadi (pisahkan dengan koma, mis. jeroan, pete, pedas)",
            value=", ".join(p.get("restrictions") or []),
        )
        pref_str = st.text_input(
            "Preferensi makanan favorit (pisahkan dengan koma, mis. ikan, tempe, sup)",
            value=", ".join(p.get("food_preferences") or []),
        )
        cp = st.columns(3)
        halal_only = cp[0].checkbox("Utamakan makanan halal", value=bool(p.get("halal_only", False)))
        vegetarian = cp[1].checkbox("Vegetarian (tanpa daging/ikan/seafood)", value=bool(p.get("vegetarian", False)))
        vegan = cp[2].checkbox("Vegan (100% nabati)", value=bool(p.get("vegan", False)))

    with tab_step3:
        st.subheader("Jadwal Harian, Anggaran & Memasak")
        ms = p.get("meal_schedule") or {"sarapan": "07:00", "makan_siang": "12:30", "camilan": "16:00", "makan_malam": "19:00"}
        cs = st.columns(4)
        t_sarapan = cs[0].text_input("Jam sarapan", value=ms.get("sarapan", "07:00"))
        t_siang = cs[1].text_input("Jam makan siang", value=ms.get("makan_siang", "12:30"))
        t_camilan = cs[2].text_input("Jam camilan", value=ms.get("camilan", "16:00"))
        t_malam = cs[3].text_input("Jam makan malam", value=ms.get("makan_malam", "19:00"))

        cs2 = st.columns(3)
        workout_time = cs2[0].text_input("Jam olahraga", value=p.get("workout_time", "17:30"))
        sleep_bedtime = cs2[1].text_input("Jam tidur", value=p.get("sleep_bedtime", "22:30"))
        sleep_waketime = cs2[2].text_input("Jam bangun", value=p.get("sleep_waketime", "06:00"))

        cb = st.columns(3)
        budget_daily = cb[0].number_input(
            "Anggaran makanan harian (Rp, 0=tanpa batas)", 0, 1_000_000, int(p.get("budget_daily_idr") or 0), step=5000
        )
        cooking_skill = cb[1].selectbox(
            "Kemampuan memasak",
            list(COOKING_SKILLS),
            index=list(COOKING_SKILLS).index(p.get("cooking_skill", "menengah")) if p.get("cooking_skill") in COOKING_SKILLS else 1,
            format_func=COOKING_SKILLS.get,
        )
        tz_sel = cb[2].selectbox(
            "Zona waktu",
            SUPPORTED_TIMEZONES,
            index=SUPPORTED_TIMEZONES.index(prefs.get("timezone", "Asia/Jakarta")) if prefs.get("timezone") in SUPPORTED_TIMEZONES else 0,
        )
        cooking_equipment = st.multiselect(
            "Peralatan memasak tersedia",
            list(COOKING_EQUIPMENT),
            default=[eq for eq in (p.get("cooking_equipment") or ["kompor", "rice_cooker"]) if eq in COOKING_EQUIPMENT],
            format_func=COOKING_EQUIPMENT.get,
        )
        avail_str = st.text_input(
            "Bahan makanan yang sering tersedia di rumah/kos (pisahkan koma, mis. telur, tempe, bayam, oat)",
            value=", ".join(p.get("available_ingredients") or []),
        )
        units_sel = st.selectbox(
            "Sistem satuan tampilan",
            UNITS,
            index=UNITS.index(prefs.get("units", UNITS[0])) if prefs.get("units") in UNITS else 0,
        )

        st.subheader("Data Kesehatan Opsional (Indikator Awal)")
        st.caption("Isi 0 bila tidak diketahui. Pengukuran berkala juga dapat dicatat lengkap di halaman Analisis Kesehatan.")
        cm = st.columns(4)
        systolic = cm[0].number_input("Sistolik (mmHg)", 0, 260, int(p.get("systolic") or 0))
        diastolic = cm[1].number_input("Diastolik (mmHg)", 0, 160, int(p.get("diastolic") or 0))
        glucose = cm[2].number_input("Gula darah puasa (mg/dL)", 0, 600, int(p.get("glucose") or 0))
        cholesterol = cm[3].number_input("Kolesterol total (mg/dL)", 0, 600, int(p.get("cholesterol") or 0))

    submitted = st.form_submit_button("Simpan Profil Kesehatan", type="primary", icon=":material/save:")

if submitted:
    data = {
        "age": int(age),
        "sex": sex,
        "height_cm": float(height),
        "weight_kg": float(weight),
        "target_weight_kg": float(target_weight) if target_weight > 0 else None,
        "activity": activity,
        "goals": goals,
        "fitness_goal": fitness_goal,
        "experience_level": experience_level,
        "workout_equipment": workout_equipment,
        "allergies": allergies,
        "intolerances": intolerances,
        "restrictions": [x.strip() for x in restrictions_str.split(",") if x.strip()],
        "food_preferences": [x.strip() for x in pref_str.split(",") if x.strip()],
        "halal_only": halal_only,
        "vegetarian": vegetarian or vegan,
        "vegan": vegan,
        "conditions": conditions,
        "gym_days": int(gym_days),
        "meal_schedule": {"sarapan": t_sarapan, "makan_siang": t_siang, "camilan": t_camilan, "makan_malam": t_malam},
        "workout_time": workout_time,
        "sleep_bedtime": sleep_bedtime,
        "sleep_waketime": sleep_waketime,
        "budget_daily_idr": int(budget_daily) if budget_daily > 0 else None,
        "available_ingredients": [x.strip() for x in avail_str.split(",") if x.strip()],
        "cooking_skill": cooking_skill,
        "cooking_equipment": cooking_equipment,
        "timezone": tz_sel,
        "units": units_sel,
        "photo_b64": p.get("photo_b64", ""),
        "systolic": int(systolic) if systolic > 0 else None,
        "diastolic": int(diastolic) if diastolic > 0 else None,
        "glucose": float(glucose) if glucose > 0 else None,
        "glucose_context": p.get("glucose_context", "puasa"),
        "cholesterol": float(cholesterol) if cholesterol > 0 else None,
        "hdl": p.get("hdl"),
        "ldl": p.get("ldl"),
        "triglycerides": p.get("triglycerides"),
        "heart_rate": p.get("heart_rate"),
        "waist_cm": p.get("waist_cm"),
    }
    errs = validate_profile_inputs(data)
    for t_lbl, t_val in (
        ("Jam sarapan", t_sarapan), ("Jam makan siang", t_siang), ("Jam camilan", t_camilan),
        ("Jam makan malam", t_malam), ("Jam olahraga", workout_time),
        ("Jam tidur", sleep_bedtime), ("Jam bangun", sleep_waketime),
    ):
        if t_val.strip() and not reminders.is_valid_hhmm(t_val):
            errs.append(f"{t_lbl} harus berformat HH:MM (00:00 sampai 23:59).")
    if errs:
        for e in errs:
            st.error(e)
    else:
        db.save_profile(u["id"], data)
        prefs = db.save_preferences(u["id"], timezone=tz_sel, units=units_sel)
        today_str = iso(ui.user_today())
        db.upsert_daily(u["id"], today_str, weight_kg=float(weight))
        tg_new = ui.targets(data)
        db.save_target_snapshot(u["id"], today_str, tg_new, weight_used_kg=tg_new["weight_used_kg"])
        st.success("Profil berhasil disimpan dan seluruh target nutrisi diperbarui otomatis.", icon=":material/check_circle:")
        p = data

with tab_hist:
    hist = db.get_profile_history(u["id"], limit=15)
    if not hist:
        st.caption("Belum ada riwayat perubahan profil.")
    else:
        for h in hist:
            changed = ", ".join(h["changed_fields"]) if h["changed_fields"] else "Penyimpanan awal"
            st.markdown(f"- **{fmt_datetime_local(h['created_at'], prefs.get('timezone'))}** | Bidang berubah: `{changed}`")

st.divider()
tg = ui.targets(p)
conflicts = detect_goal_conflicts(p)
for cf_msg in conflicts:
    st.warning(cf_msg, icon=":material/warning:")

value = bmi(tg["weight_used_kg"], p["height_cm"])
st.subheader("Ringkasan Target Nutrisi Terhitung")
c = st.columns(4)
c[0].metric("IMT", value, bmi_category(value), delta_color="off")
c[1].metric("Target Kalori", f"{tg['calories']} kkal", f"Makro: {tg['macro_kcal_total']} kkal", delta_color="off")
c[2].metric("Target Protein", f"{tg['protein_g']} g", f"Karbo {tg['carbs_g']}g | Lemak {tg['fat_g']}g", delta_color="off")
c[3].metric("Target Cairan", ui.fmt_water(tg["water_ml"], prefs), f"Serat >= {tg['fiber_min_g']} g", delta_color="off")
st.caption(
    f"Formula aktif: {tg['eer_formula']} | Berat acuan: {ui.fmt_weight(tg['weight_used_kg'], prefs)} "
    f"({tg['weight_source']}) | Tinggi: {ui.fmt_height(p['height_cm'], prefs)}"
)
for note in tg["notes"]:
    if note not in conflicts:
        st.info(note)
for f in analyze_health(p)[:2]:
    st.caption(f"{f['title']}: {f['detail']}")
