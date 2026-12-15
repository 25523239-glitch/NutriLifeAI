"""Automated UI & Integration Smoke Tests seluruh halaman memakai Streamlit AppTest."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from nutrilife import db
from nutrilife.health import DEFAULT_PROFILE

APP = str(Path(__file__).resolve().parent.parent / "app.py")

USER_PAGES = [
    "views/dashboard.py",
    "views/profile.py",
    "views/scanner.py",
    "views/barcode_scanner.py",
    "views/search.py",
    "views/checker.py",
    "views/recommend.py",
    "views/recipes.py",
    "views/health_analysis.py",
    "views/gym.py",
    "views/planner.py",
    "views/budget_planner.py",
    "views/grocery.py",
    "views/tracker.py",
    "views/wearables.py",
    "views/assistant.py",
    "views/reports.py",
    "views/reminders.py",
    "views/account.py",
    "views/about.py",
]


@pytest.fixture()
def logged_in(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setattr(db, "BACKUP_DIR", tmp_path / "backups")
    db.init_db()
    uid = db.create_user("tester", "Tester", "Rahasia123")
    prof = dict(
        DEFAULT_PROFILE,
        goals=["otot", "turun_bb"],
        gym_days=3,
        conditions=["hipertensi"],
        allergies=["kacang"],
        systolic=135,
        diastolic=85,
    )
    db.save_profile(uid, prof)
    return {"id": uid, "username": "tester", "display_name": "Tester", "role": "user"}


@pytest.fixture()
def admin_logged_in(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "admin_app.db")
    monkeypatch.setattr(db, "BACKUP_DIR", tmp_path / "backups")
    db.init_db()
    uid = db.create_user("sysadmin", "Sys Admin", "AdminPass123", role="admin")
    db.save_profile(uid, dict(DEFAULT_PROFILE))
    return {"id": uid, "username": "sysadmin", "display_name": "Sys Admin", "role": "admin"}


def test_login_screen_renders(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "x.db")
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert len(at.tabs) == 3  # Masuk, Daftar, Lupa Kata Sandi


@pytest.mark.parametrize("page", USER_PAGES)
def test_page_renders_without_error(logged_in, page):
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["user"] = logged_in
    at.run()
    assert not at.exception
    at.switch_page(page).run()
    assert not at.exception, [e.value for e in at.exception]


def test_dark_mode_renders_cleanly(logged_in):
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["user"] = logged_in
    at.session_state["theme"] = "dark"
    at.run()
    assert not at.exception


def test_admin_page_renders_for_admin(admin_logged_in):
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["user"] = admin_logged_in
    at.run()
    at.switch_page("views/admin.py").run()
    assert not at.exception, [e.value for e in at.exception]


def test_planner_generate_and_tracker(logged_in):
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["user"] = logged_in
    at.run().switch_page("views/planner.py").run()
    next(b for b in at.button if b.label == "Buat rencana").click().run()
    assert not at.exception
    from nutrilife.timeutil import iso, today

    assert db.get_plan_items(logged_in["id"], iso(today()), iso(today()))
    at.switch_page("views/tracker.py").run()
    assert not at.exception
