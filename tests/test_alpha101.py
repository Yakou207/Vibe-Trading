from __future__ import annotations

import numpy as np
import pandas as pd
from test_factor_lab import N_DATES, N_SYMBOLS, _frame, _panel

from fintech_quant.research.alpha101 import ALPHA101, correlation, rank, ts_argmax, ts_rank
from fintech_quant.research.factor_lab import FACTORS, compute_factors, run_study


def _ohlc_panel(seed: int = 0) -> dict[str, pd.DataFrame]:
    panel = _panel(seed)
    top = np.maximum(panel["open"], panel["close"])
    bottom = np.minimum(panel["open"], panel["close"])
    spread = np.random.default_rng(seed + 1).uniform(0.001, 0.01, top.shape)
    return {**panel, "high": top * (1 + spread), "low": bottom * (1 - spread)}


def test_names_are_unique_across_both_families() -> None:
    names = [f.name for f in [*FACTORS, *ALPHA101]]
    assert len(names) == len(set(names))
    assert len(ALPHA101) == 23


def test_alphas_have_values_and_do_not_look_ahead() -> None:
    panel = _ohlc_panel()
    base = compute_factors(panel, ALPHA101)
    t = 290
    shocked = {k: v.copy() for k, v in panel.items()}
    for i, frame in enumerate(shocked.values()):
        frame.iloc[t + 1 :] *= 1.3 + 0.1 * i
    after = compute_factors(shocked, ALPHA101)
    for name, frame in base.items():
        # A 3-day correlation of ranks is often undefined, because a stock can keep the same rank.
        assert frame.iloc[t].notna().mean() > (0.4 if name == "alpha_015" else 0.8), name
        assert np.isfinite(frame.to_numpy()[~frame.isna().to_numpy()]).all(), name
        pd.testing.assert_frame_equal(frame.iloc[: t + 1], after[name].iloc[: t + 1], obj=name)


def test_alphas_do_not_depend_on_a_stocks_price_units() -> None:
    """hfq price levels are arbitrary: rescaling one stock must not change its own time series
    alphas. Alphas that rank a raw price or volume level only see the rank of that level."""
    panel = _ohlc_panel()
    scaled = {k: v.copy() for k, v in panel.items()}
    for key in ("open", "high", "low", "close"):
        scaled[key].iloc[:, 0] *= 50.0
    before, after = compute_factors(panel, ALPHA101), compute_factors(scaled, ALPHA101)
    ranks_a_price_level = {"alpha_003", "alpha_004", "alpha_013", "alpha_015", "alpha_016"}
    for name in before.keys() - ranks_a_price_level:
        pd.testing.assert_series_equal(
            before[name].iloc[:, 0], after[name].iloc[:, 0], rtol=1e-6, atol=1e-6, obj=name
        )


def test_operators_on_small_examples() -> None:
    x = _frame(np.array([[1.0, 5.0], [3.0, 4.0], [2.0, 6.0], [np.nan, 7.0]]))
    assert ts_argmax(x, 3).iloc[2].tolist() == [2.0, 3.0]
    assert np.isnan(ts_argmax(x, 3).iloc[3, 0])
    assert ts_rank(x, 3).iloc[2].tolist() == [2 / 3, 1.0]
    assert correlation(x, x, 3).iloc[2].round(9).tolist() == [1.0, 1.0]
    assert correlation(x, x * 0 + 1, 3).iloc[2].isna().all()
    member = pd.DataFrame([[True, False]] * 4, index=x.index, columns=x.columns)
    assert rank({"member": member}, x).iloc[0].isna().tolist() == [False, True]


def test_known_values_of_simple_alphas() -> None:
    panel = _ohlc_panel()
    alphas = compute_factors(panel, ALPHA101)
    o, h, low, c = (panel[k].iloc[-1, 0] for k in ("open", "high", "low", "close"))
    assert np.isclose(alphas["alpha_101"].iloc[-1, 0], (c - o) / (h - low))
    assert np.isclose(alphas["alpha_054"].iloc[-1, 0], -(low - c) * o**5 / ((low - h) * c**5))
    order = (panel["open"].iloc[-1] / panel["close"].iloc[-1]).rank(pct=True).iloc[0]
    assert np.isclose(alphas["alpha_033"].iloc[-1, 0], order)
    window = slice(-10, None)
    expected = -np.corrcoef(panel["open"].iloc[window, 0], panel["volume"].iloc[window, 0])[0, 1]
    assert np.isclose(alphas["alpha_006"].iloc[-1, 0], expected)


def test_extra_factors_are_counted_but_stay_out_of_the_combined_signals() -> None:
    panel = _ohlc_panel(7)
    dates = panel["close"].index
    universe = _frame(np.ones((N_DATES, N_SYMBOLS), bool), dates)
    groups = np.array(["a", "b", "c"])[np.arange(N_SYMBOLS) % 3]
    industry = _frame(np.tile(groups, (N_DATES, 1)).astype(object), dates)
    log_mcap = _frame(np.random.default_rng(8).normal(23, 1, (N_DATES, N_SYMBOLS)), dates)
    study = run_study(panel, universe, industry, log_mcap, dates[199], dates[200], extra=ALPHA101[:3])
    total = len(FACTORS) + 3
    assert study["multiple_testing"]["tests"] == total * 3
    assert set(study["factors"]) == {f.name for f in [*FACTORS, *ALPHA101[:3]]}
    assert not any(n.startswith("alpha") for n in study["combined"]["equal_weight"]["factors"])
    assert set(study["combined"]["ridge"]["fits"][0]["coefficients"]) <= {f.name for f in FACTORS}
