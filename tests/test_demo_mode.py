from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from fintech_quant.reports.demo_fixtures import (
    DEMO_AS_OF,
    DEMO_STOCKS,
    build_demo_workspace,
    demo_jev_payload,
    demo_premarket_bundle,
    demo_premarket_context,
    demo_research_payload,
)
from fintech_quant.reports.desk import build_desk_snapshot
from fintech_quant.reports.picker import load_picker_data, picks_payload, stock_payload
from scripts.build_demo_pages import build_demo_pages


ROOT = Path(__file__).resolve().parents[1]
REAL_COMPANY_BLOCKLIST = {
    "宁德时代",
    "紫金矿业",
    "比亚迪",
    "美的集团",
    "长江电力",
    "招商银行",
    "中国平安",
    "贵州茅台",
    "恒瑞医药",
    "五粮液",
}
BROKER_RATING_TERMS = ("买入", "增持", "强烈推荐", "推荐评级")


def test_demo_stocks_are_strictly_fictional_and_have_no_broker_ratings(tmp_path: Path) -> None:
    for spec in DEMO_STOCKS:
        symbol = str(spec["symbol"])
        name = str(spec["name"])
        assert re.fullmatch(r"999\d{3}\.SH", symbol), f"non-fictional demo symbol: {symbol}"
        assert name not in REAL_COMPANY_BLOCKLIST

    demo = build_demo_workspace(tmp_path)
    picker = load_picker_data(demo.state)
    for spec in DEMO_STOCKS:
        research = demo_research_payload(picker, str(spec["symbol"]))
        blob = json.dumps(research, ensure_ascii=False)
        for term in BROKER_RATING_TERMS:
            assert term not in blob, f"unexpected broker rating term {term!r} in demo research"
        for item in research["items"]:
            assert not item.get("rating")


def test_demo_workspace_passes_hash_verified_desk_and_picker_loaders(tmp_path: Path) -> None:
    demo = build_demo_workspace(tmp_path)

    snapshot = build_desk_snapshot(demo.cycle_root, pnl_curve=demo.pnl_curve, quotes_status="demo")
    assert snapshot["as_of"] == DEMO_AS_OF
    assert snapshot["quotes_status"] == "demo"
    assert len(snapshot["agents"]) >= 6
    assert snapshot["backtest_curve"] is not None
    curve = snapshot["backtest_curve"]["series"]
    # Endpoints must match the withdrawn-leak rerun (docs/research/2026-10-29-lag-fix-rerun.md).
    assert curve["risk_controlled"]["equity"][-1] == 83000.0
    assert curve["baseline"]["equity"][-1] == 65600.0
    assert snapshot["header"]["excess_return"] is None
    assert snapshot["header"]["paper_return"] <= snapshot["header"]["benchmark_return"]

    picker = load_picker_data(demo.state)
    assert picker.as_of == DEMO_AS_OF
    assert len(picker.members) == len(DEMO_STOCKS)

    scoring_v2 = json.loads(demo.scoring_v2.read_text(encoding="utf-8"))
    payload = stock_payload(picker, "999001", live=None, scoring_v2=scoring_v2, fresh=False)
    assert payload["symbol"] == "999001.SH"
    assert payload["verdict"]["level"] == "entry"
    assert payload["scoring_v2"]["score"] is not None
    # The picker template reads these six categories; a missing one breaks the stock view.
    assert set(payload["scoring_v2"]["categories"]) == {
        "value", "quality_growth", "low_risk", "liquidity", "reversal", "momentum"
    }

    pool = json.loads((demo.pool_root / "state.json").read_text(encoding="utf-8"))
    pool_v2 = json.loads((demo.pool_v2_root / "state.json").read_text(encoding="utf-8"))
    picks = picks_payload(picker, pool, pool_v2)
    assert len(picks["candidates"]) >= 2
    assert picks["candidates"][0]["symbol"] in {"999001.SH", "999002.SH"}

    research = demo_research_payload(picker, "999001")
    assert research["symbol"] == "999001.SH"
    assert len(research["items"]) >= 1
    assert research["jev_record"]["verdict"] == "support"
    assert demo_jev_payload(picker, "999009")["verdict"] == "veto"

    pm = demo_premarket_bundle(demo, picker)
    brief = pm["brief"]
    auction = pm["auction"]
    assert brief["signal_date"] == DEMO_AS_OF
    assert brief["counts_toward_paper_evidence"] is False
    assert brief["market_pulse"]["status"] == "ok"
    assert len(brief["market_pulse"]["indices"]) == 6
    assert brief["pitfall_calendar"]["status"] == "ok"
    assert len(brief["pitfall_calendar"]["alerts"]) >= 1
    assert brief["portfolio_summary"]["drawdown_reduce_limit"] == 0.08
    assert brief["portfolio_summary"]["drawdown_liquidate_limit"] == 0.09
    assert len(brief["targets"]) == 3
    assert len(brief["near_miss"]) >= 1
    assert len(brief["paper_exits"]) == 1
    assert auction["benchmark_gap_pct"] is not None
    pm_blob = json.dumps(pm, ensure_ascii=False)
    for company in REAL_COMPANY_BLOCKLIST:
        assert company not in pm_blob, f"real company {company!r} leaked into demo premarket"
    for term in BROKER_RATING_TERMS:
        assert term not in pm_blob, f"broker rating term {term!r} leaked into demo premarket"
    for clutter in ("虚构", "合成", "Fictional", "synthetic"):
        assert clutter not in pm_blob, f"clutter term {clutter!r} in demo premarket payload"


    pm_ctx = demo_premarket_context(demo, picker)
    assert pm_ctx["status"] == "ok"
    assert pm_ctx["signal_date"] == DEMO_AS_OF
    assert len(pm_ctx["market_pulse"]["indices"]) == 6
    assert pm_ctx["pitfall_calendar"]["status"] == "ok"
    assert "999001.SH" in pm_ctx["auction"]["by_symbol"]


def test_build_demo_pages_writes_self_contained_static_site(tmp_path: Path) -> None:
    written = build_demo_pages(tmp_path)
    names = {path.name for path in written}
    assert names == {"index.html", "my.html", "factors.html", "experiments.html", "rl.html", "validation.html", ".nojekyll"}

    desk_html = (tmp_path / "validation.html").read_text(encoding="utf-8")
    picks_html = (tmp_path / "index.html").read_text(encoding="utf-8")
    factors_html = (tmp_path / "factors.html").read_text(encoding="utf-8")
    experiments_html = (tmp_path / "experiments.html").read_text(encoding="utf-8")
    rl_html = (tmp_path / "rl.html").read_text(encoding="utf-8")
    my_html = (tmp_path / "my.html").read_text(encoding="utf-8")
    assert "虚构数据，仅供界面演示，不构成任何投资建议" in my_html
    assert "const LIVE = false;" in my_html
    assert "__DESK_" not in desk_html
    assert "__PICKER_" not in picks_html
    assert "虚构数据，仅供界面演示，不构成任何投资建议" in desk_html
    assert "Fictional data for UI demo only. Not investment advice." in desk_html
    assert "虚构数据，仅供界面演示，不构成任何投资建议" in picks_html
    assert "static-demo-bundle" in picks_html
    assert "/api/premarket-context" in picks_html
    assert "premarket-panel" in picks_html
    for page, current in (
        (picks_html, "index"),
        (my_html, "my"),
        (factors_html, "factors"),
        (experiments_html, "experiments"),
        (rl_html, "rl"),
        (desk_html, "validation"),
    ):
        assert not re.search(r"__[A-Z_]+__", page)
        assert f'href="./{current}.html" aria-current="page"' in page
        assert page.count('.html" aria-current="page"') == 1
        assert all(f"./{name}.html" in page for name in ("index", "my", "factors", "experiments", "rl", "validation"))
    # the factor study is real, so its page must not claim to be fictional
    assert "沪深 300 真实因子研究结果" in factors_html
    assert "本项目真实做过的实验" in experiments_html and "本项目真实做过的实验" in rl_html
    for real in (factors_html, experiments_html, rl_html):
        assert "虚构数据" not in real
        assert "/Users/" not in real
    assert "./premarket.html" not in desk_html
    assert "./premarket.html" not in picks_html


def test_serve_trading_desk_demo_mode_serves_all_endpoints_offline() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])

    process = subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "scripts" / "serve_trading_desk.py"),
            "--demo",
            "--port",
            str(port),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        snapshot = json.loads(_get(f"http://127.0.0.1:{port}/api/snapshot"))
        assert snapshot["as_of"] == DEMO_AS_OF
        assert snapshot["quotes_status"] == "demo"

        assert "模拟验证 · " in _get(f"http://127.0.0.1:{port}/validation")
        assert "<title>选股 · " in _get(f"http://127.0.0.1:{port}/")
        assert "csi300-torch-dqn-diagnostic" in _get(f"http://127.0.0.1:{port}/rl")
        assert "backtest-corrected" in _get(f"http://127.0.0.1:{port}/experiments")
        assert '"id":"vol_60d"' in _get(f"http://127.0.0.1:{port}/factors")
        assert len(json.loads(_get(f"http://127.0.0.1:{port}/api/my"))["stocks"]) == 5
        picks_html = _get(f"http://127.0.0.1:{port}/picks")
        assert "<title>选股 · " in picks_html
        assert "premarket-panel" in picks_html

        pm_ctx = json.loads(_get(f"http://127.0.0.1:{port}/api/premarket-context"))
        assert pm_ctx["status"] == "ok"
        assert pm_ctx["signal_date"] == DEMO_AS_OF
        assert len(pm_ctx["market_pulse"]["indices"]) == 6
        assert pm_ctx["pitfall_calendar"]["status"] == "ok"
        assert "999001.SH" in pm_ctx["auction"]["by_symbol"]
        assert pm_ctx["notices_pending"] is False

        pm_fast = json.loads(_get(f"http://127.0.0.1:{port}/api/premarket-context?phase=fast"))
        assert pm_fast["status"] == "ok"
        assert pm_fast["notices_pending"] is False
        assert len(pm_fast["market_pulse"]["indices"]) == 6

        pm_notices = json.loads(_get(f"http://127.0.0.1:{port}/api/premarket-context?phase=notices"))
        assert pm_notices["notices_pending"] is False
        assert pm_notices["pitfall_calendar"]["status"] == "ok"

        stock = json.loads(_get(f"http://127.0.0.1:{port}/api/stock?q=999001"))
        assert stock["verdict"]["level"] == "entry"

        research = json.loads(_get(f"http://127.0.0.1:{port}/api/research?q=999001"))
        assert research["jev_record"]["verdict"] == "support"

        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/jev?q=999001", method="POST")
        with _NO_PROXY_OPENER.open(req, timeout=3) as resp:
            jev = json.loads(resp.read().decode("utf-8"))
        assert jev["verdict"] == "support"
    finally:
        process.terminate()
        process.wait(timeout=5)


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
