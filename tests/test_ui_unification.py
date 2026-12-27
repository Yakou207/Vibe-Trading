from __future__ import annotations

from pathlib import Path

import pytest

from fintech_quant.reports.page import nav_html, render_page

REPORTS = Path(__file__).resolve().parents[1] / "src" / "fintech_quant" / "reports"
TEMPLATES = (
    "picker_template.html",
    "my_stocks_template.html",
    "factor_library_template.html",
    "experiments_template.html",
    "rl_template.html",
    "desk_template.html",
)


@pytest.mark.parametrize("template", TEMPLATES)
def test_every_page_uses_the_shared_frame(template: str) -> None:
    source = (REPORTS / template).read_text(encoding="utf-8")
    page = render_page(template, title="<t>", nav=nav_html("/"))
    head = page.split("</head>", 1)[0]

    assert "<title>&lt;t&gt;</title>" in head
    # The theme is chosen before the first paint.
    assert head.index('localStorage.getItem("vibe_theme")') < head.index("<style>")
    assert ':root[data-theme="light"]' in head
    assert "prefers-reduced-motion: reduce" in head
    assert page.count('id="theme-toggle"') == 1
    assert page.count('aria-current="page">选股</a>') == 1
    assert 'addEventListener("storage"' in page
    # Page templates must not grow their own copy of the shared parts again.
    for shared in ("--text-primary:", ".topbar {", ".panel {", "\ntable {", "vibe_theme"):
        assert shared not in source, f"{template} redefines {shared}"


def test_page_values_cannot_be_read_as_markers() -> None:
    page = render_page(
        "factor_library_template.html", title="t", values={"__FACTOR_DATA__": '"__BASE_JS__"'}
    )
    assert '"__BASE_JS__"' in page


def test_validation_page_repaints_on_theme_change_and_animates_only_when_open() -> None:
    desk = (REPORTS / "desk_template.html").read_text(encoding="utf-8")
    assert "if (!pipeline.open) return;" in desk
    assert "drawOfficeFrame();" in desk


def test_picker_has_shimmer_skeleton_and_loading_states() -> None:
    picker = (REPORTS / "picker_template.html").read_text(encoding="utf-8")

    assert 'id="analyze-btn"' in picker
    assert "renderStockSkeleton" in picker
    assert 'id="stock-load-timer"' in picker
    assert 'id="research-load-timer"' in picker
    assert "@keyframes vibe-shimmer" in picker
    assert "@keyframes vibe-spin" in picker
    assert "setAnalyzeBusy(true)" in picker
    assert "setAnalyzeBusy(false)" in picker
