import pytest

from latexkit import blocks, bounded, reader


def one(rdr):
    (block,) = blocks(rdr)
    return block


def test_newcommand_arguments_defaults_and_renew(tmp_path):
    rdr = reader(tmp_path, "\\greet{Ada}, \\greet[Hi]{Bo}. \\name.",
                 preamble="\\newcommand{\\greet}[2][Hello]{#1 #2}\n"
                          "\\newcommand\\name{old}\\renewcommand{\\name}{new}\n"
                          "\\providecommand{\\name}{ignored}\n")
    assert one(rdr).text == "Hello Ada, Hi Bo. new."


def test_def_let_and_math_operators(tmp_path):
    rdr = reader(tmp_path, "\\pair{a}{b} \\strong{s} $\\diff x$ $\\vecx{v}$",
                 preamble="\\def\\pair#1#2{(#1, #2)}\n\\let\\strong\\textbf\n"
                          "\\DeclareMathOperator{\\diff}{d}\n"
                          "\\newcommand{\\vecx}[1]{\\mathbf{#1}}\n")
    block = one(rdr)
    assert block.text.startswith("(a, b) ")
    assert "<b>s</b>" in block.html
    assert ">\\operatorname{d}x</span>" in block.html
    assert ">\\mathbf{v}</span>" in block.html


def test_a_definition_in_the_body_applies_from_there_on(tmp_path):
    rdr = reader(tmp_path, "\\newcommand{\\x}{first}\\x{} then \\renewcommand{\\x}{second}\\x")
    assert one(rdr).text == "first then second"


def test_environments_with_arguments(tmp_path):
    rdr = reader(tmp_path, "\\begin{boxed}{Note}inside\\end{boxed}",
                 preamble="\\newenvironment{boxed}[1]{\\textbf{#1:} }{ (end)}\n")
    assert one(rdr).text == "Note: inside (end)"


def test_unsupported_definitions_are_reported_only_when_used(tmp_path):
    rdr = reader(tmp_path, "plain", preamble="\\def\\delim#1.{#1}\n")
    assert rdr.check() == []
    rdr = reader(tmp_path, "use \\delim x.", preamble="\\def\\delim#1.{#1}\n")
    assert '<span class="tex-raw">\\delim</span>' in one(rdr).html
    assert rdr.check() == ["main.tex:4: macro \\delim is not expanded: it has delimited "
                           "parameters (\\def)"]


def test_runaway_expansions_stop(tmp_path):
    rdr = reader(tmp_path, "a \\loop{} b", preamble="\\newcommand{\\loop}{\\loop}\n")
    assert "a" in one(rdr).text and "b" in one(rdr).text
    assert rdr.check() == ["main.tex:4: macro expansion deeper than 50 at \\loop; rendered as "
                           "source"]
    bomb = ("\\newcommand{\\a}{xxxxxxxxxx}\n" +
            "".join(f"\\newcommand{{\\{c}}}{{\\{p}\\{p}\\{p}\\{p}\\{p}}}\n"
                    for p, c in zip("abcdefg", "bcdefgh")))
    rdr = reader(tmp_path, "\\h", preamble=bomb)
    assert any("macro expansion of more than 20000 tokens" in p for p in rdr.check())


def test_macros_expand_in_paths_labels_and_keys(tmp_path):
    rdr = reader(tmp_path, "\\section{S}\\label{\\pre:x} see \\ref{\\pre:x} \\cite{\\key}",
                 preamble="\\newcommand{\\pre}{sec}\\newcommand{\\key}{k1}\n")
    out = "\n".join(b.html for b in blocks(rdr))
    assert ">1</a>" in out and 'data-key="k1"' in out


def bounded_blocks(out) -> list:
    return [b for doc in out["documents"] for b in doc["blocks"]]


# The recursion tests parse in a child process (latexkit.bounded): if the bug came back they
# would fail on a timeout, not hang the suite.

def test_runaway_environments_stop(tmp_path):
    out = bounded(tmp_path / "loop", "\\begin{loop}x\\end{loop}",
                  preamble="\\newenvironment{loop}{\\begin{loop}}{}\n")
    assert [b["html"] for b in bounded_blocks(out)] == [
        '<p data-pid="front-p1"><span class="tex-raw">\\begin{loop}</span>x</p>']
    assert out["check"] == [
        "main.tex:4: macro expansion deeper than 50 at \\begin{loop}; rendered as source",
        "main.tex:4: \\begin{loop} is never ended"]
    bomb = ("\\newenvironment{ea}{xxxxxxxxxx}{}\n" +
            "".join(f"\\newenvironment{{e{c}}}{{" + f"\\begin{{e{p}}}\\end{{e{p}}}" * 5 + "}{}\n"
                    for p, c in zip("abcdefg", "bcdefgh")))
    out = bounded(tmp_path / "bomb", "\\begin{eh}\\end{eh}", preamble=bomb)
    assert any("macro expansion of more than 20000 tokens at \\begin{" in p
               for p in out["check"])
    assert sum(len(b["html"]) for b in bounded_blocks(out)) < 200_000


def test_input_cycles_and_deep_inputs_are_not_followed(tmp_path):
    out = bounded(tmp_path / "cycle", "before \\input{a} after \\input{main}", split="section",
                  files={"a.tex": "in a \\input{a} \\input{b}", "b.tex": "in b \\input{a}"})
    assert [b["text"] for b in bounded_blocks(out)] == ["before", "in a", "in b", "after"]
    assert out["check"] == [
        "a.tex:1: \\input{a}: a.tex is already being read (an input cycle); not read",
        "b.tex:1: \\input{a}: a.tex is already being read (an input cycle); not read",
        "main.tex:3: \\input{main}: main.tex is already being read (an input cycle); not read"]
    chain = {f"f{i}.tex": f"{i} \\input{{f{i + 1}}}" for i in range(30)}
    out = bounded(tmp_path / "chain", "\\input{f0}", split="section", files=chain)
    assert [b["text"] for b in bounded_blocks(out)] == [str(i) for i in range(20)]
    assert out["check"] == ["f19.tex:1: \\input{f20}: inputs nested deeper than 20; not read"]


def test_a_user_environment_is_a_group(tmp_path):
    rdr = reader(tmp_path, "\\begin{loud}Loud\\end{loud}\n\nQuiet.",
                 preamble="\\newenvironment{loud}{\\bfseries}{}\n")
    assert [b.html for b in blocks(rdr)] == ['<p data-pid="front-p1"><b>Loud</b></p>',
                                            '<p data-pid="front-p2">Quiet.</p>']
    assert rdr.check() == []


WRAPPERS = ("\\newenvironment{myquote}{\\begin{quote}\\small}{\\end{quote}}\n"
            "\\newenvironment{mycenter}{\\begin{center}}{\\end{center}}\n"
            "\\newenvironment{steps}{\\begin{enumerate}}{\\end{enumerate}}\n"
            "\\newenvironment{outer}{\\begin{myquote}}{\\end{myquote}}\n")


def test_a_user_environment_ends_before_the_check(tmp_path):
    rdr = reader(tmp_path, preamble=WRAPPERS, body=(
        "\\begin{myquote}Said.\\end{myquote}\n\\begin{mycenter}Middle.\\end{mycenter}\n"
        "\\begin{steps}\\item one\\item two\\end{steps}\n\\begin{outer}Deep.\\end{outer}"))
    assert [(b.tag, b.text) for b in blocks(rdr)] == [
        ("blockquote", "Said."), ("p", "Middle."), ("ol", "onetwo"), ("blockquote", "Deep.")]
    assert rdr.check() == []


def test_a_mismatched_end_is_still_reported_once(tmp_path):
    rdr = reader(tmp_path, preamble=WRAPPERS, body=(
        "\\begin{myquote}\\begin{center}Said.\\end{myquote}\n"
        "\\begin{itemize}\\item a\\begin{center}b\\end{itemize}"))
    assert rdr.check() == ["main.tex:7: \\begin{center} is ended by \\end{quote}",
                           "main.tex:8: \\begin{center} is ended by \\end{itemize}"]


def test_a_user_environment_never_ended_is_one_problem(tmp_path):
    rdr = reader(tmp_path, "A \\input{d} B", split="section", preamble=WRAPPERS,
                 files={"d.tex": "\\begin{outer}in"})
    assert [(b.tag, b.text) for b in blocks(rdr)] == [("p", "A"), ("blockquote", "in"),
                                                     ("p", "B")]
    assert rdr.check() == ["d.tex:1: \\begin{outer} is never ended"]


INNER = "\\newenvironment{inner}{}{\\end{quote}}\n"     # its end code ends what is around it


@pytest.mark.parametrize("body, files, expected, problems", [
    ("\\begin{quote}\\begin{inner}x\\end{quote} after", {},
     [("blockquote", "x"), ("p", "after")],
     ["main.tex:4: \\begin{inner} is ended by \\end{quote}"]),
    ("\\begin{quote}\\begin{inner}x\\end{inner} y\\end{quote} after", {},
     [("blockquote", "x"), ("p", "y after")],
     ["main.tex:4: \\begin{inner} is ended by \\end{quote}",
      "main.tex:4: \\end{quote} without a matching \\begin"]),
    ("A \\input{d} B", {"d.tex": "\\begin{quote}\\begin{inner}x"},
     [("p", "A"), ("blockquote", "x"), ("p", "B")], ["d.tex:1: \\begin{inner} is never ended"]),
])
def test_end_code_that_ends_the_environment_around_it(tmp_path, body, files, expected, problems):
    # Parsed in a child process (latexkit.bounded): this used to raise IndexError.
    out = bounded(tmp_path, body, preamble=INNER, files=files, split="section")
    assert [(b["tag"], b["text"]) for b in bounded_blocks(out)] == expected
    assert out["check"] == problems
