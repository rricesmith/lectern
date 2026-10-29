import json
import re
from html.parser import HTMLParser

from helpers import raw_request, running_server
from jsharness import REVIEWER_STATIC, run_node
from lectern.context import load_context

FAKE_DOM = r"""
const NodeFilter = { SHOW_ELEMENT: 1, SHOW_TEXT: 4, FILTER_ACCEPT: 1, FILTER_REJECT: 2, FILTER_SKIP: 3 };
function TextNode(value, parent) { this.nodeType = 3; this.nodeValue = value; this.parentNode = parent || null; this.childNodes = []; }
function ElementNode(tag, attrs, parent) {
  this.nodeType = 1; this.tagName = String(tag).toUpperCase(); this._attrs = attrs || {};
  this.parentNode = parent || null; this.childNodes = [];
  const self = this;
  this.classList = { contains: (c) => (self._attrs["class"] || "").split(/\s+/).indexOf(c) !== -1 };
}
ElementNode.prototype.hasAttribute = function (n) { return Object.prototype.hasOwnProperty.call(this._attrs, n); };
ElementNode.prototype.getAttribute = function (n) { return this.hasAttribute(n) ? this._attrs[n] : null; };
function matches(node, sel) {
  let m;
  if ((m = /^\[([a-zA-Z-]+)\]$/.exec(sel))) return node.hasAttribute(m[1]);
  if ((m = /^([a-zA-Z0-9]+)\.([a-zA-Z0-9_-]+)$/.exec(sel))) return node.tagName === m[1].toUpperCase() && node.classList.contains(m[2]);
  if ((m = /^\.([a-zA-Z0-9_-]+)$/.exec(sel))) return node.classList.contains(m[1]);
  return node.tagName === sel.toUpperCase();
}
ElementNode.prototype.closest = function (sel) {
  for (let n = this; n; n = n.parentNode) if (n.nodeType === 1 && matches(n, sel)) return n;
  return null;
};
Object.defineProperty(ElementNode.prototype, "dataset", { get() {
  const ds = {};
  for (const k of Object.keys(this._attrs)) {
    if (k.startsWith("data-")) ds[k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = this._attrs[k];
  }
  return ds;
} });
const byId = {};
function build(json, parent) {
  if (json.text !== undefined) { const t = new TextNode(json.text, parent); if (json.id) byId[json.id] = t; return t; }
  const el = new ElementNode(json.tag, json.attrs, parent);
  el.childNodes = (json.children || []).map((c) => build(c, el));
  return el;
}
/* The WHATWG TreeWalker filter algorithm, restricted to what blockText() needs. */
function createTreeWalker(root, whatToShow, filter) {
  const accept = filter && typeof filter.acceptNode === "function" ? filter.acceptNode : null;
  const verdict = (node) => {
    const mask = node.nodeType === 1 ? NodeFilter.SHOW_ELEMENT : NodeFilter.SHOW_TEXT;
    if ((whatToShow & mask) === 0) return NodeFilter.FILTER_SKIP;
    return accept ? accept(node) : NodeFilter.FILTER_ACCEPT;
  };
  const out = [];
  (function walk(node) {
    const v = verdict(node);
    if (v === NodeFilter.FILTER_ACCEPT) out.push(node);
    if (v === NodeFilter.FILTER_REJECT) return;
    node.childNodes.forEach(walk);
  })(root);
  let i = 0;
  return { nextNode: () => (i < out.length ? out[i++] : null) };
}
globalThis.NodeFilter = NodeFilter;
globalThis.document = { createTreeWalker };
"""

KATEX_RENDER = """
import fs from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const katex = require("./katex.cjs");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const out = {};
for (const [name, opts] of Object.entries(input.modes)) {
  out[name] = katex.renderToString(input.latex, Object.assign({ throwOnError: false }, opts));
}
process.stdout.write(JSON.stringify(out));
"""

BLOCK_TEXT = """
import fs from "node:fs";
""" + FAKE_DOM + """
const { blockText } = await import("./web/text.js");
const { makeAnchor } = await import("./web/anchors.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const out = {};
for (const [name, json] of Object.entries(input.paragraphs)) {
  const text = blockText(build(json, null)).text;
  out[name] = { text, anchor: makeAnchor("03-p9", text, input.probe[0], input.probe[1]) };
}
process.stdout.write(JSON.stringify(out));
"""

SAFE_HREF = """
import fs from "node:fs";
""" + FAKE_DOM + """
const { isSafeLinkHref } = await import("./modules/reviewer/view.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const out = {};
for (const [name, href] of Object.entries(input)) out[name] = isSafeLinkHref(href);
process.stdout.write(JSON.stringify(out));
"""

SELECTION = """
import fs from "node:fs";
""" + FAKE_DOM + """
const { anchorFromSelection } = await import("./web/text.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const out = {};
for (const [name, sc] of Object.entries(input)) {
  const section = new ElementNode("section", { class: "doc-item", "data-address": "reviewer/03" }, null);
  const p = build(sc.paragraph, section);
  section.childNodes = [p];
  const start = byId[sc.start[0]], end = byId[sc.end[0]];
  const range = { startContainer: start, startOffset: sc.start[1], endContainer: end, endOffset: sc.end[1] };
  const sel = { isCollapsed: false, anchorNode: start, getRangeAt: () => range };
  const r = anchorFromSelection(sel);
  out[name] = r ? { anchor: r.anchor, key: r.key } : null;
}
process.stdout.write(JSON.stringify(out));
"""


class _Tree(HTMLParser):
    """KaTeX's renderToString() output -> the JSON tree the fake DOM builds from."""
    VOID = {"br", "hr", "img", "input", "meta", "link", "path", "line"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.roots, self.stack = [], []

    def _add(self, node):
        (self.stack[-1]["children"] if self.stack else self.roots).append(node)

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "children": []}
        self._add(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._add({"tag": tag, "attrs": dict(attrs), "children": []})

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1]["tag"] == tag:
            self.stack.pop()

    def handle_data(self, data):
        if data:
            self._add({"text": data})


def tree(html):
    t = _Tree()
    t.feed(html)
    t.close()
    return t.roots


def paragraph(math_children):
    return {"tag": "p", "attrs": {"data-pid": "03-p9"}, "children": [
        {"text": "Some prose right before "},
        {"tag": "span", "attrs": {"class": "math", "data-display": "0"},
         "children": math_children},
        {"text": " and prose right after."}]}


def test_block_text_ignores_math_in_every_rendering(tmp_path):
    rendered = run_node(tmp_path / "k", KATEX_RENDER,
                        {"latex": "m_{x}", "modes": {"shipped": {"output": "html"}, "dual": {}}})
    removed = {"tag": "p", "attrs": {"data-pid": "03-p9"}, "children": [
        {"text": "Some prose right before "}, {"text": " and prose right after."}]}
    paragraphs = {"removed": removed,
                  "shipped": paragraph(tree(rendered["shipped"])),
                  "dual": paragraph(tree(rendered["dual"])),
                  "unrendered": paragraph([{"text": "m_{x}"}])}
    base = "Some prose right before  and prose right after."
    probe = [base.index("prose right after"), base.index("prose right after") + 17]
    out = run_node(tmp_path / "b", BLOCK_TEXT, {"paragraphs": paragraphs, "probe": probe})
    for name in ("removed", "shipped", "dual", "unrendered"):
        assert out[name]["text"] == base, name
        for pollutant in ("katex-mathml", "annotation", "x-tex", "m_{x}"):
            assert pollutant not in out[name]["text"]
        assert out[name]["anchor"] == out["removed"]["anchor"]


def test_selection_anchoring(tmp_path):
    dup = "the rate rises. Then the rate rises again."
    second = dup.rindex("the rate rises")
    math_para = {"tag": "p", "attrs": {"data-pid": "03-p9"}, "children": [
        {"text": "Some prose right before ", "id": "before"},
        {"tag": "span", "attrs": {"class": "math"}, "children": [
            {"tag": "span", "attrs": {"class": "katex-html", "aria-hidden": "true"},
             "children": [{"text": "m_{x}", "id": "math"}]}]},
        {"text": " and prose right after.", "id": "after"}]}
    scenarios = {
        "repeated-phrase": {"paragraph": {"tag": "p", "attrs": {"data-pid": "03-p9"},
                                          "children": [{"text": dup, "id": "only"}]},
                            "start": ["only", second], "end": ["only", second + 14]},
        "math-only": {"paragraph": math_para, "start": ["math", 0], "end": ["math", 5]},
        "starts-in-math": {"paragraph": math_para, "start": ["math", 0], "end": ["after", 5]},
        "spans-math": {"paragraph": math_para, "start": ["before", 5], "end": ["after", 10]},
    }
    out = run_node(tmp_path, SELECTION, scenarios)
    rep = out["repeated-phrase"]
    assert rep["anchor"]["quote"] == "the rate rises"
    assert "Then " in rep["anchor"]["prefix"]
    assert rep["key"] == [9, second]
    # Every anchor carries the block's text as its snapshot, math excluded as everywhere.
    assert rep["anchor"]["snapshot"] == dup
    math_text = "Some prose right before  and prose right after."
    for name in ("math-only", "starts-in-math"):
        assert out[name]["anchor"] == {"pid": "03-p9", "quote": "", "prefix": "", "suffix": "",
                                       "snapshot": math_text}
        assert out[name]["key"] == [9, -1]
    spans = out["spans-math"]["anchor"]["quote"]
    assert spans == "prose right before  and prose"
    assert "m_{x}" not in spans
    assert out["spans-math"]["anchor"]["snapshot"] == math_text


def test_meta_link_href_safety(tmp_path):
    cases = {
        "relative": "figures/rate-bands.png",
        "root-relative": "/files/project/questions.md#q-1",
        "http": "http://example.org/x",
        "https": "https://example.org/x",
        "https-mixed-case": "HTTPS://example.org/x",
        "javascript": "javascript:alert(1)",
        "javascript-tab-bypass": "java\tscript:alert(1)",
        "javascript-newline-bypass": "java\nscript:alert(1)",
        "data": "data:text/html,<script>alert(1)</script>",
        "vbscript": "vbscript:msgbox(1)",
        "not-a-string": None,
    }
    out = run_node(tmp_path, SAFE_HREF, cases)
    assert out["relative"] is True
    assert out["root-relative"] is True
    assert out["http"] is True
    assert out["https"] is True
    assert out["https-mixed-case"] is True
    assert out["javascript"] is False
    assert out["javascript-tab-bypass"] is False
    assert out["javascript-newline-bypass"] is False
    assert out["data"] is False
    assert out["vbscript"] is False
    assert out["not-a-string"] is False


def test_view_contract_and_styles():
    js = (REVIEWER_STATIC / "view.js").read_text(encoding="utf-8")
    for member in ("async render(", "threadTargets(", "locate(", "orderKey(",
                   "selectionAnchor(", "reveal(", "isSafeLinkHref("):
        assert member in js, member
    assert "export default view" in js
    assert js.count("isSafeLinkHref(") >= 2, "isSafeLinkHref must be defined AND used"
    css = (REVIEWER_STATIC / "view.css").read_text(encoding="utf-8")
    panes = re.search(r"\.reviewer \.toc, \.reviewer \.doc \{([^}]*)\}", css)
    assert panes and "overflow-y: auto" in panes.group(1)
    assert "@media (max-width: 760px)" in css


def test_figure_targets_interleave_and_dedupe(tmp_path):
    driver = r"""
import fs from "fs";
const v = await import("./modules/reviewer/view.js");
const items = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
console.log(JSON.stringify(v.figureTargets(items)));
"""
    fig = lambda fid, n: {"kind": "manifest", "fid": fid, "number": n,
                          "address": f"figures/{fid}", "figure": {"title": fid.upper()}}
    items = [{"address": "reviewer/01", "id": "01", "title": "One",
              "figures": [fig("a", 1), {"kind": "table", "fid": "t", "number": 1}]},
             {"address": "reviewer/02", "id": "02", "title": "Two",
              "figures": [fig("a", 1), fig("b", 2)]}]
    got = run_node(tmp_path, driver, items)
    assert got == [
        {"address": "reviewer/01", "title": "01 One"},
        {"address": "figures/a", "title": "Figure 1: A"},
        {"address": "reviewer/02", "title": "02 Two"},
        {"address": "figures/b", "title": "Figure 2: B"},
    ]


def test_figure_html_captions_a_table_slot_as_table_n(tmp_path):
    # A table entry that resolves its own path comes back as a "file"/"gallery" slot with
    # kind_of "table"; the caption must read "Table N", not "Figure N". A figure slot (kind_of
    # "figure") is unaffected.
    driver = r"""
import fs from "fs";
const v = await import("./modules/reviewer/view.js");
const slots = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
console.log(JSON.stringify(slots.map((s) => v.figureHtml(s))));
"""
    slots = [
        {"kind": "file", "kind_of": "table", "fid": "t1", "number": 3, "src": "/files/a.png",
         "caption_html": "cap", "parsed": True},
        {"kind": "gallery", "kind_of": "table", "fid": "t2", "number": 4, "images": [],
         "caption_html": "cap", "parsed": True},
        {"kind": "placeholder", "kind_of": "table", "fid": "t3", "number": 5, "wanted": "x",
         "caption_html": "cap", "parsed": True},
        {"kind": "file", "kind_of": "figure", "fid": "f1", "number": 1, "src": "/files/b.png",
         "caption_html": "cap", "parsed": True},
    ]
    got = run_node(tmp_path, driver, slots)
    assert "Table 3" in got[0] and "Figure 3" not in got[0]
    assert "Table 4" in got[1] and "Figure 4" not in got[1]
    assert "Table 5" in got[2] and "Figure 5" not in got[2]
    assert "Figure 1" in got[3] and "Table 1" not in got[3]


def test_view_assets_are_served(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        for name, ctype in (("view.js", "text/javascript"), ("view.css", "text/css")):
            status, headers, _ = raw_request(port, "GET", "/modules/reviewer/" + name)
            assert status == 200 and headers["Content-Type"].startswith(ctype)
        assert raw_request(port, "GET", "/modules/reviewer/text.js")[0] == 404
        status, headers, _ = raw_request(port, "GET", "/web/text.js")
        assert status == 200 and headers["Content-Type"].startswith("text/javascript")
