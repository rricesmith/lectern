"""The pure helpers under the LaTeX reader (P4 spec §4.6, §4.7, §5.1): the .aux and .bib
parsers and graphics resolution."""
import subprocess
import sys

import pytest

from lectern.modules.reviewer.latex import auxfile, bib
from lectern.modules.reviewer.latex.graphics import find, in_roots, resolve_panel, viewable


def png(root, name):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n")
    return path


def test_aux_parsing():
    labels, inputs = auxfile.parse("\\relax\n\\@input{ch1.aux}\n"
                               "\\newlabel{sec:a}{{2.1}{7}}\n"
                               "\\newlabel{fig:b}{{\\relax 3.4}{9}{Cap {x}}{figure.caption.3}{}}\n"
                               "\\newlabel{sec:a}{{9}{9}}\n")
    assert labels == {"sec:a": ("2.1", "7"), "fig:b": ("3.4", "9")}
    assert inputs == ["ch1.aux"]


def test_bib_parsing_and_descriptions():
    entries = bib.parse('@string{j = "J. Lakes"}\n@comment{skip}\n'
                        "@article{one, author={M{\\\"u}ller, Ann}, title={On {Ice}}, "
                        "year=2001, journal=j}\n"
                        '@book{two, author="Ann Bee and Cy Dee", title="Two", year="1999"}\n'
                        "@misc(three, author={A and B and C}, title={Three})\n")
    assert entries["one"]["journal"] == "J. Lakes"
    assert bib.describe(entries["one"]) == "Müller (2001). On Ice."
    assert bib.describe(entries["two"]) == "Bee and Dee (1999). Two."
    assert bib.describe(entries["three"]) == "A et al. Three."


def test_bib_clean_leaves_other_macros_and_punctuation():
    assert bib.clean(r"\url{http://x.org}") == "http://x.org"
    assert bib.clean(r"\u{a}\c c\H{o}") == "ăçő"
    assert bib.describe({"author": "Ann Bee", "year": "2000", "title": "Why?"}) == \
        "Bee (2000). Why?"


def test_aux_load_follows_inputs_inside_the_project(tmp_path):
    (tmp_path / "main.aux").write_text("\\@input{ch.aux}\n\\newlabel{a}{{1}{2}}\n",
                                       encoding="utf-8")
    (tmp_path / "ch.aux").write_text("\\newlabel{b}{{3.1}{9}}\n", encoding="utf-8")
    seen = []
    labels = auxfile.load(tmp_path / "main.aux", lambda p: True, seen.append)
    assert labels == {"a": ("1", "2"), "b": ("3.1", "9")}
    assert [p.name for p in seen] == ["main.aux", "ch.aux"]
    assert auxfile.load(tmp_path / "main.aux", lambda p: False, lambda p: None) == {}


def test_find_tries_directories_and_extensions_in_order(tmp_path):
    png(tmp_path, "figs/a.png")
    png(tmp_path, "a.jpg")
    (tmp_path / "figs" / "b.pdf").write_bytes(b"%PDF")
    dirs = [tmp_path, tmp_path / "figs"]
    assert find("a", dirs) == tmp_path / "a.jpg"
    assert find("a.png", dirs) == tmp_path / "figs" / "a.png"
    assert find("b", dirs) == tmp_path / "figs" / "b.pdf"
    assert find("missing", dirs) is None
    for bad in ("/etc/x.png", "C:/x.png", "\\\\host\\share\\x.png", ""):
        assert find(bad, dirs) is None


def test_viewable_prefers_an_svg_sibling(tmp_path):
    pdf = tmp_path / "p.pdf"
    pdf.write_bytes(b"%PDF")
    assert viewable(pdf) is None
    png(tmp_path, "p.png")
    assert viewable(pdf) == tmp_path / "p.png"
    (tmp_path / "p.svg").write_text("<svg/>", encoding="utf-8")
    assert viewable(pdf) == tmp_path / "p.svg"


def test_resolve_panel(tmp_path):
    png(tmp_path, "figs/a.png")
    (tmp_path / "figs" / "doc.pdf").write_bytes(b"%PDF")
    roots = [("project", tmp_path)]
    got = resolve_panel("figs/a", [tmp_path], roots)
    assert (got["src"], got["error"]) == ("/files/project/figs/a.png", None)
    got = resolve_panel("figs/doc.pdf", [tmp_path], roots)
    assert got["src"] is None and got["href"] == "/files/project/figs/doc.pdf"
    assert got["error"] == "PDF with no browser-viewable SVG, PNG or JPG beside it"
    assert resolve_panel("nope", [tmp_path], roots)["error"] == "missing: nope"
    outside = tmp_path.parent / (tmp_path.name + "-out")
    png(outside, "o.png")
    got = resolve_panel("../" + outside.name + "/o.png", [tmp_path], roots)
    assert got["error"] == "../" + outside.name + "/o.png is outside every figure root"


def make_link(link, target):
    if sys.platform == "win32":
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              capture_output=True)
        return done.returncode == 0
    link.symlink_to(target, target_is_directory=True)
    return True


def test_a_root_that_is_a_junction_contains_its_own_files(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    png(elsewhere, "x.png")
    project = tmp_path / "project"
    project.mkdir()
    if not make_link(project / "plots", elsewhere):
        pytest.fail("could not create a junction/symlink for this test")
    found = find("plots/x", [project])
    assert in_roots(found, [("project", project)]) is None
    assert in_roots(found, [("project", project), ("plots", project / "plots")]) == \
        ("plots", "x.png")
