"""One frame for every workbench page: shared head, header, navigation, style and script.

Templates hold only what is specific to them, between ``__HEAD__`` / ``__HEADER__`` / ``__BASE_JS__``
markers.
"""

from __future__ import annotations

import html
from collections.abc import Mapping
from pathlib import Path

HERE = Path(__file__).parent

# (live route, static demo file, label)
PAGES = (
    ("/", "./index.html", "选股"),
    ("/my", "./my.html", "我的"),
    ("/factors", "./factors.html", "因子库"),
    ("/experiments", "./experiments.html", "实验"),
    ("/rl", "./rl.html", "强化学习"),
    ("/validation", "./validation.html", "模拟验证"),
)

# Runs before the first paint, so the page never flashes the other theme.
_THEME_BOOT = """<script>
(function(){var t;try{t=localStorage.getItem("vibe_theme")}catch(_){}
document.documentElement.dataset.theme=t==="light"||t==="dark"?t:matchMedia("(prefers-color-scheme: light)").matches?"light":"dark";})();
</script>"""


def nav_html(current: str, *, static: bool = False) -> str:
    links = ""
    for route, file, label in PAGES:
        mark = ' aria-current="page"' if route == current else ""
        links += f'<a href="{file if static else route}"{mark}>{label}</a>'
    return f'<nav class="nav" aria-label="工作台">{links}</nav>'


def render_page(
    template: str,
    *,
    title: str,
    nav: str = "",
    values: Mapping[str, str] | None = None,
) -> str:
    """Fill ``template``. ``values`` go in last, so page data can never be read as a marker."""
    head = (
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n{_THEME_BOOT}\n"
        f"<style>\n{(HERE / 'base.css').read_text(encoding='utf-8')}</style>"
    )
    header = (
        '<header class="topbar">\n'
        '  <div class="brand">VIBE<span>·</span>DESK</div>\n'
        f"  {nav}\n"
        '  <div class="top-right"><div class="meta" id="meta"></div>'
        '<button type="button" class="theme-btn" id="theme-toggle" title="切换深浅主题"></button>'
        "</div>\n</header>"
    )
    page = (HERE / template).read_text(encoding="utf-8")
    page = page.replace("__HEAD__", head).replace("__HEADER__", header)
    page = page.replace("__BASE_JS__", (HERE / "base.js").read_text(encoding="utf-8"))
    for marker, value in (values or {}).items():
        page = page.replace(marker, value)
    return page


def json_script(payload_json: str) -> str:
    """JSON text that is safe inside a ``<script>`` element."""
    return payload_json.replace("<", "\\u003c")
