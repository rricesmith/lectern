"""The LaTeX example project end to end: the reviewer module, threads, check, the guide, and the
browser-facing guarantees (block text the browser agrees with, math KaTeX renders)."""
import html
import re

from jsharness import run_node
from latexkit import unbalanced
from lectern.check import check_project
from lectern.cli import main
from lectern.context import load_context
from lectern.modules.reviewer import documents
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


def test_a_stub_without_a_meta_title_is_titled_from_its_file_name(example_latex_project):
    """The list and the page agree on a stub's title."""
    status = example_latex_project / "status.md"
    status.write_text("\n".join(line for line in status.read_text(encoding="utf-8").split("\n")
                                if not line.startswith("| discussion")), encoding="utf-8")
    module = load_context(example_latex_project).module("reviewer")
    listed = next(s for s in module.items() if s["id"] == "discussion")
    page = module.item("discussion")
    assert (listed["title"], listed["stub"]) == ("Discussion", True)
    assert (page["title"], page["stub"]) == ("Discussion", True)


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


def test_the_appendix_covers_the_remaining_block_rows(example_latex_project):
    """Headings at three levels with labels, a run-in \\paragraph, a
    quote, a center (its content an ordinary paragraph), an enumerate and a listing."""
    blocks = load_context(example_latex_project).module("reviewer").item("appendix")["blocks"]
    assert [b["tag"] for b in blocks] == [
        "p", "dl", "p", "pre", "p", "div", "p", "div",
        "h2", "p", "h3", "p", "blockquote", "h4", "p", "ol", "p", "pre"]
    assert [b["text"] for b in blocks if b["tag"] in ("h2", "h3", "h4")] == [
        "A.1 Camera housings", "A.1.1 Mounting", "Checks after mounting"]
    assert blocks[11]["html"].startswith(
        '<p data-pid="appendix-p12"><b>Height.</b> The housing is bolted')
    assert blocks[14]["text"] == ("A housing that moves in the wind is fixed again on the "
                                  "next visit.")
    assert blocks[17]["source"] == {"path": "chapters/appendix.tex", "line_start": 63,
                                    "line_end": 66}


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


def _set_final(project, final: str) -> None:
    manifest = project / "figures" / "manifest.md"
    text = manifest.read_text(encoding="utf-8")
    assert "**Final:** `figures:current/onset-map.png`" in text
    manifest.write_text(text.replace("**Final:** `figures:current/onset-map.png`",
                                     f"**Final:** `{final}`"), encoding="utf-8")


def test_check_reports_a_figure_that_typesets_another_file_than_its_final(
        example_latex_project):
    _set_final(example_latex_project, "figures:reference/onset-map-2019.png")
    problems = check_project(load_context(example_latex_project))
    assert [p for p in problems if "Final" in p] == [
        "modules.reviewer: chapters/results.tex:8: figure onset-map includes current/onset-map "
        "but its manifest Final is figures:reference/onset-map-2019.png"]


def test_one_image_reached_through_two_roots_is_not_a_mismatch(example_latex_project):
    """The comparison is by resolved file: the document reaches the image as
    figures:current/onset-map.png, the manifest as current:onset-map.png."""
    config = example_latex_project / "lectern.toml"
    config.write_text(config.read_text(encoding="utf-8").replace(
        'figures = "figures"\n', 'figures = "figures"\ncurrent = "figures/current"\n'),
        encoding="utf-8")
    _set_final(example_latex_project, "current:onset-map.png")
    ctx = load_context(example_latex_project)
    final = ctx.module("figures").lookup()("onset-map")["final"]
    assert (final["root"], final["path"]) == ("current", "onset-map.png") and final["src"]
    assert not [p for p in check_project(ctx) if "Final" in p]


def _all_blocks(ctx):
    module = ctx.module("reviewer")
    return [b for item_id in module.item_ids() for b in module.item(item_id)["blocks"]]


def test_block_text_is_what_the_browser_reads(example_latex_project):
    for block in _all_blocks(load_context(example_latex_project)):
        assert block["text"] == html_text(block["html"])
        assert "aria-hidden" not in block["html"] and "katex-mathml" not in block["html"]


def test_block_html_is_balanced(example_latex_project):
    """Every tag a block opens is closed inside it: a browser carries an open `<b>` or `<i>`
    into every later block of the page."""
    for block in _all_blocks(load_context(example_latex_project)):
        assert unbalanced(block["html"]) == [], block["pid"]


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
    assert thread["source"] == {"path": "chapters/method.tex", "line_start": 4, "line_end": 6,
                                "status": "exact"}
    assert main(["--root", str(example_latex_project), "threads",
                 "--target", "reviewer/method"]) == 0
    assert "    at chapters/method.tex:4-6\n" in capsys.readouterr().out


def test_threads_text_output_at_line_forms(example_latex_project, example_project, capsys,
                                           monkeypatch):
    """`lectern threads` prints `at <path>:<start>-<end>`, `at <path>:<line>` for a one-line
    source, `at <path>` when the lines are null, and no `at` line without a source."""
    ctx = load_context(example_latex_project)
    ctx.threads.create("reviewer/method", text="Is the lake named?", author="AB",
                       sha=ctx.threads.target("reviewer/method")["sha"],
                       anchor={"pid": "method-p2", "quote": ""})
    assert main(["--root", str(example_latex_project), "threads",
                 "--target", "reviewer/method"]) == 0
    lines = capsys.readouterr().out.split("\n")
    assert [line for line in lines if line.startswith("    at ")] == [
        "    at chapters/method.tex:4-6", "    at chapters/method.tex:11"]
    # The example's threads on 01 have no anchors: each is the whole item, its blocks' lines.
    args = ["--root", str(example_project), "threads", "--target", "reviewer/01",
            "--target", "reviewer/04"]
    assert main(args) == 0
    lines = capsys.readouterr().out.split("\n")
    assert [line for line in lines if line.startswith("    at ")] == [
        "    at docs/01-overview.md:8-16"] * 3
    stub = next(i for i, line in enumerate(lines) if line.startswith("reviewer/04#0 "))
    assert not lines[stub + 1].startswith("    at ")   # a meta-only item: no source
    # A document none of whose blocks could be placed is its file alone.
    monkeypatch.setattr(documents, "align", lambda *a: [])
    assert main(args) == 0
    lines = capsys.readouterr().out.split("\n")
    assert [line for line in lines if line.startswith("    at ")] == [
        "    at docs/01-overview.md"] * 3


def test_threads_text_output_says_when_a_location_is_not_certain(example_latex_project,
                                                                 capsys):
    path = example_latex_project / "reviews" / "reviewer" / "method.md"
    path.write_text(path.read_text(encoding="utf-8") + (
        '\n## Old whole-paragraph anchor\n'
        '<!-- anchor: {"pid": "method-p2", "quote": "", "prefix": "", "suffix": ""} -->\n\n'
        "**AB:** One.\n"
        '\n## Text found nowhere\n'
        '<!-- anchor: {"pid": "method-p2", "quote": "xyzzy plugh qwzx", "prefix": "", '
        '"suffix": ""} -->\n\n'
        "**AB:** Two.\n"), encoding="utf-8")
    assert main(["--root", str(example_latex_project), "threads",
                 "--target", "reviewer/method"]) == 0
    lines = [line for line in capsys.readouterr().out.split("\n") if line.startswith("    at ")]
    assert lines == ["    at chapters/method.tex:4-6",
                     "    at chapters/method.tex:11  (best guess)",
                     "    at chapters/method.tex:4-51  (text not found)"]


def test_a_malformed_anchor_never_breaks_the_listing(example_latex_project):
    """A hand-edited anchor of the wrong shape locates nothing (source null); the other
    threads, and every command that lists threads, carry on."""
    path = example_latex_project / "reviews" / "reviewer" / "method.md"
    path.write_text(path.read_text(encoding="utf-8") + (
        '\n## A number for a quote\n<!-- anchor: {"pid": "method-p1", "quote": 5} -->\n\n'
        "**AB:** One.\n"
        '\n## A list for a pid\n<!-- anchor: {"pid": ["method-p1"], "quote": "camera"} -->\n\n'
        "**AB:** Two.\n"), encoding="utf-8")
    ctx = load_context(example_latex_project)
    threads = ctx.threads.list_threads(targets=["reviewer/method"])["threads"]
    assert [t["source"] for t in threads] == [
        {"path": "chapters/method.tex", "line_start": 4, "line_end": 6, "status": "exact"},
        None, None]
    assert threads[1]["anchor"] == {"pid": "method-p1", "quote": 5}   # shown as written
    assert len(ctx.threads.list_threads()["threads"]) == 3
    root = str(example_latex_project)
    assert main(["--root", root, "threads"]) == 0
    assert main(["--root", root, "status"]) == 0


def test_source_location_for_every_kind_of_anchor(example_latex_project):
    module = load_context(example_latex_project).module("reviewer")
    caption = {"path": "chapters/method.tex", "line_start": 11, "line_end": 11}
    whole = {"path": "chapters/method.tex", "line_start": 4, "line_end": 51}
    # An old whole-block anchor is placed by its pid: a best guess.
    assert module.source_location("method", {"pid": "method-p2", "quote": ""}) == \
        dict(caption, status="approximate")
    moved = {"pid": "method-p9", "quote": "Map of the camera sites", "prefix": "",
             "suffix": ""}
    assert module.source_location("method", moved) == dict(caption, status="exact")
    snapshot = module.item("method")["blocks"][1]["text"]
    by_text = {"pid": "method-p9", "quote": "", "snapshot": snapshot}
    assert module.source_location("method", by_text) == dict(caption, status="block")
    # Found nowhere: the whole item, never the block its pid happens to name now.
    orphan = {"pid": "method-p2", "quote": "no such words", "prefix": "", "suffix": ""}
    assert module.source_location("method", orphan) == dict(whole, status="orphan")
    assert module.source_location("method", None) == dict(whole, status=None)
    # A stub item has no lines, but its file says where it should be written.
    assert module.source_location("discussion", None) == {
        "path": "chapters/discussion.tex", "line_start": None, "line_end": None, "status": None}


def test_whole_item_source_never_mixes_files(example_latex_project):
    """An item whose own file holds no blocks (they all come from its \\input files) is its
    file with null lines, never one file's name with another file's lines."""
    chapters = example_latex_project / "chapters"
    (chapters / "intro.tex").write_text(
        "\\chapter{Introduction}\n\\label{ch:intro}\n\n\\input{chapters/intro-a}\n"
        "\\input{chapters/intro-b}\n", encoding="utf-8")
    (chapters / "intro-a.tex").write_text(
        "First file, first paragraph.\n\nFirst file, second paragraph,\nwhich runs on.\n",
        encoding="utf-8")
    (chapters / "intro-b.tex").write_text(
        "\n" * 20 + "Second file, a paragraph far down,\nat lines 21-22.\n", encoding="utf-8")
    module = load_context(example_latex_project).module("reviewer")
    assert [b["source"] for b in module.item("intro")["blocks"]] == [
        {"path": "chapters/intro-a.tex", "line_start": 1, "line_end": 1},
        {"path": "chapters/intro-a.tex", "line_start": 3, "line_end": 4},
        {"path": "chapters/intro-b.tex", "line_start": 21, "line_end": 22}]
    assert module.source_location("intro", None) == {
        "path": "chapters/intro.tex", "line_start": None, "line_end": None, "status": None}
    # A pid still finds its own block in whichever file holds it.
    assert module.source_location("intro", {"pid": "intro-p3", "quote": ""}) == {
        "path": "chapters/intro-b.tex", "line_start": 21, "line_end": 22,
        "status": "approximate"}


def test_markdown_items_give_their_block_lines(example_project):
    module = load_context(example_project).module("reviewer")
    assert module.source_location("02", {"pid": "02-p1", "quote": ""}) == {
        "path": "docs/02-methods.md", "line_start": 3, "line_end": 3, "status": "approximate"}


def test_figures_module_order_and_no_strict_misses(example_latex_project):
    ctx = load_context(example_latex_project)
    figures = ctx.module("figures")
    assert [s["id"] for s in figures.items()] == ["onset-map", "melt-trend", "archive-photo"]
    assert figures.item("onset-map")["used_in"] == [
        {"address": "reviewer/results", "title": "results Results", "number": "3.1",
         "order": 1, "strict": False}]
    assert figures.check() == []
