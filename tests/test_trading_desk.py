from __future__ import annotations

import hashlib
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from fintech_quant.reports.desk import (
    build_desk_snapshot,
    latest_complete_cycle,
    render_desk_html,
    watched_symbols,
)


ROOT = Path(__file__).resolve().parents[1]
SESSIONS = ("2026-07-13", "2026-07-14", "2026-07-15", "2026-07-16")


def test_snapshot_reads_latest_complete_cycle_without_mutating_it(tmp_path: Path) -> None:
    cycles = _write_cycles(tmp_path)
    before = _tree_hashes(cycles)

    snapshot = build_desk_snapshot(cycles)

    assert _tree_hashes(cycles) == before
    assert snapshot["as_of"] == "2026-07-16"
    assert snapshot["mode"] == "post_close"
    assert snapshot["header"]["valid_sessions"] == 2
    assert snapshot["header"]["live_trading_authorized"] is False
    assert latest_complete_cycle(cycles).name == "2026-07-16"


def test_funnel_counts_follow_policy_gates_and_risk_veto(tmp_path: Path) -> None:
    snapshot = build_desk_snapshot(_write_cycles(tmp_path))

    counts = {row["stage"]: row["count"] for row in snapshot["funnel"]}
    assert counts == {
        "members": 3,
        "data_gate": 3,
        "score_gate": 2,
        "confidence_gate": 2,
        "risk_veto": 1,
        "targets": 1,
    }
    vetoed = {row["symbol"]: row["vetoed"] for row in snapshot["candidates"]}
    assert vetoed == {"600001.SH": False, "600002.SH": True, "600003.SH": False}
    vet = next(agent for agent in snapshot["agents"] if agent["id"] == "VET")
    assert vet["status"] == "alert"


def test_failed_data_health_blocks_crawler_and_empties_funnel(tmp_path: Path) -> None:
    cycles = _write_cycles(tmp_path, health_passed=False)

    snapshot = build_desk_snapshot(cycles)

    crawler = next(agent for agent in snapshot["agents"] if agent["id"] == "CRAWLER")
    assert crawler["status"] == "blocked"
    assert {row["stage"]: row["count"] for row in snapshot["funnel"]}["data_gate"] == 0


def test_timeline_marks_complete_partial_and_missing_sessions(tmp_path: Path) -> None:
    snapshot = build_desk_snapshot(_write_cycles(tmp_path))

    assert snapshot["timeline"] == [
        {"date": "2026-07-14", "status": "missing"},
        {"date": "2026-07-15", "status": "partial"},
        {"date": "2026-07-16", "status": "complete"},
    ]


def test_paper_curve_starts_at_audit_anchor(tmp_path: Path) -> None:
    snapshot = build_desk_snapshot(_write_cycles(tmp_path))

    curve = snapshot["paper_curve"]
    assert curve["dates"] == ["2026-07-13", "2026-07-16"]
    assert curve["csi300"] == [100000.0, 102000.0]


def test_live_quotes_mark_positions_and_targets(tmp_path: Path) -> None:
    cycles = _write_cycles(tmp_path)
    quotes = [
        {"symbol": "600001.SH", "price": "11.0", "change_pct": "1.5"},
        {"symbol": "600009.SH", "price": "21.0", "change_pct": "-2.0"},
    ]

    snapshot = build_desk_snapshot(cycles, quotes=quotes)

    assert snapshot["mode"] == "intraday"
    position = snapshot["positions"][0]
    assert position["mark_source"] == "live_quote"
    assert position["market_value"] == 2100.0
    assert position["unrealized_pnl"] == 100.0
    assert snapshot["header"]["live_equity"] == 98100.0
    assert snapshot["targets"][0]["quote"] == {"price": 11.0, "change_pct": 1.5}
    assert "600009.SH" in watched_symbols(snapshot)


def test_closed_epoch_is_shown_only_for_the_cycle_it_closed(tmp_path: Path) -> None:
    cycles = _write_cycles(tmp_path)
    manifest = cycles / "2026-07-16" / "cycle_manifest.json"
    record = {
        "closed_at": "2026-07-17T01:58:14+08:00",
        "audit_status": "FAILED",
        "cycle_manifest": {"sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()},
        "final_as_of": "2026-07-16",
        "final_equity": 98000.0,
        "open_positions": 1,
        "metrics": {"excess_return": -0.04},
    }
    closure = tmp_path / "epoch_closure.json"
    _write_json(closure, record)

    shown = build_desk_snapshot(cycles, epoch_closure=closure)["closure"]
    assert shown["closed_on"] == "2026-07-17"
    assert shown["passed"] is False
    assert shown["metrics"] == {"excess_return": -0.04}

    _write_json(closure, {**record, "cycle_manifest": {"sha256": "a later epoch"}})
    assert build_desk_snapshot(cycles, epoch_closure=closure)["closure"] is None
    assert build_desk_snapshot(cycles)["closure"] is None


def test_gate_that_read_a_withdrawn_backtest_is_marked(tmp_path: Path) -> None:
    cycles = _write_cycles(tmp_path)
    cycle = cycles / "2026-07-16"
    for name, change in (
        ("cycle_manifest.json", {"inputs": {"comparison": {"path": "x/hfq-formal-20260713/c.json"}}}),
        ("validation_report.json", {"gates": {
            "walk_forward_excess": {"observed": [0.2], "passed": True, "required": "> 0"},
            "minimum_sessions": {"observed": 50, "passed": True, "required": 40},
        }}),
    ):
        path = cycle / name
        _write_json(path, {**json.loads(path.read_text(encoding="utf-8")), **change})

    gates = {gate["name"]: gate["withdrawn"] for gate in build_desk_snapshot(cycles)["gates"]}

    assert gates == {"walk_forward_excess": "hfq-formal-20260713", "minimum_sessions": None}


def test_rendered_html_escapes_embedded_snapshot(tmp_path: Path) -> None:
    cycles = _write_cycles(tmp_path, name="</script><b>x")
    html_text = render_desk_html(build_desk_snapshot(cycles), live=False)

    assert "</script><b>x" not in html_text
    assert "const LIVE = false;" in html_text
    assert "__DESK_" not in html_text


def test_latest_complete_cycle_requires_complete_directory(tmp_path: Path) -> None:
    cycles = tmp_path / "cycles"
    (cycles / "2026-07-15").mkdir(parents=True)

    with pytest.raises(FileNotFoundError):
        latest_complete_cycle(cycles)


def test_export_script_writes_static_dashboard(tmp_path: Path) -> None:
    cycles = _write_cycles(tmp_path)
    output = tmp_path / "desk.html"

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "serve_trading_desk.py"),
            "--cycle-root",
            str(cycles),
            "--export",
            str(output),
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    assert f"output={output}" in result.stdout
    assert "2026-07-16" in output.read_text(encoding="utf-8")


def test_server_streams_snapshot_events(tmp_path: Path) -> None:
    cycles = _write_cycles(tmp_path)
    port = _free_port()
    process = subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "scripts" / "serve_trading_desk.py"),
            "--cycle-root",
            str(cycles),
            "--port",
            str(port),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        snapshot = json.loads(_get(f"http://127.0.0.1:{port}/api/snapshot"))
        assert snapshot["as_of"] == "2026-07-16"
        with _NO_PROXY_OPENER.open(
            f"http://127.0.0.1:{port}/api/stream", timeout=5
        ) as stream:
            assert stream.readline() == b"event: snapshot\n"
            payload = json.loads(stream.readline().decode("utf-8").removeprefix("data: "))
        assert payload["as_of"] == "2026-07-16"
    finally:
        process.terminate()
        process.wait(timeout=5)


# the server is local: a system proxy must not see these requests
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _get(url: str) -> str:
    deadline = time.monotonic() + 10
    while True:
        try:
            with _NO_PROXY_OPENER.open(url, timeout=2) as response:
                return response.read().decode("utf-8")
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.1)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _tree_hashes(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _write_cycles(tmp_path: Path, *, health_passed: bool = True, name: str = "甲") -> Path:
    cycles = tmp_path / "cycles"
    (cycles / "2026-07-15").mkdir(parents=True)
    (cycles / "2026-07-15" / "csi300_market_state.csv").write_text(
        "trade_date,index_close\n", encoding="utf-8"
    )
    _write_complete_cycle(cycles / "2026-07-13", as_of="2026-07-13", health_passed=True, name=name)
    _write_complete_cycle(
        cycles / "2026-07-16", as_of="2026-07-16", health_passed=health_passed, name=name
    )
    return cycles


def _write_complete_cycle(path: Path, *, as_of: str, health_passed: bool, name: str) -> None:
    path.mkdir(parents=True)
    policy = {
        "buy_threshold": 70.0,
        "minimum_score_confidence": 0.8,
        "maximum_position_weight": 0.08,
        "drawdown_reduce": 0.08,
        "drawdown_liquidate": 0.09,
        "drawdown_validation_limit": 0.1,
        "dqn_exposure_enabled": False,
        "live_trading_enabled": False,
        "strategy": "scored_multi_factor_baseline",
    }
    _write_json(
        path / "cycle_manifest.json",
        {
            "as_of": as_of,
            "git_sha": "abc1234def",
            "policy": policy,
            "evidence_parent": {"sha256": "parent"},
        },
    )
    scores = [
        _score("600001.SH", 78.5, 0.8125),
        _score("600002.SH", 72.0, 0.8125),
        _score("600003.SH", 50.0, 0.5),
    ]
    _write_json(
        path / "decision_report.json",
        {
            "as_of": as_of,
            "active_member_count": 3,
            "data_health_passed": health_passed,
            "data_health": {
                "passed": health_passed,
                "metrics": {"price_coverage": 0.99, "fundamental_coverage": 1.0},
            },
            "scores": scores,
            "risk_limits": {"max_position_weight": 0.08},
            "risk_summary": {"total_warnings": 1, "by_rule": {"main_outflow": 1}},
            "risk_warnings": [{"symbol": "600002.SH", "rule": "main_outflow", "action": "reduce"}],
        },
    )
    _write_json(
        path / "paper_report.json",
        {
            "account": {
                "cash": 96000.0,
                "positions": {
                    "600009.SH": {"shares": 100, "cost_basis": 20.0, "last_buy_date": "2026-07-14"}
                },
                "drawdown_control_state": {
                    "actual_peak": 100000.0,
                    "regime": "normal",
                    "transitions": [],
                },
                "pending_signal_date": as_of,
                "nav_history": [
                    {"trade_date": "2026-06-30", "equity": 100000.0},
                    {"trade_date": "2026-07-13", "equity": 100000.0},
                    {"trade_date": "2026-07-16", "equity": 98000.0},
                ],
                "shadow_nav_history": [{"trade_date": "2026-07-16", "equity": 98000.0}],
            },
            "nav": {"equity": 98000.0, "exposure_multiplier": 1.0},
            "trades": [],
            "blocked_orders": [],
        },
    )
    _write_json(
        path / "validation_report.json",
        {
            "status": "FAILED",
            "live_trading_authorized": False,
            "failures": ["missing expected CSI 300 sessions"],
            "gates": {"minimum_sessions": {"observed": 2, "passed": False, "required": 40}},
            "metrics": {"valid_sessions": 2, "paper_return": -0.02, "benchmark_return": 0.02},
            "window": {"anchor_date": "2026-07-13", "calendar_days": 3},
        },
    )
    closes = {
        "2026-06-30": 900.0,
        "2026-07-13": 1000.0,
        "2026-07-14": 1010.0,
        "2026-07-15": 1015.0,
        "2026-07-16": 1020.0,
    }
    (path / "csi300_market_state.csv").write_text(
        "trade_date,index_symbol,index_close\n"
        + "".join(f"{day},sh000300,{close}\n" for day, close in closes.items() if day <= as_of),
        encoding="utf-8",
    )
    (path / "current_universe.csv").write_text(
        f"symbol,name\n600001.SH,{name}\n600002.SH,乙\n600003.SH,丙\n600009.SH,丁\n",
        encoding="utf-8",
    )
    (path / "targets.csv").write_text(
        "symbol,raw_target_weight,target_weight,portfolio_exposure_multiplier,score,score_confidence,rl_action,reason\n"
        "600001.SH,0.08,0.08,1.0,78.5,0.8125,buy,score=78.50\n",
        encoding="utf-8",
    )


def _score(symbol: str, total: float, confidence: float) -> dict[str, object]:
    return {
        "symbol": symbol,
        "total": total,
        "confidence": confidence,
        "components": {
            "fundamental": {"score": 35.0, "max_score": 35.0, "reasons": ["ROE is above 12%."]}
        },
    }


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_desk_defaults_resolve_from_project_root_not_cwd(tmp_path, monkeypatch) -> None:
    from scripts.serve_trading_desk import ROOT as SCRIPT_ROOT, build_parser

    monkeypatch.chdir(tmp_path)
    args = build_parser().parse_args([])

    for name in (
        "cycle_root", "pnl_curve", "state", "pool_root", "pool_v2_root",
        "scoring_v2", "intel_cache", "jev_records", "premarket_root",
    ):
        path = getattr(args, name)
        assert path.is_absolute() and path.is_relative_to(SCRIPT_ROOT), name
    assert args.scoring_v2 == SCRIPT_ROOT / "outputs/research/scoring_v2/latest_scores.json"


class _FakeLive:
    """Stands in for the on-demand morning fetches: no network in tests."""

    def __init__(self) -> None:
        self.inputs: dict[str, object] = {}

    def snapshot(self, inputs, refresh=False, wait=False):
        self.inputs = dict(inputs)
        alert = {"symbol": "600001.SH", "kind": "overnight_negative", "severity": "high",
                 "date": inputs["signal_date"], "title": "减持预披露"}
        return {
            "segment": "open",
            "refreshing": False,
            "overseas": {"fetched_at": "2026-07-17T08:00:00+08:00", "items": [{"symbol": "NDX", "value": 1.0}]},
            "notices": {"fetched_at": "2026-07-17T08:00:00+08:00", "status": "ok", "alerts": [alert], "checked": 1},
            "auction": {
                "signal_date": inputs["signal_date"], "mode": "auction", "benchmark_gap_pct": 0.002,
                "checks": [{"symbol": "600001.SH", "auction_price": 10.1, "gap_pct": 0.01, "flags": []}],
            },
        }


def test_premarket_context_shows_only_the_latest_cycles_brief_plus_live_data(tmp_path: Path) -> None:
    from scripts.serve_trading_desk import DeskState, build_parser

    cycles = _write_cycles(tmp_path)
    pm_root = tmp_path / "premarket"
    args = build_parser().parse_args(  # no pipeline state: the panel works from the brief alone
        ["--cycle-root", str(cycles), "--premarket-root", str(pm_root), "--state", str(tmp_path / "none.json")]
    )
    state = DeskState(args)
    state.premarket_live = live = _FakeLive()
    as_of = state.snapshot["as_of"]
    for day in ("2026-07-01", as_of):
        (pm_root / day).mkdir(parents=True)

    _write_json(pm_root / "2026-07-01" / "brief.json", {
        "signal_date": "2026-07-01", "market_pulse": {"status": "ok", "regime": "risk_on"},
    })
    stale = state.premarket_context()
    assert stale["signal_date"] is None  # an older brief is never shown as today's
    assert stale["market_pulse"]["status"] == "partial"  # live overseas only
    assert stale["market_pulse"]["overseas"][0]["symbol"] == "NDX"

    _write_json(pm_root / as_of / "brief.json", {
        "signal_date": as_of,
        "targets": [{"symbol": "600001.SH", "name": "甲"}],
        "near_miss": [],
        "market_pulse": {"status": "ok", "regime": "neutral", "indices": []},
        "pitfall_calendar": {"status": "ok", "alerts": [
            {"symbol": "600001.SH", "kind": "ex_dividend", "severity": "medium", "date": "2026-07-17"},
            {"symbol": "000009.SZ", "kind": "unlock", "severity": "high", "date": "2026-07-17"},
        ]},
    })
    loaded = state.premarket_context()
    assert loaded["status"] == "ok" and loaded["signal_date"] == as_of
    assert loaded["market_pulse"]["regime"] == "neutral"
    assert [a["kind"] for a in loaded["pitfall_calendar"]["alerts"]] == ["ex_dividend", "overnight_negative"]
    assert loaded["auction"]["by_symbol"]["600001.SH"]["auction_price"] == 10.1
    assert loaded["auction"]["mode"] == "auction"
    assert loaded["live"]["notices_checked"] == 1
    assert live.inputs["notice_symbols"] == ["600001.SH"]


def test_premarket_context_fast_and_notices_phases_decouple_and_keep_brief_readonly(tmp_path: Path) -> None:
    from datetime import datetime
    from fintech_quant.information.premarket_live import SHANGHAI, PremarketLive
    from scripts.serve_trading_desk import DeskState, build_parser

    cycles = _write_cycles(tmp_path)
    pm_root = tmp_path / "premarket"
    args = build_parser().parse_args(
        ["--cycle-root", str(cycles), "--premarket-root", str(pm_root), "--state", str(tmp_path / "none.json")]
    )
    state = DeskState(args)
    as_of = str(state.snapshot["as_of"])  # 2026-07-16 (Thursday)
    brief_path = pm_root / as_of / "brief.json"
    brief_path.parent.mkdir(parents=True)
    _write_json(brief_path, {
        "signal_date": as_of,
        "capital": 100_000.0,
        "policy": {"commission_rate": 0.0003, "minimum_commission": 5.0},
        "targets": [{"symbol": "600001.SH", "name": "甲", "category": "target", "target_weight": 0.08}],
        "near_miss": [],
        "market_pulse": {
            "status": "ok",
            "regime": "neutral",
            "indices": [
                {
                    "symbol": "000300.SH", "name": "沪深300", "close": 4000.0, "change_pct": 0.001,
                    "sparkline": [3990.0, 4000.0],
                    "above_ma20": False, "above_ma50": False, "above_ma250": True,
                    "ma20": 4020.0, "ma50": 4010.0, "ma250": 3800.0,
                }
            ],
            "breadth": {
                "advancers": 2100, "decliners": 2800, "unchanged": 100,
                "limit_up_count": 30, "limit_down_count": 10,
                "turnover_cny_bn": 950.0, "csi300_above_ma20_pct": 0.42,
            },
        },
        "pitfall_calendar": {
            "status": "ok",
            "alerts": [
                {"symbol": "600001.SH", "kind": "ex_dividend", "severity": "medium", "date": "2026-07-17"},
            ],
        },
    })
    brief_before = brief_path.read_bytes()

    notice_calls: list[str] = []

    def fake_tencent(codes):
        fields = ["0"] * 50
        fields[3], fields[4], fields[5] = "4080.0", "4000.0", "4020.0"
        fields[30], fields[37] = "20260717103005", "50000000"
        out = {c: list(fields) for c in codes}
        out["sz399106"] = list(fields)
        out["sz399106"][37] = "60000000"
        return out

    def fake_activity():
        return [
            {"item": "上涨", "value": 3800.0}, {"item": "下跌", "value": 1100.0},
            {"item": "平盘", "value": 100.0}, {"item": "涨停", "value": 90.0},
            {"item": "跌停", "value": 2.0}, {"item": "统计日期", "value": "2026-07-17 10:30:00"},
        ]

    def fake_notices(code, begin, end):
        notice_calls.append(code)
        return [{"公告日期": as_of, "公告标题": "关于控股股东减持股份的预披露公告"}]

    state.premarket_live = PremarketLive(
        pm_root,
        {
            "sina": lambda codes: {"gb_$ixic": ["纳斯达克", "22000.0", "0.8", "2026-07-17 05:00:00"]},
            "tencent": fake_tencent,
            "activity": fake_activity,
            "notices": fake_notices,
        },
        clock=lambda: datetime(2026, 7, 17, 10, 30, tzinfo=SHANGHAI),
    )

    # Phase 1: fast skips notice scan and overlays live A-share market pulse
    fast = state.premarket_context(phase="fast")
    assert notice_calls == []
    assert fast["notices_pending"] is True
    assert fast["market_pulse"]["live_status"] == "intraday_live"
    assert fast["market_pulse"]["live_as_of"] == "10:30"
    assert fast["market_pulse"]["live_date"] == "2026-07-17"
    assert fast["market_pulse"]["regime"] == "risk_on"  # flipped from neutral on live breakout + breadth
    assert fast["market_pulse"]["breadth"]["turnover_cny_bn"] == 1100.0
    assert fast["market_pulse"]["breadth"]["csi300_above_ma20_pct"] == 0.42
    assert [a["kind"] for a in fast["pitfall_calendar"]["alerts"]] == ["ex_dividend"]
    assert fast["market_pulse"]["overseas"][0]["symbol"] == "NDX"

    # Phase 2: notices runs slow scan and returns merged pitfall_calendar
    slow = state.premarket_context(phase="notices")
    assert notice_calls == ["600001"]
    assert slow["notices_pending"] is False
    assert slow["notices_updated_at"] is not None
    assert [a["kind"] for a in slow["pitfall_calendar"]["alerts"]] == ["ex_dividend", "overnight_negative"]

    # Subsequent fast call sees cached notices and reports notices_pending=False
    fast2 = state.premarket_context(phase="fast")
    assert fast2["notices_pending"] is False
    assert [a["kind"] for a in fast2["pitfall_calendar"]["alerts"]] == ["ex_dividend", "overnight_negative"]

    # Default (no phase) remains 100% backwards-compatible full payload
    full = state.premarket_context(wait=True)
    assert full["status"] == "ok"
    assert full["market_pulse"]["live_status"] == "intraday_live"
    assert [a["kind"] for a in full["pitfall_calendar"]["alerts"]] == ["ex_dividend", "overnight_negative"]

    # Strict read-only invariant: brief.json on disk is untouched
    assert brief_path.read_bytes() == brief_before


def test_premarket_headlines_are_cached_between_page_loads(tmp_path: Path) -> None:
    from scripts.serve_trading_desk import DeskState, build_parser

    args = build_parser().parse_args(
        ["--cycle-root", str(_write_cycles(tmp_path)), "--state", str(tmp_path / "none.json")]
    )
    state = DeskState(args)
    calls = []

    def em():
        calls.append("em")
        return []

    state.headline_fetchers = {"em": em}
    first = state.premarket_headlines()
    assert first["status"] == "ok" and first["headlines"] == []
    assert state.premarket_headlines() is first and calls == ["em"]
    state.premarket_headlines(refresh=True)
    assert calls == ["em", "em"]
