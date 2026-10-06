import os
import time
from types import SimpleNamespace

import pytest

from latexkit import blocks, documents, reader, write
from lectern.errors import ConfigError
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
