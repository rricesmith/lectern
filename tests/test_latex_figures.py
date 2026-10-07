"""Figures in LaTeX documents (P4 spec §5.1, §5.2): placement, numbering, subfigures, slots."""
from latexkit import blocks, documents, reader
from lectern.modules.reviewer.figures import source_slot


def png(root, name):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n")
    return path


def slots(rdr, roots):
    return [source_slot(fig, roots) for doc in documents(rdr) for fig in doc.figures]


def test_figures_become_slots_placed_after_their_paragraph(tmp_path):
    png(tmp_path, "figs/one.png")
    png(tmp_path, "figs/two.png")
    rdr = reader(tmp_path, preamble="\\graphicspath{{figs/}}\\newcommand{\\fd}{figs}\n",
                 body="\\begin{figure}\\includegraphics{one}\\caption{First.}"
                      "\\label{fig:My First}\\end{figure}\n"
                      "Text with \\ref{fig:My First}.\n\n"
                      "\\begin{figure}\\includegraphics{\\fd/two.png}\\caption{Second.}"
                      "\\end{figure}\n"
                      "\\begin{figure}\\centering stray words\\end{figure}")
    roots = [("project", tmp_path)]
    first, second, third = slots(rdr, roots)
    assert first["kind"] == "file" and first["src"] == "/files/project/figs/one.png"
    assert (first["fid"], first["number"], first["at_start"]) == ("my-first", "1", True)
    assert first["caption_html"] == ('<span class="caption-text" data-pid="front-p1">First.'
                                     "</span>")
    assert (second["fid"], second["after_pid"], second["at_start"]) == ("two", "front-p2", False)
    assert third["kind"] == "placeholder" and third["number"] is None
    caption, text_block, caption2 = blocks(rdr)
    assert caption.in_figure == "my-first" and caption2.in_figure == "two"
    assert 'data-target-fid="my-first">1</a>' in text_block.html
    assert rdr.check() == ["main.tex:8: text inside a figure environment is not shown"]


def test_subfigures_continued_floats_and_their_references(tmp_path):
    for name in ("a", "b", "c"):
        png(tmp_path, f"{name}.png")
    rdr = reader(tmp_path, split="chapter", body=(
        "\\begin{figure}\\begin{subfigure}{.5\\linewidth}\\includegraphics{a}"
        "\\caption{Left.}\\label{fig:a}\\end{subfigure}"
        "\\subfloat[Right.]{\\includegraphics{b}\\label{fig:b}}"
        "\\caption{Both.}\\label{fig:ab}\\end{figure}\n"
        "\\begin{figure}\\ContinuedFloat\\begin{subfigure}{1\\linewidth}\\includegraphics{c}"
        "\\caption{More.}\\end{subfigure}\\caption{Both, continued.}\\end{figure}\n"
        "\\ref{fig:a} \\ref{fig:b} \\ref{fig:ab}"))
    roots = [("project", tmp_path)]
    first, second = slots(rdr, roots)
    assert first["kind"] == "panels" and first["number"] == "1"
    assert [(p["letter"], p["caption_html"], p["src"]) for p in first["panels"]] == [
        ("a", "Left.", "/files/project/a.png"), ("b", "Right.", "/files/project/b.png")]
    assert second["number"] == "1 (continued)"
    assert [p["letter"] for p in second["panels"]] == ["c"]
    assert blocks(rdr)[-1].text == "1a 1b 1"


def test_a_missing_image_is_a_panel_with_an_error(tmp_path):
    rdr = reader(tmp_path, "\\begin{figure}\\includegraphics{gone}\\caption{X}\\end{figure}")
    (slot,) = slots(rdr, [("project", tmp_path)])
    assert slot["kind"] == "panels"
    assert slot["panels"][0]["error"] == "missing: gone"


def test_includegraphics_outside_a_figure_is_a_slot_of_its_own(tmp_path):
    png(tmp_path, "logo.png")
    rdr = reader(tmp_path, "Before.\n\n\\includegraphics{logo}\n\nAfter.")
    (slot,) = slots(rdr, [("project", tmp_path)])
    assert slot["kind"] == "file" and slot["number"] is None and slot["after_pid"] == "front-p1"


def test_figure_ids_are_unique(tmp_path):
    rdr = reader(tmp_path, "\\begin{figure}\\label{fig:x}\\end{figure}"
                           "\\begin{figure}\\label{fig:x2}\\label{x}\\end{figure}"
                           "\\begin{figure}\\includegraphics{dir/x.png}\\end{figure}")
    assert [s["fid"] for s in slots(rdr, [])] == ["x", "x2", "x-2"]
    assert "duplicate" not in " ".join(rdr.check())


def test_a_table_float_in_a_list_is_a_reference_target(tmp_path):
    rdr = reader(tmp_path, "\\begin{itemize}\\item \\begin{table}\\caption{T.}\\label{tab:t}"
                           "\\begin{tabular}{l}x\\end{tabular}\\end{table}\\end{itemize}\n\n"
                           "See \\ref{tab:t}.")
    ul, para = blocks(rdr)
    assert f'<a class="ref" href="#/reviewer/front" data-target-pid="{ul.pid}">1</a>' in para.html


def test_reference_links_point_at_blocks_slots_and_items(tmp_path):
    rdr = reader(tmp_path, split="section", body=(
        "\\section{Intro}\\label{sec:intro}\n\\subsection{Sub}\\label{sec:sub}\n"
        "\\begin{figure}\\caption{F}\\label{fig:f}\\end{figure}\n"
        "\\ref{sec:intro} \\ref{sec:sub} \\ref{fig:f}"))
    last = blocks(rdr)[-1].html
    assert '<a class="ref" href="#/reviewer/intro">1</a>' in last
    assert '<a class="ref" href="#/reviewer/intro" data-target-pid="intro-p1">1.1</a>' in last
    assert '<a class="ref" href="#/reviewer/intro" data-target-fid="f">1</a>' in last


def test_figures_are_numbered_by_chapter(tmp_path):
    rdr = reader(tmp_path, cls="report", split="chapter", body=(
        "\\chapter{One}\\begin{figure}\\caption{F}\\label{fig:f}\\end{figure}\n"
        "\\chapter{Two}\\begin{figure}\\caption{G}\\label{fig:g}\\end{figure}\n"
        "\\ref{fig:f} \\ref{fig:g} \\autoref{fig:g}"))
    assert blocks(rdr)[-1].text == "1.1 2.1 Figure 2.1"


def test_a_label_in_a_subfigure_names_the_subfigure(tmp_path):
    rdr = reader(tmp_path, split="chapter", body=(
        "\\section{S}\\label{sec:s}\n\\begin{figure}"
        "\\begin{subfigure}{.5\\linewidth}\\includegraphics{a}\\caption{Left.\\label{fig:a}}"
        "\\end{subfigure}"
        "\\begin{subfigure}{.5\\linewidth}\\label{fig:b}\\includegraphics{b}\\caption{Right.}"
        "\\end{subfigure}"
        "\\subfloat[Third.\\label{fig:c}]{\\includegraphics{c}}"
        "\\subcaptionbox{Fourth.\\label{fig:d}}{\\includegraphics{d}}"
        "\\caption{All.}\\label{fig:all}\\end{figure}\n"
        "\\ref{fig:a} \\ref{fig:b} \\ref{fig:c} \\ref{fig:d} \\ref{fig:all}"))
    assert blocks(rdr)[-1].text == "1a 1b 1c 1d 1"
    (slot,) = slots(rdr, [])
    assert [(p["letter"], p["caption_html"]) for p in slot["panels"]] == [
        ("a", "Left."), ("b", "Right."), ("c", "Third."), ("d", "Fourth.")]
    assert rdr.check() == []


def test_a_label_after_a_float_names_what_it_did_before(tmp_path):
    rdr = reader(tmp_path, split="chapter", body=(
        "\\section{A}\n\\begin{figure}\\caption{F}\\label{fig:f}\\end{figure}\n"
        "\\section*{U}\\label{sec:u}\n"
        "\\begin{table}\\caption{T}\\label{tab:t}\\end{table}\nAfter.\\label{after}\n\n"
        "\\autoref{sec:u}, \\autoref{after}"))
    last = blocks(rdr)[-1]
    assert last.text == "Section 1, Section 1"
    assert "data-target-fid" not in last.html


def test_a_second_caption_in_one_figure_is_reported(tmp_path):
    rdr = reader(tmp_path, (
        "\\begin{figure}\\begin{minipage}{.5\\linewidth}\\includegraphics{a}\\caption{A.}"
        "\\label{fig:a}\\end{minipage}\n\\begin{minipage}{.5\\linewidth}\\includegraphics{b}"
        "\\caption{B.}\\label{fig:b}\\end{minipage}\\end{figure}\n"
        "\\begin{figure}\\caption{C.}\\label{fig:c}\\end{figure}\n"
        "\\ref{fig:a} \\ref{fig:b} \\ref{fig:c}"))
    first, second = slots(rdr, [])
    assert first["number"] == "1" and "A." in first["caption_html"]
    assert second["number"] == "3"            # LaTeX numbered the second caption 2
    assert blocks(rdr)[-1].text == "1 2 3"
    assert rdr.check() == ["main.tex:4: a second \\caption in one figure is not shown; split "
                           "the figure or use subfigures"]


def test_an_unnumbered_caption_is_still_the_caption(tmp_path):
    rdr = reader(tmp_path, (
        "\\begin{figure}\\includegraphics{a}\\caption*{Plain.}\\end{figure}\n"
        "\\begin{figure}\\caption[Short]{Long text.}\\label{fig:n}\\end{figure}\n"
        "\\begin{table}\\caption*{Bare.}\\begin{tabular}{l}x\\end{tabular}\\end{table}\n"
        "\\ref{fig:n}"))
    first, second = slots(rdr, [])
    assert first["number"] is None and "Plain." in first["caption_html"]
    assert second["number"] == "1" and "Long text." in second["caption_html"]
    assert "Short" not in second["caption_html"]
    assert '<p class="caption">Bare.</p><table' in blocks(rdr)[2].html
    assert blocks(rdr)[-1].text == "1"
    assert rdr.check() == []


def test_continued_letters_skip_a_slot_in_between(tmp_path):
    rdr = reader(tmp_path, (
        "\\begin{figure}\\begin{subfigure}{1\\linewidth}\\includegraphics{a}\\caption{A.}"
        "\\end{subfigure}\\caption{Both.}\\end{figure}\n\n\\includegraphics{logo}\n\n"
        "\\begin{figure}\\ContinuedFloat\\begin{subfigure}{1\\linewidth}\\includegraphics{b}"
        "\\caption{B.}\\end{subfigure}\\caption{Both, continued.}\\end{figure}"))
    first, logo, second = slots(rdr, [])
    assert [p["letter"] for p in first["panels"]] == ["a"]
    assert [p["letter"] for p in second["panels"]] == ["b"]


def test_figure_environment_arguments_are_read(tmp_path):
    rdr = reader(tmp_path, (
        "\\begin{wrapfigure}[10]{r}[0pt]{.4\\textwidth}\\includegraphics{w}\\caption{W.}"
        "\\end{wrapfigure}\n"
        "\\begin{SCfigure}[0.5][h]\\includegraphics{s}\\caption{S.}\\end{SCfigure}\n"
        "\\begin{figure}\\begin{subfigure}[t][3cm][c]{.5\\linewidth}\\includegraphics{a}"
        "\\caption{Sub.}\\end{subfigure}\\caption{F.}\\end{figure}"))
    wrap, sc, sub = slots(rdr, [])
    assert (wrap["number"], sc["number"], sub["number"]) == ("1", "2", "3")
    assert [p["letter"] for p in sub["panels"]] == ["a"]
    assert rdr.check() == []
