from __future__ import annotations

import http.client
import json
import stat
import threading
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from fintech_quant.clock import SHANGHAI
from fintech_quant.reports.my_stocks import MyStocks, alert_text, fund_symbol, market_open

A, B = "600001.SH", "000002.SZ"


def _fields(price: float, previous: float, stamp: str = "20261225103000") -> list[str]:
    fields = [""] * 31
    fields[1], fields[3], fields[4], fields[30] = "名称", str(price), str(previous), stamp
    return fields


def _store(tmp_path: Path, quotes: dict[str, list[str]]) -> MyStocks:
    store = MyStocks(tmp_path / "personal" / "my.json", fetch=lambda codes: quotes)
    return store


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=SHANGHAI)


def test_holdings_are_valued_and_weighted(tmp_path: Path) -> None:
    store = _store(tmp_path, {"sh600001": _fields(11, 10), "sz000002": _fields(9, 10)})
    store.save(A, "甲", {"shares": "300", "cost": "8"})
    store.save(B, "乙", {"shares": 100, "cost": 10})
    store.save("600003.SH", "丙", {})
    payload = store.payload({A: "trigger"})

    first, second, watched = payload["stocks"]
    assert first["value"] == 3300 and first["profit"] == 900 and first["day_profit"] == 300
    assert first["profit_pct"] == pytest.approx(0.375)
    assert first["weight"] == pytest.approx(3300 / 4200) and first["state"] == "trigger"
    assert second["profit"] == -100
    assert watched["price"] is None and watched["value"] is None
    summary = payload["summary"]
    assert summary["value"] == 4200 and summary["profit"] == 800 and summary["day_profit"] == 200
    assert summary["day_pct"] == pytest.approx(200 / 4000)


def test_file_is_private_and_a_broken_file_is_never_overwritten(tmp_path: Path) -> None:
    store = _store(tmp_path, {})
    store.save(A, "甲", {})
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    store.path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError):
        store.save(B, "乙", {})
    assert store.path.read_text(encoding="utf-8") == "{broken"


@pytest.mark.parametrize(
    "changes",
    [
        {"shares": "100"},
        {"shares": "1.5", "cost": "3"},
        {"shares": "-1", "cost": "3"},
        {"above": "0"},
        {"above": "nan"},
        {"above": "abc"},
        {"above": "9", "below": "10"},
    ],
)
def test_wrong_input_changes_nothing(tmp_path: Path, changes: dict[str, object]) -> None:
    store = _store(tmp_path, {})
    store.save(A, "甲", {"note": "x"})
    before = store.path.read_bytes()
    with pytest.raises(ValueError):
        store.save(A, "甲", changes)
    assert store.path.read_bytes() == before


def test_saving_one_field_keeps_the_others_and_clearing_shares_ends_the_holding(tmp_path: Path) -> None:
    store = _store(tmp_path, {})
    store.save(A, "甲", {"shares": 100, "cost": -0.5, "above": 12})
    store.save(A, "甲", {})
    assert store.items()[0]["shares"] == 100 and store.items()[0]["cost"] == -0.5
    store.save(A, "甲", {"shares": "", "cost": "5"})
    item = store.items()[0]
    assert item["shares"] is None and item["cost"] is None and item["above"] == 12


def test_alert_fires_once_and_can_be_armed_again(tmp_path: Path) -> None:
    store = _store(tmp_path, {"sh600001": _fields(12, 10)})
    store.save(A, "甲", {"above": 12, "below": 9})
    now = _at("2026-12-25T10:30")
    hits = store.check_alerts(now)
    assert [hit["side"] for hit in hits] == ["above"]
    assert alert_text(hits[0]) == "甲 涨到 12（提醒价 12）"
    assert store.check_alerts(now) == []
    store.save(A, "甲", {"note": "不影响提醒"})
    assert store.check_alerts(now) == []
    store.save(A, "甲", {"rearm": True})
    assert len(store.check_alerts(now)) == 1


def test_old_quote_never_fires_an_alert(tmp_path: Path) -> None:
    store = _store(tmp_path, {"sh600001": _fields(12, 10, "20261224150000")})
    store.save(A, "甲", {"above": 11})
    assert store.check_alerts(_at("2026-12-25T10:30")) == []


def test_market_hours_and_fund_codes() -> None:
    assert market_open(_at("2026-12-25T10:30")) and market_open(_at("2026-12-25T14:59"))
    assert not market_open(_at("2026-12-25T12:30")) and not market_open(_at("2026-12-26T10:30"))
    assert fund_symbol("510300") == "510300.SH" and fund_symbol("159915.sz") == "159915.SZ"
    assert fund_symbol("600519") is None and fund_symbol("510") is None


def test_only_local_pages_can_read_or_change_personal_data(tmp_path: Path) -> None:
    from scripts.serve_trading_desk import DeskState, _apply_demo_paths, build_parser, make_handler

    args = build_parser().parse_args(["--demo"])
    _apply_demo_paths(args, tmp_path)
    state = DeskState(args)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(method: str, path: str, body: object = None, **headers: str) -> tuple[int, str]:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        response = connection.getresponse()
        return response.status, response.read().decode()

    typed = {"Content-Type": "application/json"}
    symbol = state.my_stocks.items()[0]["symbol"]
    try:
        assert call("GET", "/api/my")[0] == 200
        assert call("GET", "/api/my", Host="evil.example")[0] == 403
        change = {"query": symbol, "note": "x"}
        assert call("POST", "/api/my/save", change, **typed, Origin="https://evil.example")[0] == 403
        assert call("POST", "/api/my/save", change, **{"Content-Type": "text/plain"})[0] == 400
        assert call("POST", "/api/my/save", [1], **typed)[0] == 400
        assert not state.my_stocks.items()[0].get("note")

        status, text = call("POST", "/api/my/save", change, **typed, Origin="http://localhost:1")
        assert status == 200 and json.loads(text) == {"ok": True, "symbol": symbol}
        assert state.my_stocks.items()[0]["note"] == "x"
        assert "没有找到" in call("POST", "/api/my/save", {"query": "没有这只"}, **typed)[1]
        assert "数字" in call("POST", "/api/my/save", {"query": symbol, "above": "x"}, **typed)[1]
        call("POST", "/api/my/remove", {"query": symbol}, **typed)
        assert symbol not in [item["symbol"] for item in state.my_stocks.items()]
    finally:
        server.shutdown()
        server.server_close()
