import pytest

from latexkit import blocks, documents, reader


def one(rdr):
    (block,) = blocks(rdr)
    return block


def test_ligatures_quotes_and_escapes(tmp_path):
    rdr = reader(tmp_path, "``Quoted'' -- a range---a dash; it's 100\\% \\& \\$5 \\#1 a\\_b "
                           "\\{x\\} \\textbackslash{} Fig.~2")
    assert one(rdr).text == ("“Quoted” – a range—a dash; it’s 100% & $5 "
                             "#1 a_b {x} \\ Fig.\xa02")


def test_accents_and_letters(tmp_path):
    rdr = reader(tmp_path, "caf\\'e na\\\"ive \\c{c}a \\v{s} \\ss{} \\o{} \\'{\\i}")
    assert one(rdr).text == "café naïve ça š ß ø í"


def test_fonts_and_typewriter_keeps_dashes(tmp_path):
    rdr = reader(tmp_path, "\\textbf{bold} \\emph{em} \\texttt{--flag} \\textsc{Sc} "
                           "\\textsuperscript{2} {\\itshape it}")
    out = one(rdr).html
    for part in ("<b>bold</b>", "<em>em</em>", "<code>--flag</code>", '<span class="sc">Sc</span>',
                 "<sup>2</sup>", "<i>it</i>"):
        assert part in out


def test_a_declaration_spanning_paragraphs_is_closed_and_reopened(tmp_path):
    rdr = reader(tmp_path, "{\\bfseries one\n\ntwo} three")
    first, second = blocks(rdr)
    assert first.html.endswith("><b>one</b></p>")
    assert ">" + "<b>two</b> three</p>" in second.html


def test_comments_paragraphs_and_line_breaks(tmp_path):
    rdr = reader(tmp_path, "a% gone\nb\n\nnext\\par last\\\\ line")
    # The line break is markup, not text: the browser's blockText() reads "lastline" too.
    assert [b.text for b in blocks(rdr)] == ["ab", "next", "lastline"]
    assert "<br>" in blocks(rdr)[2].html


def test_footnotes_are_numbered_text(tmp_path):
    rdr = reader(tmp_path, "One.\\footnote{First.} Two.\\footnote{Second.}")
    block = one(rdr)
    assert '<sup class="fn">1</sup><span class="tex-footnote">First.</span>' in block.html
    assert block.text == "One.1First. Two.2Second."


def test_links_only_for_safe_schemes(tmp_path):
    rdr = reader(tmp_path, "\\url{https://a.org/x%20y} \\href{https://b.org}{site} "
                           "\\href{javascript:alert(1)}{bad} \\url{ftp://c.org}")
    out = one(rdr).html
    assert '<a href="https://a.org/x%20y" target="_blank" rel="noopener">' in out
    assert '<a href="https://b.org" target="_blank" rel="noopener">site</a>' in out
    assert "javascript" not in out and "bad" in out
    assert "ftp://c.org" in out and 'href="ftp' not in out


def test_colours_and_notes(tmp_path):
    rdr = reader(tmp_path, "\\textcolor{blue}{b} \\textcolor{red!50}{mix} "
                           "\\textcolor[rgb]{1,0,0}{model} \\textcolor{red}{one\n\ntwo} "
                           "\\todo[inline]{fix} \\hl{mark}",
                 notes=["todo", "textcolor:red"])
    first, second = blocks(rdr)
    assert '<span class="tex-color" data-color="blue">b</span>' in first.html
    assert "mix" in first.text and "red!50" not in first.html and "model" in first.text
    assert '<span class="tex-note">one</span>' in first.html
    assert second.html.count('<span class="tex-note cont">two</span>') == 1
    assert '<span class="tex-note">fix</span>' in second.html
    assert "<mark>mark</mark>" in second.html
    assert documents(rdr)[0].notes == 2


def test_unknown_commands_and_environments_show_as_source(tmp_path):
    rdr = reader(tmp_path, "\\SI{10}{\\meter} works.\n\n\\begin{note}inside\\end{note}")
    first, second = blocks(rdr)
    assert first.html.startswith('<p data-pid="front-p1"><span class="tex-raw">'
                                 "\\SI{10}{\\meter}</span>")
    assert second.tag == "div" and 'class="tex-env" data-env="note"' in second.html
    assert second.text == "inside"
    assert rdr.check() == ["unknown command \\SI (1×, first at main.tex:3)",
                           "unknown environment note (1×, first at main.tex:5)"]


def test_ignore_commands(tmp_path):
    rdr = reader(tmp_path, "a \\SI[x]{10}{\\meter} b", ignore_commands={"SI": 2})
    assert one(rdr).text == "a b"
    assert rdr.check() == []


def test_lists_quotes_verbatim_and_centering(tmp_path):
    rdr = reader(tmp_path, "\\begin{itemize}\\item one \\item two\\end{itemize}\n"
                           "\\begin{enumerate}\\item a\\label{it:a}\\end{enumerate}\n"
                           "\\begin{description}\\item[Key] value\\end{description}\n"
                           "\\begin{quote}said\\end{quote}\n"
                           "\\begin{verbatim}\n<x> & y\n\\end{verbatim}\n"
                           "\\begin{center}centred\\end{center} see \\ref{it:a} and \\verb|v|")
    tags = [b.tag for b in blocks(rdr)]
    assert tags == ["ul", "ol", "dl", "blockquote", "pre", "p", "p"]
    ul, ol, dl, quote, pre, centred, last = blocks(rdr)
    assert ul.html == '<ul data-pid="front-p1"><li>one </li><li>two</li></ul>'
    assert "<dt>Key</dt><dd>value</dd>" in dl.html
    assert pre.html == '<pre data-pid="front-p5">&lt;x&gt; &amp; y</pre>'
    assert centred.text == "centred"
    assert '<a class="ref" href="#/reviewer/front" data-target-pid="front-p2">1</a>' in last.html
    assert "<code>v</code>" in last.html


def test_headings_numbering_and_run_in_paragraphs(tmp_path):
    rdr = reader(tmp_path, "\\section{Intro}\\label{sec:intro}\nText.\n"
                           "\\subsection{Sub}\nMore.\n\\subsubsection{Deep}\n"
                           "\\section*{Unnumbered}\n\\paragraph{Lead.} Body.",
                 split="file")
    # No includes: file mode has no items at all, and the body is not shown.
    assert documents(rdr) == []
    rdr = reader(tmp_path, "Lead in.\n\\section{Intro}\\label{sec:intro}\nText.\n"
                           "\\subsection{Sub}\nMore.\n\\subsubsection{Deep}\n"
                           "\\section*{Unnumbered}\n\\paragraph{Lead.} Body.", split="chapter")
    (doc,) = documents(rdr)
    assert [(b.tag, b.text) for b in doc.blocks] == [
        ("p", "Lead in."), ("h2", "1 Intro"), ("p", "Text."), ("h3", "1.1 Sub"),
        ("p", "More."), ("h4", "1.1.1 Deep"), ("h2", "Unnumbered"), ("p", "Lead. Body.")]


@pytest.mark.parametrize("snippet, expected", [
    ("$a_b$", '<span class="math" data-display="0">a_b</span>'),
    ("\\(x^2\\)", '<span class="math" data-display="0">x^2</span>'),
    ("$30\\textdegree$", '<span class="math" data-display="0">30^{\\circ}</span>'),
    ("$a < b$", '<span class="math" data-display="0">a &lt; b</span>'),
])
def test_inline_math(tmp_path, snippet, expected):
    rdr = reader(tmp_path, "x " + snippet + " y")
    assert expected in one(rdr).html
    assert one(rdr).text == "x  y"


def test_unterminated_math_is_shown_as_source(tmp_path):
    rdr = reader(tmp_path, "price $5 and more\n\nnext")
    assert '<span class="tex-raw">$5 and more</span>' in blocks(rdr)[0].html
    assert rdr.check() == ["main.tex:3: unterminated math: $ is never closed"]


def test_an_environment_is_a_group(tmp_path):
    rdr = reader(tmp_path, "\\begin{center}\\bfseries Title\\end{center}\n\nBody.\n\n"
                           "\\begin{quote}\\itshape Said.\\end{quote}\n"
                           "\\begin{itemize}\\item \\em one\\end{itemize}\nAfter.")
    assert [b.html for b in blocks(rdr)] == [
        '<p data-pid="front-p1"><b>Title</b></p>', '<p data-pid="front-p2">Body.</p>',
        '<blockquote data-pid="front-p3"><i>Said.</i></blockquote>',
        '<ul data-pid="front-p4"><li><em>one</em></li></ul>', '<p data-pid="front-p5">After.</p>']
    assert rdr.check() == []


def test_a_declaration_in_a_list_item_carries_into_the_next(tmp_path):
    # Items are not groups in LaTeX: the declaration goes on, closed and reopened per item.
    rdr = reader(tmp_path, "\\begin{itemize}\\item \\bfseries a \\item b\\end{itemize}\n"
                           "\\begin{description}\\item[K] \\itshape v \\item[L] w"
                           "\\end{description}")
    ul, dl = blocks(rdr)
    assert ul.html == '<ul data-pid="front-p1"><li><b>a </b></li><li><b>b</b></li></ul>'
    assert dl.html == ('<dl data-pid="front-p2"><dt>K</dt><dd><i>v </i></dd>'
                       "<dt><i>L</i></dt><dd><i>w</i></dd></dl>")
