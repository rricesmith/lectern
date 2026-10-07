import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from latexkit import blocks, bounded, documents, reader, write
from lectern.errors import ConfigError
from lectern.modules.reviewer.latex.convert import MAX_NESTING, Converter
from lectern.modules.reviewer.latex.reader import LatexDocuments
from lectern.plugins import Registry

BOOK = ("\\documentclass{report}\n\\begin{document}\n\\maketitle\n"
        "\\include{ch/one}\n\\input{ch/two}\n\\include{ch/gone}\n"
        "\\appendix\n\\include{ch/extra}\n\\end{document}\n")
FILES = {
    "ch/one.tex": "\\chapter{First}\\label{ch:one}\nOne a.\n\nOne b.\n\\input{ch/one-more}\n",
    "ch/one-more.tex": "Nested paragraph.\n",
    "ch/two.tex": "\\section{Lonely}\nTwo.\n\\subsection{Deeper}\nThree.\n",
    "ch/extra.tex": "\\chapter{Extra}\nLast.\n",
}


def test_registered_as_builtin():
    assert Registry.with_builtins().reader("latex-documents", "document") is LatexDocuments


def test_file_mode_items_titles_and_stubs(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    entries = rdr.entries()
    assert [(e.id, e.title, e.stub) for e in entries] == [
        ("one", "1 First", False), ("two", "1.1 Lonely", False), ("gone", "Gone", True),
        ("extra", "A Extra", False)]
    one, two, gone, extra = documents(rdr)
    assert [b.text for b in one.blocks] == ["One a.", "One b.", "Nested paragraph."]
    assert [(b.tag, b.text) for b in two.blocks] == [("p", "Two."), ("h2", "1.1.1 Deeper"),
                                                    ("p", "Three.")]
    assert gone.blocks == [] and gone.stub
    assert rdr.check() == ["main.tex:6: \\include{ch/gone}: ch/gone.tex not found"]


def test_file_mode_exclude_ids_and_text_outside_includes(tmp_path):
    main = BOOK.replace("\\maketitle\n", "\\maketitle\nStray words.\n")
    rdr = reader(tmp_path, main_text=main, files=FILES, exclude=["ch/extra.tex"],
                 id_pattern=r"^(?P<id>o)ne\.tex$")
    assert [e.id for e in rdr.entries()] == ["o"]
    problems = rdr.check()
    assert "ch/two.tex: file name does not match id_pattern; skipped" in problems
    assert "main.tex: 1 paragraph(s) of text outside any included file are not shown" in problems


def test_section_mode_front_matter_and_ids(tmp_path):
    rdr = reader(tmp_path, split="section", body=(
        "Abstract text.\n\\section{Intro}\\label{sec:intro}\nA.\n"
        "\\section{Data \\& $x$ Methods}\nB.\n\\section{Intro}\nC.\n"))
    assert [(e.id, e.title) for e in rdr.entries()] == [
        ("front", "Front matter"), ("intro", "1 Intro"),
        ("data-x-methods", "2 Data & $x$ Methods"), ("intro-2", "3 Intro")]
    assert [b.pid for d in documents(rdr) for b in d.blocks] == [
        "front-p1", "intro-p1", "data-x-methods-p1", "intro-2-p1"]
    assert rdr.check() == [
        "main.tex:6: item 'data-x-methods' takes its id from the heading text; add "
        "\\label{sec:...} so renaming the heading keeps its threads",
        "main.tex:8: id 'intro' is used twice; this item is 'intro-2'",
        "main.tex:8: item 'intro-2' takes its id from the heading text; add \\label{sec:...} "
        "so renaming the heading keeps its threads"]


@pytest.mark.parametrize("split, cls, heading", [
    ("section", "article", "section"), ("chapter", "report", "chapter")])
def test_a_label_inside_the_heading_title_names_the_item(tmp_path, split, cls, heading):
    """P4 spec §3.2, §18: a \\label inside the heading's title counts as one directly after
    it -- the id is the label's, and check gives no advice to add one."""
    rdr = reader(tmp_path, split=split, cls=cls, body=(
        f"\\{heading}{{Introduction\\label{{sec:intro}}}}\nText \\ref{{sec:intro}}.\n"
        f"\\{heading}[Short]{{Method}}\n\\label{{sec:method}}\nMore \\ref{{sec:method}}."))
    assert [(e.id, e.title) for e in rdr.entries()] == [
        ("intro", "1 Introduction"), ("method", "2 Method")]
    assert [b.text for b in blocks(rdr)] == ["Text 1.", "More 2."]
    assert rdr.check() == []
    # A label in a footnote of the title names the footnote, not the heading.
    rdr = reader(tmp_path, split=split, cls=cls,
                 body=f"\\{heading}{{Noted\\footnote{{x\\label{{fn:a}}}}}}\nA.")
    assert [e.id for e in rdr.entries()] == ["noted"]
    assert "takes its id from the heading text" in rdr.check()[0]


def test_auto_split_and_numbering(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    assert rdr.project().split == "file"
    rdr = reader(tmp_path, "\\section{A}\\label{sec:a}\nx")
    assert rdr.project().split == "section" and rdr.entries()[0].title == "1 A"
    rdr = reader(tmp_path, cls="report", body="\\chapter{C}\\section{A}x")
    assert [e.title for e in rdr.entries()] == ["1 C", "1.1 A"]


def test_source_lines(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    one = documents(rdr)[0]
    assert [b.source for b in one.blocks] == [
        {"path": "ch/one.tex", "line_start": 2, "line_end": 2},
        {"path": "ch/one.tex", "line_start": 4, "line_end": 4},
        {"path": "ch/one-more.tex", "line_start": 1, "line_end": 1}]
    rdr = reader(tmp_path, "First line\nsecond \\mac{} line\n\n\\begin{itemize}\n\\item x\n"
                           "\\end{itemize}", preamble="\\newcommand{\\mac}{expanded}\n")
    para, items = blocks(rdr)
    assert (para.source["line_start"], para.source["line_end"]) == (4, 5)
    assert (items.source["line_start"], items.source["line_end"]) == (7, 9)


def test_crlf_and_bom_sources_read_like_lf(tmp_path):
    (tmp_path / "main.tex").write_bytes(b"\xef\xbb\xbf\\documentclass{article}\r\n"
                                        b"\\begin{document}\r\nA line\r\n\r\nNext\r\n"
                                        b"\\end{document}\r\n")
    rdr = LatexDocuments(SimpleNamespace(root=tmp_path), {"main": "main.tex"}, "m")
    first, second = blocks(rdr)
    assert (first.text, second.text) == ("A line", "Next")
    assert second.source["line_start"] == 5


def test_undecodable_bytes_are_replaced_and_reported(tmp_path):
    (tmp_path / "main.tex").write_bytes(b"\\begin{document}caf\xe9\\end{document}")
    rdr = LatexDocuments(SimpleNamespace(root=tmp_path), {"main": "main.tex"}, "m")
    assert blocks(rdr)[0].text == "caf\N{REPLACEMENT CHARACTER}"
    assert rdr.check() == ["main.tex is not valid UTF-8; undecodable bytes replaced"]


def test_a_missing_main_or_document_environment(tmp_path):
    rdr = LatexDocuments(SimpleNamespace(root=tmp_path), {"main": "none.tex"}, "m")
    assert rdr.entries() == []
    assert rdr.check() == ["main file none.tex: none.tex not found"]
    write(tmp_path, "frag.tex", "Just a fragment.")
    rdr = LatexDocuments(SimpleNamespace(root=tmp_path), {"main": "frag.tex"}, "m")
    assert blocks(rdr)[0].text == "Just a fragment."
    assert rdr.check() == ["frag.tex: no \\begin{document}; the whole file is read as body"]


def test_inputs_outside_the_project_are_not_read(tmp_path):
    project = tmp_path / "project"
    write(tmp_path, "secret.tex", "secret words")
    rdr = reader(project, "a \\input{../secret} \\input{/etc/passwd} b")
    assert "secret" not in "".join(b.text for b in blocks(rdr))
    problems = rdr.check()
    assert any("outside the project root" in p for p in problems)
    assert any("\\input{/etc/passwd}: an absolute path is not read" in p for p in problems)


def test_the_parse_is_cached_until_a_file_it_read_changes(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    first = rdr.load(rdr.entries()[0])
    assert rdr.load(rdr.entries()[0]) is first
    path = tmp_path / "ch" / "one-more.tex"
    path.write_text("Changed paragraph.\n", encoding="utf-8")
    later = time.time() + 5
    os.utime(path, (later, later))
    assert documents(rdr)[0].blocks[-1].text == "Changed paragraph."
    write(tmp_path, "ch/gone.tex", "\\chapter{Back}\nHere.\n")
    assert [e.title for e in rdr.entries()][2] == "2 Back"


@pytest.mark.parametrize("options, fragment", [
    ({}, "main: required"),
    ({"main": "/abs.tex"}, "main: must be a path relative"),
    ({"main": "m.tex", "split": "pages"}, "split: must be one of"),
    ({"main": "m.tex", "numbering": "roman"}, "numbering: must be one of"),
    ({"main": "m.tex", "id_pattern": "("}, "id_pattern"),
    ({"main": "m.tex", "id_pattern": "x"}, "named group"),
    ({"main": "m.tex", "notes": ["textcolor:"]}, "notes"),
    ({"main": "m.tex", "notes": [1]}, "notes: must be a list of strings"),
    ({"main": "m.tex", "ignore_commands": {"SI": -1}}, "ignore_commands"),
    ({"main": "m.tex", "colour": 1}, "colour: unknown option"),
])
def test_invalid_options(tmp_path, options, fragment):
    with pytest.raises(ConfigError) as exc:
        LatexDocuments(SimpleNamespace(root=tmp_path), options, "modules.reviewer")
    assert fragment in str(exc.value)


def test_guide_rows(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    assert rdr.guide_rows() == [
        ("main file", "`main.tex`"),
        ("documents", "the files `main.tex` `\\include`s or `\\input`s, one item each")]


def test_what_an_included_file_opens_ends_with_it(tmp_path):
    main = ("\\documentclass{report}\n\\begin{document}\n"
            "\\include{a}\n\\include{b}\n\\include{c}\n\\end{document}\n")
    rdr = reader(tmp_path, main_text=main, files={
        "a.tex": "\\chapter{A}\n\\begin{itemize}\\item x\n",
        "b.tex": "\\chapter{B}\n{\\bfseries bold\n",
        "c.tex": "\\chapter{C}\nPlain.\n"})
    assert [(e.id, e.title) for e in rdr.entries()] == [("a", "1 A"), ("b", "2 B"),
                                                        ("c", "3 C")]
    a, b, c = documents(rdr)
    assert [x.html for x in a.blocks] == ['<ul data-pid="a-p1"><li>x </li></ul>']
    assert [x.html for x in b.blocks] == ['<p data-pid="b-p1"><b>bold</b></p>']
    assert [x.html for x in c.blocks] == ['<p data-pid="c-p1">Plain.</p>']
    assert rdr.check() == ["a.tex:2: \\begin{itemize} is never ended",
                           "b.tex:2: unbalanced braces: a { is never closed"]
    rdr = reader(tmp_path, "A \\input{d} B", split="section", files={"d.tex": "\\begin{box}in"},
                 preamble="\\newenvironment{box}{[}{]}\n")
    assert [x.text for x in blocks(rdr)] == ["A", "[in", "]", "B"]
    assert rdr.check() == ["d.tex:1: \\begin{box} is never ended"]


def test_what_was_open_before_an_input_stays_open(tmp_path):
    rdr = reader(tmp_path, main_text="\\documentclass{report}\n\\begin{document}\n"
                                     "\\include{ch}\n\\end{document}\n", files={
        "ch.tex": "\\chapter{C}\n\\begin{itemize}\\input{items}\\end{itemize}\n"
                  "\\begin{quote}\\input{said}\\end{quote}\n{\\itshape \\input{slant} more}\n",
        "items.tex": "\\item one\n\\item two\n", "said.tex": "Said.\n",
        "slant.tex": "Slanted.\n"})
    (doc,) = documents(rdr)
    assert [x.tag for x in doc.blocks] == ["ul", "blockquote", "p", "p"]
    assert doc.blocks[0].html == '<ul data-pid="ch-p1"><li>one </li><li>two </li></ul>'
    assert doc.blocks[1].html == '<blockquote data-pid="ch-p2">Said.</blockquote>'
    assert [x.html for x in doc.blocks[2:]] == ['<p data-pid="ch-p3"><i>Slanted.</i></p>',
                                                '<p data-pid="ch-p4"><i>more</i></p>']
    assert rdr.check() == []


def test_an_unknown_environment_around_includes(tmp_path):
    rdr = reader(tmp_path, main_text="\\documentclass{report}\n\\begin{document}\n"
                                     "\\begin{refsection}\n{\\bfseries\n\\include{a}\n}\n"
                                     "\\end{refsection}\n\\end{document}\n",
                 files={"a.tex": "\\chapter{Alpha}\nText.\n"})
    assert [(e.id, e.title) for e in rdr.entries()] == [("a", "1 Alpha")]
    (doc,) = documents(rdr)
    assert [x.html for x in doc.blocks] == ['<p data-pid="a-p1">Text.</p>']
    assert rdr.check() == []


def test_an_unclosed_brace_is_reported(tmp_path):
    rdr = reader(tmp_path, "Text {\\bfseries bold")
    assert blocks(rdr)[0].html == '<p data-pid="front-p1">Text <b>bold</b></p>'
    assert rdr.check() == ["main.tex:3: unbalanced braces: a { is never closed"]


def test_an_included_file_that_is_not_utf8_is_reported_once(tmp_path):
    rdr = reader(tmp_path, "\\include{ch/a}")
    write(tmp_path, "ch/a.tex", "")
    (tmp_path / "ch" / "a.tex").write_bytes(b"caf\xe9\n")
    assert blocks(rdr)[0].text == "caf\N{REPLACEMENT CHARACTER}"
    assert rdr.check() == ["main.tex:3: ch/a.tex is not valid UTF-8; undecodable bytes replaced"]
    rdr = reader(tmp_path, "\\input{ch/a} \\input{ch/a}", split="section")
    assert [b.text for b in blocks(rdr)] == ["caf\N{REPLACEMENT CHARACTER}"] * 2
    assert rdr.check() == ["main.tex:3: ch/a.tex is not valid UTF-8; undecodable bytes replaced"]


def test_a_bibliography_outside_the_root_or_not_utf8_is_reported(tmp_path):
    project = tmp_path / "project"
    write(tmp_path, "outside.bib", "@book{k1, title={Out}}\n")
    rdr = reader(project, "\\cite{k1}\\bibliography{../outside}")
    assert rdr.check() == ["../outside.bib: bibliography file is outside the project root; "
                           "not read"]
    write(project, "refs.bib", "")
    (project / "refs.bib").write_bytes(b"@book{k1, author={Ann Caf\xe9}, title={One}, "
                                       b"year=2001}\n")
    rdr = reader(project, "\\cite{k1}\\bibliography{refs}")
    assert 'title="Caf\N{REPLACEMENT CHARACTER} (2001). One."' in blocks(rdr)[0].html
    assert rdr.check() == ["refs.bib: bibliography file is not valid UTF-8; undecodable bytes "
                           "replaced"]


@pytest.mark.parametrize("opening, closing", [
    ("\\footnote{", "}"), ("\\href{https://a.org}{", "}"),
    ("\\begin{tabular}{l}", "\\end{tabular}"), ("\\begin{figure}", "\\end{figure}"),
    ("\\begin{figure}\\caption{", "}\\end{figure}"),
])
def test_nesting_past_the_limit_is_shown_as_source(tmp_path, opening, closing):
    """Arguments, cells and floats nested more than MAX_NESTING deep (far below Python's
    recursion limit, far above any real document) render as source and are reported; the rest
    is read as usual. Parsed in a child process (latexkit.bounded): this used to raise
    RecursionError on every route."""
    out = bounded(tmp_path, "Before.\n\n" + opening * 400 + "x" + closing * 400 + "\n\nAfter.")
    (doc,) = out["documents"]
    texts = [b["text"] for b in doc["blocks"]]
    assert texts[0] == "Before." and "After." in texts
    assert [p for p in out["check"] if "nested" in p] == [
        f"main.tex:5: nested more than {MAX_NESTING} levels deep (arguments, cells, floats); "
        "shown as source"]


def test_a_parse_that_fails_is_a_problem_not_an_error(tmp_path, monkeypatch):
    """What still escapes the conversion leaves the reader serving no items and one check
    problem, never an exception on every route; the next call parses again."""
    rdr = reader(tmp_path, "Text.")

    def fail(self, stop=None):
        raise RecursionError("maximum recursion depth exceeded")
    monkeypatch.setattr(Converter, "run", fail)
    assert rdr.entries() == []
    assert rdr.check() == ["main.tex: the document nests too deeply to read (maximum recursion "
                           "depth exceeded); nothing is shown"]
    monkeypatch.undo()
    assert [b.text for b in blocks(rdr)] == ["Text."]


def test_a_file_that_cannot_be_read_is_reported(tmp_path, monkeypatch):
    rdr = reader(tmp_path, "\\input{locked}\n\\cite{k1}\\bibliography{refs}", split="section",
                 files={"locked.tex": "Hidden.", "refs.bib": "@book{k1, title={One}}\n",
                        "main.aux": "\\newlabel{x}{{1}{1}}\n"})
    future = time.time() + 60
    os.utime(tmp_path / "main.aux", (future, future))
    denied = ("locked.tex", "refs.bib", "main.aux")
    read_bytes, read_text = Path.read_bytes, Path.read_text

    def deny(real):
        def read(path, *args, **kwargs):
            if path.name in denied:
                raise PermissionError(13, "Permission denied", str(path))
            return real(path, *args, **kwargs)
        return read
    monkeypatch.setattr(Path, "read_bytes", deny(read_bytes))
    monkeypatch.setattr(Path, "read_text", deny(read_text))
    assert [b.html for b in blocks(rdr)] == [
        '<p data-pid="front-p1"><span class="cite" data-key="k1">[k1]</span></p>']
    assert rdr.check() == [
        "main.tex:3: \\input{locked}: locked.tex could not be read (Permission denied)",
        "main.aux could not be read (Permission denied); numbers computed by lectern",
        "refs.bib: bibliography file could not be read (Permission denied)"]


def test_a_nul_byte_is_text(tmp_path):
    rdr = reader(tmp_path, "a \x00D7\x00 b \x00D0\x00")
    fffd = "\N{REPLACEMENT CHARACTER}"
    assert blocks(rdr)[0].text == f"a {fffd}D7{fffd} b {fffd}D0{fffd}"


def test_titles_keep_math_text_and_drop_footnotes(tmp_path):
    rdr = reader(tmp_path, split="section", body=(
        "\\section{When $a<b$ holds}\nA.\n\\section{Noted\\footnote{Published as X.}}\nB."))
    assert [(e.id, e.title) for e in rdr.entries()] == [
        ("when-a-b-holds", "1 When $a<b$ holds"), ("noted", "2 Noted")]
    rdr = reader(tmp_path, cls="report", split="chapter", body=(
        "\\chapter[Short]{Long title\\footnote{Published as X.}}\\label{ch:long}\nText."))
    assert [(e.id, e.title) for e in rdr.entries()] == [("long", "1 Long title")]


TWO_CHAPTERS = ("\\documentclass{report}\n\\begin{document}\n\\include{a}\n\\include{b}\n"
                "\\end{document}\n")


@pytest.mark.parametrize("a_text, a_texts, problem", [
    ("Text \\let\\x", ["Text"], "a.tex:2: \\let\\x: incomplete definition; ignored"),
    ("Text \\def", ["Text"], "a.tex:2: \\def: incomplete definition; ignored"),
    ("Text \\def\\x#1", ["Text"], "a.tex:2: \\def\\x: incomplete definition; ignored"),
    ("Text\\footnote{x \\let\\y} more.\n", ["Text1x more."],
     "a.tex:2: \\let\\y: incomplete definition; ignored"),
])
def test_a_definition_cut_off_by_a_file_or_argument_end(tmp_path, a_text, a_texts, problem):
    # Parsed in a child process (latexkit.bounded): this used to loop forever.
    out = bounded(tmp_path, main_text=TWO_CHAPTERS,
                  files={"a.tex": "\\chapter{A}\n" + a_text, "b.tex": "\\chapter{B}\nMore.\n"})
    assert [(d["id"], d["title"], [b["text"] for b in d["blocks"]])
            for d in out["documents"]] == [("a", "1 A", a_texts), ("b", "2 B", ["More."])]
    assert out["check"] == [problem]


def test_an_optional_argument_cut_off_by_a_file_end(tmp_path):
    rdr = reader(tmp_path, main_text=TWO_CHAPTERS,
                 files={"a.tex": "\\chapter{A}\nText \\cite[see", "b.tex": "\\chapter{B}\nMore.\n"})
    assert [(e.id, e.title) for e in rdr.entries()] == [("a", "1 A"), ("b", "2 B")]
    assert [b.text for b in documents(rdr)[1].blocks] == ["More."]
    assert "a.tex:2: unterminated optional argument [ ..." in rdr.check()


def test_an_environment_never_ended_ends_where_its_file_or_the_body_ends(tmp_path):
    rdr = reader(tmp_path, main_text=TWO_CHAPTERS,
                 files={"a.tex": "\\chapter{A}\n\\begin{itemize}\n\\item x\n\n\\item y\n",
                        "b.tex": "\\chapter{B}\nMore.\n"})
    (ul,) = documents(rdr)[0].blocks
    assert (ul.source["line_start"], ul.source["line_end"]) == (2, 5)
    rdr = reader(tmp_path, "\\begin{itemize}\n\\item x\n\n\\item y\n", split="section")
    (ul,) = blocks(rdr)                  # to the last token of the body, the blank line 7
    assert (ul.source["line_start"], ul.source["line_end"]) == (3, 7)
