"""Build a self-contained static GitHub Pages demo site (one file per workbench page).

Uses strictly fictional sample tickers (``999001.SH``..``999010.SH``) from ``demo_fixtures`` and
only numpy and pandas (needed by the picker's scoring imports), so GitHub Actions can publish an
interactive preview without network access or API keys. The factor library,
the experiment register and the RL page are the exceptions: they show real aggregate results, and their banners say so.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fintech_quant.reports.demo_fixtures import (  # noqa: E402
    build_demo_workspace,
    demo_jev_payload,
    demo_my_stocks,
    demo_premarket_context,
    demo_research_payload,
)
from fintech_quant.reports.desk import build_desk_snapshot, render_desk_html  # noqa: E402
from fintech_quant.reports.experiments import (  # noqa: E402
    experiments_payload,
    render_experiments_html,
)
from fintech_quant.reports.factor_library import (  # noqa: E402
    DEMO_PAYLOAD_PATH,
    render_factor_library_html,
)
from fintech_quant.reports.my_stocks import render_my_stocks_html  # noqa: E402
from fintech_quant.reports.page import nav_html, render_page  # noqa: E402
from fintech_quant.reports.picker import (  # noqa: E402
    load_picker_data,
    picks_payload,
    stock_payload,
    universe_payload,
)
from fintech_quant.reports.rl_lab import render_rl_html, rl_payload  # noqa: E402


def _banner(notice: str) -> str:
    return (
        '<div style="background:#161b22;color:#c9d1d9;border-bottom:1px solid #30363d;'
        'padding:8px 16px;font:12px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;'
        'display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">'
        f'<span><strong>STATIC DEMO</strong> · {notice} · '
        'Local: <code>python scripts/serve_trading_desk.py --demo</code></span>'
        '<a href="https://github.com/Yakou207/Vibe-Trading" '
        'style="color:#58a6ff;text-decoration:none" target="_blank" rel="noopener">'
        'GitHub Repo ↗</a></div>'
    )


DEMO_BANNER_HTML = _banner(
    '虚构数据，仅供界面演示，不构成任何投资建议 / '
    'Fictional data for UI demo only. Not investment advice.'
)
FACTOR_BANNER_HTML = _banner(
    '沪深 300 真实因子研究结果，仅供研究，不构成任何投资建议 / '
    'Real CSI 300 factor study. Research only, not investment advice.'
)


EXPERIMENTS_BANNER_HTML = _banner(
    '本项目真实做过的实验，仅供研究，不构成任何投资建议 / '
    'Real experiments from this project. Research only, not investment advice.'
)


def _replace_required(source: str, old: str, new: str, *, label: str) -> str:
    if old not in source:
        raise RuntimeError(f"expected template marker not found while exporting {label}: {old!r}")
    return source.replace(old, new, 1)


def _static_fetch_shim(bundle: dict[str, object]) -> str:
    payload = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    return (
        f'<script type="application/json" id="static-demo-bundle">{payload}</script>\n'
        "<script>\n"
        "(function(){\n"
        "  const B = JSON.parse(document.getElementById('static-demo-bundle').textContent);\n"
        "  const origFetch = window.fetch.bind(window);\n"
        "  function resolveSym(q){\n"
        "    const s = String(q || '').trim().toUpperCase();\n"
        "    if (!s) return null;\n"
        "    if (B.stocks[s]) return s;\n"
        "    for (const sym of Object.keys(B.stocks)) {\n"
        "      const item = B.stocks[sym];\n"
        "      const bare = sym.split('.')[0];\n"
        "      if (bare === s || (item.name && item.name.includes(q.trim()))) return sym;\n"
        "    }\n"
        "    return null;\n"
        "  }\n"
        "  function jsonResp(obj){\n"
        "    return Promise.resolve(new Response(JSON.stringify(obj), {\n"
        "      status: 200, headers: { 'Content-Type': 'application/json; charset=utf-8' }\n"
        "    }));\n"
        "  }\n"
        "  window.fetch = function(input, init){\n"
        "    const raw = typeof input === 'string' ? input : (input && input.url) || '';\n"
        "    if (!raw.startsWith('/api/')) return origFetch(input, init);\n"
        "    const u = new URL(raw, 'http://demo.local');\n"
        "    const p = u.pathname;\n"
        "    const q = u.searchParams.get('q') || '';\n"
        "    if (p === '/api/my') return jsonResp({error: 'demo'});\n"
        "    if (p === '/api/universe') return jsonResp(B.universe);\n"
        "    if (p === '/api/picks') return jsonResp(B.picks);\n"
        "    if (p === '/api/premarket-context') {\n"
        "      if (u.searchParams.get('phase') === 'notices') {\n"
        "        return jsonResp({status: 'ok', signal_date: B.premarket_context.signal_date, pitfall_calendar: B.premarket_context.pitfall_calendar, notices_updated_at: null, notices_pending: false});\n"
        "      }\n"
        "      return jsonResp(B.premarket_context);\n"
        "    }\n"
        "    if (p === '/api/intraday-monitor') return jsonResp(null);\n"
        "    if (p === '/api/intraday') return jsonResp({error: '静态 Demo 不包含盘中分时行情'});\n"
        "    if (p === '/api/events_llm') return jsonResp({error: '静态 Demo 不调用外部 LLM API'});\n"
        "    const sym = resolveSym(q);\n"
        "    if (p === '/api/stock') return jsonResp(sym ? B.stocks[sym] : {error: 'Demo 仅包含 10 只演示标的（999001–999010），未找到：' + q});\n"
        "    if (p === '/api/research') return jsonResp(sym ? B.research[sym] : {error: 'Demo 未找到：' + q});\n"
        "    if (p === '/api/jev') return jsonResp(sym ? B.jev[sym] : {error: 'Demo 未找到：' + q});\n"
        "    return jsonResp({error: 'Unsupported demo endpoint: ' + p});\n"
        "  };\n"
        "})();\n"
        "</script>"
    )


def build_demo_pages(output_dir: Path) -> list[Path]:
    """Generate the pages and ``.nojekyll`` into ``output_dir``."""
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vibe-trading-pages-") as tmp:
        demo = build_demo_workspace(Path(tmp))
        snapshot = build_desk_snapshot(
            demo.cycle_root,
            pnl_curve=demo.pnl_curve,
            quotes_status="demo",
        )
        desk_html = render_desk_html(
            snapshot, live=False, nav=nav_html("/validation", static=True)
        )
        desk_html = _replace_required(
            desk_html, "<body>", f"<body>\n{DEMO_BANNER_HTML}", label="desk body"
        )

        picker_data = load_picker_data(demo.state)
        pool_state = json.loads((demo.pool_root / "state.json").read_text(encoding="utf-8"))
        pool_v2_state = json.loads((demo.pool_v2_root / "state.json").read_text(encoding="utf-8"))
        scoring_v2 = json.loads(demo.scoring_v2.read_text(encoding="utf-8"))

        stocks_map: dict[str, object] = {}
        research_map: dict[str, object] = {}
        jev_map: dict[str, object] = {}
        for symbol in sorted(picker_data.members):
            stocks_map[symbol] = stock_payload(
                picker_data, symbol, live=None, scoring_v2=scoring_v2, fresh=False
            )
            research_map[symbol] = demo_research_payload(picker_data, symbol)
            jev_map[symbol] = demo_jev_payload(picker_data, symbol)

        bundle: dict[str, object] = {
            "universe": universe_payload(picker_data, live=None),
            "picks": picks_payload(picker_data, pool_state, pool_v2_state),
            "premarket_context": demo_premarket_context(demo, picker_data),
            "stocks": stocks_map,
            "research": research_map,
            "jev": jev_map,
        }

        my_html = _replace_required(
            render_my_stocks_html(
                demo_my_stocks(picker_data).payload(
                    {str(r["symbol"]): str(r["state"]) for r in picker_data.screen_results}
                ),
                nav=nav_html("/my", static=True),
                live=False,
            ),
            "<body>",
            f"<body>\n{DEMO_BANNER_HTML}",
            label="my stocks body",
        )

        picker_html = render_page(
            "picker_template.html",
            title=f"选股 Demo · {picker_data.as_of}",
            nav=nav_html("/", static=True),
        )
        picker_html = _replace_required(
            picker_html, "<body>", f"<body>\n{DEMO_BANNER_HTML}", label="picker body"
        )
        picker_html = _replace_required(
            picker_html, "</head>", f"{_static_fetch_shim(bundle)}\n</head>", label="picker head"
        )

    factors_html = _replace_required(
        render_factor_library_html(
            json.loads(DEMO_PAYLOAD_PATH.read_text(encoding="utf-8")),
            nav=nav_html("/factors", static=True),
        ),
        "<body>",
        f"<body>\n{FACTOR_BANNER_HTML}",
        label="factor library body",
    )

    experiments_html = _replace_required(
        render_experiments_html(experiments_payload(None), nav=nav_html("/experiments", static=True)),
        "<body>",
        f"<body>\n{EXPERIMENTS_BANNER_HTML}",
        label="experiments body",
    )

    rl_html = _replace_required(
        render_rl_html(rl_payload(None), nav=nav_html("/rl", static=True)),
        "<body>",
        f"<body>\n{EXPERIMENTS_BANNER_HTML}",
        label="rl body",
    )

    written = []
    for name, text in (
        ("index.html", picker_html),
        ("my.html", my_html),
        ("factors.html", factors_html),
        ("experiments.html", experiments_html),
        ("rl.html", rl_html),
        ("validation.html", desk_html),
        (".nojekyll", ""),
    ):
        path = output_dir / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="Build static GitHub Pages demo site.")
    parser.add_argument("--output", type=Path, default=ROOT / "_site")
    args = parser.parse_args()
    written = build_demo_pages(args.output)
    for path in written:
        print(f"wrote {path} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
