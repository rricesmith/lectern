"""The LaTeX example project end to end: the reviewer module, threads, check, the guide, and the
browser-facing guarantees (block text the browser agrees with, math KaTeX renders)."""
import html
import re

from jsharness import run_node
from lectern.check import check_project
from lectern.cli import main
from lectern.context import load_context
from lectern.modules.reviewer.documents import html_text

MATH = re.compile(r'<span class="math" data-display="([01])">(.*?)</span>', re.DOTALL)


def test_items_badges_and_stubs(example_latex_project):
    items = load_context(example_latex_project).module("reviewer").items()
    assert [(s["id"], s["stub"]) for s in items] == [
        ("intro", False), ("method", False), ("results", False), ("discussion", True),
        ("appendix", False)]
    assert items[0]["badges"] == [{"kind": "notes", "count": 1}]
    assert items[1]["badges"] == [{"kind": "open-threads", "count": 1},
                                  {"kind": "notes", "count": 1}]


def test_blocks_carry_their_source_and_captions_their_figure(example_latex_project):
    item = load_context(example_latex_project).module("reviewer").item("method")
    first, caption = item["blocks"][:2]
    assert first["source"] == {"path": "chapters/method.tex", "line_start": 4, "line_end": 6}
    assert caption["in_figure"] == "camera-map" and caption["tag"] == "span"
    table = next(b for b in item["blocks"] if b["html"].startswith('<div class="tex-table"'))
    assert table["source"] == {"path": "chapters/method-table.tex", "line_start": 1,
                               "line_end": 16}
    (fig,) = item["figures"]
    assert (fig["kind"], fig["number"], fig["after_pid"], fig["src"]) == (
        "file", "2.1", "method-p1", "/files/project/figures/maps/sites.png")


def test_results_slots(example_latex_project):
    item = load_context(example_latex_project).module("reviewer").item("results")
    kinds = [(f["fid"], f["kind"], f["number"]) for f in item["figures"]]
    assert kinds == [("onset-map", "manifest", "3.1"), ("cover", "panels", "3.2"),
                     ("cover-compare", "panels", "3.2 (continued)"),
                     ("melt-trend", "manifest", "3.3")]
    cover, compare = item["figures"][1:3]
    assert [(p["letter"], p["src"]) for p in cover["panels"]] == [
        ("a", "/files/project/figures/sweep/a-cover.png"),
        ("b", "/files/project/figures/sweep/b-cover.png")]
    # The PDF has a PNG beside it: the browser is shown the PNG.
    assert compare["panels"][0]["src"] == "/files/project/figures/reference/cover-2019.png"
    assert item["figures"][0]["figure"]["status"] == "final"
    assert item["figures"][0]["open_threads"] == 0


def test_check_lists_what_the_example_gets_wrong_on_purpose(example_latex_project):
    assert check_project(load_context(example_latex_project)) == [
        "modules.reviewer: main.tex:24: \\include{chapters/discussion}: chapters/discussion.tex "
        "not found",
        "modules.reviewer: chapters/appendix.tex:28: \\begin{tabular}: a row has more cells "
        "than the 2 columns; shown as source",
        "modules.reviewer: chapters/appendix.tex:19: cite key 'missing_key' is in no .bib file",
        "modules.reviewer: chapters/appendix.tex:20: \\ref{sec:nowhere}: unresolved",
        "modules.reviewer: unknown command \\SI (1×, first at chapters/appendix.tex:26)",
        "modules.reviewer: unknown environment note (1×, first at chapters/appendix.tex:22)",
        "modules.reviewer: chapters/results.tex:48: figure melt-trend: missing: "
        "current/melt-trend",
    ]


def _all_blocks(ctx):
    module = ctx.module("reviewer")
    return [b for item_id in module.item_ids() for b in module.item(item_id)["blocks"]]


def test_block_text_is_what_the_browser_reads(example_latex_project):
    for block in _all_blocks(load_context(example_latex_project)):
        assert block["text"] == html_text(block["html"])
        assert "aria-hidden" not in block["html"] and "katex-mathml" not in block["html"]


KATEX_DRIVER = r"""
import fs from "fs";
import { createRequire } from "module";
const katex = createRequire(import.meta.url)("./katex.cjs");
const formulas = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const failed = [];
for (const [display, src] of formulas) {
  try { katex.renderToString(src, { displayMode: display, throwOnError: true, output: "html" }); }
  catch (e) { failed.push([src, String(e.message).slice(0, 120)]); }
}
console.log(JSON.stringify(failed));
"""


def _formulas(html_text_):
    return [(m.group(1) == "1", html.unescape(m.group(2))) for m in MATH.finditer(html_text_)]


def test_katex_renders_every_formula_of_the_example(example_latex_project, tmp_path):
    ctx = load_context(example_latex_project)
    formulas = [f for b in _all_blocks(ctx) for f in _formulas(b["html"])]
    assert len(formulas) == 3
    assert run_node(tmp_path, KATEX_DRIVER, formulas) == []


def test_katex_renders_every_rewritten_environment(tmp_path):
    from latexkit import blocks, reader
    body = "\n".join(f"\\begin{{{env}}}{src}\\end{{{env}}}" for env, src in (
        ("equation", "a=b\\label{e1}"), ("equation", "\\begin{split}a&=b\\\\c&=d\\end{split}"),
        ("align", "a&=b\\\\c&=d\\nonumber"), ("align*", "a&=b"), ("flalign", "a&=b"),
        ("gather", "a\\\\b"), ("alignat", "{2}a&=b&c&=d"), ("multline", "a\\\\b"),
        ("eqnarray", "a&=&b\\\\c&<&d"), ("displaymath", "x"), ("align", "x&=1\\tag{A}")))
    body += "\n\\[ y^2 \\] $$ z $$ $30\\textdegree$"
    rdr = reader(tmp_path / "project", body)
    formulas = [f for b in blocks(rdr) for f in _formulas(b.html)]
    assert len(formulas) == 14
    assert run_node(tmp_path / "node", KATEX_DRIVER, formulas) == []


def test_threads_carry_their_source(example_latex_project, capsys):
    ctx = load_context(example_latex_project)
    (thread,) = ctx.threads.list_threads(targets=["reviewer/method"])["threads"]
    assert thread["source"] == {"path": "chapters/method.tex", "line_start": 4, "line_end": 6}
    assert main(["--root", str(example_latex_project), "threads",
                 "--target", "reviewer/method"]) == 0
    assert "    at chapters/method.tex:4-6\n" in capsys.readouterr().out


def test_source_location_for_every_kind_of_anchor(example_latex_project):
    module = load_context(example_latex_project).module("reviewer")
    caption = {"path": "chapters/method.tex", "line_start": 11, "line_end": 11}
    assert module.source_location("method", {"pid": "method-p2", "quote": ""}) == caption
    moved = {"pid": "method-p9", "quote": "Map of the camera sites", "prefix": "",
             "suffix": ""}
    assert module.source_location("method", moved) == caption
    orphan = {"pid": "method-p2", "quote": "no such words", "prefix": "", "suffix": ""}
    assert module.source_location("method", orphan) == caption
    assert module.source_location("method", None) == {"path": "chapters/method.tex",
                                                      "line_start": 4, "line_end": 51}
    # A stub item has no lines, but its file says where it should be written.
    assert module.source_location("discussion", None) == {
        "path": "chapters/discussion.tex", "line_start": None, "line_end": None}


def test_markdown_items_give_their_file_only(example_project):
    module = load_context(example_project).module("reviewer")
    assert module.source_location("02", {"pid": "02-p1", "quote": ""}) == {
        "path": "docs/02-methods.md", "line_start": None, "line_end": None}


def test_figures_module_order_and_no_strict_misses(example_latex_project):
    ctx = load_context(example_latex_project)
    figures = ctx.module("figures")
    assert [s["id"] for s in figures.items()] == ["onset-map", "melt-trend", "archive-photo"]
    assert figures.item("onset-map")["used_in"] == [
        {"address": "reviewer/results", "title": "results Results", "number": "3.1",
         "order": 1, "strict": False}]
    assert figures.check() == []
