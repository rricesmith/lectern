from jsharness import WEB, run_node

PANEL = """
import { centerScrollTop } from "./web/threads.js";
const cases = {
  middle: [{ top: 100, height: 800 }, 1000, { top: 600, height: 40 }],
  "top-edge": [{ top: 0, height: 800 }, 50, { top: 10, height: 40 }],
  tall: [{ top: 0, height: 800 }, 200, { top: 300, height: 1000 }],
  centred: [{ top: 0, height: 800 }, 400, { top: 380, height: 40 }],
};
const out = {};
for (const [name, args] of Object.entries(cases)) out[name] = centerScrollTop(...args);
process.stdout.write(JSON.stringify(out));
"""


def test_center_scroll_top(tmp_path):
    # middle: 1000 + (600 - 100) - (800 - 40) / 2 = 1120; top edge clamps to 0;
    # a target taller than the pane is top-aligned; an already-centred one does not move.
    assert run_node(tmp_path, PANEL) == {"middle": 1120, "top-edge": 0, "tall": 500,
                                         "centred": 400}


def test_panel_structure():
    js = (WEB / "threads.js").read_text(encoding="utf-8")
    for fn in ("scrollToCenter", "flash", "focusCard", "focusInView", "observeInView",
               "openDraft", "hasTypedDraft", "wireResolvedToggle", "paint"):
        assert fn + "(" in js, fn
    assert "scrollIntoView" not in js
    assert "Finish or cancel the open comment first." in js
    assert 'addEventListener("mousedown"' in js and "preventDefault" in js
