from latexkit import blocks, reader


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


def test_runaway_environments_stop(tmp_path):
    rdr = reader(tmp_path, "\\begin{loop}x\\end{loop}",
                 preamble="\\newenvironment{loop}{\\begin{loop}}{}\n")
    assert one(rdr).html == ('<p data-pid="front-p1"><span class="tex-raw">\\begin{loop}</span>'
                             "x</p>")
    assert rdr.check() == [
        "main.tex:4: macro expansion deeper than 50 at \\begin{loop}; rendered as source",
        "main.tex:4: \\begin{loop} is never ended"]
    bomb = ("\\newenvironment{ea}{xxxxxxxxxx}{}\n" +
            "".join(f"\\newenvironment{{e{c}}}{{" + f"\\begin{{e{p}}}\\end{{e{p}}}" * 5 + "}{}\n"
                    for p, c in zip("abcdefg", "bcdefgh")))
    rdr = reader(tmp_path, "\\begin{eh}\\end{eh}", preamble=bomb)
    assert any("macro expansion of more than 20000 tokens at \\begin{" in p
               for p in rdr.check())
    assert len(one(rdr).html) < 200_000


def test_input_cycles_and_deep_inputs_are_not_followed(tmp_path):
    rdr = reader(tmp_path, "before \\input{a} after \\input{main}", split="section",
                 files={"a.tex": "in a \\input{a} \\input{b}", "b.tex": "in b \\input{a}"})
    assert [b.text for b in blocks(rdr)] == ["before", "in a", "in b", "after"]
    assert rdr.check() == [
        "a.tex:1: \\input{a}: a.tex is already being read (an input cycle); not read",
        "b.tex:1: \\input{a}: a.tex is already being read (an input cycle); not read",
        "main.tex:3: \\input{main}: main.tex is already being read (an input cycle); not read"]
    chain = {f"f{i}.tex": f"{i} \\input{{f{i + 1}}}" for i in range(30)}
    rdr = reader(tmp_path, "\\input{f0}", split="section", files=chain)
    assert [b.text for b in blocks(rdr)] == [str(i) for i in range(20)]
    assert rdr.check() == ["f19.tex:1: \\input{f20}: inputs nested deeper than 20; not read"]
