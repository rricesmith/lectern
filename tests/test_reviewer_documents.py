from types import SimpleNamespace

import markdown
import pytest

from lectern.errors import ConfigError
from lectern.modules.reviewer.documents import MarkdownDocuments, _Tagger, split_sections
from lectern.plugins import Registry

DOC = """---
status: draft
section: 03
---
<!-- Key claims this document rests on: scaffolding, never rendered. -->
# Results

First paragraph with $a_b$ inline math, a citation \\cite{smith_2020} and a gap \\cite{TODO-flux}.

Second paragraph referencing (Figure: camera-map) here.

$$
E = mc^2
$$

---

| a | b |
|---|---|
| 1 | 2 |

- item one
- item two

## Figures

- **Figure camera-map** (`maps/sites.png`) — Map of the camera sites.

## Notes to self

Private scaffolding that must not render.

## Onset dates

Final paragraph after the dropped sections.
"""

OPTIONS = {"documents": "docs/*.md", "exclude": ["docs/*-internal.md"],
           "id_pattern": "^(?P<id>\\d{2})-", "drop_headings": ["Notes to self"]}


def reader(root, options=None):
    return MarkdownDocuments(SimpleNamespace(root=root),
                             dict(OPTIONS if options is None else options),
                             "modules.reviewer")


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "03-results.md").write_text(DOC, encoding="utf-8")
    (d / "03-results-internal.md").write_text("# Internal\n\nx\n", encoding="utf-8")
    (d / "01-overview.md").write_text("Just text, no heading.\n", encoding="utf-8")
    return tmp_path


def test_registered_as_builtin():
    assert Registry.with_builtins().reader("markdown-documents", "document") is MarkdownDocuments


def test_entries(docs):
    entries = reader(docs).entries()
    assert [(e.id, e.title) for e in entries] == [("01", "01 Overview"), ("03", "Results")]
    assert entries[1].source == docs / "docs" / "03-results.md"
    assert reader(docs).check() == []


def test_load_strips_scaffolding_and_keeps_content(docs):
    r = reader(docs)
    doc = r.load(r.entries()[1])
    assert doc.title == "Results"
    joined = " ".join(b.text for b in doc.blocks if b.in_figure is None)
    for leaked in ("status: draft", "Key claims", "Private scaffolding", "Notes to self",
                   "Map of the camera sites"):
        assert leaked not in joined
    assert "Final paragraph after the dropped sections." in joined
    assert "Onset dates" in joined
    assert [f.fid for f in doc.figures] == ["camera-map"]


def test_pids_are_unique_ordered_and_prefixed(docs):
    r = reader(docs)
    blocks = [b for b in r.load(r.entries()[1]).blocks if b.in_figure is None]
    assert [b.pid for b in blocks] == [f"03-p{i}" for i in range(1, len(blocks) + 1)]
    assert all(f'data-pid="{b.pid}"' in b.html for b in blocks)
    assert not blocks[1].text.startswith(("\n", " "))


CAPTIONED = """# Captions

A paragraph.

## Figures

- **Figure a** — First, with $x_1$ math.
- **Table t** — A table of onset dates.
- **Figure b** (`x.png`)
- **Figure c** — Third.
"""


def test_captions_are_blocks_outside_the_paragraph_sequence(docs):
    """P5 spec §7: a captioned figure-list entry gets a caption block named by the label the
    page shows (numbered per kind, as the slots are), after the paragraphs, so no paragraph's
    pid moves; an entry without a caption gets none."""
    (docs / "docs" / "03-results.md").write_text(CAPTIONED, encoding="utf-8")
    r = reader(docs)
    doc = r.load(r.entries()[1])
    assert [(b.pid, b.in_figure) for b in doc.blocks] == [
        ("03-p1", None), ("03-fig1", "a"), ("03-tab1", "t"), ("03-fig3", "c")]
    first = doc.blocks[1]
    assert first.tag == "span"
    assert first.html.startswith('<span class="caption-text" data-pid="03-fig1">')
    assert '<span class="math" data-display="0">x_1</span>' in first.html
    assert first.text == "First, with  math."
    assert doc.blocks[2].text == "A table of onset dates."
    by_fid = {f.fid: f for f in doc.figures}
    assert by_fid["a"].caption_pid == "03-fig1" and by_fid["a"].caption_html == first.html
    assert by_fid["b"].caption_pid is None and by_fid["b"].caption_html is None


def test_math_cites_and_text_match_the_browser(docs):
    r = reader(docs)
    blocks = r.load(r.entries()[1]).blocks
    first = blocks[0]
    assert '<span class="math" data-display="0">a_b</span>' in first.html
    assert "a_b" not in first.text            # rendered math contributes no text
    assert first.text == ("First paragraph with  inline math, a citation [smith_2020] and "
                          "a gap [TODO-flux].")
    assert 'class="cite todo"' in first.html
    assert all("\\cite{" not in b.text for b in blocks)
    assert any('data-display="1"' in b.html for b in blocks)
    assert blocks[1].figure_refs == ["camera-map"]


def test_body_hr_is_its_own_block(docs):
    r = reader(docs)
    blocks = r.load(r.entries()[1]).blocks
    hrs = [b for b in blocks if b.tag == "hr"]
    assert len(hrs) == 1
    assert all("<hr" not in b.html for b in blocks if b.tag != "hr")


def test_void_tag_isolated_between_paragraphs():
    rendered = markdown.Markdown(extensions=["tables", "sane_lists"]).convert(
        "First paragraph.\n\n---\n\nSecond paragraph.\n")
    tagger = _Tagger("fx")
    tagger.feed(rendered)
    tagger.close()
    blocks = [b for b in tagger.blocks if b.html.strip()]
    assert [(b.tag, b.text) for b in blocks] == [("p", "First paragraph."), ("hr", ""),
                                                 ("p", "Second paragraph.")]
    assert 'data-pid="fx-p2"' in blocks[1].html


def test_bom_document_reads_like_plain_utf8(docs):
    (docs / "docs" / "05-bom.md").write_bytes(b"\xef\xbb\xbf" + DOC.encode("utf-8"))
    r = reader(docs)
    by_id = {e.id: e for e in r.entries()}
    assert by_id["05"].title == by_id["03"].title == "Results"
    plain = [b.text for b in r.load(by_id["03"]).blocks]
    bom = [b.text for b in r.load(by_id["05"]).blocks]
    assert plain == bom
    assert "\ufeff" not in bom[0]


def test_crlf_document_reads_like_lf(docs):
    (docs / "docs" / "04-crlf.md").write_bytes(DOC.replace("\n", "\r\n").encode("utf-8"))
    r = reader(docs)
    by_id = {e.id: e for e in r.entries()}
    lf = [b.text for b in r.load(by_id["03"]).blocks]
    crlf = [b.text for b in r.load(by_id["04"]).blocks]
    assert lf == crlf


def test_load_caches_the_document_and_reloads_on_change(docs):
    # F2: repeated calls for the same entry must not re-parse the file; a change to its content
    # (and therefore its size and mtime) must be picked up.
    r = reader(docs)
    entry = r.entries()[1]
    first = r.load(entry)
    second = r.load(entry)
    assert first is second
    path = docs / "docs" / "03-results.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("Results", "Results Revised"), encoding="utf-8")
    third = r.load(entry)
    assert third is not first
    assert third.title == "Results Revised"
    # A fresh DocEntry for the same path (as _scan() produces on every call) still hits the
    # cache -- keyed on the source path, not on DocEntry identity.
    fresh_entry = r.entries()[1]
    assert fresh_entry is not entry
    assert r.load(fresh_entry) is third


def test_check_reports_unmatched_and_duplicate_files(docs):
    (docs / "docs" / "notes.md").write_text("# Notes\n", encoding="utf-8")
    (docs / "docs" / "03-zzz.md").write_text("# Dup\n", encoding="utf-8")
    r = reader(docs)
    assert [e.id for e in r.entries()] == ["01", "03"]
    problems = r.check()
    assert any("notes.md" in p and "id_pattern" in p for p in problems)
    assert any("03-zzz.md" in p and "already used" in p for p in problems)


def test_split_sections():
    body = "intro\n## Figures and more\n- a\n## Drop me\nsecret\n## Keep\ntext\n"
    kept, figures = split_sections(body, "Figures", ["drop me"])
    assert kept == "intro\n## Keep\ntext\n"
    assert figures == "- a\n"


def test_split_sections_ignores_unicode_line_separators():
    # str.splitlines() treats \x0c (form feed) and \u2028 (line separator) as line breaks;
    # this reader must split only on "\n" (global constraint), or a pasted form feed / U+2028
    # inside ordinary prose fragments a line into pieces that can be misread as a "## "
    # heading and desync the section state that a later real heading depends on.
    dirty = ("intro line with a \u2028 separator inside it\n"
             "para two has a form feed here\x0c## Notes to self\n"
             "after the drop\n"
             "## Keep\n"
             "kept text\n")
    clean = dirty.replace("\u2028", " ").replace("\x0c", " ")
    for body in (dirty, clean):
        kept, figures = split_sections(body, "Figures", ["Notes to self"])
        assert kept == body
        assert figures == ""


@pytest.mark.parametrize("options, fragment", [
    ({}, "documents: required"),
    ({"documents": "*.md", "id_pattern": "^(\\d+)"}, "named group"),
    ({"documents": "*.md", "id_pattern": "("}, "id_pattern"),
    ({"documents": "*.md", "colour": "red"}, "unknown option"),
    ({"documents": "*.md", "exclude": [3]}, "exclude"),
])
def test_invalid_options(tmp_path, options, fragment):
    with pytest.raises(ConfigError, match=fragment):
        reader(tmp_path, options)
