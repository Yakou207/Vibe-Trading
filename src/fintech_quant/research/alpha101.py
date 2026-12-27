"""Alpha101 formulas for the factor lab.

Source: Z. Kakushadze, "101 Formulaic Alphas" (2015), Appendix A. The number in each name is the
paper's number.

Which formulas are here was decided before any result was seen: every formula that needs only
daily open, high, low, close and volume, and whose value does not depend on a stock's price
units. Left out are formulas that need VWAP, industry neutralization or market cap, and formulas
that compare raw price differences between stocks, because adjusted (hfq) price levels are not
comparable from one stock to another.

``rank`` ranks the index members of that date only. A rolling window with a missing day
(suspension, or a stock that joined the index inside a ranked window) gives no value.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fintech_quant.research.factor_lab import FactorDefinition

Panel = dict[str, pd.DataFrame]


# ------------------------------------------------------------------------- operators


def rank(p: Panel, x: pd.DataFrame) -> pd.DataFrame:
    """Cross-sectional percentile among the members of each date."""
    if "member" in p:
        x = x.where(p["member"])
    return x.rank(axis=1, pct=True)


def delta(x: pd.DataFrame, days: int) -> pd.DataFrame:
    return x - x.shift(days)


def ts_rank(x: pd.DataFrame, window: int) -> pd.DataFrame:
    """Percentile of today's value within its own last ``window`` values."""
    return x.rolling(window).rank(pct=True)


def ts_argmax(x: pd.DataFrame, window: int) -> pd.DataFrame:
    """Position of the window's maximum: 1 = oldest day, ``window`` = today."""
    values = x.to_numpy(float)
    out = np.full(values.shape, np.nan)
    if len(values) >= window:
        windows = np.lib.stride_tricks.sliding_window_view(values, window, axis=0)
        complete = np.isfinite(windows).all(axis=-1)
        position = np.where(np.isfinite(windows), windows, -np.inf).argmax(axis=-1) + 1.0
        out[window - 1 :] = np.where(complete, position, np.nan)
    return pd.DataFrame(out, index=x.index, columns=x.columns)


def correlation(x: pd.DataFrame, y: pd.DataFrame, window: int) -> pd.DataFrame:
    """Rolling correlation; undefined (NaN) when either side is constant in the window."""
    result = x.rolling(window).corr(y)
    constant = (x.rolling(window).max() == x.rolling(window).min()) | (
        y.rolling(window).max() == y.rolling(window).min()
    )
    return _finite(result.mask(constant)).clip(-1.0, 1.0)


def covariance(x: pd.DataFrame, y: pd.DataFrame, window: int) -> pd.DataFrame:
    return x.rolling(window).cov(y)


def scale(x: pd.DataFrame) -> pd.DataFrame:
    return x.div(x.abs().sum(axis=1).replace(0.0, np.nan), axis=0)


def _finite(x: pd.DataFrame) -> pd.DataFrame:
    return x.replace([np.inf, -np.inf], np.nan)


def _returns(p: Panel) -> pd.DataFrame:
    return p["close"].pct_change(fill_method=None)


def _adv20(p: Panel) -> pd.DataFrame:
    """The paper's adv20 is 20-day average dollar volume."""
    return p["amount"].rolling(20).mean()


def _log_volume(p: Panel) -> pd.DataFrame:
    return np.log(p["volume"].where(p["volume"] > 0))


# -------------------------------------------------------------------------- formulas


def _alpha_001(p: Panel) -> pd.DataFrame:
    returns = _returns(p)
    base = p["close"].where(~(returns < 0), returns.rolling(20).std())
    base = base.where(returns.notna())
    return rank(p, ts_argmax(np.sign(base) * base**2, 5)) - 0.5


def _alpha_007(p: Panel) -> pd.DataFrame:
    change = delta(p["close"], 7)
    signal = -ts_rank(change.abs(), 60) * np.sign(change)
    adv20 = _adv20(p)
    return signal.where(p["amount"] > adv20, -1.0).where(signal.notna() & adv20.notna())


def _alpha_030(p: Panel) -> pd.DataFrame:
    step = np.sign(delta(p["close"], 1))
    streak = step + step.shift(1) + step.shift(2)
    volume = p["volume"]
    return (1.0 - rank(p, streak)) * volume.rolling(5).sum() / volume.rolling(20).sum()


def _alpha_053(p: Panel) -> pd.DataFrame:
    high, low, close = p["high"], p["low"], p["close"]
    return -delta(_finite(((close - low) - (high - close)) / (close - low)), 9)


def _alpha_054(p: Panel) -> pd.DataFrame:
    high, low, close = p["high"], p["low"], p["close"]
    return _finite(-(low - close) * (p["open"] / close) ** 5 / (low - high))


def _alpha_055(p: Panel) -> pd.DataFrame:
    lowest, highest = p["low"].rolling(12).min(), p["high"].rolling(12).max()
    position = _finite((p["close"] - lowest) / (highest - lowest))
    return -correlation(rank(p, position), rank(p, p["volume"]), 6)


def _alpha_060(p: Panel) -> pd.DataFrame:
    high, low, close = p["high"], p["low"], p["close"]
    flow = _finite(((close - low) - (high - close)) / (high - low)) * p["volume"]
    return -(2.0 * scale(rank(p, flow)) - scale(rank(p, ts_argmax(close, 10))))


def _alpha(number: int, formula: str, compute) -> FactorDefinition:
    return FactorDefinition(f"alpha_{number:03d}", "alpha101", formula, compute)


ALPHA101: list[FactorDefinition] = [
    _alpha(1, "rank(ts_argmax(signedpower(returns < 0 ? stddev(returns, 20) : close, 2), 5)) - 0.5",
           _alpha_001),
    _alpha(2, "-correlation(rank(delta(log(volume), 2)), rank((close - open) / open), 6)",
           lambda p: -correlation(rank(p, delta(_log_volume(p), 2)),
                                  rank(p, p["close"] / p["open"] - 1.0), 6)),
    _alpha(3, "-correlation(rank(open), rank(volume), 10)",
           lambda p: -correlation(rank(p, p["open"]), rank(p, p["volume"]), 10)),
    _alpha(4, "-ts_rank(rank(low), 9)", lambda p: -ts_rank(rank(p, p["low"]), 9)),
    _alpha(6, "-correlation(open, volume, 10)",
           lambda p: -correlation(p["open"], p["volume"], 10)),
    _alpha(7, "adv20 < amount ? -ts_rank(abs(delta(close, 7)), 60) * sign(delta(close, 7)) : -1",
           _alpha_007),
    _alpha(13, "-rank(covariance(rank(close), rank(volume), 5))",
           lambda p: -rank(p, covariance(rank(p, p["close"]), rank(p, p["volume"]), 5))),
    _alpha(14, "-rank(delta(returns, 3)) * correlation(open, volume, 10)",
           lambda p: -rank(p, delta(_returns(p), 3)) * correlation(p["open"], p["volume"], 10)),
    _alpha(15, "-sum(rank(correlation(rank(high), rank(volume), 3)), 3)",
           lambda p: -rank(p, correlation(rank(p, p["high"]), rank(p, p["volume"]), 3))
           .rolling(3).sum()),
    _alpha(16, "-rank(covariance(rank(high), rank(volume), 5))",
           lambda p: -rank(p, covariance(rank(p, p["high"]), rank(p, p["volume"]), 5))),
    _alpha(19, "-sign(close - delay(close, 7) + delta(close, 7)) * (1 + rank(1 + sum(returns, 250)))",
           lambda p: -np.sign(delta(p["close"], 7))
           * (1.0 + rank(p, _returns(p).rolling(250, min_periods=200).sum()))),
    _alpha(26, "-ts_max(correlation(ts_rank(volume, 5), ts_rank(high, 5), 5), 3)",
           lambda p: -correlation(ts_rank(p["volume"], 5), ts_rank(p["high"], 5), 5)
           .rolling(3).max()),
    _alpha(30, "(1 - rank(sum of the last 3 signs of delta(close, 1))) * sum(volume, 5) / sum(volume, 20)",
           _alpha_030),
    _alpha(33, "rank(-(1 - open / close))", lambda p: rank(p, p["open"] / p["close"] - 1.0)),
    _alpha(35, "ts_rank(volume, 32) * (1 - ts_rank(close + high - low, 16)) * (1 - ts_rank(returns, 32))",
           lambda p: ts_rank(p["volume"], 32)
           * (1.0 - ts_rank(p["close"] + p["high"] - p["low"], 16))
           * (1.0 - ts_rank(_returns(p), 32))),
    _alpha(38, "-rank(ts_rank(close, 10)) * rank(close / open)",
           lambda p: -rank(p, ts_rank(p["close"], 10)) * rank(p, p["close"] / p["open"])),
    _alpha(43, "ts_rank(amount / adv20, 20) * ts_rank(-delta(close, 7), 8)",
           lambda p: ts_rank(p["amount"] / _adv20(p), 20) * ts_rank(-delta(p["close"], 7), 8)),
    _alpha(44, "-correlation(high, rank(volume), 5)",
           lambda p: -correlation(p["high"], rank(p, p["volume"]), 5)),
    _alpha(53, "-delta(((close - low) - (high - close)) / (close - low), 9)", _alpha_053),
    _alpha(54, "-(low - close) * open^5 / ((low - high) * close^5)", _alpha_054),
    _alpha(55, "-correlation(rank((close - ts_min(low, 12)) / (ts_max(high, 12) - ts_min(low, 12))), "
               "rank(volume), 6)", _alpha_055),
    _alpha(60, "-(2 * scale(rank(((close - low) - (high - close)) / (high - low) * volume)) "
               "- scale(rank(ts_argmax(close, 10))))", _alpha_060),
    _alpha(101, "(close - open) / (high - low)",
           lambda p: _finite((p["close"] - p["open"]) / (p["high"] - p["low"]))),
]
