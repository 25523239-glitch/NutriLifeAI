"""Regression & Interactive E2E Tests for every defect uncovered in the Independent Final Audit."""
from __future__ import annotations

import csv
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from nutrilife import db, foods, health, recipes, reminders, rules, ui
from nutrilife.exceptions import AuthorizationError
from nutrilife.timeutil import iso, today

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    test_db = tmp_path / "audit_reg.db"
    test_bkp = tmp_path / "backups"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    monkeypatch.setattr(db, "BACKUP_DIR", test_bkp)
    db.init_db()
    return test_db


def test_foods_csv_clean_whitespace_and_sandwich_allergen():
    csv_path = ROOT / "nutrilife" / "data" / "foods.csv"
    with open(csv_path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 239
    for r in rows:
        for col, val in r.items():
            assert not (val and val.strip() == ""), f"Whitespace-only cell in {r['id']}.{col}"
    sw = next(r for r in rows if r["id"] == "sandwich_telur_gandum")
    assert "susu" in sw["allergens"].split(";")

    # Verify Safety Engine blocks sandwich_telur_gandum for dairy-allergic users
    f = foods.get_food("sandwich_telur_gandum")
    prof = {**health.DEFAULT_PROFILE, "allergies": ["susu"]}
    tg = health.daily_targets(prof)
    ev = rules.evaluate([(f, 1.0)], prof, tg, "sarapan")
    assert ev["verdict"] == "tidak_sesuai"


def test_extreme_obesity_protein_uses_adjusted_body_weight():
    prof = {
        **health.DEFAULT_PROFILE,
        "age": 35,
        "sex": "Laki-laki",
        "height_cm": 170.0,
        "weight_kg": 180.0,
        "goals": ["turun_bb", "otot"],
    }
    tg = health.daily_targets(prof)
    # Previously 302g using raw 180kg; with adjusted body weight (~99.2 kg) it stays clinically safe (< 200g)
    assert tg["protein_g"] <= 200
    assert abs(tg["macro_kcal_diff"]) <= 25
    assert any("berat badan terkoreksi" in n.lower() for n in tg["notes"])


def test_idor_food_item_overwrite_blocked_and_admin_rbac_enforced(isolated_db):
    u1 = db.create_user("owner_a", "Owner A", "AmanPass123!")
    u2 = db.create_user("attacker_b", "Attacker B", "AmanPass123!")
    admin_id = db.create_user("admin_c", "Admin C", "AmanPass123!", role="admin")

    rec = {
        "id": f"u{u1}_custom_item",
        "name": "Makanan Asli A",
        "category": "Makanan sehat",
        "portion_desc": "1 porsi (150 g)",
        "portion_g": 150.0,
        "calories": 220.0,
        "carbs": 25.0,
        "protein": 12.0,
        "fat": 7.0,
        "price_idr": None,
        "is_shared": True,
        "moderation_status": "pending",
    }
    db.upsert_food_item(rec, owner_user_id=u1)

    # IDOR attempt: u2 tries to overwrite u1's food_id
    with pytest.raises(AuthorizationError):
        db.upsert_food_item({**rec, "name": "Hacked"}, owner_user_id=u2)

    # Non-admin RBAC attempts at data layer
    with pytest.raises(AuthorizationError):
        db.moderate_food_item(rec["id"], "approved", u2)
    with pytest.raises(AuthorizationError):
        db.get_audit_logs(actor_role="user")
    with pytest.raises(AuthorizationError):
        db.get_error_logs(actor_role="user")

    # Admin succeeds
    db.moderate_food_item(rec["id"], "approved", admin_id, actor_role="admin")
    assert len(db.get_audit_logs(actor_role="admin")) >= 1


def test_audit_log_redacts_sensitive_metadata_and_export_complete(isolated_db):
    uid = db.create_user("priv_user", "Priv", "PrivPass123!")
    db.log_audit(uid, "test_redaction", metadata={"password": "SECRET", "glucose": 199, "safe_key": "ok"})
    logs = db.get_audit_logs(limit=5, actor_role="admin")
    row = next(x for x in logs if x["action"] == "test_redaction")
    assert "SECRET" not in row["metadata_json"]
    assert "199" not in row["metadata_json"]
    assert "REDACTED" in row["metadata_json"]

    exported = db.export_user_data(uid)
    for key in ("ai_conversations", "ai_messages", "user_food_prices", "search_history"):
        assert key in exported


def test_change_password_session_rotation_and_revocation(isolated_db):
    uid = db.create_user("sess_u", "Sess", "PassAwal123!")
    sess1 = db.login("sess_u", "PassAwal123!")
    sess2 = db.login("sess_u", "PassAwal123!")
    tok1 = sess1["session_token"]
    tok2 = sess2["session_token"]

    new_tok = db.change_password(uid, "PassAwal123!", "PassBaru456!", "PassBaru456!", rotate_session=True)
    assert new_tok is not None
    assert not db.verify_session(uid, tok1)
    assert not db.verify_session(uid, tok2)
    assert db.verify_session(uid, new_tok)


def test_nan_price_custom_food_in_recipes_and_budget_planner(isolated_db):
    uid = db.create_user("nan_u", "Nan User", "NanPass123!")
    db.save_profile(uid, health.DEFAULT_PROFILE)
    user_obj = db.login("nan_u", "NanPass123!")

    # Custom food with price_idr=None becomes float NaN in pandas DataFrame
    db.upsert_food_item(
        {
            "id": f"u{uid}_no_price_dish",
            "name": "Salad Tanpa Harga",
            "category": "Sayuran",
            "portion_desc": "1 mangkuk (150 g)",
            "portion_g": 150.0,
            "calories": 110.0,
            "carbs": 14.0,
            "protein": 4.0,
            "fat": 4.0,
            "price_idr": None,
        },
        owner_user_id=uid,
    )
    prof = db.get_profile(uid)
    tg = health.daily_targets(prof)
    built = recipes.build_custom_recipe(
        "Resep Tanpa Harga", [(f"u{uid}_no_price_dish", 1.0)], 1, ["Campur rata"], prof, tg, user_id=uid
    )
    assert built["estimated_total_cost_idr"] is None

    # Previously crashed views/budget_planner.py with ValueError: cannot convert float NaN to integer
    at = AppTest.from_file(str(ROOT / "views" / "budget_planner.py"), default_timeout=20)
    at.session_state["user"] = user_obj
    at.run()
    assert not at.exception, str(at.exception)


def test_unit_formatting_and_hhmm_validation():
    metric = {"units": "Metrik (kg, cm, ml)"}
    imp = {"units": "Imperial (lb, in, oz)"}
    assert ui.fmt_weight(70.0, metric) == "70 kg"
    assert ui.fmt_weight(70.0, imp).endswith(" lb")
    assert ui.fmt_height(170.0, metric) == "170 cm"
    assert "'" in ui.fmt_height(170.0, imp)
    assert ui.fmt_water(2000, metric) == "2000 ml"
    assert ui.fmt_water(2000, imp).endswith(" fl oz")

    assert reminders.is_valid_hhmm("07:30")
    assert reminders.is_valid_hhmm("23:59")
    assert not reminders.is_valid_hhmm("24:00")
    assert not reminders.is_valid_hhmm("12:60")
    assert not reminders.is_valid_hhmm("pagi")


def test_e2e_interactive_journeys_and_navigation(isolated_db):
    uid = db.create_user("journey_u", "Journey", "JourneyPass123!")
    user_obj = db.login("journey_u", "JourneyPass123!")
    db.save_profile(uid, health.DEFAULT_PROFILE)

    # 1. Full app.py navigation renders Dashboard (default page) without page_link errors
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
    at.session_state["user"] = user_obj
    at.run()
    assert not at.exception, str(at.exception)

    # 2. Search pagination caption fixed (no '(halaman )')
    at_s = AppTest.from_file(str(ROOT / "views" / "search.py"), default_timeout=20)
    at_s.session_state["user"] = user_obj
    at_s.run()
    assert not at_s.exception
    assert any("halaman 1 dari" in c.value for c in at_s.caption)

    # 3. Planner MILP generate -> Catat -> Grocery List -> Edit Grocery Item
    at_p = AppTest.from_file(str(ROOT / "views" / "planner.py"), default_timeout=20)
    at_p.session_state["user"] = user_obj
    at_p.run()
    for btn in at_p.button:
        if btn.label == "Buat rencana":
            btn.click()
            break
    at_p.run()
    assert not at_p.exception
    for btn in at_p.button:
        if "Buat Daftar Belanja Minggu Ini" in btn.label:
            btn.click()
            break
    at_p.run()
    assert not at_p.exception
    glists = db.get_grocery_lists(uid)
    assert len(glists) >= 1

    # 4. Grocery edit item form works
    at_g = AppTest.from_file(str(ROOT / "views" / "grocery.py"), default_timeout=20)
    at_g.session_state["user"] = user_obj
    at_g.run()
    assert not at_g.exception
    for btn in at_g.button:
        if btn.label == "Simpan Perubahan Item":
            btn.click()
            break
    at_g.run()
    assert not at_g.exception

    # 5. Account password change preserves active session via token rotation
    orig_tok = user_obj["session_token"]
    at_a = AppTest.from_file(str(ROOT / "views" / "account.py"), default_timeout=20)
    at_a.session_state["user"] = dict(user_obj)
    at_a.run()
    for ti in at_a.text_input:
        if ti.label == "Kata sandi saat ini":
            ti.set_value("JourneyPass123!")
        elif "Kata sandi baru (min." in ti.label:
            ti.set_value("JourneyBaru456!")
        elif ti.label == "Ulangi kata sandi baru":
            ti.set_value("JourneyBaru456!")
    for btn in at_a.button:
        if btn.label == "Perbarui Kata Sandi":
            btn.click()
            break
    at_a.run()
    assert not at_a.exception
    rotated_tok = at_a.session_state["user"]["session_token"]
    assert rotated_tok != orig_tok
    assert db.verify_session(uid, rotated_tok)
    assert not db.verify_session(uid, orig_tok)

    # 6. Verify date snapshot & tracker hydration with Imperial preference
    db.save_preferences(uid, units="Imperial (lb, in, oz)")
    db.upsert_daily(uid, iso(today()), water_ml=1500, weight_kg=65.0)
    at_t = AppTest.from_file(str(ROOT / "views" / "tracker.py"), default_timeout=20)
    at_t.session_state["user"] = {**user_obj, "session_token": rotated_tok}
    at_t.run()
    assert not at_t.exception
