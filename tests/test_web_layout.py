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


GEOMETRY = """
import { MAX_SCALE, clampView, fitScale, zoomAt } from "./web/lightbox.js";
const box = { w: 1000, h: 800 }, size = { w: 1000, h: 800 };
const at = (v, p) => ({ x: (p.x - box.w / 2 - v.x) / v.scale, y: (p.y - box.h / 2 - v.y) / v.scale });
const v0 = { scale: 1, x: 0, y: 0 };
const p = { x: 750, y: 300 };
const v1 = zoomAt(v0, 2, p, size, box);
process.stdout.write(JSON.stringify({
  MAX_SCALE,
  fitUp: fitScale({ w: 200, h: 100 }, box), fitDown: fitScale({ w: 4000, h: 1000 }, box),
  v1, before: at(v0, p), after: at(v1, p),
  max: zoomAt(v0, 100, p, size, box).scale,
  back: zoomAt(v1, 0.1, p, size, box),
  panned: clampView({ scale: 2, x: 9999, y: -9999 }, size, box),
  small: clampView({ scale: 1.5, x: 40, y: 40 }, { w: 400, h: 300 }, box),
}));
"""


def test_viewer_geometry(tmp_path):
    out = run_node(tmp_path, GEOMETRY)
    assert out["MAX_SCALE"] == 8
    assert out["fitUp"] == 5 and out["fitDown"] == 0.25      # up or down, to fill the box
    assert out["v1"]["scale"] == 2
    assert out["before"] == out["after"]                      # the point under the pointer stays
    assert out["max"] == 8
    assert out["back"] == {"scale": 1, "x": 0, "y": 0}        # zoomed out: centred again
    assert out["panned"] == {"scale": 2, "x": 500, "y": -400}  # never past the image's edge
    assert out["small"] == {"scale": 1.5, "x": 0, "y": 0}     # smaller than the box: centred
