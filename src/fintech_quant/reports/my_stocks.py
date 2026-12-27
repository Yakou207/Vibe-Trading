"""The user's own watchlist, holdings and price alerts.

Records only: nothing here places an order or feeds a strategy. Everything lives in one local,
git-ignored JSON file. A stock is watched as soon as it is listed; with shares it is a holding;
with a price above or below it has an alert.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path

from fintech_quant.clock import shanghai_now
from fintech_quant.information.premarket_data import tencent_code, tencent_quotes
from fintech_quant.reports.page import json_script, render_page

QUOTE_TTL_SECONDS = 15.0
ALERT_SIDES = ("above", "below")
NUMBERS = {"shares": "持股数", "cost": "成本价", "above": "涨到提醒价", "below": "跌到提醒价"}

Fetch = Callable[[Sequence[str]], Mapping[str, Sequence[str]]]


class MyStocks:
    """``path=None`` keeps everything in memory (demo mode)."""

    def __init__(
        self,
        path: Path | None,
        *,
        fetch: Fetch = tencent_quotes,
        items: Sequence[Mapping[str, object]] = (),
    ) -> None:
        self.path = path
        self.fetch = fetch
        self._memory = [dict(item) for item in items]
        self._lock = threading.Lock()
        self._quotes: tuple[float, tuple[str, ...], dict[str, dict[str, object]]] | None = None

    # ---- storage

    def items(self) -> list[dict[str, object]]:
        if self.path is None:
            return [dict(item) for item in self._memory]
        if not self.path.exists():
            return []
        return list(json.loads(self.path.read_text(encoding="utf-8"))["stocks"])

    def _write(self, items: list[dict[str, object]]) -> None:
        if self.path is None:
            self._memory = items
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        with open(temporary, "w", encoding="utf-8", opener=_private) as handle:
            json.dump({"stocks": items}, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, self.path)

    def save(self, symbol: str, name: str, changes: Mapping[str, object]) -> None:
        """Add ``symbol`` or change it. Fields missing from ``changes`` keep their value."""
        with self._lock:
            items = self.items()
            item = next((i for i in items if i["symbol"] == symbol), None)
            if item is None:
                item = {"symbol": symbol, "added_on": shanghai_now().date().isoformat()}
                items.append(item)
            item["name"] = name or item.get("name", "")
            before = {side: item.get(side) for side in ALERT_SIDES}
            for key in NUMBERS:
                if key in changes:
                    item[key] = _number(changes[key], key)
            if "note" in changes:
                item["note"] = str(changes["note"] or "").strip()[:200]
            if not item.get("shares"):
                item["shares"] = item["cost"] = None
            elif item.get("cost") is None:
                raise ValueError("填了持股数，也要填成本价")
            above, below = item.get("above"), item.get("below")
            if above is not None and below is not None and above <= below:
                raise ValueError("涨到提醒价要高于跌到提醒价")
            for side in ALERT_SIDES:  # a new price, or an explicit request, arms the alert again
                if item.get(side) != before[side] or changes.get("rearm"):
                    item.pop(f"{side}_hit", None)
            self._write(items)

    def remove(self, symbol: str) -> None:
        with self._lock:
            self._write([item for item in self.items() if item["symbol"] != symbol])

    # ---- quotes and alerts

    def quotes(self, symbols: Sequence[str]) -> dict[str, dict[str, object]]:
        wanted = tuple(sorted(symbols))
        if not wanted:
            return {}
        cached = self._quotes
        if cached and cached[1] == wanted and time.monotonic() - cached[0] < QUOTE_TTL_SECONDS:
            return cached[2]
        raw = self.fetch([tencent_code(symbol) for symbol in wanted])
        quotes = {}
        for symbol in wanted:
            quote = _quote(raw.get(tencent_code(symbol)) or ())
            if quote:
                quotes[symbol] = quote
        self._quotes = (time.monotonic(), wanted, quotes)
        return quotes

    def check_alerts(self, now: datetime | None = None) -> list[dict[str, object]]:
        """Mark every armed alert whose price is reached today and return the new hits."""
        now = now or shanghai_now()
        listed = self.items()
        if not any(_armed(item, side) for item in listed for side in ALERT_SIDES):
            return []
        quotes = self.quotes([item["symbol"] for item in listed])
        hits = []
        with self._lock:
            items = self.items()
            for item in items:
                quote = quotes.get(item["symbol"])
                # A quote from an earlier day (holiday, suspension) says nothing about today.
                if not quote or not str(quote["time"]).startswith(now.date().isoformat()):
                    continue
                for side in ALERT_SIDES:
                    price = quote["price"]
                    if _armed(item, side) and (
                        price >= item[side] if side == "above" else price <= item[side]
                    ):
                        item[f"{side}_hit"] = {"price": price, "time": quote["time"]}
                        hits.append({**item, "side": side, "price": price})
            if hits:
                self._write(items)
        return hits

    # ---- page data

    def payload(self, states: Mapping[str, str] | None = None) -> dict[str, object]:
        items = self.items()
        error = None
        try:
            quotes = self.quotes([item["symbol"] for item in items])
        except Exception as exc:  # the list stays usable without prices
            quotes, error = {}, f"行情抓取失败：{type(exc).__name__}"
        rows = [_row(item, quotes.get(item["symbol"]), (states or {})) for item in items]
        held = [row for row in rows if row["value"] is not None]
        value = sum(row["value"] for row in held)
        for row in held:
            row["weight"] = row["value"] / value if value else None
        summary = None
        if held:
            cost = sum(row["shares"] * row["cost"] for row in held)
            day = sum(row["day_profit"] for row in held)
            summary = {
                "value": value,
                "profit": value - cost,
                "profit_pct": (value - cost) / cost if cost > 0 else None,
                "day_profit": day,
                "day_pct": day / (value - day) if value - day > 0 else None,
                "unpriced": sum(1 for row in rows if row["shares"] and row["value"] is None),
            }
        times = [str(quote["time"]) for quote in quotes.values()]
        return {
            "stocks": rows,
            "summary": summary,
            "quote_time": max(times) if times else None,
            "error": error,
        }


def _row(
    item: Mapping[str, object], quote: Mapping[str, object] | None, states: Mapping[str, str]
) -> dict[str, object]:
    row = {
        key: item.get(key)
        for key in ("symbol", "name", "shares", "cost", "above", "below", "note", "above_hit", "below_hit")
    }
    row.update(price=None, change=None, value=None, profit=None, profit_pct=None, day_profit=None)
    row["weight"] = None
    row["state"] = states.get(str(item["symbol"]))
    row["fund"] = is_fund(str(item["symbol"]))
    if quote:
        row["price"] = quote["price"]
        row["change"] = quote["price"] / quote["prev_close"] - 1 if quote["prev_close"] else None
        if item.get("shares"):
            shares, cost = item["shares"], item["cost"]
            row["value"] = shares * quote["price"]
            row["profit"] = shares * (quote["price"] - cost)
            row["profit_pct"] = quote["price"] / cost - 1 if cost > 0 else None
            row["day_profit"] = shares * (quote["price"] - quote["prev_close"])
    return row


def _armed(item: Mapping[str, object], side: str) -> bool:
    return item.get(side) is not None and not item.get(f"{side}_hit")


def _number(raw: object, key: str) -> float | int | None:
    if raw is None or raw == "":
        return None
    label = NUMBERS[key]
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ValueError(f"{label}要填数字") from None
    if not abs(value) < 1e12:
        raise ValueError(f"{label}超出范围")
    if key == "shares":
        if value < 0 or value != int(value):
            raise ValueError("持股数要填不小于 0 的整数")
        return int(value)
    # A broker's cost price can fall below zero after profitable partial sales.
    if key != "cost" and value <= 0:
        raise ValueError(f"{label}要大于 0")
    return value


def _quote(fields: Sequence[str]) -> dict[str, object] | None:
    try:
        price, previous, stamp = float(fields[3]), float(fields[4]), fields[30]
        moment = datetime.strptime(stamp, "%Y%m%d%H%M%S")
    except (IndexError, ValueError):
        return None
    if price <= 0:  # suspended or before the opening auction
        price = previous
    if price <= 0:
        return None
    return {
        "name": fields[1],
        "price": price,
        "prev_close": previous,
        "time": moment.isoformat(sep=" ", timespec="minutes"),
    }


def is_fund(symbol: str) -> bool:
    """Exchange-traded funds: 5xxxxx in Shanghai, 1xxxxx in Shenzhen."""
    return symbol[:1] in ("1", "5")


def fund_symbol(query: str) -> str | None:
    code = query.strip().upper().split(".")[0]
    if len(code) == 6 and code.isdigit() and is_fund(code):
        return f"{code}.{'SH' if code[0] == '5' else 'SZ'}"
    return None


def alert_text(hit: Mapping[str, object]) -> str:
    word = "涨到" if hit["side"] == "above" else "跌到"
    return f"{hit['name'] or hit['symbol']} {word} {hit['price']:g}（提醒价 {hit[hit['side']]:g}）"


def notify(message: str) -> None:
    """A macOS notification; other systems still see the alert on the page."""
    script = "/usr/bin/osascript"
    if Path(script).exists():
        subprocess.run(
            [script, "-e", "on run argv", "-e",
             'display notification (item 1 of argv) with title "到价提醒"', "-e", "end run", message],
            check=False, capture_output=True, timeout=10,
        )


def market_open(now: datetime) -> bool:
    minute = now.hour * 60 + now.minute
    return now.weekday() < 5 and (565 <= minute <= 691 or 780 <= minute <= 901)


def _private(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


def render_my_stocks_html(payload: Mapping[str, object] | None, *, nav: str, live: bool) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return render_page(
        "my_stocks_template.html",
        title="我的",
        nav=nav,
        values={"__MY_LIVE__": "true" if live else "false", "__MY_DATA__": json_script(data)},
    )
