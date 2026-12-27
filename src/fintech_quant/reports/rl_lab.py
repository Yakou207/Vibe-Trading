"""Reinforcement-learning page: what the DQN did out of sample, and why it stays switched off.

``rl_results.json`` holds the recorded results in small form, because the full reports stay out of
git. New walk-forward reports under the runs directory are added to them.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from fintech_quant.reports.page import json_script, render_page

RESULTS_PATH = Path(__file__).with_name("rl_results.json")


def rl_payload(runs_root: Path | None, index_curve: Path | None = None) -> dict[str, object]:
    payload = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    known = {run["id"] for run in payload["runs"]}
    for path in sorted(runs_root.glob("*/report.json")) if runs_root else []:
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("policy") == "torch_dqn_v1" and report["run_id"] not in known:
            payload["runs"].append(run_summary(report, _index_equity(index_curve)))
    return payload


def run_summary(report: Mapping[str, object], index: Mapping[str, float]) -> dict[str, object]:
    windows = []
    for window in report["windows"]:
        result = window["evaluation"]["summary"]
        start, end = window["eval_start"], window["eval_end"]
        inside = [index[day] for day in sorted(index) if start <= day <= end]
        windows.append(
            {
                "start": start,
                "end": end,
                "return": result["total_return"],
                "max_drawdown": result["max_drawdown"],
                "invested": result["invested_step_rate"],
                "trades": result["trade_count"],
                "index_return": round(inside[-1] / inside[0] - 1, 6) if inside else None,
            }
        )
    config = report["config"]
    return {
        "id": report["run_id"],
        "episodes": config["episodes"],
        "seed": config["seed"],
        "windows": windows,
    }


def _index_equity(path: Path | None) -> dict[str, float]:
    if path is None or not path.exists():
        return {}
    curve = json.loads(path.read_text(encoding="utf-8"))
    return dict(zip(curve["dates"], curve["series"]["csi300"]["equity"], strict=True))


def render_rl_html(payload: Mapping[str, object], *, nav: str) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return render_page(
        "rl_template.html", title="强化学习", nav=nav, values={"__RL_DATA__": json_script(data)}
    )
