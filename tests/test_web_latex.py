"""The browser half of P4 that runs without a DOM: slot builders and figure targets."""
from jsharness import run_node

DRIVER = r"""
import fs from "fs";
const v = await import("./modules/reviewer/view.js");
const f = await import("./web/figure.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
console.log(JSON.stringify({
  html: input.slots.map((s) => v.figureHtml(s)),
  targets: v.figureTargets(input.items),
  label: [f.slotLabel("Figure", null), f.slotLabel("Figure", "3.2"), f.slotLabel("Table", 4)],
}));
"""

PANELS = {"kind": "panels", "kind_of": "figure", "fid": "cover", "number": "3.2",
          "caption_html": '<span class="caption-text" data-pid="r-p4">Both.</span>',
          "panels": [{"letter": "a", "src": "/files/p/a.png", "name": "a.png",
                      "caption_html": "Left.", "error": None, "href": None, "wanted": "a"},
                     {"letter": None, "src": None, "name": "d.pdf", "caption_html": None,
                      "error": "PDF with no browser-viewable SVG, PNG or JPG beside it",
                      "href": "/files/p/d.pdf", "wanted": "d.pdf"}]}
UNNUMBERED = {"kind": "file", "kind_of": "figure", "fid": "logo", "number": None,
              "src": "/files/p/logo.png", "caption_html": "", "parsed": True}


def test_slot_builders(tmp_path):
    manifest = {"kind": "manifest", "fid": "m", "number": "1.1", "address": "figures/m",
                "caption_html": "", "open_threads": 0,
                "figure": {"id": "m", "title": "M", "status": "final", "key": False,
                           "labels": {"reference": "Reference", "current": "Current"},
                           "reference": [], "current": {"mode": "to-make", "images": []},
                           "to_make": None}}
    items = [{"address": "reviewer/r", "id": "r", "title": "R", "figures": [manifest]}]
    got = run_node(tmp_path, DRIVER, {"slots": [PANELS, UNNUMBERED, manifest],
                                      "items": items})
    panels, unnumbered, manifest_html = got["html"]
    assert panels.startswith('<figure class="figure panels" data-fid="cover">'
                             '<div class="panel-grid multi">')
    assert '<img loading="lazy" src="/files/p/a.png" alt="a.png">' in panels
    assert "<figcaption>(a) Left.</figcaption>" in panels
    assert ('<div class="fig-tile fig-error"><a href="/files/p/d.pdf" target="_blank" '
            'rel="noopener">PDF with no browser-viewable SVG, PNG or JPG beside it</a></div>') \
        in panels
    assert panels.endswith("<figcaption><b>Figure 3.2</b> "
                           '<span class="caption-text" data-pid="r-p4">Both.</span>'
                           "</figcaption></figure>")
    assert "figcaption" not in unnumbered and "Figure" not in unnumbered
    assert '<b class="fig-num">Figure 1.1</b>' in manifest_html
    assert got["targets"][1] == {"address": "figures/m", "title": "Figure 1.1: M"}
    assert got["label"] == ["Figure", "Figure 3.2", "Table 4"]


def test_view_handles_latex_blocks_and_refs():
    from lectern.modules.reviewer.module import ReviewerModule
    js = (ReviewerModule.static_dir / "view.js").read_text(encoding="utf-8")
    for needed in ("b.in_figure", "f.at_start", "wireRefs(doc)", "scrollToCenter(target)",
                   "flash(target)", 'kind === "notes"'):
        assert needed in js, needed
    assert "scrollIntoView" not in js
    css = (ReviewerModule.static_dir / "view.css").read_text(encoding="utf-8")
    for selector in (".tex-raw", ".tex-note", ".tex-env::before", ".equation", "a.ref",
                     ".panel-grid", '.tex-color[data-color="red"]', ".figure.flash"):
        assert selector in css, selector
