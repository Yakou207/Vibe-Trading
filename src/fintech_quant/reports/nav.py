"""The workbench navigation shared by every page (templates carry a ``__NAV__`` marker)."""

from __future__ import annotations

# (live route, static demo file, label)
PAGES = (
    ("/", "./index.html", "选股"),
    ("/factors", "./factors.html", "因子库"),
    ("/validation", "./validation.html", "模拟验证"),
)


def nav_html(current: str, *, static: bool = False) -> str:
    links = ""
    for route, file, label in PAGES:
        mark = ' aria-current="page"' if route == current else ""
        links += f'<a href="{file if static else route}"{mark}>{label}</a>'
    return f'<nav class="nav" aria-label="工作台">{links}</nav>'
