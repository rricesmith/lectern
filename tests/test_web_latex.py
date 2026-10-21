"""The browser half of LaTeX documents that runs without a DOM: slot builders and figure targets."""
import re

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
    assert ('<div class="fig-tile fig-error"><code>d.pdf</code> <a href="/files/p/d.pdf" '
            'target="_blank" rel="noopener">PDF with no browser-viewable SVG, PNG or JPG '
            "beside it</a></div>") in panels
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


HOSTILE = "\"><img src=x onerror=alert(1)>&'<"
HOSTILE_ESC = "&quot;&gt;&lt;img src=x onerror=alert(1)&gt;&amp;&#39;&lt;"


def test_panel_fields_are_escaped(tmp_path):
    ok = {"letter": HOSTILE, "src": HOSTILE, "name": HOSTILE, "caption_html": "",
          "error": None, "href": None, "wanted": HOSTILE}
    bad = {"letter": None, "src": None, "name": HOSTILE, "caption_html": None,
           "error": HOSTILE, "href": HOSTILE, "wanted": HOSTILE}
    slot = {"kind": "panels", "kind_of": "figure", "fid": HOSTILE, "number": HOSTILE,
            "caption_html": "", "panels": [ok, bad]}
    html = run_node(tmp_path, DRIVER, {"slots": [slot], "items": []})["html"][0]
    assert "<img src=x" not in html and "onerror=alert(1)>" not in html
    assert html.count(HOSTILE_ESC) >= 9
    assert f'data-fid="{HOSTILE_ESC}"' in html
    assert f"<b>Figure {HOSTILE_ESC}</b>" in html
    assert f"<code>{HOSTILE_ESC}</code>" in html


def test_error_panel_without_href_names_the_file(tmp_path):
    panel = {"letter": "b", "src": None, "name": "x.eps", "caption_html": None,
             "error": "no viewable sibling", "href": None, "wanted": "x.eps"}
    slot = {"kind": "panels", "kind_of": "figure", "fid": "f", "number": None,
            "caption_html": "", "panels": [panel]}
    html = run_node(tmp_path, DRIVER, {"slots": [slot], "items": []})["html"][0]
    assert '<div class="fig-tile fig-error"><code>x.eps</code> no viewable sibling</div>' in html
    assert "<a " not in html
    assert "<figcaption>(b) </figcaption>" in html
    assert "Figure" not in html      # a null number draws no "Figure" label and no caption


def test_panels_slot_with_null_number_keeps_its_caption(tmp_path):
    slot = {"kind": "panels", "kind_of": "figure", "fid": "f", "number": None,
            "caption_html": "Only text.", "panels": []}
    html = run_node(tmp_path, DRIVER, {"slots": [slot], "items": []})["html"][0]
    assert html.endswith("<figcaption>Only text.</figcaption></figure>")
    assert "<b>" not in html


def test_latex_css_leaves_figure_markup_alone():
    from lectern.modules.reviewer.module import ReviewerModule
    css = (ReviewerModule.static_dir / "view.css").read_text(encoding="utf-8")
    # `.prose h4` (0,1,1) would beat `.fig-col-title` (0,1,0) inside every slot's div.prose
    assert ".prose h4" not in css and ".prose > h4" in css
    assert "overflow-x: auto" in css.split(".prose .equation")[1].split("}")[0]
    # one hue per theme: dark overrides exist, and no literal colour is left in the rules
    assert css.count("--tc-lightgray:") == 3
    assert ".tex-color[data-color=\"red\"] { color: var(--tc-red); }" in css
    theme = (ReviewerModule.static_dir.parent.parent.parent / "web" / "theme.css"
             ).read_text(encoding="utf-8")
    assert '.card .count[data-kind="notes"]::before' in theme


def test_an_equation_keeps_one_margin():
    """`.prose .equation` scrolls sideways, so it is a block formatting context and the margins
    of the display math inside it no longer collapse into its own: they are zeroed there."""
    from lectern.modules.reviewer.module import ReviewerModule
    css = (ReviewerModule.static_dir / "view.css").read_text(encoding="utf-8")
    inner = re.search(r'\.prose \.equation > \.math\[data-display="1"\],\s*'
                      r"\.prose \.equation \.katex-display\s*\{([^}]*)\}", css)
    assert inner is not None and inner.group(1).strip() == "margin: 0;"
    outer = css.split(".prose .equation {")[1].split("}")[0]
    assert "margin: 1em 0;" in outer and "padding: 4px 0;" in outer
    assert "pre.tex-raw" not in css                   # a pre is a block already
