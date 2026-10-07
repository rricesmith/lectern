"""Display-math rewriting and macro substitution (P4 spec §4.3, §4.4): the pure parts."""
from lectern.modules.reviewer.latex import mathenv
from lectern.modules.reviewer.latex.lexer import PARAM, TEXT, Token, detokenize, prepare, tokenize
from lectern.modules.reviewer.latex.macros import substitute


def test_split_rows_ignores_nested_rows_and_braces():
    rows = mathenv.split_rows("a \\\\ {b \\\\ c} \\\\[2pt] \\begin{cases} x \\\\ y \\end{cases}")
    assert [r.text.strip() for r in rows] == ["a", "{b \\\\ c}",
                                             "\\begin{cases} x \\\\ y \\end{cases}"]
    assert rows[1].sep == "\\\\[2pt]"


def test_plan_reads_labels_tags_and_notag_per_row():
    out_env, rows, numbered, single = mathenv.plan(
        "align", "a&=b \\label{x} \\\\ c&=d \\nonumber \\\\ e&=f \\tag{T}")
    assert (out_env, numbered, single) == ("align*", True, False)
    assert [(r.labels, r.numbered, r.tag) for r in rows] == [
        (["x"], True, None), ([], False, None), ([], True, "T")]
    assert "\\label" not in rows[0].text and "\\nonumber" not in rows[1].text


def test_render_writes_the_numbers_in():
    out_env, rows, _numbered, _single = mathenv.plan("gather", "a \\\\[2pt] b")
    assert mathenv.render(out_env, rows, ["1", "2"]) == (
        "\\begin{gather*}\na \\tag{1} \\\\[2pt]\nb \\tag{2}\n\\end{gather*}")
    out_env, rows, _numbered, single = mathenv.plan("equation", "x \\\\ y")
    assert single and len(rows) == 1
    assert mathenv.render(out_env, rows, ["3"]) == "x \\\\ y \\tag{3}"


def test_fix_and_strip_labels():
    assert mathenv.fix("30\\textdegree + a\\textless b") == "30^{\\circ} + a< b"
    assert mathenv.strip_labels("x\\label{a} = y\\label{b}") == ("x = y", ["a", "b"])


def test_substitute_fills_arguments_and_restamps_tokens():
    body = tokenize(prepare("<#1|#2|##1>"))
    at = Token("cs", "m", 3, 17, depth=2, origin=9)
    args = [tokenize(prepare("a")), tokenize(prepare("b c"))]
    out = substitute(body, args, at, 9)
    assert detokenize(out) == "<a|b c|#1>"
    assert {(t.src, t.line, t.depth, t.origin) for t in out} == {(3, 17, 3, 9)}
    assert [t.kind for t in out if t.kind == PARAM] == [PARAM]
    assert out[0].kind == TEXT
