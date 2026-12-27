from __future__ import annotations

import json
from pathlib import Path

from fintech_quant.reports.rl_lab import rl_payload


def test_new_walk_forward_runs_are_added_to_the_recorded_ones(tmp_path: Path) -> None:
    recorded = rl_payload(None)
    summary = {"total_return": 0.01, "max_drawdown": 0.02, "invested_step_rate": 0.3, "trade_count": 4}
    window = {"eval_start": "2025-01-02", "eval_end": "2025-01-31", "evaluation": {"summary": summary}}
    report = {
        "policy": "torch_dqn_v1",
        "run_id": "dqn-seed7",
        "config": {"episodes": 5, "seed": 7},
        "windows": [window],
    }
    known = report | {"run_id": recorded["runs"][0]["id"]}
    other = {"policy": "something_else"}
    for name, content in (("new", report), ("known", known), ("other", other)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "report.json").write_text(json.dumps(content), encoding="utf-8")
    curve = tmp_path / "pnl_curve.json"
    curve.write_text(
        json.dumps(
            {
                "dates": ["2024-12-31", "2025-01-02", "2025-01-31", "2025-02-05"],
                "series": {"csi300": {"equity": [50, 100, 110, 300]}},
            }
        ),
        encoding="utf-8",
    )

    runs = rl_payload(tmp_path, curve)["runs"]

    assert [r["id"] for r in runs] == [*(r["id"] for r in recorded["runs"]), "dqn-seed7"]
    assert runs[-1]["windows"][0]["index_return"] == 0.1  # only the test period counts
    assert runs[-1]["windows"][0]["invested"] == 0.3
