from __future__ import annotations

import json
from pathlib import Path

import pytest

from fintech_quant.reports.factor_library import (
    CATEGORY_NAMES,
    DEMO_PAYLOAD_PATH,
    FACTOR_NAMES,
    factor_library_payload,
    render_factor_library_html,
    verdict,
)
from fintech_quant.research.alpha101 import ALPHA101
from fintech_quant.research.factor_lab import FACTORS


@pytest.mark.parametrize(
    ("train_t", "holdout_t", "expected"),
    [
        (-5.2, -2.1, "confirmed"),
        (3.9, 1.1, "faded"),
        (-2.1, 2.7, "flipped"),
        (2.3, -0.1, "flipped"),
        (0.3, 9.0, "weak"),  # a hold-out hit cannot rescue a factor training did not find
    ],
)
def test_verdict(train_t: float, holdout_t: float, expected: str) -> None:
    assert verdict(train_t, holdout_t) == expected


def test_every_factor_and_category_has_a_chinese_name() -> None:
    assert {f.name for f in [*FACTORS, *ALPHA101]} == set(FACTOR_NAMES)
    assert {f.category for f in [*FACTORS, *ALPHA101]} == set(CATEGORY_NAMES)


def test_payload_reads_the_study_and_drops_local_paths(tmp_path: Path) -> None:
    path = tmp_path / "factor_lab.json"
    path.write_text(json.dumps(_study()), encoding="utf-8")

    payload = factor_library_payload(path)

    assert payload["horizons"] == ["5"]
    ep, bp = payload["factors"]
    assert ep["name"] == "盈利收益率（1/PE）"
    assert ep["verdict"] == {"5": "confirmed"}
    assert bp["verdict"] == {"5": "flipped"}
    assert ep["samples"]["holdout"]["horizons"]["5"]["quantiles"] == [0.01, 0.02, 0.03, 0.04, 0.05]
    assert ep["related"] == [{"id": "bp", "name": "账面市值比（1/PB）", "corr": 0.7}]
    assert "/secret/" not in json.dumps(payload)


def test_missing_study_renders_an_empty_state(tmp_path: Path) -> None:
    assert factor_library_payload(tmp_path / "absent.json") is None
    page = render_factor_library_html(None, nav="<nav></nav>")
    assert 'id="factor-data">null</script>' in page


def test_demo_payload_matches_the_page_schema() -> None:
    demo = json.loads(DEMO_PAYLOAD_PATH.read_text(encoding="utf-8"))
    assert {f["id"] for f in demo["factors"]} == set(FACTOR_NAMES)
    assert demo["primary_horizon"] in demo["horizons"]


def _study() -> dict[str, object]:
    def sample(t: float) -> dict[str, object]:
        return {
            "rank_ic": {"5": {"mean": t / 100, "icir": t / 10, "t_stat_nonoverlap": t, "hit_rate": 0.5}},
            "quantiles": {
                "5": {
                    "annualized_quantile_return": {str(q): q / 100 for q in range(1, 6)},
                    "long_short_annualized": 0.04,
                    "top_quantile_turnover": 0.2,
                }
            },
            "ic_decay": {"1": 0.01, "5": 0.005},
        }

    def factor(train: float, holdout: float) -> dict[str, object]:
        return {
            "category": "value", "formula": "f", "coverage": 0.9,
            "train": sample(train), "holdout": sample(holdout),
        }

    combined = {"holdout": sample(1.0), "holdout_ex_window": sample(0.5)}
    return {
        "calendar": {"first": "2021-06-15", "last": "2026-10-16", "sessions": 10},
        "split": {"train_end": "2024-06-30", "holdout_start": "2024-07-01"},
        "horizons": [5],
        "primary_horizon": 5,
        "multiple_testing": {"tests": 2, "bonferroni_t_threshold_5pct": 2.2},
        "factors": {"ep": factor(3.5, 3.1), "bp": factor(3.9, -0.5)},
        "correlation_train": {"ep": {"ep": 1.0, "bp": 0.7}, "bp": {"ep": 0.7, "bp": 1.0}},
        "combined": {"equal_weight": combined, "ridge": combined},
        "inputs": {"membership": {"path": "/secret/membership.csv"}},
    }
