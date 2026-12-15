from datetime import date

import pytest

from nutrilife import db, health, planner, recommender, rules
from nutrilife.foods import get_food, load_foods
from nutrilife.health import DEFAULT_PROFILE


def make_profile(**kw):
    p = dict(DEFAULT_PROFILE)
    p.update(kw)
    return p


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    return tmp_path


def test_food_database_is_consistent():
    df = load_foods()
    assert len(df) >= 40
    assert df["id"].is_unique
    assert (df["calories"] > 0).all()
    # kalori konsisten dengan makronutrien (faktor Atwater, toleransi 20%)
    est = df["carbs"] * 4 + df["protein"] * 4 + df["fat"] * 9
    assert ((df["calories"] - est).abs() / df["calories"] <= 0.20).all()
    assert (df["sat_fat"] <= df["fat"]).all()
    assert (df["sugar"] <= df["carbs"]).all() and (df["fiber"] <= df["carbs"]).all()
    assert df[df["ml_class"] != ""]["ml_class"].nunique() >= 10


def test_bmi_and_category():
    assert health.bmi(70, 175) == 22.9
    assert health.bmi_category(22.9) == "Normal"
    assert health.bmi_category(30) == "Obesitas"
    assert health.bmi_category(17) == "Kurus"


def test_targets_follow_goals():
    base = make_profile(goals=["bugar"])
    lose = make_profile(goals=["turun_bb"])
    gain = make_profile(goals=["naik_bb"])
    muscle = make_profile(goals=["otot"], gym_days=4)
    t0, tl, tg, tm = (health.daily_targets(p) for p in (base, lose, gain, muscle))
    assert tl["calories"] < t0["calories"] < tg["calories"]
    assert tm["protein_g"] >= 1.8 * 65 - 1
    assert tm["water_ml"] > t0["water_ml"]


def test_calorie_floor():
    p = make_profile(sex="Perempuan", weight_kg=42, height_cm=150, age=60, activity="sedentari", goals=["turun_bb"])
    assert health.daily_targets(p)["calories"] >= 1200


def test_allergy_is_danger():
    p = make_profile(allergies=["kacang"], goals=["hindari_alergi"])
    t = health.daily_targets(p)
    res = rules.evaluate([(get_food("gado_gado"), 1)], p, t)
    assert res["verdict"] == "tidak_sesuai"
    assert any("ALERGEN" in f["text"] for f in res["findings"])


def test_may_contain_is_warning_not_danger():
    p = make_profile(allergies=["seafood"])
    t = health.daily_targets(p)
    res = rules.evaluate([(get_food("nasi_goreng"), 1)], p, t)
    assert res["verdict"] == "perhatikan"


def test_hypertension_flags_high_sodium():
    p = make_profile(conditions=["hipertensi"])
    t = health.daily_targets(p)
    assert rules.evaluate([(get_food("bakso"), 1)], p, t, "makan_siang")["verdict"] == "tidak_sesuai"
    assert rules.evaluate([(get_food("apel"), 1)], p, t, "camilan")["verdict"] == "sesuai"


def test_diabetes_flags_sweet_drink():
    p = make_profile(conditions=["diabetes"])
    t = health.daily_targets(p)
    assert rules.evaluate([(get_food("es_teh_manis"), 1)], p, t, "camilan")["verdict"] != "sesuai"


def test_cholesterol_flags_saturated_fat():
    p = make_profile(conditions=["kolesterol"])
    t = health.daily_targets(p)
    assert rules.evaluate([(get_food("rendang"), 1)], p, t, "makan_siang")["verdict"] != "sesuai"


def test_meal_combination_sums_nutrients():
    a, b = get_food("nasi_putih"), get_food("telur_rebus")
    p = make_profile()
    res = rules.evaluate([(a, 1), (b, 2)], p, health.daily_targets(p))
    assert res["nutrients"]["calories"] == pytest.approx(a["calories"] + 2 * b["calories"], abs=0.2)
    assert "telur" in res["allergens"]


def test_recommendations_respect_allergy_and_vegetarian():
    p = make_profile(allergies=["kacang", "telur"], vegetarian=True)
    t = health.daily_targets(p)
    recs = recommender.recommend(p, t, top_n=50)
    assert recs
    for r in recs:
        assert "kacang" not in r["food"]["allergens"]
        assert "telur" not in r["food"]["allergens"]
        assert r["food"]["vegetarian"]


def test_alternatives_are_safe_and_distinct():
    p = make_profile(conditions=["hipertensi"], allergies=["susu"])
    t = health.daily_targets(p)
    alts = recommender.alternatives("bakso", p, t, "makan_siang")
    assert alts
    assert all(a["food"]["id"] != "bakso" and "susu" not in a["food"]["allergens"] for a in alts)


def test_plan_generation_covers_all_days():
    p = make_profile(goals=["otot"], gym_days=3, allergies=["seafood"])
    t = health.daily_targets(p)
    items = planner.generate_plan(p, t, date(2026, 1, 5), 7)
    days = {i["date"] for i in items}
    assert len(days) == 7
    for cat in ("sarapan", "makan_siang", "makan_malam", "air", "tidur", "gym"):
        assert any(i["category"] == cat for i in items)
    assert sum(i["category"] == "gym" for i in items) == 3
    assert not any("seafood" in i["title"].lower() for i in items)


def test_db_auth_and_data_flow(tmp_db):
    uid = db.create_user("budi", "Budi", "rahasia123")
    with pytest.raises(db.AuthError):
        db.create_user("budi", "Dup", "rahasia123")
    assert db.login("budi", "rahasia123")["id"] == uid
    for _ in range(db.MAX_FAILED):
        with pytest.raises(db.AuthError):
            db.login("budi", "salah")
    with pytest.raises(db.AuthError, match="Terlalu banyak"):
        db.login("budi", "rahasia123")

    prof = make_profile(goals=["otot"])
    db.save_profile(uid, prof)
    assert db.get_profile(uid)["goals"] == ["otot"]

    db.add_food_log(uid, "2026-01-05", "sarapan", get_food("pisang"), 2, "search")
    logs = db.get_food_logs(uid, "2026-01-05", "2026-01-05")
    assert logs[0]["calories"] == 180
    db.upsert_daily(uid, "2026-01-05", water_ml=500)
    db.upsert_daily(uid, "2026-01-05", weight_kg=64.5)
    d = db.get_daily(uid, "2026-01-05", "2026-01-05")[0]
    assert d["water_ml"] == 500 and d["weight_kg"] == 64.5

    items = planner.generate_plan(prof, health.daily_targets(prof), date(2026, 1, 5), 2)
    db.replace_auto_plan(uid, "2026-01-05", "2026-01-06", items)
    stored = db.get_plan_items(uid, "2026-01-05", "2026-01-06")
    assert len(stored) == len(items)
    db.set_plan_done(uid, stored[0]["id"], True)
    assert db.get_plan_items(uid, "2026-01-05", "2026-01-06")[0]["done"] == 1

    other = db.create_user("sari", "Sari", "rahasia123")
    db.delete_food_log(other, logs[0]["id"])  # tidak boleh menghapus data pengguna lain
    assert db.get_food_logs(uid, "2026-01-05", "2026-01-05")

    assert db.export_user_data(uid)["food_logs"]
    db.delete_user(uid)
    assert not db.get_food_logs(uid, "2026-01-05", "2026-01-05")
