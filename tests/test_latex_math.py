import html

import pytest

from latexkit import blocks, reader


def katex_source(block):
    start = block.html.index('data-display="1">') + len('data-display="1">')
    return html.unescape(block.html[start:block.html.index("</span>", start)])


@pytest.mark.parametrize("env, body, expected", [
    ("equation", "a=b \\label{e}", "a=b \\tag{1}"),
    ("equation*", "a=b", "a=b"),
    ("align", "a&=b \\label{e} \\\\ c&=d \\nonumber",
     "\\begin{align*}\na&=b \\tag{1} \\\\\nc&=d\n\\end{align*}"),
    ("gather", "a \\\\ b", "\\begin{gather*}\na \\tag{1} \\\\\nb \\tag{2}\n\\end{gather*}"),
    ("multline", "a \\\\ b \\label{e}", "\\begin{gather*}\na \\\\\nb \\tag{1}\n\\end{gather*}"),
    ("eqnarray", "a &=& b \\label{e}", "\\begin{align*}\na &= b \\tag{1}\n\\end{align*}"),
    ("align", "x &= 1 \\tag{A}", "\\begin{align*}\nx &= 1 \\tag{A}\n\\end{align*}"),
])
def test_display_environments_become_katex_forms(tmp_path, env, body, expected):
    rdr = reader(tmp_path, f"\\begin{{{env}}}{body}\\end{{{env}}}")
    (block,) = blocks(rdr)
    assert block.tag == "div" and block.text == ""
    assert katex_source(block) == expected


def test_alignat_keeps_its_column_count(tmp_path):
    rdr = reader(tmp_path, "\\begin{alignat}{2}a&=b&c&=d\\end{alignat}")
    assert katex_source(blocks(rdr)[0]) == ("\\begin{alignat*}{2}\na&=b&c&=d \\tag{1}\n"
                                            "\\end{alignat*}")


def test_equation_numbers_and_references(tmp_path):
    rdr = reader(tmp_path, "\\begin{equation}a\\label{eq:a}\\end{equation}\n"
                           "\\begin{align}b\\label{eq:b}\\\\c\\tag{T}\\label{eq:c}\\end{align}\n"
                           "\\[d\\]\n$$e$$\n"
                           "See \\eqref{eq:a}, \\ref{eq:b}, \\eqref{eq:c} and \\autoref{eq:b}.")
    eq_a, eq_bc, eq_d, eq_e, last = blocks(rdr)
    assert katex_source(eq_a) == "a \\tag{1}"
    assert "b \\tag{2}" in katex_source(eq_bc) and "c\\tag{T}" in katex_source(eq_bc)
    assert katex_source(eq_d) == "d" and katex_source(eq_e) == "e"
    assert last.text == "See (1), 2, (T) and Equation (2)."
    assert f'data-target-pid="{eq_a.pid}">(1)</a>' in last.html


def test_chapter_numbering_of_equations(tmp_path):
    rdr = reader(tmp_path, cls="report", split="chapter",
                 body="\\chapter{One}\\begin{equation}x\\end{equation}"
                      "\\chapter{Two}\\begin{equation}y\\end{equation}")
    one, two = (b for b in blocks(rdr) if b.tag == "div")
    assert katex_source(one) == "x \\tag{1.1}" and katex_source(two) == "y \\tag{2.1}"
