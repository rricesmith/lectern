"""LaTeX source -> tokens, following TeX's own rules for spaces, line ends and comments (P4 spec
§4.1).

The lexer knows only the commands whose argument must never be tokenized: `\\verb`, the
verbatim-like environments and the URL argument of `\\url` / `\\href` (which may hold `%` and
`#`). Everything else is the converter's business.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

CS = "cs"              # a control sequence; value is its name ("section", "%", " ")
BGROUP = "bgroup"      # {
EGROUP = "egroup"      # }
MATH = "math"          # $
ALIGN = "align"        # &
PARAM = "param"        # #1 .. #9 (value is the digit) or ## (value "#")
TILDE = "tilde"        # ~
SPACE = "space"
PAR = "par"            # a blank line
TEXT = "text"          # a run of ordinary characters; "[", "]" and "*" always stand alone
VERB = "verb"          # \verb|...|; value is the content
VERBATIM = "verbatim"  # a verbatim-like environment; arg is its name, value its content
RAWARG = "rawarg"      # the braced first argument of \url / \href, read raw
SPECIAL_KINDS = ("boundary", "endframe", "stop")   # made by the converter, never by the lexer

VERBATIM_ENVS = ("verbatim", "verbatim*", "Verbatim", "lstlisting", "minted", "comment")
RAW_ARG_COMMANDS = ("url", "href")
SINGLE = "[]*"
STOPS = set("\\{}$&#~% \t\n") | set(SINGLE)
RE_VERBATIM_BEGIN = re.compile(r"[ \t]*\{(" + "|".join(re.escape(e) for e in VERBATIM_ENVS)
                               + r")\}")


@dataclass(slots=True)
class Token:
    kind: str
    value: str
    src: int           # index into the converter's file list
    line: int          # 1-based line of the token's first character
    depth: int = 0     # macro expansion depth (0: written in the source)
    origin: int = 0    # the top-level macro expansion it came from (0: none)
    arg: str = ""      # VERBATIM: the environment name


def _letter(c: str) -> bool:
    return ("a" <= c <= "z") or ("A" <= c <= "Z") or c == "@"


def prepare(text: str) -> str:
    """A file's text as the lexer reads it: no BOM, `\\n` line ends (a lone CR is a space), and
    U+FFFD for a NUL (the converter's placeholders are delimited by NULs)."""
    if text.startswith("\N{BYTE ORDER MARK}"):
        text = text[1:]
    return (text.replace("\r\n", "\n").replace("\r", " ")
            .replace("\x00", "\N{REPLACEMENT CHARACTER}"))


def tokenize(text: str, src: int = 0) -> list:
    """Tokens of `text` (already through prepare()). States as in TeX: N at the start of a line
    (blanks skipped, a line end is a paragraph break), M mid-line (a line end is a space), S
    after a space or a control word (blanks and a line end skipped)."""
    out = []
    i, n, line, state = 0, len(text), 1, "N"
    while i < n:
        c = text[i]
        if c == "\\":
            if i + 1 >= n:
                out.append(Token(TEXT, "\\", src, line))
                i += 1
                state = "M"
                continue
            d = text[i + 1]
            if _letter(d):
                j = i + 1
                while j < n and _letter(text[j]):
                    j += 1
                name = text[i + 1:j]
                if name == "verb" and j < n:
                    star = text[j] == "*"
                    k = j + 1 if star else j
                    if k < n and text[k] not in " \t\n":
                        end = text.find(text[k], k + 1)
                        stop = text.find("\n", k + 1)
                        if end != -1 and (stop == -1 or end < stop):
                            out.append(Token(VERB, text[k + 1:end], src, line))
                            i, state = end + 1, "M"
                            continue
                if name == "begin":
                    m = RE_VERBATIM_BEGIN.match(text, j)
                    if m:
                        env = m.group(1)
                        close = text.find("\\end{" + env + "}", m.end())
                        body_end = n if close == -1 else close
                        body = text[m.end():body_end]
                        out.append(Token(VERBATIM, body, src, line, arg=env))
                        line += text.count("\n", i, body_end)
                        i = n if close == -1 else close + len("\\end{" + env + "}")
                        state = "M"
                        continue
                out.append(Token(CS, name, src, line))
                i, state = j, "S"
                if name in RAW_ARG_COMMANDS:
                    k = i
                    while k < n and text[k] in " \t":
                        k += 1
                    if k < n and text[k] == "{":
                        depth, m = 0, k
                        while m < n:
                            if text[m] == "{":
                                depth += 1
                            elif text[m] == "}":
                                depth -= 1
                                if depth == 0:
                                    break
                            elif text[m] == "\\" and m + 1 < n:
                                m += 1
                            m += 1
                        if m < n:
                            out.append(Token(RAWARG, text[k + 1:m], src, line))
                            line += text.count("\n", k, m)
                            i, state = m + 1, "M"
                continue
            if d == "\n":                      # backslash at a line end: a control space
                out.append(Token(CS, " ", src, line))
                line += 1
                i, state = i + 2, "S"
                continue
            out.append(Token(CS, d, src, line))
            i += 2
            state = "S" if d == " " else "M"
            continue
        if c == "%":
            stop = text.find("\n", i)
            if stop == -1:
                break
            i, line, state = stop + 1, line + 1, "N"
            continue
        if c == "\n":
            if state == "N":
                if not out or out[-1].kind != PAR:
                    out.append(Token(PAR, "", src, line))
            elif state == "M":
                out.append(Token(SPACE, " ", src, line))
            i, line, state = i + 1, line + 1, "N"
            continue
        if c in " \t":
            if state == "M":
                out.append(Token(SPACE, " ", src, line))
                state = "S"
            i += 1
            continue
        state = "M"
        if c == "{":
            out.append(Token(BGROUP, "{", src, line))
        elif c == "}":
            out.append(Token(EGROUP, "}", src, line))
        elif c == "$":
            out.append(Token(MATH, "$", src, line))
        elif c == "&":
            out.append(Token(ALIGN, "&", src, line))
        elif c == "~":
            out.append(Token(TILDE, "~", src, line))
        elif c == "#":
            if i + 1 < n and (text[i + 1].isdigit() or text[i + 1] == "#"):
                out.append(Token(PARAM, text[i + 1], src, line))
                i += 2
                continue
            out.append(Token(TEXT, "#", src, line))
        elif c in SINGLE:
            out.append(Token(TEXT, c, src, line))
        else:
            j = i + 1
            while j < n and text[j] not in STOPS:
                j += 1
            out.append(Token(TEXT, text[i:j], src, line))
            i = j
            continue
        i += 1
    return out


def detokenize(tokens) -> str:
    """Tokens back to LaTeX source (comments gone, spacing normalised). Used for math, for paths
    and keys, and for the raw rendering of what the converter does not know."""
    out = []
    for i, t in enumerate(tokens):
        k = t.kind
        if k == CS:
            out.append("\\" + t.value)
            if _letter(t.value[:1]) and i + 1 < len(tokens):
                nxt = tokens[i + 1]
                if nxt.kind == TEXT and _letter(nxt.value[:1]):
                    out.append(" ")
        elif k == PARAM:
            out.append("#" + t.value)
        elif k == PAR:
            out.append("\n\n")
        elif k == VERB:
            out.append("\\verb|" + t.value + "|")
        elif k == VERBATIM:
            out.append("\\begin{" + t.arg + "}" + t.value + "\\end{" + t.arg + "}")
        elif k == RAWARG:
            out.append("{" + t.value + "}")
        elif k in SPECIAL_KINDS:
            continue
        else:
            out.append(t.value)
    return "".join(out)
