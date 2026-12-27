from __future__ import annotations

import json
from pathlib import Path

import pytest

from fintech_quant.epoch_closure import epoch_closed
from fintech_quant.execution.paper_evidence import file_reference
from scripts.build_premarket_brief import market_only_brief
from scripts.close_csi300_paper_epoch import close_epoch
from scripts.serve_trading_desk import _default_state


def _write(path: Path, payload: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _epoch(root: Path, status: str) -> tuple[Path, Path, Path, Path]:
    paper = root / "data/paper/csi300_baseline"
    account = _write(
        paper / "account.json",
        {
            "last_processed_date": "2026-12-25",
            "nav_history": [{"equity": 92211.7}],
            "positions": {"000001.SZ": {}},
            "pending_targets": {},
        },
    )
    audit = _write(root / "audit.json", {"status": status, "failures": ["x"], "metrics": {}})
    state = _write(
        paper / "pipeline_state.json",
        {
            "schema_version": 1,
            "last_successful_as_of": "2026-12-25",
            **{k: {} for k in ("membership", "current_universe", "benchmark", "manifests")},
            **{k: {} for k in ("decision_report", "data_health")},
            "validation_anchor": file_reference(_write(root / "anchor.json", {})),
            "cycle_manifest": file_reference(_write(root / "cycle.json", {})),
            "validation_report": file_reference(audit),
            "account": file_reference(account),
        },
    )
    research = root / "outputs/research/csi300_daily/pipeline_state.json"
    return state, account, research, _write(root / "review.md", "review")


def test_closing_records_the_epoch_once_and_leaves_the_account_alone(tmp_path: Path) -> None:
    state, account, research, review = _epoch(tmp_path, "FAILED")
    before = (state.read_bytes(), account.read_bytes())
    assert not epoch_closed(state)
    assert _default_state(tmp_path) == state

    closure = close_epoch(state, account, research, review)

    assert epoch_closed(state)
    assert _default_state(tmp_path) == research
    assert (closure["audit_status"], closure["open_positions"]) == ("FAILED", 1)
    assert "validation_anchor" not in json.loads(research.read_text(encoding="utf-8"))
    assert (state.read_bytes(), account.read_bytes()) == before
    with pytest.raises(FileExistsError):
        close_epoch(state, account, research, review)


def test_an_unfinished_epoch_cannot_be_closed(tmp_path: Path) -> None:
    state, account, research, review = _epoch(tmp_path, "COLLECTING")
    with pytest.raises(ValueError, match="not ready"):
        close_epoch(state, account, research, review)
    assert not research.exists() and not epoch_closed(state)


def test_market_only_brief_has_market_data_and_no_orders(tmp_path: Path, monkeypatch) -> None:
    universe = _write(tmp_path / "day/current_universe.csv", {})
    state = _write(
        tmp_path / "state.json",
        {"last_successful_as_of": "2026-12-25", "current_universe": {"path": str(universe)}},
    )
    monkeypatch.setattr(
        "scripts.build_premarket_brief.market_data",
        lambda *args: {"market_pulse": {"status": "ok"}, "pitfall_calendar": {"status": "ok"}},
    )

    assert market_only_brief(state, tmp_path / "premarket", 100_000.0) == 0

    brief = json.loads((tmp_path / "premarket/2026-12-25/brief.json").read_text(encoding="utf-8"))
    assert brief["market_pulse"] == {"status": "ok"}
    assert brief["targets"] == brief["near_miss"] == brief["paper_exits"] == []
