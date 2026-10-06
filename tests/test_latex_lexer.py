from lectern.modules.reviewer.latex.lexer import (BGROUP, CS, EGROUP, MATH, PAR, PARAM, RAWARG,
                                                  SPACE, TEXT, VERB, VERBATIM, detokenize,
                                                  prepare, tokenize)


def kinds(text):
    return [(t.kind, t.value) for t in tokenize(prepare(text))]


def test_control_words_swallow_the_spaces_after_them():
    assert kinds("\\alpha  x") == [(CS, "alpha"), (TEXT, "x")]
    assert kinds("\\% x") == [(CS, "%"), (SPACE, " "), (TEXT, "x")]
    assert kinds("a\\ b") == [(TEXT, "a"), (CS, " "), (TEXT, "b")]


def test_line_ends_blank_lines_and_comments_follow_tex():
    assert kinds("a\nb") == [(TEXT, "a"), (SPACE, " "), (TEXT, "b")]
    assert kinds("a\n\n\nb") == [(TEXT, "a"), (SPACE, " "), (PAR, ""), (TEXT, "b")]
    assert kinds("a% note\n   b") == [(TEXT, "a"), (TEXT, "b")]
    assert kinds("a %c\n b") == [(TEXT, "a"), (SPACE, " "), (TEXT, "b")]
    assert kinds("a%\n\nb") == [(TEXT, "a"), (PAR, ""), (TEXT, "b")]


def test_specials_and_single_characters():
    assert kinds("{$&#1~}") == [(BGROUP, "{"), (MATH, "$"), ("align", "&"), (PARAM, "1"),
                                ("tilde", "~"), (EGROUP, "}")]
    assert kinds("x[a]*") == [(TEXT, "x"), (TEXT, "["), (TEXT, "a"), (TEXT, "]"), (TEXT, "*")]


def test_verbatim_verb_and_raw_url_arguments():
    toks = tokenize(prepare("\\verb|a%b| \\begin{verbatim}\n% kept\n\\x\n\\end{verbatim}z"))
    assert (toks[0].kind, toks[0].value) == (VERB, "a%b")
    verbatim = next(t for t in toks if t.kind == VERBATIM)
    assert verbatim.arg == "verbatim" and verbatim.value == "\n% kept\n\\x\n"
    assert toks[-1].value == "z" and toks[-1].line == 4
    url = tokenize(prepare("\\url{http://a.org/x%20y#frag} after"))
    assert (url[1].kind, url[1].value) == (RAWARG, "http://a.org/x%20y#frag")


def test_lines_bom_and_crlf():
    toks = tokenize(prepare("\N{BYTE ORDER MARK}a\r\nb\r\n\r\nc"))
    assert [(t.kind, t.line) for t in toks] == [(TEXT, 1), (SPACE, 1), (TEXT, 2), (SPACE, 2),
                                                (PAR, 3), (TEXT, 4)]


def test_detokenize_round_trips_what_matters():
    assert detokenize(tokenize(prepare("\\frac{a}{b} + \\alpha x"))) == "\\frac{a}{b} + \\alpha x"
    assert detokenize(tokenize(prepare("\\mathrm{d}x"))) == "\\mathrm{d}x"
