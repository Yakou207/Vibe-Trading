from __future__ import annotations

import json
from pathlib import Path

import pytest

from fintech_quant.reports.experiments import experiments_payload, load_register

ROOT = Path(__file__).resolve().parents[1]


def test_register_is_valid_and_its_records_exist() -> None:
    for entry in load_register():
        assert (ROOT / str(entry["doc"])).exists(), entry["id"]


def test_withdrawn_backtest_is_never_shown_as_a_result() -> None:
    withdrawn = {e.get("run") for e in load_register() if e["status"] == "withdrawn"}
    assert "hfq-formal-20260713" in withdrawn


def test_a_planned_experiment_needs_a_pass_rule(tmp_path: Path) -> None:
    entry = {"id": "x", "date": "2027-01-01", "kind": "factor", "status": "planned", "title": "t", "question": "q"}
    path = tmp_path / "register.json"
    path.write_text(json.dumps([entry]), encoding="utf-8")
    with pytest.raises(ValueError, match="pass_rule"):
        load_register(path)
    path.write_text(json.dumps([entry | {"pass_rule": "r"}]), encoding="utf-8")
    assert load_register(path)[0]["id"] == "x"
    path.write_text(json.dumps([entry | {"pass_rule": "r"}] * 2), encoding="utf-8")
    with pytest.raises(ValueError, match="repeated"):
        load_register(path)


def test_unregistered_backtests_are_listed_with_a_thinned_curve(tmp_path: Path) -> None:
    run = tmp_path / "my-run"
    run.mkdir()
    (run / "manifest.json").write_text('{"created_at": "2027-01-02T00:00:00Z"}', encoding="utf-8")
    (run / "benchmark_comparison.json").write_text(
        json.dumps(
            {
                "candidate": {"total_return": -0.1, "max_drawdown": 0.2},
                "benchmarks": {"i": {"name": "CSI 300", "total_return": 0.05}},
            }
        ),
        encoding="utf-8",
    )
    equity = {"equity": [100.0 + i for i in range(1000)]}
    (run / "pnl_curve.json").write_text(
        json.dumps(
            {
                "dates": [str(i) for i in range(1000)],
                "series": {k: equity for k in ("risk_controlled", "baseline", "csi300")},
            }
        ),
        encoding="utf-8",
    )
    known = {"id": "a", "run": "gone", "date": "2026-01-01", "status": "failed"}

    first, second = experiments_payload(tmp_path, [known])["experiments"]

    assert second["id"] == "a"
    assert (first["id"], first["date"], first["unregistered"]) == ("my-run", "2027-01-02", True)
    assert first["metrics"][0] == ["策略总收益", "−10.0%"]
    assert first["curve"]["dates"][-1] == "999"
    assert len(first["curve"]["dates"]) <= 262
