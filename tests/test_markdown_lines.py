"""Source lines for markdown blocks: every block of the markdown reader names the lines of the
file it was rendered from, exactly, or none at all."""
import random
import re
from pathlib import Path
from types import SimpleNamespace

import markdown
import pytest

from lectern.context import load_context
from lectern.modules.reviewer import documents
from lectern.modules.reviewer.documents import (
    RE_COMMENT, MarkdownDocuments, _prepare, _Tagger, _title, split_sections)
from lectern.modules.reviewer.lines import Tracked, chunks, split_group, widen
from lectern.modules.reviewer.protect import protect, restore
from lectern.modules.reviewer.references import link_references

OPTIONS = {"documents": "docs/*.md", "id_pattern": "^(?P<id>\\d{2})-",
           "drop_headings": ["Notes to self"]}


def reader(root):
    return MarkdownDocuments(SimpleNamespace(root=root), dict(OPTIONS), "modules.reviewer")


def load(tmp_path, text, newline="\n", bom=False):
    """The blocks of `text` written as docs/01-doc.md: {pid: (line_start, line_end, tag)}."""
    d = tmp_path / "docs"
    d.mkdir(exist_ok=True)
    path = d / "01-doc.md"
    data = text.replace("\n", newline).encode("utf-8")
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + data)
    r = reader(tmp_path)
    doc = r.load(r.entries()[0])
    return {b.pid: (b.source["line_start"], b.source["line_end"], b.tag) for b in doc.blocks}


def spans(tmp_path, text, **kw):
    return [v[:2] for v in load(tmp_path, text, **kw).values()]


# -- one test per construct ------------------------------------------------------------------

def test_paragraphs_after_front_matter_and_title(tmp_path):
    text = "---\nstatus: draft\n---\n# Title\n\nFirst para\nwraps here.\n\nSecond.\n"
    assert spans(tmp_path, text) == [(6, 7), (9, 9)]


def test_comments_before_and_inside_paragraphs(tmp_path):
    text = ("<!-- one line -->\nFirst para.\n\n<!-- a comment\nover two lines -->\n\n"
            "Second <!-- inside\nit --> para.\n\nThird.\n")
    # A comment on lines of its own belongs to no block; one inside a paragraph widens it to
    # the comment's last line.
    assert spans(tmp_path, text) == [(2, 2), (7, 8), (10, 10)]


def test_a_comment_after_text_on_the_last_line_widens_the_span(tmp_path):
    text = "Para text <!-- starts here\nends here -->\n\nNext.\n"
    assert spans(tmp_path, text) == [(1, 2), (4, 4)]


def test_figure_list_captions_get_their_entry_lines(tmp_path):
    text = ("# T\n\nBody.\n\n## Figures\n\n- **Figure a** (`a.png`) — Caption a,\n"
            "  continued here.\n- **Table t** — Caption t.\n\n## Later\n\nAfter.\n")
    got = load(tmp_path, text)
    assert got["01-p1"][:2] == (3, 3)
    assert got["01-fig1"][:2] == (7, 8)
    assert got["01-tab1"][:2] == (9, 9)
    assert got["01-p2"][:2] == (11, 11) and got["01-p2"][2] == "h2"
    assert got["01-p3"][:2] == (13, 13)


def test_dropped_sections_leave_no_lines(tmp_path):
    text = "Before.\n\n## Notes to self\n\nPrivate.\n\n## Kept\n\nAfter.\n"
    assert spans(tmp_path, text) == [(1, 1), (7, 7), (9, 9)]


def test_display_math_spanning_lines_and_a_blank_line(tmp_path):
    text = "Intro.\n\n$$\nE = mc^2\n$$\n\n$$\na = b\n\nc = d\n$$\n\nAfter.\n"
    assert spans(tmp_path, text) == [(1, 1), (3, 5), (7, 11), (13, 13)]


def test_tight_and_loose_lists(tmp_path):
    text = "- a\n- b\n\nPara.\n\n- c\n\n- d\n\n- e\n\nEnd.\n"
    got = load(tmp_path, text)
    assert [v for v in got.values()] == [(1, 2, "ul"), (4, 4, "p"), (6, 10, "ul"),
                                         (12, 12, "p")]


def test_a_list_item_with_a_continuation_paragraph(tmp_path):
    text = "- item one\n\n    more of item one\n\n- item two\n\nAfter.\n"
    got = load(tmp_path, text)
    assert list(got.values()) == [(1, 5, "ul"), (7, 7, "p")]


def test_indented_code_with_a_blank_line(tmp_path):
    text = "Para.\n\n    code one\n\n    code two\n\nAfter.\n"
    got = load(tmp_path, text)
    assert list(got.values()) == [(1, 1, "p"), (3, 5, "pre"), (7, 7, "p")]


def test_a_heading_directly_above_a_paragraph_is_split(tmp_path):
    text = "## Heading\nText right under it.\nAnd more.\n\nNext.\n"
    got = load(tmp_path, text)
    assert list(got.values()) == [(1, 1, "h2"), (2, 3, "p"), (5, 5, "p")]


def test_setext_headings(tmp_path):
    # Python-Markdown reads a setext heading only at the start of a block: the first run is
    # one paragraph, underline and all.
    text = "Para line\nHeading\n=======\n\nAnother\n-------\n\nEnd.\n"
    got = load(tmp_path, text)
    assert list(got.values()) == [(1, 3, "p"), (5, 6, "h2"), (8, 8, "p")]


def test_a_table(tmp_path):
    text = "Para.\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nAfter.\n"
    got = load(tmp_path, text)
    assert list(got.values()) == [(1, 1, "p"), (3, 5, "table"), (7, 7, "p")]


def test_a_reference_definition_renders_no_block(tmp_path):
    text = "See [the site][s] here.\n\n[s]: https://example.org\n\nAfter.\n"
    got = load(tmp_path, text)
    assert list(got.values()) == [(1, 1, "p"), (5, 5, "p")]


def test_raw_html_blocks(tmp_path):
    text = "Para.\n\n<div class=\"note\">\n\nInside.\n\n</div>\n\nAfter.\n"
    got = load(tmp_path, text)
    assert got["01-p1"] == (1, 1, "p")
    assert list(got.values())[-1] == (9, 9, "p")
    # Every block in between holds the HTML block's lines and nothing else.
    for start, end, _tag in list(got.values())[1:-1]:
        assert 3 <= start <= end <= 7


def test_a_rule_and_a_lone_rule_line(tmp_path):
    text = "Para.\n\n---\n\nAfter.\n\n***\n"
    got = load(tmp_path, text)
    assert list(got.values()) == [(1, 1, "p"), (3, 3, "hr"), (5, 5, "p"), (7, 7, "hr")]


@pytest.mark.parametrize("newline,bom", [("\r\n", False), ("\n", True), ("\r\n", True)])
def test_crlf_and_bom_files_count_the_same_lines(tmp_path, newline, bom):
    text = "---\na: 1\n---\n# Title\n\nFirst.\n\n## H\nUnder it.\n"
    assert spans(tmp_path, text, newline=newline, bom=bom) == [(6, 6), (8, 8), (9, 9)]


# -- the line map and its helpers --------------------------------------------------------------

def test_tracked_keeps_each_characters_line_through_removals():
    t = Tracked.of("a\nb <!-- x\ny --> c\nd")
    out = t.sub(RE_COMMENT)
    assert out.text == "a\nb  c\nd"
    assert out.span_lines(2, 6) == (2, 3)          # "b  c": b on line 2, c on line 3
    assert out.span_lines(out.text.index("d"), len(out.text)) == (4, 4)
    assert out.span_lines(1, 2) is None            # only a newline


def test_chunks_never_split_display_math():
    t = Tracked.of("a\n\n$$\nx\n\ny\n$$\n\nb")
    whole = [(t.text.index("$$"), t.text.rindex("$$") + 2)]
    assert [c.text for c in chunks(t, whole)] == ["a", "$$\nx\n\ny\n$$", "b"]


def test_split_group():
    assert split_group("## H\ntext\nmore", 2) == [(0, 4), (5, 14)]
    assert split_group("para\nH\n===", 2) == [(0, 4), (5, 10)]
    assert split_group("## H\ntext", 3) is None


def test_widen_over_comments():
    assert widen((3, 3), [(1, 2), (3, 5)]) == (3, 5)
    assert widen((3, 3), [(2, 3), (5, 6)]) == (2, 3)
    assert widen((3, 4), [(4, 6), (6, 8)]) == (3, 8)
    assert widen((3, 4), [(1, 2)]) == (3, 4)


# -- the example documents ---------------------------------------------------------------------

RE_DEFINITION = re.compile(r"^ {0,3}\[[^\[\]]+\]:[ \t]*\S.*$", re.MULTILINE)


def _alone(text, definitions=""):
    """`text` (source lines of one block) rendered on its own by the reader's pipeline, with
    the document's reference definitions, which apply wherever they stand."""
    protected, store = protect(RE_COMMENT.sub("", text) + "\n\n" + definitions)
    tagger = _Tagger("x")
    tagger.feed(link_references(restore(markdown.Markdown(
        extensions=["tables", "sane_lists"]).convert(protected), store), ()))
    tagger.close()
    return [b for b in tagger.blocks if b.html.strip()]


def _plain_blocks(path, r):
    """The blocks the reader rendered before it tracked lines: a fresh converter over the plain
    pipeline. The whole render must not change."""
    raw = _prepare(path.read_text(encoding="utf-8-sig"))
    _title_text, raw = _title(raw, "")
    body, _figures = split_sections(raw, r.figure_heading, r.drop_headings)
    protected, store = protect(body)
    tagger = _Tagger("x")
    tagger.feed(link_references(restore(markdown.Markdown(
        extensions=["tables", "sane_lists"]).convert(protected), store), r.references))
    tagger.close()
    return [b for b in tagger.blocks if b.html.strip()]


def _check_document(root, r, entry):
    doc = r.load(entry)
    source = (root / doc.blocks[0].source["path"]).read_text(encoding="utf-8") \
        if doc.blocks else ""
    lines = source.split("\n")
    definitions = "\n".join(m.group(0) for m in RE_DEFINITION.finditer(source))
    placed = []
    for b in doc.blocks:
        s = b.source
        assert s["line_start"] is not None, (entry.id, b.pid)
        placed.append((s["line_start"], s["line_end"], b))
    paragraphs = [b for b in doc.blocks if b.in_figure is None]
    plain = _plain_blocks(entry.source, r)
    assert [(b.html.replace(f'data-pid="{b.pid}"', ""), b.text) for b in paragraphs] == \
        [(p.html.replace(f'data-pid="{p.pid}"', ""), p.text) for p in plain]
    for start, end, b in placed:
        if b.in_figure is not None:
            continue
        alone = _alone("\n".join(lines[start - 1:end]), definitions)
        assert b.tag in [a.tag for a in alone], (entry.id, b.pid)
        if len(alone) == 1 and b.tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6"):
            assert alone[0].text == b.text, (entry.id, b.pid)
    return placed


def _assert_ordered(placed):
    """Spans in document order never overlap unless they are the same span (a shared run)."""
    body = [(s, e) for s, e, b in placed if b.in_figure is None]
    for (s1, e1), (s2, e2) in zip(body, body[1:]):
        assert (s1, e1) == (s2, e2) or e1 < s2, (s1, e1, s2, e2)


def test_every_example_document_block_has_exact_lines(example_project):
    r = load_context(example_project).module("reviewer").reader
    for entry in r.entries():
        _assert_ordered(_check_document(example_project, r, entry))


def test_the_whole_render_is_unchanged_by_reusing_a_converter(example_project):
    r = load_context(example_project).module("reviewer").reader
    entry = r.entries()[1]
    first = [(b.html, b.text) for b in r.load(entry).blocks]
    for other in r.entries():
        r.load(other)
    r._cache.clear()
    assert [(b.html, b.text) for b in r.load(entry).blocks] == first


# -- a seeded fuzz over the constructs ---------------------------------------------------------

PIECES = [
    "A plain paragraph of prose.",
    "A paragraph\nwrapped over\nthree lines.",
    "Text with $a_b$ math and a \\cite{key_one} citation.",
    "$$\nx = y\n$$",
    "- one\n- two",
    "- loose one\n\n- loose two",
    "1. first\n2. second",
    "- item\n\n    its continuation",
    "    code line\n\n    more code",
    "## A heading",
    "### A heading\nWith text under it.",
    "Setext\n------",
    "| a | b |\n|---|---|\n| 1 | 2 |",
    "> A quotation\n> over two lines.",
    "---",
    "<!-- a comment -->",
    "Before <!-- inline\ncomment --> after.",
    "See [x][r].\n\n[r]: https://example.org",
    '<div class="note">\n\nInside a div.\n\n</div>',
    "> quote one\n\n> quote two",
    "> quote\n>\n> continued",
    "## Heading\n- a list right under it",
    "1. a\n\n    para in item\n\n2. b",
    "Paragraph\n    with an indented second line",
    "    code\n\n\n    after two blanks",
    "* * *",
    "#### Deep heading\n\n##### Deeper",
    "- a\n    - nested\n- b",
]


def _document(rng):
    parts = ["# Title", ""]
    for _ in range(rng.randint(3, 12)):
        parts.append(rng.choice(PIECES))
        parts.append("\n" * rng.choice([1, 1, 1, 2]))
    return "\n".join(parts)


def test_seeded_fuzz(tmp_path):
    rng = random.Random(20261028)
    for n in range(200):
        root = tmp_path / str(n)
        (root / "docs").mkdir(parents=True)
        text = _document(rng)
        (root / "docs" / "01-doc.md").write_text(text, encoding="utf-8")
        r = reader(root)
        entry = r.entries()[0]
        try:
            _assert_ordered(_check_document(root, r, entry))
        except AssertionError as exc:
            raise AssertionError(f"document {n}:\n{text}") from exc


# -- the module: shared spans, check, thread sources -------------------------------------------

def test_shared_is_set_where_spans_overlap(example_project, monkeypatch):
    doc = example_project / "docs" / "01-overview.md"
    doc.write_text(doc.read_text(encoding="utf-8") + "\n## Tail\nUnder the tail heading.\n",
                   encoding="utf-8")
    monkeypatch.setattr(documents, "split_group", lambda text, n: None)
    blocks = load_context(example_project).module("reviewer").item("01")["blocks"]
    shared = [b for b in blocks if b.get("shared")]
    assert [b["tag"] for b in shared] == ["h2", "p"]
    assert shared[0]["source"] == shared[1]["source"]
    assert not any(b.get("shared") for b in blocks[:-2])


def test_latex_blocks_on_one_line_are_shared(example_latex_project):
    rv = load_context(example_latex_project).module("reviewer")
    for item_id in rv.item_ids():
        blocks = rv.item(item_id)["blocks"]
        seen = {}
        for b in blocks:
            s = b["source"]
            for n in range(s["line_start"], s["line_end"] + 1):
                seen.setdefault((s["path"], n), []).append(b)
        for owners in seen.values():
            if len(owners) > 1:
                assert all(b.get("shared") for b in owners)


def test_check_reports_blocks_without_lines(example_project, monkeypatch):
    monkeypatch.setattr(documents, "align", lambda *a: [])
    problems = load_context(example_project).module("reviewer").check()
    assert "docs/01-overview.md: block 01-p1 has no source lines" in problems


def test_a_markdown_thread_source_gives_its_block_lines(example_project):
    ctx = load_context(example_project)
    rv = ctx.module("reviewer")
    block = rv.item("02")["blocks"][2]
    out = ctx.threads.create("reviewer/02", text="A comment.", author="AB",
                             sha=ctx.threads.target("reviewer/02")["sha"],
                             anchor={"pid": block["pid"], "quote": ""})
    thread = next(t for t in ctx.threads.list_threads(["reviewer/02"])["threads"]
                  if t["thread_id"] == out["thread_id"])
    assert thread["source"] == dict(block["source"], status="block")
    assert isinstance(thread["source"]["line_start"], int)
