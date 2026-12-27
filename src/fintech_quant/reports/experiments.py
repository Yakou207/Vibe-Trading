"""Experiment register: every strategy test, what it asked and how it ended.

``experiments.json`` is written by hand and tracked in git, so the commit that adds an entry with
``status: planned`` proves the question and the pass rule existed before the result. Backtests found
under the runs directory that no entry mentions are listed as unregistered.

``experiment_curves.json`` holds the thinned equity curves of registered runs, because the runs
themselves stay out of git.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from fintech_quant.reports.page import json_script, render_page

REGISTER_PATH = Path(__file__).with_name("experiments.json")
CURVES_PATH = Path(__file__).with_name("experiment_curves.json")
STATUSES = {
    "planned": "已登记",
    "passed": "通过",
    "failed": "未通过",
    "inconclusive": "仅供参考",
    "withdrawn": "已撤回",
}
KINDS = {"factor": "因子", "backtest": "回测", "paper": "模拟盘", "rl": "强化学习"}
CURVE_POINTS = 260


def load_register(path: Path = REGISTER_PATH) -> list[dict[str, object]]:
    entries = json.loads(path.read_text(encoding="utf-8"))
    seen: set[str] = set()
    for entry in entries:
        name = entry.get("id")
        if not name or name in seen:
            raise ValueError(f"experiment id missing or repeated: {name!r}")
        seen.add(name)
        if entry["status"] not in STATUSES or entry["kind"] not in KINDS:
            raise ValueError(f"{name}: unknown status or kind")
        needed = ("pass_rule",) if entry["status"] == "planned" else ("result", "lesson")
        for key in ("date", "title", "question", *needed):
            if not entry.get(key):
                raise ValueError(f"{name}: {key} is required")
    return entries


def experiments_payload(
    runs_root: Path | None, register: Sequence[Mapping[str, object]] | None = None
) -> dict[str, object]:
    entries = [dict(entry) for entry in (load_register() if register is None else register)]
    known = {str(entry["run"]): entry for entry in entries if entry.get("run")}
    for run, curve in json.loads(CURVES_PATH.read_text(encoding="utf-8")).items():
        if run in known:
            known[run]["curve"] = curve
    for path in sorted(runs_root.glob("*/benchmark_comparison.json")) if runs_root else []:
        entry = known.get(path.parent.name)
        if entry is None:
            entry = _unregistered(path)
            entries.append(entry)
        entry.setdefault("curve", _curve(path.with_name("pnl_curve.json")))
    entries.sort(key=lambda entry: str(entry["date"]), reverse=True)
    return {"statuses": STATUSES, "kinds": KINDS, "experiments": entries}


def _unregistered(path: Path) -> dict[str, object]:
    result = json.loads(path.read_text(encoding="utf-8"))
    manifest = path.with_name("manifest.json")
    created = json.loads(manifest.read_text(encoding="utf-8"))["created_at"] if manifest.exists() else ""
    strategy, index = result["candidate"], next(iter(result["benchmarks"].values()))
    return {
        "id": path.parent.name,
        "date": str(created)[:10],
        "kind": "backtest",
        "title": path.parent.name,
        "status": "inconclusive",
        "preregistered": False,
        "unregistered": True,
        "metrics": [
            ["策略总收益", _percent(strategy["total_return"])],
            [str(index["name"]).replace("CSI 300", "沪深 300"), _percent(index["total_return"])],
            ["最大回撤", f"{strategy['max_drawdown']:.1%}"],
        ],
    }


def _curve(path: Path) -> dict[str, object] | None:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    count = len(data["dates"])
    step = max(1, -(-count // CURVE_POINTS))
    keep = sorted({*range(0, count, step), count - 1})
    return {
        "dates": [data["dates"][i] for i in keep],
        "series": {
            key: [round(data["series"][key]["equity"][i]) for i in keep]
            for key in ("risk_controlled", "baseline", "csi300")
        },
    }


def _percent(value: float) -> str:
    return f"{'+' if value > 0 else '−' if value < 0 else ''}{abs(value):.1%}"


def render_experiments_html(payload: Mapping[str, object], *, nav: str) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return render_page(
        "experiments_template.html",
        title="实验",
        nav=nav,
        values={"__EXPERIMENT_DATA__": json_script(data)},
    )
