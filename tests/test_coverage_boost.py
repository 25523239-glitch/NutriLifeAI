"""Targeted branch & edge-case tests to achieve >=85% coverage across core business logic modules."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from nutrilife import (
    assistant,
    auth,
    barcode_ocr,
    classifier,
    config,
    db,
    fitness,
    foods,
    grocery,
    health,
    logging_util,
    migrations,
    planner,
    recipes,
    recommender,
    reminders,
    reports,
    rules,
    timeutil,
    wearables,
)
from nutrilife.exceptions import AuthError, DataError, ValidationError
from nutrilife.health import DEFAULT_PROFILE


def _prof(**kw):
    p = dict(DEFAULT_PROFILE)
    p.update(kw)
    return p


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "cov.db")
    monkeypatch.setattr(db, "BACKUP_DIR", tmp_path / "backups")
    db.init_db()
    return tmp_path


# ------------------------------------------------------------------ auth & logging & timeutil & config
def test_auth_strength_totp_uri_and_edge_cases():
    s0, tips0 = auth.password_strength_score("abc")
    assert s0 < 4 and tips0
    s4, tips4 = auth.password_strength_score("SuperStrong!2026")
    assert s4 == 4 and not tips4
    assert auth.validate_password("x" * 130) is not None
    assert not auth.verify_password("x", "", "00")
    assert not auth.verify_password("x", "scrypt$bad", "00")
    assert not auth.verify_password("x", "scrypt$16384$8$1$deadbeef", "zz_not_hex")
    assert not auth.verify_password("x", "deadbeef", "zz_not_hex")

    sec = auth.generate_totp_secret()
    uri = auth.totp_uri(sec, "budi")
    assert uri.startswith("otpauth://totp/")
    assert not auth.verify_totp(sec, "abc")
    assert not auth.verify_totp("", "123456")
    code = auth.generate_totp(sec, for_time=1_700_000_000)
    assert auth.verify_totp(sec, code, for_time=1_700_000_029)

    assert config.t("welcome", "id") == "Halo"
    assert config.t("welcome", "en") == "Hello"
    assert config.t("unknown_key", "en") == "unknown_key"

    logger = logging_util.get_logger("nutrilife.test_cov")
    logging_util.log_event(logger, logging.INFO, "test event", password="secret", items=[1, 2], long_str="a" * 600)
    fmt = logging_util._JsonFormatter()
    rec = logger.makeRecord("nutrilife.test_cov", logging.INFO, "x.py", 1, "msg", (), None)
    rec.extra_data = {"systolic": 140, "ok": True}
    out = json.loads(fmt.format(rec))
    assert out["data"]["systolic"] == "[REDACTED]"

    assert timeutil.get_tz("Invalid/Zone_XYZ") is not None
    assert "2026" in timeutil.fmt_date(date(2026, 12, 15))
    assert "2026" in timeutil.fmt_datetime_local("2026-12-15T10:00:00", "Asia/Jakarta")
    assert timeutil.week_start(date(2026, 12, 16)) == date(2026, 12, 14)


# ------------------------------------------------------------------ health comprehensive branches
def test_health_all_biometrics_and_conflicts():
    # Validasi batas ekstrem
    errs = health.validate_profile_inputs(
        _prof(target_weight_kg=500, systolic=40, diastolic=200, glucose=700, cholesterol=800, heart_rate=250, waist_cm=300)
    )
    assert len(errs) >= 6
    with pytest.raises(ValidationError):
        health.bmr(_prof(weight_kg="abc"))
    with pytest.raises(ValidationError):
        health.bmr(_prof(weight_kg=float("inf")))

    # Konflik tujuan & target BB
    c1 = health.detect_goal_conflicts(_prof(goals=["turun_bb", "naik_bb", "jaga_bb"], weight_kg=70, target_weight_kg=80))
    assert len(c1) >= 2
    c2 = health.detect_goal_conflicts(_prof(goals=["naik_bb"], weight_kg=70, target_weight_kg=60))
    assert c2
    c3 = health.detect_goal_conflicts(_prof(age=15, goals=["turun_bb"]))
    c4 = health.detect_goal_conflicts(_prof(conditions=["hamil"], goals=["turun_bb"]))
    assert c3 and c4

    pct, missing = health.profile_completeness(_prof())
    assert 0 < pct < 100 and missing
    assert len(health.profile_signature(_prof())) == 16
    assert health.ideal_weight_range(0) == (0.0, 0.0)
    assert health.bmi_category(0) == "Tidak valid"
    assert health.bmi_category(26.0) == "Gemuk (kelebihan berat badan)"

    # Weight smoothing outlier & empty
    assert health.smoothed_weight(65.0, []) == (65.0, "profil")
    assert health.smoothed_weight(65.0, [("2026-12-01", 200.0)])[0] == 65.0
    assert health.smoothed_weight(65.0, [("2026-12-01", -5.0)])[0] == 65.0

    # Target obesitas tanpa turun_bb, menyusui, remaja laki-laki/perempuan
    assert health.daily_targets(_prof(conditions=["obesitas"], goals=["pola_sehat"]))["calories"] < health.daily_targets(_prof())["calories"]
    assert health.daily_targets(_prof(sex="Perempuan", conditions=["menyusui"]))["safety_mode"] == "clinical_caution"
    assert health.daily_targets(_prof(age=11, sex="Laki-laki"))["safety_mode"] == "pediatric_education"
    assert health.daily_targets(_prof(age=16, sex="Perempuan"))["safety_mode"] == "pediatric_education"

    # Semua cabang biometrik analyze_health
    for meas in [
        {"systolic": 145, "diastolic": 92, "glucose": 320, "glucose_context": "puasa", "cholesterol_total": 250, "ldl": 170, "hdl": 35, "triglycerides": 220, "waist_cm": 98, "heart_rate": 110},
        {"systolic": 132, "diastolic": 82, "glucose": 110, "glucose_context": "puasa", "cholesterol_total": 215, "ldl": 135, "hdl": 55, "triglycerides": 165, "waist_cm": 82, "heart_rate": 45},
        {"systolic": 124, "diastolic": 75, "glucose": 210, "glucose_context": "2_jam_pp", "cholesterol_total": 180, "ldl": 100, "hdl": 55, "triglycerides": 110, "heart_rate": 70},
        {"systolic": 85, "diastolic": 55, "glucose": 155, "glucose_context": "2_jam_pp"},
        {"systolic": 112, "diastolic": 72, "glucose": 110, "glucose_context": "2_jam_pp"},
        {"glucose": 215, "glucose_context": "sewaktu"},
        {"glucose": 130, "glucose_context": "sewaktu"},
        {"glucose": 90, "glucose_context": "puasa"},
    ]:
        findings = health.analyze_health(_prof(age=17), latest_measurement=meas)
        assert findings


# ------------------------------------------------------------------ rules, foods, recommender
def test_rules_foods_recommender_extra_branches(tmp_db):
    p_full = _prof(
        allergies=["seafood"],
        intolerances=["laktosa", "gluten", "kafein"],
        conditions=["asam_urat", "gerd", "ginjal_kronis", "diabetes", "kolesterol", "obesitas"],
        restrictions=["santan"],
        goals=["turun_bb", "naik_bb", "otot"],
        vegan=True,
        halal_only=True,
    )
    tg = health.daily_targets(p_full)
    # Empty items
    assert rules.evaluate([], p_full, tg)["verdict"] == "tidak_dapat_dipastikan"
    # Render multiple rule hits
    ev = rules.evaluate(
        [(foods.get_food("rendang"), 1.5), (foods.get_food("kopi_susu_gula"), 1.0), (foods.get_food("mie_goreng"), 1.0)],
        p_full,
        tg,
        "makan_siang",
        daily_consumed={"calories": 2000, "sodium_mg": 1800, "sugar": 40, "sat_fat": 20},
        strict_allergen=True,
    )
    assert ev["verdict"] == "tidak_sesuai" and ev["hard_blocked"]

    # Foods: sorting modes, pagination, errors, export
    for s in ("calories_asc", "calories_desc", "protein_desc", "sodium_asc", "price_asc", "name_asc"):
        res = foods.search_foods("", sort_by=s, limit=5, offset=2, max_calories=500, min_protein=5, max_price=50000, halal_only=True, meal="makan_siang")
        assert len(res) <= 5
    with pytest.raises(KeyError):
        foods.get_food("tidak_ada_id")
    assert foods.food_for_ml_class("tidak_ada_ml") is None
    assert foods.food_by_barcode("") is None
    assert foods.per_100g({"portion_g": 0})["calories"] is None
    assert "nasi_goreng" in foods.export_catalog_csv()
    foods.clear_food_cache()

    # Recommender: pre/post workout, budget, ingredients, favorites, feedback
    p2 = _prof(goals=["otot", "naik_bb", "bugar"])
    tg2 = health.daily_targets(p2)
    r_pre = recommender.recommend(p2, tg2, context="pre_workout", max_budget_idr=25000, available_ingredients=["pisang", "oat"], favorites={"pisang"}, feedback={"apel": "like", "pepaya": "dislike", "mangga": "too_expensive", "salak": "unavailable", "pir": "hide"}, recent_ids=["pisang"])
    r_post = recommender.recommend(p2, tg2, context="post_workout", daily_consumed={"calories": 500, "protein": 10})
    assert r_pre and r_post
    assert recommender.alternatives("tidak_ada", p2, tg2) == []


# ------------------------------------------------------------------ fitness, grocery, recipes, wearables, barcode, reminders
def test_fitness_grocery_recipes_wearables_barcode_reminders_branches(tmp_db):
    uid = db.create_user("covu", "Cov", "CovPass123")
    # Fitness all equipment + levels + medical advisories
    for equip in ("tanpa_alat", "dumbbell", "gym_lengkap"):
        for exp in ("pemula", "menengah", "lanjut"):
            wp = fitness.generate_workout_plan(_prof(workout_equipment=equip, experience_level=exp, fitness_goal="kekuatan", gym_days=4, conditions=["hipertensi", "diabetes"]))
            assert wp["mode"] == "standard" and wp["sessions"]
    assert fitness.medical_exercise_screening(_prof(conditions=["penyakit_jantung", "hamil", "ginjal_kronis"]))["risk_level"] == "tinggi"
    guide = fitness.workout_nutrition_guide(_prof(goals=["turun_bb"]), health.daily_targets(_prof()))
    assert guide["pre_workout"] and guide["post_workout"]
    assert fitness.calculate_activity_burn("Lari", 70, 30, "tinggi") > 0

    # Planner swap & format
    sw = planner.swap_meal_options("makan_siang", _prof(), health.daily_targets(_prof()), limit=4)
    assert len(sw) >= 1

    # Recipes custom + grocery from recipes + text/csv export + tips
    built = recipes.build_custom_recipe("Tes Resep", [("nasi_merah", 2.0), ("dada_ayam_panggang", 2.0)], 2, ["Masak", "Sajikan"], _prof(), health.daily_targets(_prof()))
    rid = db.save_recipe(uid, built["name"], 2, 20, "kompor", built["steps"], built["nutrition_per_serving"], built["allergens"], built["ingredients"], built["estimated_total_cost_idr"])
    saved = db.get_recipes(uid)
    assert len(saved) == 1
    g_rec = grocery.build_grocery_from_recipes(saved)
    assert g_rec
    assert "DAFTAR BELANJA" in grocery.export_grocery_text("Tes", g_rec)
    assert grocery.format_quantity_unit(1500, is_liquid=True) == (1.5, "L")
    assert grocery.format_quantity_unit(1500, is_liquid=False) == (1.5, "kg")
    assert grocery.budget_meal_prep_tips(25000)
    db.delete_recipe(uid, rid)

    # Reminders defaults, quiet hours daytime, snoozed & upcoming
    defs = reminders.default_reminders_from_profile(_prof())
    assert len(defs) >= 6
    assert reminders.is_in_quiet_hours(datetime(2026, 12, 15, 14, 0), "13:00", "15:00")
    assert not reminders.is_in_quiet_hours(datetime(2026, 12, 15, 14, 0), "14:00", "14:00")
    snz = reminders.snooze_timestamp(30, "Asia/Jakarta")
    ev_r = reminders.evaluate_reminders(
        [
            {"id": 1, "enabled": 1, "days_of_week": "0,1,2,3,4,5,6", "schedule_time": "20:00", "last_done_date": None, "snoozed_until": None},
            {"id": 2, "enabled": 1, "days_of_week": "0,1,2,3,4,5,6", "schedule_time": "08:00", "last_done_date": "2026-12-15", "snoozed_until": None},
            {"id": 3, "enabled": 1, "days_of_week": "0,1,2,3,4,5,6", "schedule_time": "09:00", "last_done_date": None, "snoozed_until": "2026-12-15T12:00:00+07:00"},
        ],
        {"timezone": "Asia/Jakarta", "notifications_enabled": True, "quiet_start": "22:00", "quiet_end": "06:00"},
        now_dt=datetime(2026, 12, 15, 10, 0, tzinfo=timeutil.get_tz("Asia/Jakarta")),
    )
    assert len(ev_r["upcoming"]) == 1 and len(ev_r["done_today"]) == 1 and len(ev_r["snoozed"]) == 1
    assert snz

    # Wearables CSV, JSON, Apple sleep/lb, error paths
    csv_w = "date,steps,sleep_hours,weight_kg,heart_rate,active_kcal\n2026-12-15,8200,7.5,65.2,64,310\n"
    r_csv = wearables.parse_wearable_csv(csv_w, "fitbit")
    assert len(r_csv) == 5
    r_json = wearables.parse_wearable_json(json.dumps([{"date": "2026-12-15", "steps": 6000, "sleep_hours": 7.0}]), "garmin")
    assert len(r_json) == 2
    r_json2 = wearables.parse_wearable_json(json.dumps({"records": [{"date": "2026-12-15", "metric_type": "steps", "value": 5000}]}), "health_connect")
    assert len(r_json2) == 1
    xml_sleep = (
        b'<HealthData>'
        b'<Record type="HKQuantityTypeIdentifierBodyMass" value="150" unit="lb" startDate="2026-12-15 07:00:00 +0700"/>'
        b'<Record type="HKCategoryTypeIdentifierSleepAnalysis" startDate="2026-12-15 22:00:00 +0700" endDate="2026-12-16 05:30:00 +0700"/>'
        b'</HealthData>'
    )
    assert len(wearables.parse_apple_health_xml(xml_sleep)) == 2
    with pytest.raises(ValidationError):
        wearables.parse_apple_health_xml(b"<broken")
    with pytest.raises(ValidationError):
        wearables.parse_wearable_json("{bad json", "fitbit")

    # Barcode & OCR edge cases
    assert barcode_ocr.capabilities()["openfoodfacts_enabled"] in (True, False)
    assert not barcode_ocr.lookup_barcode("123", allow_network=False)["found"]
    ocr_low = barcode_ocr.parse_nutrition_label("Energi 500 kkal\nProtein 1 g\nKarbohidrat 1 g\nLemak 1 g")
    assert ocr_low["warnings"]

    # Assistant additional intents (progres, rekomendasi, log_food, fallback)
    r_prog = assistant.respond(201, "Bagaimana progres kalori saya hari ini?", profile=_prof(), targets=health.daily_targets(_prof()), today_consumed={"calories": 800, "protein": 40})
    assert "Ringkasan hari ini" in r_prog["reply"]
    r_ide = assistant.respond(202, "Beri saya rekomendasi sarapan sehat", profile=_prof(), targets=health.daily_targets(_prof()))
    assert "Ide makanan" in r_ide["reply"]
    r_log = assistant.respond(203, "Catat makan pisang", profile=_prof(), targets=health.daily_targets(_prof()))
    assert r_log["pending_action"] and r_log["pending_action"]["type"] == "log_food"
    r_fb = assistant.respond(204, "Halo salam kenal", profile=_prof(), targets=health.daily_targets(_prof()))
    assert "basis pengetahuan lokal" in r_fb["reply"].lower()
    with pytest.raises(ValidationError):
        assistant.respond(205, "   ")

    # Classifier metadata & checksum
    meta = classifier.load_model_metadata()
    assert meta["status"] == "untrained"
    assert classifier.file_sha256(Path(__file__))
    assert classifier.is_confident(classifier.Prediction("soto_ayam", 0.8, None))


# ------------------------------------------------------------------ db CRUD completeness
def test_db_remaining_crud_operations(tmp_db):
    uid = db.create_user("cruduser", "Crud User", "CrudPass123")
    adm = db.create_user("crudadmin", "Admin", "AdminPass123", role="admin")

    # Account updates, password change, recovery regen, 2FA disable, sessions
    upd = db.update_account_info(uid, "Crud Updated", "crud@example.com")
    assert upd["email"] == "crud@example.com"
    db.change_password(uid, "CrudPass123", "CrudNew456", "CrudNew456")
    codes = db.regenerate_recovery_codes(uid, "CrudNew456")
    assert len(codes) == 6
    sec = auth.generate_totp_secret()
    db.enable_totp(uid, sec, auth.generate_totp(sec))
    db.disable_totp(uid, "CrudNew456")
    assert not db.get_user(uid)["totp_enabled"]

    # Preferences, consents, profile history, target history, measurements
    db.save_preferences(uid, theme="dark", language="en")
    assert db.get_preferences(uid)["theme"] == "dark"
    db.record_consent(uid, "ai_context", True)
    assert db.get_consents(uid)
    db.save_profile(uid, _prof(weight_kg=66.0))
    assert db.get_profile_history(uid)
    db.save_target_snapshot(uid, "2026-12-15", health.daily_targets(_prof()), 66.0)
    assert db.get_target_history(uid)
    mid = db.add_health_measurement(uid, "2026-12-15", systolic=120, diastolic=78, glucose=95)
    assert db.get_health_measurements(uid, "2026-12-01", "2026-12-31")
    db.delete_health_measurement(uid, mid)

    # Food logs update, recent, workout logs, activity delete
    lid = db.add_food_log(uid, "2026-12-15", "sarapan", foods.get_food("pisang"), 1.0, "tracker")
    assert db.update_food_log(uid, lid, portion=2.0, notes="2 buah")
    assert db.recent_food_ids(uid)
    aid = db.add_activity(uid, "2026-12-15", "Jalan cepat", 30, 150)
    db.delete_activity(uid, aid)
    wid = db.add_workout_log(uid, "2026-12-15", "Push-up", 3, 12, 0, 60, "Dada", 7.0)
    assert db.get_workout_logs(uid, "2026-12-15", "2026-12-15")
    db.delete_workout_log(uid, wid)

    # Favorites, search history, feedback, prices, custom food + moderation
    assert db.toggle_favorite(uid, "pisang") is True
    assert db.toggle_favorite(uid, "pisang") is False
    db.add_search_history(uid, "soto")
    assert "soto" in db.get_search_history(uid)
    db.set_food_feedback(uid, "pisang", "like")
    assert db.get_food_feedback(uid)["pisang"] == "like"
    db.set_user_food_price(uid, "pisang", 3500)
    assert db.get_user_food_prices(uid)["pisang"] == 3500
    cf_id = db.upsert_food_item({"id": "u_cf1", "name": "Kustom 1", "category": "Camilan", "portion_desc": "100 g", "portion_g": 100, "calories": 100, "carbs": 15, "protein": 5, "fat": 2, "is_shared": True, "moderation_status": "pending"}, owner_user_id=uid)
    db.moderate_food_item(cf_id, "approved", adm)
    db.delete_food_item(cf_id, owner_user_id=uid)

    # Grocery, reminders, wearables, AI conversations, admin & error logs
    gid = db.create_grocery_list(uid, "List 1", [{"item_name": "Bayam", "category": "Sayuran", "quantity": 1, "unit": "ikat"}])
    gi_id = db.add_grocery_item(uid, gid, "Telur", "Protein", 6, "butir", 18000)
    db.update_grocery_item(uid, gi_id, checked=True, quantity=12, estimated_price_idr=36000)
    assert db.get_grocery_items(uid, gid)
    db.delete_grocery_item(uid, gi_id)
    db.delete_grocery_list(uid, gid)

    rem_id = db.add_reminder(uid, "air", "Minum", "09:00")
    db.update_reminder(uid, rem_id, enabled=0)
    db.delete_reminder(uid, rem_id)

    db.upsert_wearable_connection(uid, "fitbit", ["steps"])
    assert db.get_wearable_connections(uid)
    db.revoke_wearable_connection(uid, "fitbit")

    cid = db.create_ai_conversation(uid, "Chat")
    db.add_ai_message(uid, cid, "user", "Hi")
    assert db.get_ai_messages(uid, cid) and db.get_ai_conversations(uid)

    db.log_error("test_mod", "sample error")
    assert db.get_error_logs() and db.get_audit_logs()
    db.admin_set_user_status(adm, "admin", uid, is_active=False, role="user")
    with pytest.raises(AuthError, match="dinonaktifkan"):
        db.login("cruduser", "CrudNew456")

    # Migration error guards
    with pytest.raises(DataError):
        migrations.backup_database(Path("nonexistent_db_file.db"), tmp_db / "x.db")
    with pytest.raises(DataError):
        migrations.restore_database(Path("nonexistent_bak.db"), tmp_db / "y.db")
