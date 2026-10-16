"""Resizable columns (P5 spec §5): the handles' bounds, as pure functions, and the layout
contract of the shell and the reviewer."""
import re

from jsharness import PKG, WEB, run_node

BOUNDS = """
import { DOC_MIN, GAP, PANEL, TOC, clampWidth, panelBounds, tocBounds } from "./web/splitter.js";
process.stdout.write(JSON.stringify({
  consts: { DOC_MIN, GAP, PANEL, TOC },
  panelWide: panelBounds(1500), panelMid: panelBounds(900), panelTight: panelBounds(500),
  tocWide: tocBounds(1200), tocMid: tocBounds(650), tocTight: tocBounds(300),
  clamp: [clampWidth(100, { min: 260, max: 700 }), clampWidth(500.4, { min: 260, max: 700 }),
          clampWidth(9999, { min: 260, max: 700 })],
}));
"""


def test_handle_bounds(tmp_path):
    out = run_node(tmp_path, BOUNDS)
    assert out["consts"] == {"DOC_MIN": 360, "GAP": 32,
                             "PANEL": {"min": 260, "def": 340},
                             "TOC": {"min": 140, "max": 400, "def": 220}}
    # The panel: 260 px up to half the app, and never leaving the document under 360 px.
    assert out["panelWide"] == {"min": 260, "max": 750}
    assert out["panelMid"] == {"min": 260, "max": 450}
    assert out["panelTight"] == {"min": 260, "max": 260}
    # The contents: 140-400 px, and never leaving the document under 360 px.
    assert out["tocWide"] == {"min": 140, "max": 400}
    assert out["tocMid"] == {"min": 140, "max": 258}
    assert out["tocTight"] == {"min": 140, "max": 140}
    assert out["clamp"] == [260, 500, 700]


def test_layout_contract():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert '<div id="panel-splitter" class="splitter"' in html
    assert html.index('id="view"') < html.index('id="panel-splitter"') < \
        html.index('id="thread-panel"')
    css = (WEB / "theme.css").read_text(encoding="utf-8")
    assert "grid-template-columns: minmax(0, 1fr) 32px var(--panel-w);" in css
    assert "max-width: 2000px;" in css
    assert "@media (max-width: 760px)" in css and "@media (max-width: 1100px)" not in css
    for module in ("reviewer", "checkpoints", "figures"):
        sheet = (PKG / "modules" / module / "static" / "view.css").read_text(encoding="utf-8")
        assert "@media (max-width: 1100px)" not in sheet, module
        assert "@media (max-width: 760px)" in sheet, module
    reviewer = (PKG / "modules" / "reviewer" / "static" / "view.css").read_text(encoding="utf-8")
    assert re.search(r"grid-template-columns: var\(--toc-w\) 32px minmax\(0, 1fr\);", reviewer)

