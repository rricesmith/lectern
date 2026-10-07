"""Browser-side figure slot and card renderer (web/figure.js): pure HTML-string builders,
exercised under Node (see jsharness.run_node). No DOM; every function takes plain data and
returns an HTML string."""
from __future__ import annotations

from jsharness import run_node

DRIVER = r"""
import fs from "fs";
const f = await import("./web/figure.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const out = {};
for (const [name, args] of Object.entries(input)) {
  const fn = name.split("#")[0];
  out[name] = f[fn](...args);
}
console.log(JSON.stringify(out));
"""

IM = {"root": "ref", "path": "a.png", "name": "a.png", "note": "n", "note_html": "n <i>",
      "src": "/files/ref/a.png", "svg_src": None, "svg_path": None, "error": None}
SVG = dict(IM, name="b.png", path="b.png", src="/files/ref/b.png",
           svg_src="/files/ref/b.svg", note_html="")
BAD = dict(IM, name="gone.png", path="gone.png", src=None, error="not found: ref:gone.png")
NOROOT = dict(IM, root=None, name="c.png", path="c.png", src=None, note="", note_html="",
              error="`c.png` has no root: prefix")
LABELS = {"reference": "Thesis", "current": "This work"}


def fig(**kw):
    base = {"id": "done", "title": "Done <x>", "status": "candidate", "key": True,
            "labels": LABELS, "reference": [IM], "candidates": [IM, SVG], "final": None,
            "current": {"mode": "candidates", "images": [IM, SVG]}, "made_by": None,
            "to_make": None, "notes": None, "problems": []}
    base.update(kw)
    return base


def run(tmp_path, calls):
    return run_node(tmp_path, DRIVER, calls)


def test_image_tiles(tmp_path):
    out = run(tmp_path, {"imageTile": [IM], "imageTile#svg": [SVG], "imageTile#bad": [BAD],
                         "imageTile#noroot": [NOROOT], "esc": ["<a href=\"x\">'&"]})
    assert 'loading="lazy"' in out["imageTile"] and 'src="/files/ref/a.png"' in out["imageTile"]
    assert "n <i>" in out["imageTile"]                        # note_html is trusted
    assert 'src="/files/ref/b.svg"' in out["imageTile#svg"]
    assert 'href="/files/ref/b.png"' in out["imageTile#svg"]  # the raster stays linked
    assert "fig-error" in out["imageTile#bad"] and "ref:gone.png" in out["imageTile#bad"]
    # A rootless path (im.root is null) must not stringify to the literal word "null" (F4).
    assert "<code>c.png</code>" in out["imageTile#noroot"]
    assert "null" not in out["imageTile#noroot"]
    assert out["esc"] == "&lt;a href=&quot;x&quot;&gt;&#39;&amp;"


def test_columns_by_mode(tmp_path):
    to_make = fig(status="to-make", current={"mode": "to-make", "images": [BAD]},
                  to_make="needs <b>data</b>", reference=[])
    final = fig(status="final", final=IM, current={"mode": "final", "images": [IM]})
    out = run(tmp_path, {"columnsHtml": [fig()], "columnsHtml#tomake": [to_make],
                         "columnsHtml#final": [final]})
    cand = out["columnsHtml"]
    assert "Thesis" in cand and "This work" in cand and "fig-grid multi" in cand
    t = out["columnsHtml#tomake"]
    assert "fig-tomake" in t and "Not made yet" in t and "needs <b>data</b>" in t
    assert "fig-error" in t and "fig-empty" in t
    assert "fig-final" in out["columnsHtml#final"]


def test_slots_and_card(tmp_path):
    slot = {"kind": "manifest", "fid": "done", "number": 4, "caption_html": "Cap <b>x</b>",
            "address": "figures/done", "figure": fig(), "open_threads": 2}
    table = {"kind": "table", "fid": "t1", "number": 2, "caption_html": "Tab"}
    missing = {"kind": "missing", "fid": "gone", "number": 1, "caption_html": "C",
               "wanted": "gone"}
    summary = {"id": "done", "title": "Done <x>", "status": "final", "key": True,
               "address": "figures/done", "problems": 1,
               "used_in": [{"address": "reviewer/05", "title": "05 Coincidences", "number": 2},
                           {"address": "reviewer/x", "title": "x", "number": "3.<i>1"}],
               "thumb": {"reference": IM, "current": None},
               "badges": [{"kind": "open-threads", "count": 3}]}
    out = run(tmp_path, {"manifestSlotHtml": [slot], "tableSlotHtml": [table],
                         "missingSlotHtml": [missing], "statusChip": [None]})
    s = out["manifestSlotHtml"]
    assert s.startswith('<figure class="figure manifest" data-fid="done" '
                        'data-address="figures/done">')
    assert "Figure 4" in s and "fig-key" in s and 'data-status="candidate"' in s
    assert 'class="fig-comment" data-address="figures/done"' in s
    assert "Cap <b>x</b>" in s and "Done &lt;x&gt;" not in s  # the title is not in the slot
    assert 'href="#/figures/done"' in s and "2 threads" in s
    assert "table-slot" in out["tableSlotHtml"] and "Table 2" in out["tableSlotHtml"]
    assert "not in the manifest" in out["missingSlotHtml"]
    assert 'data-status="none"' in out["statusChip"]
    card = run_node(tmp_path, DRIVER.replace(
        'out[name] = f[fn](...args);',
        'out[name] = fn === "figureCardHtml" ? f[fn](args[0], (a) => "#/" + a) : '
        'f[fn](...args);'), {"figureCardHtml": [summary]})["figureCardHtml"]
    assert card.startswith('<li class="fig-card" data-id="done">')
    assert 'href="#/reviewer/05"' in card and "Done &lt;x&gt;" in card
    # A LaTeX number is a string, from the .aux when there is one: text, never markup.
    assert "05 Coincidences · Fig. 2</a>" in card and "x · Fig. 3.&lt;i&gt;1</a>" in card
    assert "1 problem" in card and "3" in card and "fig-thumb-empty" in card


def test_apply_filter(tmp_path):
    driver = r"""
import fs from "fs";
const v = await import("./modules/figures/view.js");
const { items, filters } = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
console.log(JSON.stringify(filters.map((f) => {
  const r = v.applyFilter(items, f);
  return [r.placed.map((s) => s.id), r.unplaced.map((s) => s.id)];
})));
"""
    items = [{"id": "a", "status": "final", "key": True, "used_in": [{"address": "reviewer/01"}]},
             {"id": "b", "status": "to-make", "key": False, "used_in": []},
             {"id": "c", "status": "to-make", "key": True, "used_in": [{"address": "x"}]}]
    filters = [{"status": "all", "keyOnly": False}, {"status": "to-make", "keyOnly": False},
               {"status": "all", "keyOnly": True}]
    got = run_node(tmp_path, driver, {"items": items, "filters": filters})
    assert got == [[["a", "c"], ["b"]], [["c"], ["b"]], [["a", "c"], []]]
