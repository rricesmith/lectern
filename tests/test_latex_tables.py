import pytest

from latexkit import blocks, reader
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
])
def test_column_specs(spec, aligns, borders):
    cols = parse_spec(spec)
    assert "".join(c.align for c in cols) == aligns
    assert [(c.left, c.right) for c in cols] == borders


def test_bad_spec():
    with pytest.raises(TableError):
        parse_spec("p{3cm")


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


def test_longtable_caption_rows(tmp_path):
    rdr = reader(tmp_path, "\\begin{longtable}{ll}\\caption{Long.}\\\\ a & b \\\\ \\endhead "
                           "c & d \\\\\\end{longtable}")
    out = table_html(rdr).html
    assert '<p class="caption">Long.</p><table' in out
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
