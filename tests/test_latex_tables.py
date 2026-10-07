import pytest

from latexkit import blocks, bounded, reader, unbalanced
from lectern.modules.reviewer.latex.tables import TableError, parse_spec


def table_html(rdr):
    (block,) = [b for b in blocks(rdr) if b.tag == "div"]
    return block


@pytest.mark.parametrize("spec, aligns, borders", [
    ("lcr", "lcr", [(False, False)] * 3),
    ("|l|c|", "lc", [(True, True), (False, True)]),
    ("@{}lp{3cm}r@{}", "llr", [(False, False)] * 3),
    ("*{3}{c}", "ccc", [(False, False)] * 3),
    (">{\\bfseries}l S[table-format=2.1]", "ll", [(False, False)] * 2),
    ("LCRJ", "lcrl", [(False, False)] * 4),
])
def test_column_specs(spec, aligns, borders):
    cols = parse_spec(spec)
    assert "".join(c.align for c in cols) == aligns
    assert [(c.left, c.right) for c in cols] == borders


def test_bad_spec():
    with pytest.raises(TableError):
        parse_spec("p{3cm")
    with pytest.raises(TableError):
        parse_spec("*{1001}{c}")


def test_a_huge_column_specification_is_refused(tmp_path):
    # Parsed in a child process (latexkit.bounded): this used to run without end.
    out = bounded(tmp_path, "\\begin{tabular}{*{100000}{*{100000}{c}}}x\\end{tabular}")
    assert out["check"] == ["main.tex:3: \\begin{tabular}: more than 1000 columns; shown as "
                            "source"]


def test_booktabs_multicolumn_and_multirow(tmp_path):
    rdr = reader(tmp_path, "\\begin{tabular}{lcc}\\toprule\n"
                           "Class & \\multicolumn{2}{c}{Range} \\\\ \\cmidrule(lr){2-3}\n"
                           " & from & to \\\\ \\midrule\n"
                           "\\multirow{2}{*}{ice} & 0.1 & 0.9 \\\\\n"
                           " & 0.9 & 1 \\\\ \\bottomrule\n\\end{tabular}")
    block = table_html(rdr)
    assert block.html == (
        '<div class="tex-table" data-pid="front-p1"><table class="tex-tabular"><tbody>'
        '<tr class="rule-above thick"><td class="al-l">Class</td>'
        '<td class="al-c" colspan="2">Range</td></tr>'
        '<tr><td class="al-l"></td><td class="al-c rule-above">from</td>'
        '<td class="al-c rule-above">to</td></tr>'
        '<tr class="rule-above"><td class="al-l" rowspan="2">ice</td><td class="al-c">0.1</td>'
        '<td class="al-c">0.9</td></tr>'
        '<tr class="rule-below thick"><td class="al-c">0.9</td><td class="al-c">1</td></tr>'
        "</tbody></table></div>")
    assert block.text == "ClassRangefromtoice0.10.90.91"


def test_borders_hlines_and_nested_tabulars(tmp_path):
    rdr = reader(tmp_path, "\\begin{tabular}{|l|r|}\\hline a & "
                           "\\begin{tabular}{@{}l@{}}one\\\\two\\end{tabular} \\\\\\hline\n"
                           "\\end{tabular}")
    out = table_html(rdr).html
    assert '<tr class="rule-above rule-below"><td class="al-l bl br">a</td>' in out
    assert '<td class="al-r br">one<br>two</td></tr>' in out


def test_a_table_float_has_a_numbered_caption(tmp_path):
    rdr = reader(tmp_path, "\\begin{table}\\centering\\caption{Sizes.}\\label{tab:s}"
                           "\\begin{tabular}{l}x\\end{tabular}\\end{table} See \\ref{tab:s} "
                           "(\\autoref{tab:s}).")
    table, para = blocks(rdr)
    assert table.html.startswith('<div class="tex-table" data-pid="front-p1"><p class="caption">'
                                 "<b>Table 1</b> Sizes.</p><table")
    assert table.text.startswith("Table 1 Sizes.")
    assert 'data-target-pid="front-p1">1</a>' in para.html
    assert para.text == "See 1 (Table 1)."


def test_a_declaration_in_a_table_float_ends_with_it(tmp_path):
    """A table float is a group: a declaration at its top level closes inside its block (the
    final review's fuzz: `<i>` was left open in the div)."""
    rdr = reader(tmp_path, "\\begin{table}\\itshape\\caption{T.}\\begin{tabular}{l}x\\\\"
                           "\\end{tabular}\\end{table}\nAfter.")
    table, para = blocks(rdr)
    assert table.html.startswith('<div class="tex-table" data-pid="front-p1"><i>'
                                 '<p class="caption">')
    assert table.html.endswith("</table></i></div>")
    assert unbalanced(table.html) == [] and para.html == '<p data-pid="front-p2">After.</p>'


def test_longtable_caption_rows(tmp_path):
    rdr = reader(tmp_path, "\\begin{longtable}{ll}\\caption{Long.}\\\\ a & b \\\\ \\endhead "
                           "c & d \\\\\\end{longtable}")
    out = table_html(rdr).html
    assert '<p class="caption"><b>Table 1</b> Long.</p><table' in out
    assert out.count("<tr") == 2


@pytest.mark.parametrize("body, why", [
    ("a & b & c \\\\", "a row has more cells than the 2 columns"),
    ("\\multirow{2}{*}{x} & y \\\\ z & w \\\\", "a \\multirow covers a cell that is not empty"),
])
def test_what_cannot_be_placed_is_shown_as_source(tmp_path, body, why):
    rdr = reader(tmp_path, "\\begin{tabular}{ll}" + body + "\\end{tabular}")
    block = table_html(rdr)
    assert block.html.startswith('<div class="tex-table" data-pid="front-p1">'
                                 '<pre class="tex-raw">\\begin{tabular}{ll}')
    assert rdr.check() == [f"main.tex:3: \\begin{{tabular}}: {why}; shown as source"]


def test_rows_from_an_input_fall_back_and_rows_from_a_macro_are_split(tmp_path):
    rdr = reader(tmp_path, "\\begin{tabular}{lr}\\input{rows}\\end{tabular}", split="section",
                 files={"rows.tex": "a & 1 \\\\ b & 2 \\\\\n"})
    assert table_html(rdr).html.startswith('<div class="tex-table" data-pid="front-p1">'
                                           '<pre class="tex-raw">\\begin{tabular}{lr}\\input')
    assert rdr.check() == ["main.tex:3: \\begin{tabular}: a cell holds an & that does not "
                           "separate cells (one inside braces, or from an \\input), so its row "
                           "cannot be split; shown as source"]
    rdr = reader(tmp_path, "\\begin{tabular}{ll}\\myrow\\myrow\\end{tabular}",
                 preamble="\\newcommand{\\myrow}{x & y \\\\}\n")
    row = '<tr><td class="al-l">x</td><td class="al-l">y</td></tr>'
    assert table_html(rdr).html.count(row) == 2
    assert rdr.check() == []


def test_a_longtable_caption_is_numbered_and_names_the_longtable(tmp_path):
    rdr = reader(tmp_path, (
        "\\begin{table}\\caption{First.}\\begin{tabular}{l}a\\end{tabular}\\end{table}\n"
        "\\begin{longtable}{ll}\\caption{Long.}\\label{tab:long}\\\\ a & b \\\\\\end{longtable}\n"
        "\\begin{table}\\caption{Third.}\\label{tab:third}\\begin{tabular}{l}c\\end{tabular}"
        "\\end{table}\nAfter.\\label{after}\n\n"
        "See \\ref{tab:long}, \\ref{tab:third} and \\ref{after}."))
    first, long_, third, after, para = blocks(rdr)
    assert '<p class="caption"><b>Table 2</b> Long.</p><table' in long_.html
    assert long_.html.count("<tr") == 1
    assert third.text.startswith("Table 3 Third.")
    assert f'data-target-pid="{long_.pid}">2</a>' in para.html
    assert para.text == "See 2, 3 and ??."
    assert rdr.check() == ["main.tex:8: \\ref{after}: names nothing numbered"]


def test_cells_under_a_multirow_in_the_usual_idioms(tmp_path):
    rdr = reader(tmp_path, "\\begin{tabular}{lll}"
                           "\\multicolumn{2}{c}{\\multirow{2}{*}{x}} & a \\\\"
                           "\\multicolumn{2}{c}{} & b \\\\"
                           "\\multirow{2}{*}{y} & c & d \\\\"
                           "\\cellcolor{gray} & e & f \\\\"
                           "\\multirow{2}{*}{z} & & \\\\"
                           " & & \\\\"
                           "g & h & i \\\\\\end{tabular}")
    td = '<td class="al-l">{}</td>'.format
    assert table_html(rdr).html == (
        '<div class="tex-table" data-pid="front-p1"><table class="tex-tabular"><tbody>'
        '<tr><td class="al-c" colspan="2" rowspan="2">x</td>' + td("a") + "</tr>"
        "<tr>" + td("b") + "</tr>"
        '<tr><td class="al-l" rowspan="2">y</td>' + td("c") + td("d") + "</tr>"
        "<tr>" + td("e") + td("f") + "</tr>"
        '<tr><td class="al-l" rowspan="2">z</td>' + td("") + td("") + "</tr>"
        "<tr>" + td("") + td("") + "</tr>"
        "<tr>" + td("g") + td("h") + td("i") + "</tr></tbody></table></div>")
    assert rdr.check() == []


def test_makecell_and_shortstack_join_their_lines(tmp_path):
    rdr = reader(tmp_path, "\\begin{tabular}{ll}\\makecell[c]{one\\\\two} & "
                           "\\shortstack[l]{a\\\\b}\\\\\\end{tabular}")
    assert ('<td class="al-l">one<br>two</td><td class="al-l">a<br>b</td>'
            in table_html(rdr).html)
    assert rdr.check() == []


def test_tabularx_and_tabular_star_read_their_width(tmp_path):
    rdr = reader(tmp_path, "\\begin{tabularx}{\\textwidth}{lX}a & b\\\\\\end{tabularx}\n"
                           "\\begin{tabular*}{\\textwidth}{@{\\extracolsep{\\fill}}lr}c & d\\\\"
                           "\\end{tabular*}")
    first, second = blocks(rdr)
    assert first.html.endswith('<tr><td class="al-l">a</td><td class="al-l">b</td></tr>'
                               "</tbody></table></div>")
    assert second.html.endswith('<tr><td class="al-l">c</td><td class="al-r">d</td></tr>'
                                "</tbody></table></div>")
    assert rdr.check() == []
