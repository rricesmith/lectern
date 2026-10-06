import os
import time

from latexkit import blocks, documents, reader, write


def texts(rdr):
    return [b.text for b in blocks(rdr)]


def test_global_numbering_and_reference_forms(tmp_path):
    rdr = reader(tmp_path, split="chapter", body=(
        "\\section{A}\\label{sec:a}\n\\subsection{B}\\label{sec:b}\nA note.\\label{in:b}\n"
        "\\ref{sec:a} \\ref{sec:b} \\ref{in:b} \\autoref{sec:b} \\cref{sec:a,sec:b} "
        "\\pageref{sec:a} \\ref{nope}"))
    assert texts(rdr)[-1] == "A note. 1 1.1 1.1 Section 1.1 Section 1, Section 1.1 ? ??"
    assert rdr.check() == ["main.tex:6: \\ref{nope}: unresolved"]


def test_chapter_numbering_and_appendix_letters(tmp_path):
    rdr = reader(tmp_path, cls="report", split="chapter", body=(
        "\\chapter{One}\\section{S}\n"
        "\\chapter{Two}\\label{ch:two}\\section{T}\\label{sec:t}\n"
        "\\appendix\\chapter{Extra}\\label{app:x}\\section{X}\\label{sec:x}\n"
        "\\ref{ch:two} \\ref{sec:t} \\ref{app:x} \\ref{sec:x} \\autoref{app:x} "
        "\\autoref{ch:two}"))
    titles = [d.title for d in documents(rdr)]
    assert titles == ["1 One", "2 Two", "A Extra"]
    assert texts(rdr)[-1] == "2 2.1 A A.1 Appendix A Chapter 2"


def test_starred_headings_and_secnumdepth(tmp_path):
    rdr = reader(tmp_path, split="chapter", preamble="\\setcounter{secnumdepth}{1}\n",
                 body="\\section{A}\\subsection{B}\\section*{C}\\section{D}")
    assert [b.text for b in blocks(rdr) if b.tag.startswith("h")] == ["1 A", "B", "C", "2 D"]


def test_a_label_before_any_counter_names_nothing(tmp_path):
    rdr = reader(tmp_path, "Text\\label{early} and \\ref{early}.")
    assert texts(rdr) == ["Text and ??."]
    assert rdr.check() == ["main.tex:3: \\ref{early}: names nothing numbered"]


def test_duplicate_labels_are_reported(tmp_path):
    rdr = reader(tmp_path, split="chapter",
                 body="\\section{A}\\label{x}\n\\section{B}\\label{x}\n\\ref{x}")
    assert texts(rdr)[-1] == "1"
    assert rdr.check()[0] == "main.tex:4: duplicate \\label{x} (first at main.tex:3)"


def _aux_project(tmp_path):
    rdr = reader(tmp_path, split="chapter",
                 body="\\section{A}\\label{sec:a}\n\\section{B}\\label{sec:b}\n"
                      "\\ref{sec:a} \\ref{sec:b} \\pageref{sec:b}")
    write(tmp_path, "main.aux", "\\@input{more.aux}\n\\newlabel{sec:a}{{1}{1}}\n")
    write(tmp_path, "more.aux", "\\newlabel{sec:b}{{7}{12}}\n")
    future = time.time() + 60
    for name in ("main.aux", "more.aux"):
        os.utime(tmp_path / name, (future, future))
    return rdr


def test_a_fresh_aux_wins_for_labelled_things(tmp_path):
    rdr = _aux_project(tmp_path)
    assert texts(rdr) == ["1 A", "7 B", "1 7 12"]
    assert rdr.check() == ["main.tex:4: \\label{sec:b}: lectern numbers it 2, the .aux says 7"]


def test_a_stale_or_disabled_aux_is_ignored(tmp_path):
    rdr = _aux_project(tmp_path)
    past = time.time() - 3600
    os.utime(tmp_path / "main.aux", (past, past))
    assert texts(rdr) == ["1 A", "2 B", "1 2 ?"]
    assert rdr.check() == ["main.aux is older than the sources; numbers computed by lectern; "
                           "recompile to refresh"]
    rdr = reader(tmp_path, split="chapter", aux="",
                 body="\\section{A}\\label{sec:a}\n\\ref{sec:a}")
    assert texts(rdr) == ["1 A", "1"] and rdr.check() == []


def test_citations(tmp_path):
    files = {"refs.bib": "@book{k1, author={Ann Bee}, title={One}, year=2001}\n"
                         "@book{k2, author={Cy Dee}, title={Two}, year=2002}\n"}
    rdr = reader(tmp_path, "\\cite{k1} \\citep{k1,k2} \\citet[see][p.~3]{k2} \\cite{gone} "
                           "\\cite{TODO-x} \\nocite{k2}\n\\bibliography{refs}", files=files)
    (block,) = blocks(rdr)
    assert block.text == "[k1] [k1, k2] [see k2, p.\xa03] [gone] [TODO-x]"
    assert '<span class="cite" data-key="k1" title="Bee (2001). One.">[k1]</span>' in block.html
    assert 'title="Bee (2001). One.; Dee (2002). Two."' in block.html
    assert '<span class="cite missing" data-key="gone">' in block.html
    assert '<span class="cite todo" data-key="TODO-x">' in block.html
    assert rdr.check() == ["main.tex:3: cite key 'gone' is in no .bib file"]


def test_citations_without_a_bibliography(tmp_path):
    rdr = reader(tmp_path, "\\cite{any}")
    assert '<span class="cite" data-key="any">[any]</span>' in blocks(rdr)[0].html
    assert rdr.check() == []
    rdr = reader(tmp_path, "\\cite{any}\\bibliography{none}")
    assert rdr.check() == ["none.bib: bibliography file not found"]


def test_a_label_after_a_footnote_names_the_heading(tmp_path):
    rdr = reader(tmp_path, cls="report", split="chapter", body=(
        "\\chapter{Title\\footnote{Based on a paper.}}\\label{ch:t}\nSee \\autoref{ch:t}."))
    assert texts(rdr) == ["See Chapter 1."]
    rdr = reader(tmp_path, split="chapter", body=(
        "\\section{A}\\subsection{B} T\\footnote{x}\\footnote{y} \\label{after}\n"
        "\\ref{after} \\autoref{after}"))
    assert texts(rdr)[-1] == "T1x2y 1.1 Section 1.1"


def test_a_label_after_an_equation_or_a_list_names_the_heading(tmp_path):
    rdr = reader(tmp_path, split="chapter", body=(
        "\\section{A}\\subsection{B}\n"
        "\\begin{equation}x\\end{equation}\\begin{equation}y\\label{eq:y}\\end{equation}\n"
        "After.\\label{after-eq}\n"
        "\\begin{enumerate}\\item a\\item b\\item c\\label{it:c}\\end{enumerate}\n"
        "Later.\\label{after-list}\n"
        "\\ref{eq:y} \\ref{after-eq} \\ref{it:c} \\autoref{after-list}"))
    assert texts(rdr)[-1] == "Later. 2 1.1 3 Section 1.1"
