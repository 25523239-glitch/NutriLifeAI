"""Skrip benchmark performa modul inti NutriLife AI (startup, food search, safety engine, recommender, MILP planner, PDF export)."""
from __future__ import annotations

import platform
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nutrilife import db, foods, health, planner, recommender, reports, rules


def bench(label: str, fn, rounds: int = 5) -> dict:
    times = []
    for _ in range(rounds):
        t0 = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t0) * 1000.0)
    return {
        "operation": label,
        "rounds": rounds,
        "min_ms": round(min(times), 2),
        "avg_ms": round(sum(times) / len(times), 2),
        "max_ms": round(max(times), 2),
    }


def main() -> None:
    prof = dict(health.DEFAULT_PROFILE, goals=["otot"], gym_days=3, conditions=["hipertensi"], allergies=["kacang"])
    tg = health.daily_targets(prof)

    with tempfile.TemporaryDirectory() as td:
        db.DB_PATH = Path(td) / "bench.db"
        db.init_db()
        uid = db.create_user("benchuser", "Bench", "BenchPass123")
        db.save_profile(uid, prof)
        db.add_food_log(uid, "2026-12-15", "sarapan", foods.get_food("oatmeal"), 1.0, "bench")
        db.add_food_log(uid, "2026-12-15", "makan_siang", foods.get_food("dada_ayam_panggang"), 1.0, "bench")
        u = {"id": uid, "username": "benchuser", "display_name": "Bench"}

        results = [
            bench("Load food catalog (cached, 239 items)", lambda: foods.load_foods(include_db=False), rounds=20),
            bench("Fuzzy food search ('nasgor')", lambda: foods.search_foods("nasgor", limit=20), rounds=10),
            bench("Safety Engine evaluate (combined meal)", lambda: rules.evaluate([(foods.get_food("nasi_merah"), 1), (foods.get_food("dada_ayam_panggang"), 1), (foods.get_food("brokoli_kukus"), 1)], prof, tg, "makan_siang"), rounds=20),
            bench("Hybrid Recommender (top 8)", lambda: recommender.recommend(prof, tg, meal="makan_siang", top_n=8), rounds=5),
            bench("MILP Smart Planner (7 days)", lambda: planner.generate_plan_with_report(prof, tg, date(2026, 12, 15), 7), rounds=3),
            bench("MILP Smart Planner (30 days)", lambda: planner.generate_plan_with_report(prof, tg, date(2026, 12, 15), 30), rounds=2),
            bench("Health Report + PDF export (7 days)", lambda: reports.export_report_pdf(reports.build_report_data(u, date(2026, 12, 9), date(2026, 12, 15))), rounds=3),
        ]

    print(f"Environment: Python {platform.python_version()} | {platform.platform()} | Foods: {len(foods.load_foods(include_db=False))}")
    print(f"{'Operation':<44}{'Avg (ms)':>10}{'Min (ms)':>10}{'Max (ms)':>10}")
    print("-" * 74)
    for r in results:
        print(f"{r['operation']:<44}{r['avg_ms']:>10.2f}{r['min_ms']:>10.2f}{r['max_ms']:>10.2f}")


if __name__ == "__main__":
    main()
