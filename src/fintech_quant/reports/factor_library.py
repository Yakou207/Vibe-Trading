"""Factor-library page: a read-only view of the factor-lab study (``scripts/run_factor_lab.py``)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

TEMPLATE_PATH = Path(__file__).with_name("factor_library_template.html")
DEMO_PAYLOAD_PATH = Path(__file__).with_name("demo_factor_library.json")
SAMPLES = ("train", "holdout")
SIGNIFICANT_T = 2.0

FACTOR_NAMES = {
    "mom_1m_skip1m": "1 个月动量",
    "mom_3m_skip1m": "3 个月动量",
    "mom_6m_skip1m": "6 个月动量",
    "mom_12m_skip1m": "12 个月动量",
    "rev_5d": "5 日反转",
    "rev_20d": "20 日反转",
    "vol_20d": "20 日波动率",
    "vol_60d": "60 日波动率",
    "max_ret_20d": "20 日最大单日涨幅",
    "turnover_20d": "20 日换手率",
    "abnormal_turnover": "异常换手",
    "log_amount_20d": "20 日成交额",
    "amihud_20d": "Amihud 非流动性",
    "volume_ratio_5_60": "5/60 日量比",
    "ep": "盈利收益率（1/PE）",
    "bp": "账面市值比（1/PB）",
    "roe": "净资产收益率 ROE",
    "growth": "营收同比增速",
    "rsi14": "RSI(14)",
    "macd_hist_norm": "MACD 柱 / 收盘价",
    "dist_ma20": "距 20 日均线",
    "dist_ma60": "距 60 日均线",
    "dist_ma250": "距 250 日均线",
    "high_52w": "距 52 周高点",
    "pv_flow_signal": "量价资金代理",
    "cmf": "Chaikin 资金流",
    "obv_momentum": "OBV 动量",
}
CATEGORY_NAMES = {
    "momentum": "动量",
    "reversal": "反转",
    "volatility": "波动",
    "liquidity": "流动性",
    "value": "估值",
    "quality": "质量",
    "technical": "技术",
}


def factor_library_payload(path: Path) -> dict[str, object] | None:
    """The study reduced to what the page shows; ``None`` when it has not been run."""
    if not path.exists():
        return None
    study = json.loads(path.read_text(encoding="utf-8"))
    horizons = [str(h) for h in study["horizons"]]
    correlation = study["correlation_train"]
    return {
        "calendar": study["calendar"],
        "split": {key: study["split"][key] for key in ("train_end", "holdout_start")},
        "horizons": horizons,
        "primary_horizon": str(study["primary_horizon"]),
        "significant_t": SIGNIFICANT_T,
        "tests": study["multiple_testing"]["tests"],
        "bonferroni_t": study["multiple_testing"]["bonferroni_t_threshold_5pct"],
        "categories": CATEGORY_NAMES,
        "factors": [
            {
                "id": name,
                "name": FACTOR_NAMES.get(name, name),
                "category": factor["category"],
                "formula": factor["formula"],
                "coverage": round(factor["coverage"], 4),
                "samples": {s: _sample(factor[s], horizons) for s in SAMPLES},
                "verdict": {
                    h: verdict(_t(factor["train"], h), _t(factor["holdout"], h)) for h in horizons
                },
                "related": _related(name, correlation.get(name) or {}),
            }
            for name, factor in study["factors"].items()
        ],
        "combined": [
            {
                "name": label,
                "samples": {
                    s: _sample(study["combined"][key][s], horizons)
                    for s in ("holdout", "holdout_ex_window")
                },
            }
            for key, label in (("equal_weight", "等权合成"), ("ridge", "岭回归合成"))
        ],
    }


def verdict(train_t: float, holdout_t: float) -> str:
    """Describe one factor at one horizon. Labels describe the study; they do not select factors."""
    if abs(train_t) < SIGNIFICANT_T:
        return "weak"
    if train_t * holdout_t < 0:
        return "flipped"
    return "confirmed" if abs(holdout_t) >= SIGNIFICANT_T else "faded"


def render_factor_library_html(payload: Mapping[str, object] | None, *, nav: str) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (
        TEMPLATE_PATH.read_text(encoding="utf-8")
        .replace("__NAV__", nav)
        .replace("__FACTOR_DATA__", data)
    )


def _t(sample: Mapping[str, object], horizon: str) -> float:
    return sample["rank_ic"][horizon]["t_stat_nonoverlap"]


def _sample(sample: Mapping[str, object], horizons: list[str]) -> dict[str, object]:
    return {
        "ic_decay": {k: round(v, 4) for k, v in sample["ic_decay"].items()},
        "horizons": {
            h: {
                "ic": round(sample["rank_ic"][h]["mean"], 4),
                "icir": round(sample["rank_ic"][h]["icir"], 3),
                "t": round(sample["rank_ic"][h]["t_stat_nonoverlap"], 2),
                "hit_rate": round(sample["rank_ic"][h]["hit_rate"], 4),
                "quantiles": [
                    round(sample["quantiles"][h]["annualized_quantile_return"][str(q)], 4)
                    for q in range(1, 6)
                ],
                "long_short": round(sample["quantiles"][h]["long_short_annualized"], 4),
                "turnover": round(sample["quantiles"][h]["top_quantile_turnover"], 4),
            }
            for h in horizons
        },
    }


def _related(name: str, row: Mapping[str, float]) -> list[dict[str, object]]:
    others = sorted((k for k in row if k != name), key=lambda k: -abs(row[k]))[:3]
    return [
        {"id": k, "name": FACTOR_NAMES.get(k, k), "corr": round(row[k], 2)} for k in others
    ]
