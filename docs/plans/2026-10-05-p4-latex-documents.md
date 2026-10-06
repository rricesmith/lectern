# lectern P4 — LaTeX documents: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A built-in `latex-documents` reader, so a project whose prose is LaTeX turns the reviewer
on with one config line (`reader = "latex-documents"`, written by `lectern init --format latex`)
and everything after that works as it does for markdown: typeset math, numbered headings, figures,
tables and equations, resolved references and citations, comments on any paragraph, caption,
table or equation, and threads that tell an agent which source lines they are about.

**Architecture:** A new package `src/lectern/modules/reviewer/latex/`. A TeX-faithful lexer
(`lexer.py`) feeds a one-pass conversion engine (`convert.py`) that expands user macros
(`macros.py`), keeps output sinks and formatting frames, counts and labels, and dispatches each
command and environment to a handler (`handlers.py`, tables a plugin can extend). Display math is
rewritten for KaTeX (`mathenv.py`), tables become HTML (`tables.py`), figures become slots.
Everything only known after the pass (numbers the `.aux` may override, references, citations) is a
placeholder the reader (`reader.py`) resolves after splitting the nodes into items and giving
every block its pid. `auxfile.py`, `bib.py` and `graphics.py` are pure helpers. The reviewer module
learns reader-placed figures (`source_slot`), source locations for threads and figure checks; the
thread service and CLI expose `source`; `check` finds orphaned thread files; the front end draws
panels, captions inside slots, notes badges and reference clicks.

**Tech Stack:** Python 3.11+ stdlib + `Markdown` (already a dependency); browser ES modules, no
build step; pytest; Node 22+ for the JS harness and the headless browser check.

**Spec:** `docs/specs/2026-10-05-p4-latex-documents-design.md` (read it first, including §17,
its amendments; section numbers below refer to it). Parent: `docs/specs/2026-09-24-architecture.md`.

This plan was written against a working prototype. Every task's code below is that prototype's,
and the repository as it stands after each task was built and tested on its own (the full suite
passes at the end of every task). The prototype also passed the browser check on both example
projects and on the reference thesis (Task 10).

## Global Constraints

- Work on branch `p4-latex` in `C:/Users/17146/Code/lectern`, from `main`; never commit to `main`.
- Python: `requires-python = ">=3.11"`; **no new dependencies** (runtime or dev).
- Every Python module starts with a docstring and `from __future__ import annotations`; lines ≤ 100
  columns; match the surrounding code's naming and comment density.
- Files are UTF-8 with `\n` line ends (the repository's `.gitattributes` says `eol=lf`).
- **Copy code exactly.** Invisible characters are written as named escapes in Python
  (`"\N{NO-BREAK SPACE}"`, `"\N{COMBINING ACUTE ACCENT}"`, `"\N{BYTE ORDER MARK}"`), never as the
  characters themselves; `tests/test_package.py` rejects a raw BOM or line separator. Visible
  typographic characters (`“ ” ‘ ’ – — … ° × ¶`) are written as themselves.
- **Never name a file after a Windows device** (`aux`, `con`, `prn`, `nul`, `com1`…, `lpt1`…, with
  any extension): git on Windows cannot index it. The `.aux` reader is `auxfile.py`.
- Every element with `data-pid` on the reviewer page is a commentable block (the text layer and the
  thread panel collect `[data-pid]`). Markup that points at a block uses `data-target-pid` /
  `data-target-fid` (spec §17.1).
- lectern is project-agnostic: no thesis, paper, field or person is named in code, tests, fixtures
  or docs. The LaTeX example project is invented content (the lake-ice study of the markdown
  example) with the invented people `AB` and `AI`. The reference thesis is named only in the owner's
  `CLAUDE.local.md`.
- The markdown reader and every markdown project behave as before. Their output changes only by
  the new thread `source` field, the `order`/`strict` keys of figure uses, and the orphan-thread
  check.
- Test command (from the lectern root): `python -m pytest -q`. JS tests run under Node through
  `tests/jsharness.py`; a missing `node` fails, never skips.
- Browser check: `python tests/browser/run_check.py` and `python tests/browser/run_check.py
  --example latex` must both end `OK`.
- On Windows, run shell commands with the Bash tool (Git Bash), not PowerShell.
- Commit after each task. End every commit message with a blank line and the `Co-Authored-By:`
  trailer your harness's attribution instructions give you (this repository's history uses
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` when none is given).

## Reading the steps

- **Create `path`:** write the file with exactly the content shown.
- **Change `path`:** a unified diff against the file as the previous tasks left it. Apply it with
  `git apply` (save the block to a temporary file outside the repository first) or make the same
  edit by hand; either way the result must be identical.
- **Run:** the command and what it must print. "Expected: fails" steps confirm a test fails for the
  stated reason before the code exists.

## File map

| File | Task | Responsibility |
|---|---|---|
| `src/lectern/modules/reviewer/latex/__init__.py` | 1 | package marker |
| `src/lectern/modules/reviewer/latex/lexer.py` | 1 | LaTeX → tokens, TeX's rules for spaces, line ends, comments; verbatim, `\verb`, raw URL arguments; `detokenize` |
| `src/lectern/modules/reviewer/latex/macros.py` | 2 | user macro data, argument substitution, expansion limits |
| `src/lectern/modules/reviewer/latex/mathenv.py` | 2 | display environments → KaTeX forms with explicit `\tag`s |
| `src/lectern/modules/reviewer/latex/auxfile.py` | 3 | the `.aux` file: label → (number, page), `\@input` followed |
| `src/lectern/modules/reviewer/latex/bib.py` | 3 | `.bib` → key → "Surname et al. (Year). Title." |
| `src/lectern/modules/reviewer/latex/graphics.py` | 3 | `\includegraphics` paths → a viewable file inside a figure root |
| `src/lectern/modules/reviewer/latex/nodes.py` | 4 | blocks, headings, slots, item marks, `Numbered`; text helpers |
| `src/lectern/modules/reviewer/latex/sources.py` | 4 | the files read, contained in the project root; `\input` candidates |
| `src/lectern/modules/reviewer/latex/convert.py` | 4 | the conversion engine: stream, macro expansion, sinks, frames, counters, labels, math, references, citations |
| `src/lectern/modules/reviewer/latex/handlers.py` | 4, 5 | what each command and environment does; `COMMANDS`, `ENVIRONMENTS` |
| `src/lectern/modules/reviewer/latex/reader.py` | 4 | the `latex-documents` reader: options, cache, items and pids, `.aux`, `.bib`, resolution |
| `src/lectern/modules/reviewer/latex/tables.py` | 5 | tabular → HTML table, or source on failure |
| `src/lectern/modules/reviewer/documents.py` | 4 | `Block.source`, `Block.in_figure`; `DocEntry`/`Document` stub and notes |
| `src/lectern/modules/reviewer/figures.py` | 4, 5 | reader-placed `Figure` fields; `source_slot()` |
| `src/lectern/plugins.py` | 4 | register `LatexDocuments` |
| `src/lectern/modules/reviewer/module.py` | 6 | slots for reader-placed figures, block fields, notes badge, stubs, `figure_uses` order/strict, `source_location`, figure checks |
| `src/lectern/modules/figures/module.py` | 6 | order uses by `order`; strict misses only |
| `src/lectern/threads/service.py`, `src/lectern/cli.py` | 6 | thread `source`; the `at` line of `lectern threads` |
| `tests/fixtures/example-latex-project/…` | 6 | the LaTeX example project |
| `src/lectern/check.py` | 7 | thread files that belong to no item |
| `src/lectern/web/figure.js`, `web/home.js`, `modules/reviewer/static/view.js`, `view.css` | 8 | panels, captions inside slots, figures at an item's start, null numbers, notes badge, reference clicks, styles |
| `src/lectern/cli.py`, `src/lectern/guide.py`, `src/lectern/templates/…` | 9 | `init --format latex [--main]`, starter config, the guide's Documents section, `source` bullet, LaTeX figure action |
| `tests/browser/run_check.py`, `tests/browser/check.js` | 10 | `--example latex`, `--config`; checks (4a)–(4e); robustness |
| `docs/api.md`, `README.md`, `AGENTS.md`, `docs/backlog.md` | 11 | documentation |

---

### Task 1: The lexer

**Files:**
- Create: `src/lectern/modules/reviewer/latex/__init__.py`
- Create: `src/lectern/modules/reviewer/latex/lexer.py`
- Test: `tests/test_latex_lexer.py`

**Interfaces:**
- Produces: `Token` (slotted dataclass: `kind, value, src, line, depth=0, origin=0, arg=""`); the
  kinds `CS, BGROUP, EGROUP, MATH, ALIGN, PARAM, TILDE, SPACE, PAR, TEXT, VERB, VERBATIM, RAWARG`
  (the converter adds `"boundary"`, `"endframe"`, `"stop"`); `prepare(text) -> str` (no BOM, `\n`
  line ends); `tokenize(text, src=0) -> list[Token]`; `detokenize(tokens) -> str`.
- Rules (spec §4.1): TeX's states N/M/S for spaces and line ends; `%` swallows the line end and the
  next line's leading blanks; a blank line is one `PAR`; a control word swallows the blanks after
  it; `[`, `]` and `*` are always single-character `TEXT` tokens (argument readers look for them);
  `\verb`, the verbatim-like environments (`verbatim`, `verbatim*`, `Verbatim`, `lstlisting`,
  `minted`, `comment`) and the braced first argument of `\url` / `\href` are read raw, because
  their content may hold `%` and `#`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_latex_lexer.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_latex_lexer.py -q`
Expected: collection error, `ModuleNotFoundError: No module named 'lectern.modules.reviewer.latex'`.

- [ ] **Step 3: Implement**

Create `src/lectern/modules/reviewer/latex/__init__.py`:

```python
"""LaTeX sources for the reviewer (P4): lexer, macro expansion, conversion to commentable blocks,
numbering and references, tables, figures, the `.aux` and `.bib` files, and the reader."""
```

Create `src/lectern/modules/reviewer/latex/lexer.py`:

```python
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
    """A file's text as the lexer reads it: no BOM, `\\n` line ends (a lone CR is a space)."""
    if text.startswith("\N{BYTE ORDER MARK}"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", " ")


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
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest -q`
Expected: all pass (the new file and the whole existing suite).

- [ ] **Step 5: Commit**

```bash
git add src/lectern/modules/reviewer/latex tests/test_latex_lexer.py
git commit -m "LaTeX lexer: TeX's rules for spaces, line ends and comments; raw verbatim and URLs"
```

---

### Task 2: Macro substitution and display math

**Files:**
- Create: `src/lectern/modules/reviewer/latex/macros.py`
- Create: `src/lectern/modules/reviewer/latex/mathenv.py`
- Test: `tests/test_latex_mathenv.py`

**Interfaces:**
- Consumes: `lexer.Token`, `PARAM`, `TEXT`.
- Produces:
  - `macros.Macro(nargs=0, default=None, body=[], unsupported="")`,
    `macros.EnvMacro(nargs=0, default=None, begin=[], end=[])`, `MAX_DEPTH = 50`,
    `MAX_TOKENS = 20000`, `substitute(body, args, at, origin) -> list[Token]` (each `#n` replaced by
    `args[n-1]`, `##` by `#`, every token re-stamped with the invocation's `src`, `line`, depth + 1
    and `origin`: spec §6, an expansion counts at the line of its invocation).
  - `mathenv.DISPLAY_ENVS` (environment → (KaTeX environment, numbered?, one number for the
    whole environment?)), `Row(text, sep="", labels=[], numbered=True, tag=None)`,
    `fix(src)` (`\textdegree` → `^{\circ}`, `\textgreater`, `\textless`),
    `strip_labels(src) -> (src, [label])`, `split_rows(body) -> [Row]` (at `\\` outside braces
    and nested environments, keeping each separator, `\\[2pt]` included),
    `plan(env, body) -> (katex_env, rows, numbered, single)`,
    `render(katex_env, rows, tags, env_arg="") -> str` (each row with ` \tag{t}` where
    `tags[i]` is not None).
- The table of spec §4.4 is `DISPLAY_ENVS`; KaTeX 0.16.11 was checked to render every output form
  (Task 6's KaTeX test renders all of them with `throwOnError: true`).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_latex_mathenv.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_latex_mathenv.py -q`
Expected: collection error, `ImportError: cannot import name 'mathenv'`.

- [ ] **Step 3: Implement**

Create `src/lectern/modules/reviewer/latex/macros.py`:

```python
"""User macros (P4 spec §4.3): definitions read from `\\newcommand` and its relatives, and the
substitution of arguments into a macro's body. The converter does the reading and the pushing;
this module holds the data and the pure parts."""
from __future__ import annotations

from dataclasses import dataclass, field

from .lexer import PARAM, TEXT, Token

MAX_DEPTH = 50          # nested expansions
MAX_TOKENS = 20000      # tokens produced by one top-level expansion


@dataclass
class Macro:
    nargs: int = 0
    default: list | None = None       # tokens of the optional first argument's default
    body: list = field(default_factory=list)
    unsupported: str = ""             # why it cannot be expanded (delimited parameters, ...)


@dataclass
class EnvMacro:
    nargs: int = 0
    default: list | None = None
    begin: list = field(default_factory=list)
    end: list = field(default_factory=list)


def substitute(body: list, args: list, at: Token, origin: int) -> list:
    """`body` with each #n replaced by args[n-1] and ## by #, every token re-stamped with the
    invocation's file and line, one level deeper (spec §6: an expansion counts at the line of its
    invocation)."""
    depth = at.depth + 1
    out = []
    i = 0
    while i < len(body):
        t = body[i]
        if t.kind == PARAM and t.value.isdigit():
            k = int(t.value) - 1
            for a in (args[k] if 0 <= k < len(args) else []):
                out.append(Token(a.kind, a.value, at.src, at.line, depth, origin, a.arg))
        elif t.kind == PARAM and t.value == "#":
            nxt = body[i + 1] if i + 1 < len(body) else None
            if nxt is not None and nxt.kind == TEXT and nxt.value[:1].isdigit():
                out.append(Token(PARAM, nxt.value[0], at.src, at.line, depth, origin))
                if len(nxt.value) > 1:
                    out.append(Token(TEXT, nxt.value[1:], at.src, at.line, depth, origin))
                i += 1
            else:
                out.append(Token(PARAM, "#", at.src, at.line, depth, origin))
        else:
            out.append(Token(t.kind, t.value, at.src, at.line, depth, origin, t.arg))
        i += 1
    return out
```

Create `src/lectern/modules/reviewer/latex/mathenv.py`:

```python
"""Math for KaTeX (P4 spec §4.4). The vendored KaTeX rejects `\\label`, `multline`, `eqnarray`
and `\\textdegree`, and numbers nothing on its own, so every display environment is rewritten
to one it renders, with each number written in as an explicit `\\tag{n}`."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# environment -> (what KaTeX gets, numbered?, one number for the whole environment?)
DISPLAY_ENVS = {
    "equation": ("", True, True),
    "equation*": ("", False, True),
    "displaymath": ("", False, True),
    "math": ("", False, True),
    "align": ("align*", True, False),
    "align*": ("align*", False, False),
    "flalign": ("align*", True, False),
    "flalign*": ("align*", False, False),
    "gather": ("gather*", True, False),
    "gather*": ("gather*", False, False),
    "alignat": ("alignat*", True, False),
    "alignat*": ("alignat*", False, False),
    "multline": ("gather*", True, True),
    "multline*": ("gather*", False, True),
    "eqnarray": ("align*", True, False),
    "eqnarray*": ("align*", False, False),
}

RE_LABEL = re.compile(r"\\label\s*\{([^{}]*)\}")
RE_NOTAG = re.compile(r"\\(?:nonumber|notag)(?![A-Za-z])")
RE_TAG = re.compile(r"\\tag\*?\s*\{([^{}]*)\}")
TEXT_IN_MATH = ((re.compile(r"\\textdegree(?![A-Za-z])"), r"^{\\circ}"),
                (re.compile(r"\\textgreater(?![A-Za-z])"), ">"),
                (re.compile(r"\\textless(?![A-Za-z])"), "<"))


@dataclass
class Row:
    text: str
    sep: str = ""                      # the "\\" (with any [len]) that ended it; "" for the last
    labels: list = field(default_factory=list)
    numbered: bool = True              # False after \nonumber / \notag
    tag: str | None = None             # an explicit \tag's text


def fix(src: str) -> str:
    """Text-mode commands that sneak into math, rewritten to what KaTeX knows."""
    for pattern, repl in TEXT_IN_MATH:
        src = pattern.sub(repl, src)
    return src


def strip_labels(src: str) -> tuple:
    """(src without \\label{...}, [label, ...])"""
    labels = RE_LABEL.findall(src)
    return RE_LABEL.sub("", src), labels


def split_rows(body: str) -> list:
    """Rows of an alignment, split at `\\\\` outside braces and nested environments; each row
    keeps the separator that ended it."""
    rows, depth, envs, start, i, n = [], 0, 0, 0, 0, len(body)
    while i < n:
        c = body[i]
        if c == "\\":
            if body.startswith("\\begin", i):
                envs += 1
            elif body.startswith("\\end", i):
                envs -= 1
            elif body.startswith("\\\\", i) and depth == 0 and envs == 0:
                j = i + 2
                k = j
                while k < n and body[k] in " \t\n":
                    k += 1
                if k < n and body[k] == "[":
                    close = body.find("]", k)
                    if close != -1:
                        j = close + 1
                rows.append(Row(body[start:i], body[i:j]))
                start = i = j
                continue
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        i += 1
    rows.append(Row(body[start:]))
    if len(rows) > 1 and not rows[-1].text.strip():
        rows[-2].sep = ""
        rows.pop()
    return rows


def _row_meta(row: Row) -> Row:
    text, row.labels = strip_labels(row.text)
    if RE_NOTAG.search(text):
        row.numbered = False
        text = RE_NOTAG.sub("", text)
    m = RE_TAG.search(text)
    if m:
        row.tag = m.group(1).strip()
    row.text = text
    return row


def _collapse_eqnarray(text: str) -> str:
    """`a &=& b` -> `a &= b`: drop the second top-level `&`."""
    depth, seen = 0, 0
    for i, c in enumerate(text):
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == "&" and depth == 0 and (i == 0 or text[i - 1] != "\\"):
            seen += 1
            if seen == 2:
                return text[:i] + text[i + 1:]
    return text


def plan(env: str, body: str) -> tuple:
    """(katex environment, rows, numbered?, single number?). Rows carry their labels, whether
    they take a number and any explicit tag; `render` then writes the numbers in."""
    out_env, numbered, single = DISPLAY_ENVS[env]
    body = fix(body)
    if single and env != "multline" and env != "multline*":
        rows = [Row(body)]
    else:
        rows = split_rows(body)
    rows = [_row_meta(r) for r in rows]
    if env.startswith("eqnarray"):
        for r in rows:
            r.text = _collapse_eqnarray(r.text)
    return out_env, rows, numbered, single


def render(out_env: str, rows: list, tags: list, env_arg: str = "") -> str:
    """The KaTeX source: each row with `\\tag{t}` appended where `tags[i]` is not None (rows that
    already hold an explicit \\tag keep it and get None)."""
    parts = []
    for row, tag in zip(rows, tags):
        text = row.text.strip()
        if tag is not None:
            text += " \\tag{" + tag + "}"
        parts.append(text + (" " + row.sep + "\n" if row.sep else ""))
    inner = "".join(parts).strip()
    if not out_env:
        return inner
    return "\\begin{" + out_env + "}" + env_arg + "\n" + inner + "\n\\end{" + out_env + "}"
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/lectern/modules/reviewer/latex tests/test_latex_mathenv.py
git commit -m "LaTeX macros and display math: argument substitution, KaTeX forms with explicit tags"
```

---

### Task 3: The `.aux`, `.bib` and graphics helpers

**Files:**
- Create: `src/lectern/modules/reviewer/latex/auxfile.py` (not `aux.py`: see Global Constraints)
- Create: `src/lectern/modules/reviewer/latex/bib.py`
- Create: `src/lectern/modules/reviewer/latex/graphics.py`
- Test: `tests/test_latex_support.py`

**Interfaces:**
- Produces:
  - `auxfile.parse(text) -> ({label: (number, page)}, [aux file named by \@input])`; the first
    `\newlabel` of a label wins; `{\relax 3.4}` and hyperref's five-field form read as `3.4`.
    `auxfile.load(path, inside, record) -> {label: (number, page)}`, following `\@input`
    relative to the main `.aux`'s directory; `inside(path)` decides whether a file may be read,
    `record(path)` notes each one for the reader's cache.
  - `bib.parse(text) -> {key: {field: value}}` (`@string` macros and `#` concatenation applied;
    `@comment`, `@preamble` skipped; braces and quotes nest), `bib.clean(value)`,
    `bib.describe(fields) -> "Surname et al. (Year). Title."` (one author: the surname; two: both;
    three or more: the first and "et al.").
  - `graphics.find(raw, dirs) -> Path | None` (each directory in turn; a path without an
    extension tries `.png .jpg .jpeg .svg .pdf .eps`; an absolute, drive or UNC path is never
    touched on disk), `graphics.viewable(path)` (the file itself when a browser shows it, else a
    same-stem `.svg`, `.png` or `.jpg`), `graphics.in_roots(path, roots) -> (root, rel) | None`
    (both sides resolved: a root may be a junction), `graphics.resolve_panel(raw, dirs, roots) ->
    {src, name, error, href, path}` (`path` is for checks and never sent to the browser).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_latex_support.py`:

```python
"""The pure helpers under the LaTeX reader (P4 spec §4.6, §4.7, §5.1): the .aux and .bib
parsers and graphics resolution."""
import subprocess
import sys

import pytest

from lectern.modules.reviewer.latex import auxfile, bib
from lectern.modules.reviewer.latex.graphics import find, in_roots, resolve_panel, viewable


def png(root, name):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n")
    return path


def test_aux_parsing():
    labels, inputs = auxfile.parse("\\relax\n\\@input{ch1.aux}\n"
                               "\\newlabel{sec:a}{{2.1}{7}}\n"
                               "\\newlabel{fig:b}{{\\relax 3.4}{9}{Cap {x}}{figure.caption.3}{}}\n"
                               "\\newlabel{sec:a}{{9}{9}}\n")
    assert labels == {"sec:a": ("2.1", "7"), "fig:b": ("3.4", "9")}
    assert inputs == ["ch1.aux"]


def test_bib_parsing_and_descriptions():
    entries = bib.parse('@string{j = "J. Lakes"}\n@comment{skip}\n'
                        "@article{one, author={M{\\\"u}ller, Ann}, title={On {Ice}}, "
                        "year=2001, journal=j}\n"
                        '@book{two, author="Ann Bee and Cy Dee", title="Two", year="1999"}\n'
                        "@misc(three, author={A and B and C}, title={Three})\n")
    assert entries["one"]["journal"] == "J. Lakes"
    assert bib.describe(entries["one"]) == "Müller (2001). On Ice."
    assert bib.describe(entries["two"]) == "Bee and Dee (1999). Two."
    assert bib.describe(entries["three"]) == "A et al.. Three."


def test_aux_load_follows_inputs_inside_the_project(tmp_path):
    (tmp_path / "main.aux").write_text("\\@input{ch.aux}\n\\newlabel{a}{{1}{2}}\n",
                                       encoding="utf-8")
    (tmp_path / "ch.aux").write_text("\\newlabel{b}{{3.1}{9}}\n", encoding="utf-8")
    seen = []
    labels = auxfile.load(tmp_path / "main.aux", lambda p: True, seen.append)
    assert labels == {"a": ("1", "2"), "b": ("3.1", "9")}
    assert [p.name for p in seen] == ["main.aux", "ch.aux"]
    assert auxfile.load(tmp_path / "main.aux", lambda p: False, lambda p: None) == {}


def test_find_tries_directories_and_extensions_in_order(tmp_path):
    png(tmp_path, "figs/a.png")
    png(tmp_path, "a.jpg")
    (tmp_path / "figs" / "b.pdf").write_bytes(b"%PDF")
    dirs = [tmp_path, tmp_path / "figs"]
    assert find("a", dirs) == tmp_path / "a.jpg"
    assert find("a.png", dirs) == tmp_path / "figs" / "a.png"
    assert find("b", dirs) == tmp_path / "figs" / "b.pdf"
    assert find("missing", dirs) is None
    for bad in ("/etc/x.png", "C:/x.png", "\\\\host\\share\\x.png", ""):
        assert find(bad, dirs) is None


def test_viewable_prefers_an_svg_sibling(tmp_path):
    pdf = tmp_path / "p.pdf"
    pdf.write_bytes(b"%PDF")
    assert viewable(pdf) is None
    png(tmp_path, "p.png")
    assert viewable(pdf) == tmp_path / "p.png"
    (tmp_path / "p.svg").write_text("<svg/>", encoding="utf-8")
    assert viewable(pdf) == tmp_path / "p.svg"


def test_resolve_panel(tmp_path):
    png(tmp_path, "figs/a.png")
    (tmp_path / "figs" / "doc.pdf").write_bytes(b"%PDF")
    roots = [("project", tmp_path)]
    got = resolve_panel("figs/a", [tmp_path], roots)
    assert (got["src"], got["error"]) == ("/files/project/figs/a.png", None)
    got = resolve_panel("figs/doc.pdf", [tmp_path], roots)
    assert got["src"] is None and got["href"] == "/files/project/figs/doc.pdf"
    assert got["error"] == "PDF with no browser-viewable SVG, PNG or JPG beside it"
    assert resolve_panel("nope", [tmp_path], roots)["error"] == "missing: nope"
    outside = tmp_path.parent / (tmp_path.name + "-out")
    png(outside, "o.png")
    got = resolve_panel("../" + outside.name + "/o.png", [tmp_path], roots)
    assert got["error"] == "../" + outside.name + "/o.png is outside every figure root"


def make_link(link, target):
    if sys.platform == "win32":
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              capture_output=True)
        return done.returncode == 0
    link.symlink_to(target, target_is_directory=True)
    return True


def test_a_root_that_is_a_junction_contains_its_own_files(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    png(elsewhere, "x.png")
    project = tmp_path / "project"
    project.mkdir()
    if not make_link(project / "plots", elsewhere):
        pytest.fail("could not create a junction/symlink for this test")
    found = find("plots/x", [project])
    assert in_roots(found, [("project", project)]) is None
    assert in_roots(found, [("project", project), ("plots", project / "plots")]) == \
        ("plots", "x.png")
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_latex_support.py -q`
Expected: collection error, `ImportError: cannot import name 'auxfile'`.

- [ ] **Step 3: Implement**

Create `src/lectern/modules/reviewer/latex/auxfile.py`:

```python
"""The compiled `.aux` file: label -> (number, page) as the last LaTeX run wrote them (P4 spec
§4.6). Both `\\newlabel{x}{{3.2}{45}}` and hyperref's five-field form are read; `\\@input{y.aux}`
(one per \\include'd file) is followed relative to the main `.aux`'s directory."""
from __future__ import annotations

import re
from pathlib import Path

RE_CS = re.compile(r"\\[A-Za-z@]+\s*")


def _group(text: str, i: int) -> tuple:
    """(inner text, index after) of the {...} group starting at or after i; (None, i) if none."""
    while i < len(text) and text[i] in " \t\n":
        i += 1
    if i >= len(text) or text[i] != "{":
        return None, i
    depth, j = 0, i
    while j < len(text):
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[i + 1:j], j + 1
        j += 1
    return None, len(text)


def _clean(value: str) -> str:
    return RE_CS.sub("", value).replace("{", "").replace("}", "").strip()


def parse(text: str) -> tuple:
    """({label: (number, page)}, [aux files named by \\@input])."""
    labels, inputs, i = {}, [], 0
    while True:
        a = text.find("\\newlabel", i)
        b = text.find("\\@input", i)
        if a == -1 and b == -1:
            break
        if b != -1 and (a == -1 or b < a):
            name, i = _group(text, b + len("\\@input"))
            if name:
                inputs.append(name.strip())
            continue
        label, j = _group(text, a + len("\\newlabel"))
        data, j = _group(text, j)
        i = max(j, a + 1)
        if label is None or data is None:
            continue
        number, k = _group(data, 0)
        page, _ = _group(data, k)
        if number is not None:
            labels.setdefault(label.strip(), (_clean(number), _clean(page or "")))
    return labels, inputs


def load(path: Path, inside, record) -> dict:
    """Every label of `path` and the .aux files it \\@inputs. `inside(path)` says whether a
    file may be read (project containment); `record(path)` notes it for the reader's cache."""
    labels, todo, seen = {}, [Path(path)], set()
    while todo:
        p = todo.pop(0)
        key = str(p.resolve()) if p.exists() else str(p)
        if key in seen:
            continue
        seen.add(key)
        record(p)
        if not p.is_file() or not inside(p):
            continue
        found, inputs = parse(p.read_text(encoding="utf-8", errors="replace"))
        for label, value in found.items():
            labels.setdefault(label, value)
        todo += [Path(path).parent / name for name in inputs]
    return labels
```

Create `src/lectern/modules/reviewer/latex/bib.py`:

```python
"""BibTeX files -> {key: "Surname et al. (Year). Title."} for citation tooltips and the missing-key
check (P4 spec §4.7). Entries, @string macros and `#` concatenation are read; @comment and
@preamble are skipped; crossref is not followed."""
from __future__ import annotations

import re
import unicodedata

RE_ENTRY = re.compile(r"@\s*([A-Za-z]+)\s*([{(])")
RE_FIELD = re.compile(r"\s*([A-Za-z][A-Za-z0-9_:.+-]*)\s*=\s*")
RE_ACCENT = re.compile(r"\\([`'^\"~=.uvHcrk])\s*\{?\s*([A-Za-z])\s*\}?")
COMBINING = {
    "'": "\N{COMBINING ACUTE ACCENT}", "`": "\N{COMBINING GRAVE ACCENT}",
    "^": "\N{COMBINING CIRCUMFLEX ACCENT}", '"': "\N{COMBINING DIAERESIS}",
    "~": "\N{COMBINING TILDE}", "=": "\N{COMBINING MACRON}",
    ".": "\N{COMBINING DOT ABOVE}", "u": "\N{COMBINING BREVE}", "v": "\N{COMBINING CARON}",
    "H": "\N{COMBINING DOUBLE ACUTE ACCENT}", "c": "\N{COMBINING CEDILLA}",
    "r": "\N{COMBINING RING ABOVE}", "k": "\N{COMBINING OGONEK}",
}


def _matching(text: str, i: int, open_: str, close: str) -> int:
    """Index of the `close` matching text[i] == open_ (braces nest), or len(text)."""
    depth = 0
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "{" or (c == open_ and open_ != "{"):
            depth += 1
        elif c == "}" or (c == close and close != "}"):
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(text)


def _value(text: str, i: int, strings: dict) -> tuple:
    """(value, index after it): parts joined by '#'."""
    parts = []
    while True:
        while i < len(text) and text[i] in " \t\n":
            i += 1
        if i >= len(text):
            break
        c = text[i]
        if c == "{":
            end = _matching(text, i, "{", "}")
            parts.append(text[i + 1:end])
            i = end + 1
        elif c == '"':
            j, depth = i + 1, 0
            while j < len(text) and not (text[j] == '"' and depth == 0):
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                j += 1
            parts.append(text[i + 1:j])
            i = j + 1
        else:
            m = re.match(r"[A-Za-z0-9_:.+-]+", text[i:])
            if not m:
                break
            word = m.group(0)
            parts.append(strings.get(word.lower(), word))
            i += len(word)
        while i < len(text) and text[i] in " \t\n":
            i += 1
        if i < len(text) and text[i] == "#":
            i += 1
            continue
        break
    return "".join(parts), i


def _fields(text: str, strings: dict) -> dict:
    out, i = {}, 0
    while i < len(text):
        m = RE_FIELD.match(text, i)
        if not m:
            comma = text.find(",", i)
            if comma == -1:
                break
            i = comma + 1
            continue
        value, i = _value(text, m.end(), strings)
        out[m.group(1).lower()] = value
        comma = text.find(",", i)
        i = len(text) if comma == -1 else comma + 1
    return out


def parse(text: str) -> dict:
    """{key: {field: value}} for every entry in a .bib file's text."""
    entries, strings, i = {}, {}, 0
    while True:
        at = text.find("@", i)
        if at == -1:
            break
        m = RE_ENTRY.match(text, at)
        if not m:
            i = at + 1
            continue
        kind = m.group(1).lower()
        open_ = m.group(2)
        close = "}" if open_ == "{" else ")"
        end = _matching(text, m.end() - 1, open_, close)
        body = text[m.end():end]
        i = end + 1
        if kind in ("comment", "preamble"):
            continue
        if kind == "string":
            fields = _fields(body, strings)
            strings.update(fields)
            continue
        key, _, rest = body.partition(",")
        key = key.strip()
        if key:
            entries[key] = _fields(rest, strings)
    return entries


def clean(value: str) -> str:
    value = RE_ACCENT.sub(lambda m: unicodedata.normalize(
        "NFC", m.group(2) + COMBINING[m.group(1)]), value)
    value = re.sub(r"\\[A-Za-z]+\s*", "", value)
    value = value.replace("{", "").replace("}", "").replace("~", " ")
    return " ".join(value.split())


def _surname(author: str) -> str:
    author = author.strip()
    if "," in author:
        return author.split(",", 1)[0].strip()
    return author.split()[-1] if author.split() else author


def describe(fields: dict) -> str:
    authors = [a for a in re.split(r"\s+and\s+", clean(fields.get("author", "") or
                                                         fields.get("editor", "")),
                                    flags=re.IGNORECASE) if a.strip()]
    if not authors:
        who = ""
    elif len(authors) == 1:
        who = _surname(authors[0])
    elif len(authors) == 2:
        who = f"{_surname(authors[0])} and {_surname(authors[1])}"
    else:
        who = f"{_surname(authors[0])} et al."
    year = clean(fields.get("year", "") or fields.get("date", "")[:4])
    title = clean(fields.get("title", ""))
    head = f"{who} ({year})." if who and year else (f"{who}." if who else
                                                    (f"({year})." if year else ""))
    return " ".join(p for p in (head, f"{title}." if title else "") if p)
```

Create `src/lectern/modules/reviewer/latex/graphics.py`:

```python
"""\\includegraphics paths -> files a browser can show, served from a figure root (P4 spec §5.1).

Resolution happens per request, not at parse time, so an image made after the last edit to the
sources still shows (the parse cache is keyed on the sources only)."""
from __future__ import annotations

from pathlib import Path, PureWindowsPath

from ....files import file_url

SEARCH_EXTS = (".png", ".jpg", ".jpeg", ".svg", ".pdf", ".eps")
VIEWABLE = (".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp")
SIBLINGS = (".svg", ".png", ".jpg")


def find(raw: str, dirs) -> Path | None:
    """The file `\\includegraphics{raw}` names: tried in each directory of `dirs` (the main
    file's, then each \\graphicspath entry), with the extensions LaTeX would try when none is
    given. None for an absolute, drive or UNC path (never touched on disk)."""
    raw = (raw or "").strip()
    pure = PureWindowsPath(raw)
    if not raw or "\x00" in raw or pure.drive or pure.root or raw.startswith(("/", "\\")):
        return None
    has_ext = Path(raw).suffix.lower() in SEARCH_EXTS
    for d in dirs:
        base = Path(d) / raw
        if has_ext:
            if base.is_file():
                return base
            continue
        for ext in SEARCH_EXTS:
            candidate = Path(d) / (raw + ext)
            if candidate.is_file():
                return candidate
        if base.is_file():
            return base
    return None


def viewable(path: Path) -> Path | None:
    """`path` itself when a browser shows it, else a same-stem SVG, PNG or JPG beside it."""
    if path.suffix.lower() in VIEWABLE:
        return path
    for ext in SIBLINGS:
        sibling = path.with_suffix(ext)
        if sibling.is_file():
            return sibling
    return None


def in_roots(path: Path, roots) -> tuple | None:
    """(root name, root-relative posix path) of the first root holding `path`, both sides
    resolved (a root may be a junction to a directory outside the project)."""
    try:
        target = path.resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    for name, root in roots:
        try:
            base = Path(root).resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if target == base or target.is_relative_to(base):
            return name, target.relative_to(base).as_posix()
    return None


def resolve_panel(raw: str | None, dirs, roots) -> dict:
    """{src, name, error, href, path} for one image of a figure; `path` (the file found, or
    None) is for checks and never sent to the browser."""
    if not raw:
        return {"src": None, "name": "", "error": "no \\includegraphics here", "href": None,
                "path": None}
    found = find(raw, dirs)
    if found is None:
        return {"src": None, "name": raw, "error": f"missing: {raw}", "href": None,
                "path": None}
    shown = viewable(found)
    if shown is None:
        located = in_roots(found, roots)
        return {"src": None, "name": found.name,
                "error": f"{found.suffix.lstrip('.').upper()} with no browser-viewable SVG, PNG "
                         "or JPG beside it",
                "href": file_url(*located) if located else None, "path": found}
    located = in_roots(shown, roots)
    if located is None:
        return {"src": None, "name": shown.name,
                "error": f"{raw} is outside every figure root", "href": None, "path": found}
    return {"src": file_url(*located), "name": shown.name, "error": None, "href": None,
            "path": found}
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest -q`
Expected: all pass. The junction test needs `mklink /J` on Windows (a symlink elsewhere); it
fails, never skips, if the link cannot be made.

- [ ] **Step 5: Commit**

```bash
git add src/lectern/modules/reviewer/latex tests/test_latex_support.py
git commit -m "LaTeX helpers: .aux labels, .bib descriptions, \\includegraphics resolution"
```

---

### Task 4: The conversion engine and the reader

**Files:**
- Create: `src/lectern/modules/reviewer/latex/nodes.py`
- Create: `src/lectern/modules/reviewer/latex/sources.py`
- Create: `src/lectern/modules/reviewer/latex/convert.py`
- Create: `src/lectern/modules/reviewer/latex/handlers.py` (everything but figures and tables,
  which Task 5 appends)
- Create: `src/lectern/modules/reviewer/latex/reader.py`
- Change: `src/lectern/modules/reviewer/documents.py`, `src/lectern/modules/reviewer/figures.py`
  (the `Figure` fields only), `src/lectern/plugins.py`
- Test: `tests/latexkit.py` (helper), `tests/test_latex_text.py`, `tests/test_latex_macros.py`,
  `tests/test_latex_math.py`, `tests/test_latex_refs.py`, `tests/test_latex_reader.py`

**How the pieces fit (read before the code):**
- `reader.build()` loads the main file (`sources.FileSet`, contained in the project root),
  splits it at `\begin{document}`, scans the body once for includes and `\chapter` (deciding
  `split` and `numbering` when they are `auto`), then runs the `Converter` twice: over the preamble
  with a throw-away sink (definitions and settings only, unknown commands not reported), then over
  the body.
- The `Converter` reads tokens from a `Stream` (a stack, so macro expansions and `\input`ed files
  are pushed in place). Output goes to the current *sink*: the `TopSink` turns inline HTML into
  paragraph `Block`s and collects nodes; a `ContainerSink` builds one block's inner HTML (a list, a
  quotation, a table float, a caption, a heading title), where a paragraph break is a line break.
- Formatting is kept as *frames* of tags: a group `{…}` or a command's argument pushes a frame; at a
  paragraph break the top sink closes every open tag and reopens it in the next paragraph (with
  `reopen`, e.g. `<span class="tex-note cont">`, so a note spanning paragraphs counts once).
- Numbers go through `Numbered` objects; anything only known after the pass (a number the `.aux`
  may override, a reference, a citation) is written as a placeholder `\x00D<n>\x00` with a
  deferred function. After the pass the reader splits the nodes into items (`file`: one per
  top-level include, marked by `ItemMark`/`ItemEnd`; `chapter`/`section`: at headings), turns
  headings into blocks, gives every block its pid and every slot its `after_pid`, reads the `.aux`
  and `.bib`, and resolves every placeholder.
- Block text is computed by the markdown reader's own `html_text()` from the final HTML: the only
  text-excluded markup is `span.math`, so the browser's `blockText()` reads the same text
  (spec §3.3).

**Interfaces:**
- Consumes: Tasks 1–3; `documents.html_text`, `documents.DOC_ID_RE`, `plugins.read_options`.
- Produces:
  - `nodes`: `esc`, `text_html(text, typewriter=False)`, `slug`, `label_slug` (spec §3.2),
    `safe_href` (http, https, mailto only), `letters(n)` (1 → A), `PLACEHOLDER`, `LIGATURES`,
    `NAMED_COLOURS`; dataclasses `Numbered(kind, computed, labels, node, appendix)` with
    `final(aux)`, `Block(tag, inner, start, end, attrs="", in_figure=None, pid=None, item=None)`
    with `html()`, `Heading`, `Panel(raw, letter, caption_html, label)`, `Slot`, `ItemMark`,
    `ItemEnd`.
  - `sources`: `FileSet(root, main_dir)` with `load(path) -> (src | None, problem | None)`,
    `rel(src)`, `rel_path(path)`, `inside(path)`, static `stat(path) -> (mtime_ns, size) | None`,
    `read` (path → signature, for the cache); `resolve_input(name, base)` (name.tex first).
  - `convert.Converter(files, main_dir, *, commands, environments, notes=(), ignore=None,
    numbering="chapter", split="file")`: the engine above, with `LEVELS`, `COUNTER_OF_LEVEL`,
    `KIND_NAMES`, `TopSink`, `ContainerSink`, `NullSink`, `Frame`, `EnvEntry`, `SubGroup`,
    `FigCtx`, `TableCtx`, `Stream`.
  - `handlers.COMMANDS`, `handlers.ENVIRONMENTS`: handler tables; a handler is
    `handler(conv, tok)` (commands) or `handler(conv, tok, name)` (environments).
  - `reader.LatexDocuments` (`@reader("latex-documents", shape="document")`): options of spec §2.2;
    `entries()`, `load(entry)`, `check()`, `project()`, `guide_rows()`, `source_format = "latex"`,
    `COMMANDS`/`ENVIRONMENTS` class attributes (a plugin subclass may extend them, spec §4.9),
    `main_rel`, `notes`.
  - `documents.Block` gains `source` and `in_figure`; `DocEntry` and `Document` gain `stub` and
    `notes`. `figures.Figure` gains `number, order, after_pid, at_start, caption_pid,
    caption_html, panels, search, source` (a figure with `panels` not None is drawn by Task 5's
    `source_slot()`).

- [ ] **Step 1: Write the failing tests**

Create `tests/latexkit.py`:

```python
"""Small LaTeX projects in a temp directory, read with the `latex-documents` reader."""
from __future__ import annotations

from types import SimpleNamespace

from lectern.modules.reviewer.latex.reader import LatexDocuments


def write(root, name: str, text: str):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def reader(root, body: str = "", *, preamble: str = "", cls: str = "article", files=None,
           main_text: str | None = None, **options) -> LatexDocuments:
    """A reader for root/main.tex: `\\documentclass{cls}`, the preamble, then `body` inside
    the document environment (or `main_text` as the whole file). `files` maps further
    project-relative paths to their text."""
    if main_text is None:
        main_text = (f"\\documentclass{{{cls}}}\n{preamble}\\begin{{document}}\n{body}\n"
                     "\\end{document}\n")
    write(root, "main.tex", main_text)
    for name, text in (files or {}).items():
        write(root, name, text)
    return LatexDocuments(SimpleNamespace(root=root), {"main": "main.tex", **options},
                          "modules.reviewer")


def documents(rdr) -> list:
    return [rdr.load(entry) for entry in rdr.entries()]


def blocks(rdr) -> list:
    return [b for doc in documents(rdr) for b in doc.blocks]


def html(rdr) -> str:
    return "\n".join(b.html for b in blocks(rdr))


def text(rdr) -> str:
    return "\n".join(b.text for b in blocks(rdr))
```

Create `tests/test_latex_text.py`:

```python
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
```

Create `tests/test_latex_macros.py`:

```python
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
```

Create `tests/test_latex_math.py`:

```python
import html

import pytest

from latexkit import blocks, reader


def katex_source(block):
    start = block.html.index('data-display="1">') + len('data-display="1">')
    return html.unescape(block.html[start:block.html.index("</span>", start)])


@pytest.mark.parametrize("env, body, expected", [
    ("equation", "a=b \\label{e}", "a=b \\tag{1}"),
    ("equation*", "a=b", "a=b"),
    ("align", "a&=b \\label{e} \\\\ c&=d \\nonumber",
     "\\begin{align*}\na&=b \\tag{1} \\\\\nc&=d\n\\end{align*}"),
    ("gather", "a \\\\ b", "\\begin{gather*}\na \\tag{1} \\\\\nb \\tag{2}\n\\end{gather*}"),
    ("multline", "a \\\\ b \\label{e}", "\\begin{gather*}\na \\\\\nb \\tag{1}\n\\end{gather*}"),
    ("eqnarray", "a &=& b \\label{e}", "\\begin{align*}\na &= b \\tag{1}\n\\end{align*}"),
    ("align", "x &= 1 \\tag{A}", "\\begin{align*}\nx &= 1 \\tag{A}\n\\end{align*}"),
])
def test_display_environments_become_katex_forms(tmp_path, env, body, expected):
    rdr = reader(tmp_path, f"\\begin{{{env}}}{body}\\end{{{env}}}")
    (block,) = blocks(rdr)
    assert block.tag == "div" and block.text == ""
    assert katex_source(block) == expected


def test_alignat_keeps_its_column_count(tmp_path):
    rdr = reader(tmp_path, "\\begin{alignat}{2}a&=b&c&=d\\end{alignat}")
    assert katex_source(blocks(rdr)[0]) == ("\\begin{alignat*}{2}\na&=b&c&=d \\tag{1}\n"
                                            "\\end{alignat*}")


def test_equation_numbers_and_references(tmp_path):
    rdr = reader(tmp_path, "\\begin{equation}a\\label{eq:a}\\end{equation}\n"
                           "\\begin{align}b\\label{eq:b}\\\\c\\tag{T}\\label{eq:c}\\end{align}\n"
                           "\\[d\\]\n$$e$$\n"
                           "See \\eqref{eq:a}, \\ref{eq:b}, \\eqref{eq:c} and \\autoref{eq:b}.")
    eq_a, eq_bc, eq_d, eq_e, last = blocks(rdr)
    assert katex_source(eq_a) == "a \\tag{1}"
    assert "b \\tag{2}" in katex_source(eq_bc) and "c\\tag{T}" in katex_source(eq_bc)
    assert katex_source(eq_d) == "d" and katex_source(eq_e) == "e"
    assert last.text == "See (1), 2, (T) and Equation (2)."
    assert f'data-target-pid="{eq_a.pid}">(1)</a>' in last.html


def test_chapter_numbering_of_equations(tmp_path):
    rdr = reader(tmp_path, cls="report", split="chapter",
                 body="\\chapter{One}\\begin{equation}x\\end{equation}"
                      "\\chapter{Two}\\begin{equation}y\\end{equation}")
    one, two = (b for b in blocks(rdr) if b.tag == "div")
    assert katex_source(one) == "x \\tag{1.1}" and katex_source(two) == "y \\tag{2.1}"
```

Create `tests/test_latex_refs.py`:

```python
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
```

Create `tests/test_latex_reader.py`:

```python
import os
import time
from types import SimpleNamespace

import pytest

from latexkit import blocks, documents, reader, write
from lectern.errors import ConfigError
from lectern.modules.reviewer.latex.reader import LatexDocuments
from lectern.plugins import Registry

BOOK = ("\\documentclass{report}\n\\begin{document}\n\\maketitle\n"
        "\\include{ch/one}\n\\input{ch/two}\n\\include{ch/gone}\n"
        "\\appendix\n\\include{ch/extra}\n\\end{document}\n")
FILES = {
    "ch/one.tex": "\\chapter{First}\\label{ch:one}\nOne a.\n\nOne b.\n\\input{ch/one-more}\n",
    "ch/one-more.tex": "Nested paragraph.\n",
    "ch/two.tex": "\\section{Lonely}\nTwo.\n\\subsection{Deeper}\nThree.\n",
    "ch/extra.tex": "\\chapter{Extra}\nLast.\n",
}


def test_registered_as_builtin():
    assert Registry.with_builtins().reader("latex-documents", "document") is LatexDocuments


def test_file_mode_items_titles_and_stubs(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    entries = rdr.entries()
    assert [(e.id, e.title, e.stub) for e in entries] == [
        ("one", "1 First", False), ("two", "1.1 Lonely", False), ("gone", "Gone", True),
        ("extra", "A Extra", False)]
    one, two, gone, extra = documents(rdr)
    assert [b.text for b in one.blocks] == ["One a.", "One b.", "Nested paragraph."]
    assert [(b.tag, b.text) for b in two.blocks] == [("p", "Two."), ("h2", "1.1.1 Deeper"),
                                                    ("p", "Three.")]
    assert gone.blocks == [] and gone.stub
    assert rdr.check() == ["main.tex:6: \\include{ch/gone}: ch/gone.tex not found"]


def test_file_mode_exclude_ids_and_text_outside_includes(tmp_path):
    main = BOOK.replace("\\maketitle\n", "\\maketitle\nStray words.\n")
    rdr = reader(tmp_path, main_text=main, files=FILES, exclude=["ch/extra.tex"],
                 id_pattern=r"^(?P<id>o)ne\.tex$")
    assert [e.id for e in rdr.entries()] == ["o"]
    problems = rdr.check()
    assert "ch/two.tex: file name does not match id_pattern; skipped" in problems
    assert "main.tex: 1 paragraph(s) of text outside any included file are not shown" in problems


def test_section_mode_front_matter_and_ids(tmp_path):
    rdr = reader(tmp_path, split="section", body=(
        "Abstract text.\n\\section{Intro}\\label{sec:intro}\nA.\n"
        "\\section{Data \\& $x$ Methods}\nB.\n\\section{Intro}\nC.\n"))
    assert [(e.id, e.title) for e in rdr.entries()] == [
        ("front", "Front matter"), ("intro", "1 Intro"),
        ("data-x-methods", "2 Data & $x$ Methods"), ("intro-2", "3 Intro")]
    assert [b.pid for d in documents(rdr) for b in d.blocks] == [
        "front-p1", "intro-p1", "data-x-methods-p1", "intro-2-p1"]
    assert rdr.check() == [
        "main.tex:6: item 'data-x-methods' takes its id from the heading text; add "
        "\\label{sec:...} so renaming the heading keeps its threads",
        "main.tex:8: id 'intro' is used twice; this item is 'intro-2'",
        "main.tex:8: item 'intro-2' takes its id from the heading text; add \\label{sec:...} "
        "so renaming the heading keeps its threads"]


def test_auto_split_and_numbering(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    assert rdr.project().split == "file"
    rdr = reader(tmp_path, "\\section{A}\\label{sec:a}\nx")
    assert rdr.project().split == "section" and rdr.entries()[0].title == "1 A"
    rdr = reader(tmp_path, cls="report", body="\\chapter{C}\\section{A}x")
    assert [e.title for e in rdr.entries()] == ["1 C", "1.1 A"]


def test_source_lines(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    one = documents(rdr)[0]
    assert [b.source for b in one.blocks] == [
        {"path": "ch/one.tex", "line_start": 2, "line_end": 2},
        {"path": "ch/one.tex", "line_start": 4, "line_end": 4},
        {"path": "ch/one-more.tex", "line_start": 1, "line_end": 1}]
    rdr = reader(tmp_path, "First line\nsecond \\mac{} line\n\n\\begin{itemize}\n\\item x\n"
                           "\\end{itemize}", preamble="\\newcommand{\\mac}{expanded}\n")
    para, items = blocks(rdr)
    assert (para.source["line_start"], para.source["line_end"]) == (4, 5)
    assert (items.source["line_start"], items.source["line_end"]) == (7, 9)


def test_crlf_and_bom_sources_read_like_lf(tmp_path):
    (tmp_path / "main.tex").write_bytes(b"\xef\xbb\xbf\\documentclass{article}\r\n"
                                        b"\\begin{document}\r\nA line\r\n\r\nNext\r\n"
                                        b"\\end{document}\r\n")
    rdr = LatexDocuments(SimpleNamespace(root=tmp_path), {"main": "main.tex"}, "m")
    first, second = blocks(rdr)
    assert (first.text, second.text) == ("A line", "Next")
    assert second.source["line_start"] == 5


def test_undecodable_bytes_are_replaced_and_reported(tmp_path):
    (tmp_path / "main.tex").write_bytes(b"\\begin{document}caf\xe9\\end{document}")
    rdr = LatexDocuments(SimpleNamespace(root=tmp_path), {"main": "main.tex"}, "m")
    assert blocks(rdr)[0].text == "caf\N{REPLACEMENT CHARACTER}"
    assert rdr.check() == ["main.tex is not valid UTF-8; undecodable bytes replaced"]


def test_a_missing_main_or_document_environment(tmp_path):
    rdr = LatexDocuments(SimpleNamespace(root=tmp_path), {"main": "none.tex"}, "m")
    assert rdr.entries() == []
    assert rdr.check() == ["main file none.tex: none.tex not found"]
    write(tmp_path, "frag.tex", "Just a fragment.")
    rdr = LatexDocuments(SimpleNamespace(root=tmp_path), {"main": "frag.tex"}, "m")
    assert blocks(rdr)[0].text == "Just a fragment."
    assert rdr.check() == ["frag.tex: no \\begin{document}; the whole file is read as body"]


def test_inputs_outside_the_project_are_not_read(tmp_path):
    project = tmp_path / "project"
    write(tmp_path, "secret.tex", "secret words")
    rdr = reader(project, "a \\input{../secret} \\input{/etc/passwd} b")
    assert "secret" not in "".join(b.text for b in blocks(rdr))
    problems = rdr.check()
    assert any("outside the project root" in p for p in problems)
    assert any("\\input{/etc/passwd}: an absolute path is not read" in p for p in problems)


def test_the_parse_is_cached_until_a_file_it_read_changes(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    first = rdr.load(rdr.entries()[0])
    assert rdr.load(rdr.entries()[0]) is first
    path = tmp_path / "ch" / "one-more.tex"
    path.write_text("Changed paragraph.\n", encoding="utf-8")
    later = time.time() + 5
    os.utime(path, (later, later))
    assert documents(rdr)[0].blocks[-1].text == "Changed paragraph."
    write(tmp_path, "ch/gone.tex", "\\chapter{Back}\nHere.\n")
    assert [e.title for e in rdr.entries()][2] == "2 Back"


@pytest.mark.parametrize("options, fragment", [
    ({}, "main: required"),
    ({"main": "/abs.tex"}, "main: must be a path relative"),
    ({"main": "m.tex", "split": "pages"}, "split: must be one of"),
    ({"main": "m.tex", "numbering": "roman"}, "numbering: must be one of"),
    ({"main": "m.tex", "id_pattern": "("}, "id_pattern"),
    ({"main": "m.tex", "id_pattern": "x"}, "named group"),
    ({"main": "m.tex", "notes": ["textcolor:"]}, "notes"),
    ({"main": "m.tex", "notes": [1]}, "notes: must be a list of strings"),
    ({"main": "m.tex", "ignore_commands": {"SI": -1}}, "ignore_commands"),
    ({"main": "m.tex", "colour": 1}, "colour: unknown option"),
])
def test_invalid_options(tmp_path, options, fragment):
    with pytest.raises(ConfigError) as exc:
        LatexDocuments(SimpleNamespace(root=tmp_path), options, "modules.reviewer")
    assert fragment in str(exc.value)


def test_guide_rows(tmp_path):
    rdr = reader(tmp_path, main_text=BOOK, files=FILES)
    assert rdr.guide_rows() == [
        ("main file", "`main.tex`"),
        ("documents", "the files `main.tex` `\\include`s or `\\input`s, one item each")]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_latex_text.py tests/test_latex_reader.py -q`
Expected: collection errors, `ModuleNotFoundError: No module named
'lectern.modules.reviewer.latex.reader'`.

- [ ] **Step 3: Extend the shared dataclasses**

Change `src/lectern/modules/reviewer/documents.py`:

```diff
--- a/src/lectern/modules/reviewer/documents.py
+++ b/src/lectern/modules/reviewer/documents.py
@@ -41,6 +41,8 @@
     text: str
     tag: str
     figure_refs: list = field(default_factory=list)
+    source: dict | None = None    # {path, line_start, line_end} (LaTeX, P4 spec §6)
+    in_figure: str | None = None  # the fid of the figure this block is the caption of
 
 
 @dataclass
@@ -48,6 +50,8 @@
     id: str
     source: Path
     title: str
+    stub: bool = False            # listed, but its file does not exist (LaTeX file mode)
+    notes: int = 0                # note markers in it (P4 spec §4.8)
 
 
 @dataclass
@@ -57,6 +61,8 @@
     source: Path
     blocks: list
     figures: list
+    notes: int = 0
+    stub: bool = False
 
 
 class _Tagger(HTMLParser):
```

Change `src/lectern/modules/reviewer/figures.py`:

```diff
--- a/src/lectern/modules/reviewer/figures.py
+++ b/src/lectern/modules/reviewer/figures.py
@@ -58,6 +58,17 @@
     parsed: bool = True
     kind: str = "figure"      # "figure" | "table"
     named: bool = False       # written as **Figure <id>**: the id is meant to be looked up
+    # Set by a reader that places and numbers its own figures (LaTeX, P4 spec §5.2); a
+    # figure with `panels` not None is drawn by source_slot(), never by slot().
+    number: str | None = None
+    order: int = 0
+    after_pid: str | None = None
+    at_start: bool = False
+    caption_pid: str | None = None
+    caption_html: str | None = None
+    panels: list | None = None    # [{letter, raw, caption_html}]
+    search: list = field(default_factory=list)   # directories \includegraphics searches
+    source: dict | None = None
 
 
 def _slug(label: str) -> str:
```

- [ ] **Step 4: Implement the nodes and the files**

Create `src/lectern/modules/reviewer/latex/nodes.py`:

```python
"""What the LaTeX conversion produces (P4 spec §3.3): paragraph-level blocks, headings, figure
slots and item boundaries, plus `Numbered` -- anything a \\label can name -- and the small text
helpers the converter, the handlers and the reader share."""
from __future__ import annotations

import html as html_mod
import re
from dataclasses import dataclass, field
from pathlib import Path

NAMED_COLOURS = ("black", "blue", "brown", "cyan", "darkgray", "gray", "green", "lightgray",
                 "lime", "magenta", "olive", "orange", "pink", "purple", "red", "teal",
                 "violet", "white", "yellow")
SAFE_SCHEME = re.compile(r"^(?:https?|mailto):", re.IGNORECASE)
LIGATURES = (("---", "—"), ("--", "–"), ("``", "“"), ("''", "”"),
             ("`", "‘"), ("'", "’"))
PLACEHOLDER = re.compile("\x00D(\\d+)\x00")


def esc(text: str) -> str:
    return html_mod.escape(text, quote=True)


def text_html(text: str, typewriter: bool = False) -> str:
    if not typewriter:
        for a, b in LIGATURES:
            text = text.replace(a, b)
    return html_mod.escape(text, quote=False)


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "item"


def label_slug(label: str) -> str:
    """A label as an id: everything up to the first ':' dropped, then slugged (spec §3.2)."""
    return slug(label.split(":", 1)[1] if ":" in label else label)


def safe_href(url: str) -> bool:
    normalized = re.sub(r"[\t\n\r]", "", url).strip("\x00\x01\x02\x03\x04\x05\x06\x07\x08\x0b"
                                                    "\x0c\x0e\x0f\x10\x11\x12\x13\x14\x15\x16"
                                                    "\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f ")
    return bool(SAFE_SCHEME.match(normalized))


def letters(value: int) -> str:
    """1 -> A, 26 -> Z, 27 -> AA (appendix numbering)."""
    out = ""
    while value > 0:
        value, rem = divmod(value - 1, 26)
        out = chr(ord("A") + rem) + out
    return out or "0"


@dataclass(eq=False)
class Numbered:
    """Something a \\label can name. `computed` is lectern's number (a string, or a callable
    taking the aux table for numbers built from another's, e.g. a subfigure's "3.2a")."""
    kind: str
    computed: object
    labels: list = field(default_factory=list)
    node: object = None
    appendix: bool = False

    def final(self, aux: dict) -> str:
        for label in self.labels:
            if label in aux:
                return aux[label][0]
        return self.computed(aux) if callable(self.computed) else self.computed


@dataclass(eq=False)
class Block:
    tag: str
    inner: str
    start: tuple                 # (src, line)
    end: tuple
    attrs: str = ""              # extra attributes, e.g. ' class="equation"'
    in_figure: object = None     # the Slot this block is the caption of
    pid: str | None = None
    item: str | None = None

    def html(self) -> str:
        pid = f' data-pid="{self.pid}"' if self.pid else ""
        return f"<{self.tag}{self.attrs}{pid}>{self.inner}</{self.tag}>"


@dataclass(eq=False)
class Heading:
    level: int
    numbered: Numbered | None
    title: str                   # html, placeholders unresolved
    start: tuple
    end: tuple
    label: str | None = None     # a \label written directly after the heading
    block: Block | None = None   # set when the heading becomes a block (not an item title)
    item: str | None = None


@dataclass(eq=False)
class Panel:
    raw: str | None              # the \includegraphics path as written (None: no image)
    letter: str | None = None
    caption_html: str | None = None
    label: str | None = None


@dataclass(eq=False)
class Slot:
    start: tuple
    end: tuple
    panels: list = field(default_factory=list)
    caption: Block | None = None
    numbered: Numbered | None = None
    continued: bool = False
    labels: list = field(default_factory=list)
    fid: str = ""
    order: int = 0
    item: str | None = None
    after_pid: str | None = None
    subcount: int = 0


@dataclass(eq=False)
class ItemMark:
    src: int | None
    name: str                    # the included file's name, for the id
    path: Path | None
    missing: bool = False


@dataclass(eq=False)
class ItemEnd:
    pass
```

Create `src/lectern/modules/reviewer/latex/sources.py`:

```python
"""The files a LaTeX project is read from (P4 spec §3.1): each one loaded and tokenized once,
indexed by `Token.src`, and only when it resolves inside the project root."""
from __future__ import annotations

from pathlib import Path, PureWindowsPath

from ....files import relative_to_root
from .lexer import prepare, tokenize


class FileSet:
    """Every file the conversion reads, by index (`Token.src`). A file must resolve inside the
    project root after resolving links (spec §3.1); `read` records (path -> stat signature or
    None) for the reader's cache."""

    def __init__(self, root: Path, main_dir: Path):
        self.root = Path(root)
        self.main_dir = Path(main_dir)
        self.paths, self.tokens = [], []
        self.index = {}
        self.read = {}

    def rel(self, src) -> str:
        return relative_to_root(self.paths[src], self.root)

    def rel_path(self, path) -> str:
        return relative_to_root(path, self.root)

    def inside(self, path: Path) -> bool:
        try:
            return path.resolve().is_relative_to(self.root.resolve())
        except (OSError, RuntimeError, ValueError):
            return False

    @staticmethod
    def stat(path: Path):
        """(mtime_ns, size), or None for a file that is not there."""
        try:
            st = path.stat()
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def load(self, path: Path):
        """(src index, None) or (None, problem)."""
        path = Path(path)
        key = str(path.resolve()) if path.exists() else str(path)
        if key in self.index:
            return self.index[key], None
        self.read[path] = self.stat(path)
        if not self.inside(path):
            return None, f"{self.rel_path(path)} is outside the project root; not read"
        if not path.is_file():
            return None, f"{self.rel_path(path)} not found"
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
            problem = None
        except UnicodeDecodeError:
            text = raw.decode("utf-8", errors="replace")
            problem = f"{self.rel_path(path)} is not valid UTF-8; undecodable bytes replaced"
        src = len(self.paths)
        self.paths.append(path)
        self.tokens.append(tokenize(prepare(text), src))
        self.index[key] = src
        return src, problem


def resolve_input(name: str, base: Path):
    """Candidate paths for \\input{name}: name.tex first unless it already ends in .tex, then
    name as written. None for an absolute, drive or UNC name (never touched on disk)."""
    name = name.strip()
    pure = PureWindowsPath(name)
    if not name or "\x00" in name or pure.drive or pure.root or name.startswith(("/", "\\")):
        return None
    if name.endswith(".tex"):
        return [base / name]
    return [base / (name + ".tex"), base / name]
```

- [ ] **Step 5: Implement the engine**

Create `src/lectern/modules/reviewer/latex/convert.py`:

```python
"""The LaTeX conversion engine (P4 spec §3.3, §4): tokens -> nodes in one pass over the body,
inputs inlined as they are met.

The engine reads tokens (expanding user macros), keeps the output sinks (the top level makes
paragraph blocks; a container -- a list, a table, a caption -- builds one block's HTML), the
formatting frames that close and reopen across paragraph breaks, the counters and the labels.
What each command and environment does is in `handlers.py`, looked up in the tables the reader
passes in, so a project plugin can subclass the reader with extended tables (spec §4.9).

Anything only known after the whole pass -- a number the `.aux` may override, a reference, a
citation -- is written as a placeholder `\\x00D<n>\\x00` and resolved by the reader
(`Converter.deferred`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import mathenv
from .lexer import (ALIGN, BGROUP, CS, EGROUP, MATH, PAR, PARAM, RAWARG, SPACE, TEXT, TILDE,
                    VERB, VERBATIM, Token, detokenize)
from .macros import MAX_DEPTH, MAX_TOKENS, substitute
from .nodes import (PLACEHOLDER, Block, Heading, ItemEnd, Numbered, Slot, esc, letters,
                    text_html)
from .sources import FileSet

LEVELS = {"part": -1, "chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3,
          "paragraph": 4, "subparagraph": 5}
COUNTER_OF_LEVEL = ("chapter", "section", "subsection", "subsubsection", "paragraph",
                    "subparagraph")
KIND_NAMES = {"chapter": "Chapter", "section": "Section", "subsection": "Section",
              "subsubsection": "Section", "paragraph": "Section", "subparagraph": "Section",
              "figure": "Figure", "subfigure": "Figure", "table": "Table",
              "equation": "Equation", "item": "Item", "footnote": "Footnote"}


class TopSink:
    """Paragraphs and block nodes at the top level of the body."""
    container = False

    def __init__(self, conv):
        self.conv = conv
        self.nodes = []
        self.parts = None
        self.start = self.end = None
        self.content = False
        self.node = None

    def _open(self, tok):
        self.parts = [self.conv.reopen_tags(self)]
        self.start = self.end = (tok.src, tok.line)
        self.content = False

    def inline(self, html, tok):
        if self.parts is None:
            self._open(tok)
        self.parts.append(html)
        self.end = (tok.src, tok.line)
        self.content = True

    def space(self, tok):
        if self.parts is not None and self.content and not self.parts[-1].endswith(" "):
            self.parts.append(" ")

    def linebreak(self, tok):
        if self.parts is not None and self.content:
            self.inline("<br>", tok)

    def emit_tag(self, html):
        if self.parts is not None:
            self.parts.append(html)

    def is_open(self):
        return self.parts is not None

    def par(self):
        if self.parts is None:
            return
        parts, self.parts = self.parts, None
        if not self.content:
            return
        inner = "".join(parts).rstrip(" ") + self.conv.close_tags(self)
        self.nodes.append(Block("p", inner, self.start, self.end))

    def add(self, node):
        self.par()
        self.nodes.append(node)


class ContainerSink:
    """One block's inner HTML (a list, a quotation, a table float, a caption, a heading title):
    a paragraph break inside it is a line break, and block constructs are drawn inline."""
    container = True

    def __init__(self, conv, kind, tok, node=None):
        self.conv = conv
        self.kind = kind
        self.parts = []
        self.start = self.end = (tok.src, tok.line)
        self.content = False
        self.fresh = True             # nothing since the last item or line break
        self.node = node
        self.list_tag = None
        self.item_open = False
        self.counter = 0
        self.enum_level = 0

    def inline(self, html, tok):
        self.parts.append(html)
        self.end = (tok.src, tok.line)
        if html.strip():
            self.content = True
            self.fresh = False

    def space(self, tok):
        if self.parts and not self.fresh and not self.parts[-1].endswith(" "):
            self.parts.append(" ")

    def linebreak(self, tok):
        if not self.fresh:
            self.parts.append("<br>")
            self.fresh = True

    def emit_tag(self, html):
        self.parts.append(html)

    def is_open(self):
        return True

    def par(self):
        self.linebreak(None)

    def add(self, node):
        self.inline(node.html() if isinstance(node, Block) else "", Token(TEXT, "", *node.end))

    def html(self) -> str:
        out = "".join(self.parts)
        while out.endswith("<br>"):
            out = out[:-4]
        return out.strip()


class NullSink(ContainerSink):
    """Output that is thrown away: the preamble, the inside of a figure environment. Remembers
    whether any text arrived (spec §5.1: other text in a figure is a check note)."""

    def inline(self, html, tok):
        if PLACEHOLDER.sub("", re.sub(r"<[^>]*>", "", html)).strip():
            self.content = True

    def emit_tag(self, html):
        pass

    def linebreak(self, tok):
        pass

    def add(self, node):
        pass


@dataclass
class Tag:
    open: str
    close: str
    reopen: str
    sink: object
    typewriter: bool = False
    emitted: bool = False


@dataclass
class Frame:
    tags: list = field(default_factory=list)
    arg: bool = False             # pushed for a command's argument (closed by an endframe)


@dataclass
class EnvEntry:
    name: str
    end: object                   # callable(tok)
    tok: Token


@dataclass
class SubGroup:
    """One open subfigure: its images, and its letter and caption once \\caption gives them
    (before or after the images: \\subfloat[caption]{...} names it first)."""
    panels: list = field(default_factory=list)
    letter: str | None = None
    caption_html: str | None = None


@dataclass
class FigCtx:
    slot: Slot
    groups: list = field(default_factory=list)   # open subfigures (SubGroup)


@dataclass
class TableCtx:
    node: Block


class Stream:
    def __init__(self):
        self.stack = []

    def push(self, tokens):
        if tokens:
            self.stack.append([tokens, 0])

    def next(self):
        while self.stack:
            frame = self.stack[-1]
            tokens, i = frame
            if i < len(tokens):
                frame[1] = i + 1
                return tokens[i]
            self.stack.pop()
        return None

    def peek(self):
        for tokens, i in reversed(self.stack):
            if i < len(tokens):
                return tokens[i]
        return None


class Converter:
    def __init__(self, files: FileSet, main_dir: Path, *, commands, environments, notes=(),
                 ignore=None, numbering="chapter", split="file"):
        self.files = files
        self.main_dir = Path(main_dir)
        self.commands = commands
        self.environments = environments
        self.note_colours = {n.split(":", 1)[1] for n in notes if n.startswith("textcolor:")}
        self.note_commands = {n for n in notes if not n.startswith("textcolor:")}
        self.ignore = dict(ignore or {})
        self.numbering = numbering
        self.split = split
        self.secnumdepth = None
        self.stream = Stream()
        self.last = None
        self.macros, self.env_macros, self.aliases = {}, {}, {}
        self.origins = {}
        self.next_origin = 1
        self.top = TopSink(self)
        self.sinks = [self.top]
        self.frames = [Frame()]
        self.env_stack = []
        self.floats = []
        self.pending_slots = []
        self.counters = dict.fromkeys(COUNTER_OF_LEVEL + ("figure", "table", "equation",
                                                          "footnote"), 0)
        self.appendix = False
        self.label_target = None
        self.awaiting = None          # a heading whose \label would name its item
        self.labels = {}              # label -> (Numbered | None, src, line)
        self.slots = []
        self.fids = set()
        self.last_subcount = 0
        self.deferred = []
        self.problems = []            # (src | None, line, message)
        self.unknown_commands = {}    # name -> [count, src, line]
        self.unknown_envs = {}
        self.graphicspath = []
        self.bibliography = []
        self.preamble = False
        self.quiet = False
        self.file_depth = 0
        self.in_item = False
        self.enum_depth = 0
        self.unresolved_seen = set()  # (key, src, line) already reported
        self.bib = None               # {key: description} once the .bib files are read

    # -- reporting --------------------------------------------------------------------------
    @property
    def sink(self):
        return self.sinks[-1]

    def problem(self, tok, message: str):
        self.problems.append((tok.src if tok else None, tok.line if tok else 0, message))

    def defer(self, fn) -> str:
        self.deferred.append(fn)
        return f"\x00D{len(self.deferred) - 1}\x00"

    # -- the stream ---------------------------------------------------------------------------
    def next(self):
        tok = self.stream.next()
        if tok is not None and tok.kind not in ("stop", "endframe", "boundary"):
            self.last = tok
        return tok

    def peek(self):
        return self.stream.peek()

    def unread(self, tok):
        self.stream.push([tok])

    def skip_spaces(self):
        while True:
            t = self.peek()
            if t is None or t.kind != SPACE:
                return
            self.next()

    def read_star(self) -> bool:
        self.skip_spaces()
        t = self.peek()
        if t is not None and t.kind == TEXT and t.value == "*":
            self.next()
            return True
        return False

    def read_optional(self):
        """Tokens of a [...] argument, or None when there is none."""
        self.skip_spaces()
        t = self.peek()
        if t is None or t.kind != TEXT or t.value != "[":
            return None
        self.next()
        out, depth = [], 0
        while True:
            t = self.next()
            if t is None or t.kind == "stop" or t.kind == PAR:
                if t is not None:
                    self.unread(t)
                self.problem(self.last, "unterminated optional argument [ ...")
                return out
            if t.kind == BGROUP:
                depth += 1
            elif t.kind == EGROUP:
                depth -= 1
            elif t.kind == TEXT and t.value == "]" and depth == 0:
                return out
            out.append(t)

    def read_group(self, open_tok):
        """The tokens up to the EGROUP matching an already consumed BGROUP."""
        out, depth = [], 0
        while True:
            t = self.next()
            if t is None or t.kind == "stop" or t.kind == "boundary":
                if t is not None:
                    self.unread(t)
                self.problem(open_tok, "unbalanced braces: a { is never closed")
                return out
            if t.kind == BGROUP:
                depth += 1
            elif t.kind == EGROUP:
                if depth == 0:
                    return out
                depth -= 1
            out.append(t)

    def read_arg(self):
        """A mandatory argument: a group's tokens, or one token (one character of a text
        run)."""
        self.skip_spaces()
        t = self.next()
        if t is None:
            return []
        if t.kind in ("stop", "boundary", "endframe") or t.kind == PAR:
            self.unread(t)
            return []
        if t.kind == BGROUP:
            return self.read_group(t)
        if t.kind == TEXT and len(t.value) > 1:
            self.unread(Token(TEXT, t.value[1:], t.src, t.line, t.depth, t.origin))
            return [Token(TEXT, t.value[0], t.src, t.line, t.depth, t.origin)]
        return [t]

    def text_of(self, tokens) -> str:
        return detokenize(self.expand_all(tokens)).strip()

    def read_text_arg(self) -> str:
        return self.text_of(self.read_arg())

    def consume(self, spec: str):
        """Skip arguments by spec: '*' an optional star, '[]' an optional argument, '{}' a
        mandatory one."""
        i = 0
        while i < len(spec):
            if spec[i] == "*":
                self.read_star()
                i += 1
            elif spec.startswith("[]", i):
                self.read_optional()
                i += 2
            elif spec.startswith("{}", i):
                self.read_arg()
                i += 2
            else:
                i += 1

    # -- macros -------------------------------------------------------------------------------
    def expandable(self, tok) -> bool:
        return tok.kind == CS and tok.value in self.macros

    def expand(self, tok) -> bool:
        """Push the expansion of macro `tok`. False (and a raw rendering) when it cannot."""
        macro = self.macros[tok.value]
        if macro.unsupported:
            self.raw(tok, "\\" + tok.value)
            self.problem(tok, f"macro \\{tok.value} is not expanded: {macro.unsupported}")
            return False
        if tok.depth >= MAX_DEPTH:
            self.raw(tok, "\\" + tok.value)
            self.problem(tok, f"macro expansion deeper than {MAX_DEPTH} at \\{tok.value}; "
                              "rendered as source")
            return False
        args = []
        if macro.nargs:
            if macro.default is not None:
                opt = self.read_optional()
                args.append(macro.default if opt is None else opt)
            while len(args) < macro.nargs:
                args.append(self.read_arg())
        origin = tok.origin
        if not origin:
            origin = self.next_origin
            self.next_origin += 1
        out = substitute(macro.body, args, tok, origin)
        self.origins[origin] = self.origins.get(origin, 0) + len(out)
        if self.origins[origin] > MAX_TOKENS:
            self.raw(tok, "\\" + tok.value)
            self.problem(tok, f"macro expansion of more than {MAX_TOKENS} tokens at "
                              f"\\{tok.value}; rendered as source")
            return False
        self.stream.push(out)
        return True

    def expand_all(self, tokens) -> list:
        """`tokens` with every user macro expanded (math, paths, keys, labels)."""
        if not any(t.kind == CS and t.value in self.macros for t in tokens):
            return list(tokens)
        saved, saved_last = self.stream, self.last
        self.stream = Stream()
        self.stream.push(list(tokens))
        out = []
        try:
            while True:
                t = self.stream.next()
                if t is None:
                    break
                if self.expandable(t):
                    macro = self.macros[t.value]
                    if not macro.unsupported and t.depth < MAX_DEPTH:
                        sink_len = len(self.sinks)
                        self.sinks.append(NullSink(self, "x", t))
                        try:
                            if self.expand(t):
                                continue
                        finally:
                            del self.sinks[sink_len:]
                out.append(t)
        finally:
            self.stream, self.last = saved, saved_last
        return out

    # -- formatting frames ------------------------------------------------------------------
    def reopen_tags(self, sink) -> str:
        out = []
        for frame in self.frames:
            for tag in frame.tags:
                if tag.sink is sink:
                    out.append(tag.reopen if tag.emitted else tag.open)
                    tag.emitted = True
        return "".join(out)

    def close_tags(self, sink) -> str:
        return "".join(tag.close for frame in reversed(self.frames)
                       for tag in reversed(frame.tags) if tag.sink is sink)

    def add_tag(self, open_, close, reopen=None, typewriter=False):
        sink = self.sink
        tag = Tag(open_, close, reopen if reopen is not None else open_, sink, typewriter)
        self.frames[-1].tags.append(tag)
        if sink.is_open():
            sink.emit_tag(open_)
            tag.emitted = True

    def push_frame(self, arg=False):
        self.frames.append(Frame(arg=arg))

    def pop_frame(self, tok):
        if len(self.frames) == 1:
            self.problem(tok, "unbalanced braces: a } closes nothing")
            return
        frame = self.frames.pop()
        sink = self.sink
        if sink.is_open():
            for tag in reversed(frame.tags):
                if tag.sink is sink:
                    sink.emit_tag(tag.close)

    def with_frame(self, tokens, open_="", close="", reopen=None, typewriter=False):
        """Run `tokens` inside a new frame carrying one tag (none when `open_` is empty)."""
        self.push_frame(arg=True)
        if open_:
            self.add_tag(open_, close, reopen, typewriter)
        self.stream.push(list(tokens) + [Token("endframe", "", 0, 0)])

    def typewriter(self) -> bool:
        return any(tag.typewriter for frame in self.frames for tag in frame.tags)

    # -- output ---------------------------------------------------------------------------------
    def touch(self):
        self.awaiting = None

    def inline(self, html, tok):
        self.sink.inline(html, tok)
        if html.strip():
            self.touch()

    def raw(self, tok, source: str):
        self.inline('<span class="tex-raw">' + esc(source) + "</span>", tok)

    def add_block(self, node):
        self.touch()
        sink = self.sink
        sink.add(node)
        if sink is self.top:
            self.flush_slots()

    def flush_slots(self):
        for slot in self.pending_slots:
            self.top.nodes.append(slot)
            if slot.caption is not None:
                self.top.nodes.append(slot.caption)
        self.pending_slots = []

    def target_node(self, node):
        """What a reference to something inside the current output should scroll to: the
        node itself at the top level, else the outermost container's block."""
        for sink in self.sinks[1:]:
            if sink.node is not None:
                return sink.node
        return node

    def push_sink(self, sink):
        self.sinks.append(sink)

    def pop_sink(self):
        return self.sinks.pop()

    def run(self, stop=None):
        while True:
            tok = self.next()
            if tok is None or tok is stop:
                return
            self.dispatch(tok)

    def run_tokens(self, tokens):
        """Convert `tokens` into the current sink, then restore frames and environments that
        they opened and did not close."""
        stop = Token("stop", "", 0, 0)
        frames, envs = len(self.frames), len(self.env_stack)
        self.stream.push(list(tokens) + [stop])
        self.run(stop)
        while len(self.env_stack) > envs:
            entry = self.env_stack.pop()
            self.problem(entry.tok, f"\\begin{{{entry.name}}} is never ended")
            entry.end(entry.tok)
        while len(self.frames) > frames:
            self.pop_frame(self.last)

    def render_inline(self, tokens, tok, node=None, kind="inline") -> str:
        sink = ContainerSink(self, kind, tok, node)
        self.push_sink(sink)
        try:
            self.run_tokens(tokens)
        finally:
            self.pop_sink()
        return sink.html()

    def dispatch(self, tok):
        k = tok.kind
        if k == TEXT:
            self.inline(text_html(tok.value, self.typewriter()), tok)
        elif k == SPACE:
            self.sink.space(tok)
        elif k == PAR:
            self.sink.par()
        elif k == CS:
            self.command(tok)
        elif k == BGROUP:
            self.push_frame()
        elif k == EGROUP:
            if self.frames[-1].arg:
                self.problem(tok, "unbalanced braces: a } closes nothing")
            else:
                self.pop_frame(tok)
        elif k == "endframe":
            self.pop_frame(tok)
        elif k == MATH:
            self.dollar(tok)
        elif k == TILDE:
            self.inline("\N{NO-BREAK SPACE}", tok)
        elif k == ALIGN:
            self.inline("&amp;", tok)
        elif k == PARAM:
            self.inline("#", tok)
        elif k == VERB:
            self.inline("<code>" + esc(tok.value) + "</code>", tok)
        elif k == VERBATIM:
            self.verbatim(tok)
        elif k == RAWARG:
            self.inline(esc(tok.value), tok)
        elif k == "boundary":
            self.boundary(tok)

    def command(self, tok):
        name = tok.value
        if name in self.macros:
            self.expand(tok)
            return
        if name in self.note_commands:
            self.note(tok)
            return
        name = self.aliases.get(name, name)
        handler = self.commands.get(name)
        if handler is not None:
            handler(self, tok)
        elif name in self.ignore:
            self.read_star()
            while self.read_optional() is not None:
                pass
            for _ in range(self.ignore[name]):
                self.read_arg()
                while self.read_optional() is not None:
                    pass
        else:
            self.unknown(tok)

    def note(self, tok):
        """A note marker written as a command, e.g. \\todo[opts]{x} (spec §4.8): its argument
        highlighted, still text."""
        self.read_optional()
        self.with_frame(self.read_arg(), '<span class="tex-note">', "</span>",
                        '<span class="tex-note cont">')

    def unknown(self, tok):
        """Show the command and the groups right after it as source (spec §4.9)."""
        parts = []
        t = self.peek()
        if t is not None and t.kind == TEXT and t.value == "*":
            parts.append(self.next())
        while True:
            t = self.peek()
            if t is not None and t.kind == BGROUP:
                self.next()
                parts += [t] + self.read_group(t) + [Token(EGROUP, "}", t.src, t.line)]
            elif t is not None and t.kind == TEXT and t.value == "[":
                self.next()
                inner = self.read_optional_after_bracket()
                parts += [t] + inner + [Token(TEXT, "]", t.src, t.line)]
            else:
                break
        self.raw(tok, "\\" + tok.value + detokenize(parts))
        if not self.quiet:
            entry = self.unknown_commands.setdefault(tok.value, [0, tok.src, tok.line])
            entry[0] += 1

    def read_optional_after_bracket(self):
        out, depth = [], 0
        while True:
            t = self.next()
            if t is None or t.kind in ("stop", "boundary") or t.kind == PAR:
                if t is not None:
                    self.unread(t)
                return out
            if t.kind == BGROUP:
                depth += 1
            elif t.kind == EGROUP:
                depth -= 1
            elif t.kind == TEXT and t.value == "]" and depth == 0:
                return out
            out.append(t)

    # -- inputs ---------------------------------------------------------------------------------
    def boundary(self, tok):
        self.sink.par()
        top = tok.arg == "top"
        if tok.value == "start":
            self.file_depth += 1
            if top:
                self.in_item = True
                self.quiet = False
        else:
            self.file_depth -= 1
            if top:
                self.top.par()
                self.top.nodes.append(ItemEnd())
                self.in_item = False
                self.quiet = self.split == "file"

    def push_file(self, src, top):
        tokens = self.files.tokens[src]
        last = tokens[-1].line if tokens else 1
        flag = "top" if top else ""
        self.stream.push([Token("boundary", "start", src, 1, arg=flag), *tokens,
                          Token("boundary", "end", src, last, arg=flag)])

    # -- environments ---------------------------------------------------------------------------
    def env_name(self) -> str:
        return self.read_text_arg()

    def collect_env(self, name, open_tok):
        """The raw tokens up to the matching \\end{name} (consumed)."""
        out, depth = [], 0
        while True:
            t = self.next()
            if t is None or t.kind in ("stop", "boundary"):
                if t is not None:
                    self.unread(t)
                self.problem(open_tok, f"\\begin{{{name}}} is never ended")
                return out
            if t.kind == CS and t.value in ("begin", "end"):
                group = self.read_arg()
                inner = detokenize(group).strip()
                if inner == name:
                    if t.value == "begin":
                        depth += 1
                    elif depth == 0:
                        return out
                    else:
                        depth -= 1
                out += [t, Token(BGROUP, "{", t.src, t.line), *group,
                        Token(EGROUP, "}", t.src, t.line)]
                continue
            out.append(t)

    def verbatim(self, tok):
        body = tok.value
        if tok.arg == "comment":
            return
        if tok.arg == "lstlisting":
            body = re.sub(r"^\s*\[[^\]]*\]", "", body, count=1)
        elif tok.arg == "minted":
            body = re.sub(r"^\s*(\[[^\]]*\])?\s*\{[^}]*\}", "", body, count=1)
        body = body.strip("\n")
        start = (tok.src, tok.line)
        end = (tok.src, tok.line + tok.value.count("\n"))
        self.add_block(Block("pre", esc(body), start, end))

    # -- math -------------------------------------------------------------------------------------
    def collect_math(self, closer, tok):
        """Tokens up to `closer(t)`; None when a paragraph ends or the file runs out first."""
        out = []
        while True:
            t = self.next()
            if t is None or t.kind in ("stop", "boundary") or t.kind == PAR:
                if t is not None:
                    self.unread(t)
                return out, False
            if closer(t):
                return out, True
            out.append(t)

    def math_source(self, tokens) -> str:
        return mathenv.fix(detokenize(self.expand_all(tokens))).strip()

    def inline_math(self, tokens, tok):
        src, labels = mathenv.strip_labels(self.math_source(tokens))
        for label in labels:
            self.add_label(label, tok)
        self.inline('<span class="math" data-display="0">' + esc(src) + "</span>", tok)

    def dollar(self, tok):
        nxt = self.peek()
        if nxt is not None and nxt.kind == MATH:
            self.next()

            def closer(t):
                if t.kind == MATH:
                    after = self.peek()
                    if after is not None and after.kind == MATH:
                        self.next()
                        return True
                return False
            body, ok = self.collect_math(closer, tok)
            if not ok:
                self.raw(tok, ("$$" + detokenize(body)).rstrip())
                self.problem(tok, "unterminated math: $$ is never closed")
                return
            self.display_math("equation*", body, tok)
            return
        body, ok = self.collect_math(lambda t: t.kind == MATH, tok)
        if not ok:
            self.raw(tok, ("$" + detokenize(body)).rstrip())
            self.problem(tok, "unterminated math: $ is never closed")
            return
        self.inline_math(body, tok)

    def display_math(self, env, tokens, tok, env_arg=""):
        out_env, rows, numbered, single = mathenv.plan(env, self.math_source(tokens))
        end = self.last or tok
        node = Block("div", "", (tok.src, tok.line), (end.src, end.line), ' class="equation"')
        target = self.target_node(node)
        tags = [None] * len(rows)
        if single:
            labels = [label for r in rows for label in r.labels]
            explicit = next((r.tag for r in rows if r.tag is not None), None)
            if explicit is not None:
                num = Numbered("equation", explicit, node=target)
            elif numbered and all(r.numbered for r in rows):
                num = self.refstep("equation", target)
                tags[-1] = self.number_placeholder(num)
            else:
                num = None
            if num is not None:
                self.label_target = num
            for label in labels:
                self.add_label(label, tok)
        else:
            for i, row in enumerate(rows):
                if row.tag is not None:
                    num = Numbered("equation", row.tag, node=target)
                elif numbered and row.numbered:
                    num = self.refstep("equation", target)
                    tags[i] = self.number_placeholder(num)
                else:
                    num = None
                if num is not None:
                    self.label_target = num
                for label in row.labels:
                    self.add_label(label, tok)
        katex = mathenv.render(out_env, rows, tags, env_arg)
        node.inner = '<span class="math" data-display="1">' + esc(katex) + "</span>"
        self.add_block(node)

    # -- numbering ------------------------------------------------------------------------------
    def top_counter(self) -> str:
        return "chapter" if self.numbering == "chapter" else "section"

    def fmt_top(self, value: int) -> str:
        if self.appendix:
            return letters(value)
        return str(value)

    def number_of(self, kind: str) -> str:
        c = self.counters
        if self.numbering == "chapter":
            ch = self.fmt_top(c["chapter"])
            if kind == "chapter":
                return ch
            if kind in ("figure", "table", "equation"):
                return f"{ch}.{c[kind]}"
            if kind == "footnote":
                return str(c[kind])
            depth = COUNTER_OF_LEVEL.index(kind)
            return ".".join([ch] + [str(c[COUNTER_OF_LEVEL[i]]) for i in range(1, depth + 1)])
        if kind == "chapter":
            return str(c["chapter"])
        if kind in ("figure", "table", "equation", "footnote"):
            return str(c[kind])
        depth = COUNTER_OF_LEVEL.index(kind)
        sec = self.fmt_top(c["section"])
        return ".".join([sec] + [str(c[COUNTER_OF_LEVEL[i]]) for i in range(2, depth + 1)])

    def resets(self, name: str) -> tuple:
        if name in COUNTER_OF_LEVEL:
            below = COUNTER_OF_LEVEL[COUNTER_OF_LEVEL.index(name) + 1:]
            if name == "chapter" and self.numbering == "chapter":
                below += ("figure", "table", "equation", "footnote")
            return below
        return ()

    def refstep(self, name: str, node=None) -> Numbered:
        self.counters[name] += 1
        for other in self.resets(name):
            self.counters[other] = 0
        num = Numbered(name, self.number_of(name), node=node,
                       appendix=self.appendix and name == self.top_counter())
        self.label_target = num
        return num

    def number_placeholder(self, num: Numbered) -> str:
        return self.defer(lambda aux, num=num: num.final(aux))

    def add_label(self, key: str, tok):
        key = key.strip()
        if not key:
            return
        if key in self.labels:
            prev = self.labels[key]
            where = self.files.rel(prev[1]) if prev[1] is not None else "?"
            self.problem(tok, f"duplicate \\label{{{key}}} (first at {where}:{prev[2]})")
            return
        target = self.label_target
        if target is not None:
            target.labels.append(key)
        self.labels[key] = (target, tok.src, tok.line)

    # -- references and citations, resolved after the pass --------------------------------
    def render_ref(self, kind, keys, tok, aux):
        """A reference's HTML once every label is known (spec §4.5): its number (from the aux
        where it has one), a link to the target, or `??` and a check problem."""
        parts = []
        for key in keys:
            found = self.labels.get(key)
            num = found[0] if found else None
            if num is None:
                if (key, tok.src, tok.line) not in self.unresolved_seen:
                    self.unresolved_seen.add((key, tok.src, tok.line))
                    why = "unresolved" if found is None else "names nothing numbered"
                    self.problem(tok, f"\\{kind}{{{key}}}: {why}")
                parts.append('<span class="ref unresolved">??</span>')
                continue
            number = num.final(aux)
            if kind == "pageref" or kind == "cpageref":
                text = next((aux[label][1] for label in num.labels if label in aux), "?")
            elif kind == "eqref":
                text = f"({number})"
            elif kind in ("autoref", "Autoref", "cref", "Cref", "vref"):
                name = "Appendix" if num.appendix and num.kind == "chapter" else \
                    KIND_NAMES.get(num.kind, "")
                text = (f"{name} ({number})" if num.kind == "equation"
                        else f"{name} {number}".strip())
            else:
                text = number
            parts.append(self.ref_link(num.node, esc(text)))
        return ", ".join(parts)

    def ref_link(self, node, text_html_):
        if isinstance(node, Heading) and node.block is not None:
            node = node.block
        item = getattr(node, "item", None)
        if item is None:
            return f'<span class="ref">{text_html_}</span>'
        # data-target-*, never data-pid: every [data-pid] on the page is a commentable block.
        attr = ""
        if isinstance(node, Block) and node.pid:
            attr = f' data-target-pid="{esc(node.pid)}"'
        elif isinstance(node, Slot):
            attr = f' data-target-fid="{esc(node.fid)}"'
        return f'<a class="ref" href="#/reviewer/{esc(item)}"{attr}>{text_html_}</a>'

    def render_cite(self, keys, pre, post, tok):
        """A citation's HTML once the .bib files are read (spec §4.7)."""
        classes = ["cite"]
        if any(k.startswith("TODO") for k in keys):
            classes.append("todo")
        title = ""
        if self.bib is not None:
            missing = [k for k in keys if k not in self.bib and not k.startswith("TODO")]
            for key in missing:
                if (key, tok.src, tok.line) not in self.unresolved_seen:
                    self.unresolved_seen.add((key, tok.src, tok.line))
                    self.problem(tok, f"cite key {key!r} is in no .bib file")
            if missing:
                classes.append("missing")
            title = "; ".join(self.bib[k] for k in keys if k in self.bib)
        body = esc(", ".join(keys))
        if pre:
            body = pre + " " + body
        if post:
            body = body + ", " + post
        title_attr = f' title="{esc(title)}"' if title else ""
        return (f'<span class="{" ".join(classes)}" data-key="{esc(",".join(keys))}"'
                f"{title_attr}>[{body}]</span>")
```

- [ ] **Step 6: Implement the handlers**

Create `src/lectern/modules/reviewer/latex/handlers.py` (Task 5 widens its imports and appends the
figures-and-tables section):

```python
"""What each LaTeX command and environment does (P4 spec §4, §5): handler functions
`handler(conv, tok)` for commands and `handler(conv, tok, name)` for environments, collected in
COMMANDS and ENVIRONMENTS. The reader passes both tables to the converter; a project plugin can
subclass the reader with extended copies (spec §4.9). Each section below adds its own entries."""
from __future__ import annotations

import unicodedata

from . import mathenv
from .convert import COUNTER_OF_LEVEL, LEVELS, ContainerSink, EnvEntry, FigCtx
from .lexer import BGROUP, CS, EGROUP, PARAM, RAWARG, TEXT, Token, detokenize
from .macros import EnvMacro, Macro, substitute
from .nodes import (NAMED_COLOURS, Block, Heading, ItemEnd, ItemMark, Numbered, esc,
                    safe_href)
from .sources import resolve_input


# -- text -------------------------------------------------------------------------------------

def _font(open_, close, typewriter=False):
    def handler(conv, tok):
        conv.with_frame(conv.read_arg(), open_, close, typewriter=typewriter)
    return handler


def _plain_arg(conv, tok):
    conv.with_frame(conv.read_arg())


def _declaration(open_, close, typewriter=False):
    def handler(conv, tok):
        conv.add_tag(open_, close, typewriter=typewriter)
    return handler


def _symbol(text):
    def handler(conv, tok):
        conv.inline(esc(text), tok)
    return handler


def _noop(spec=""):
    def handler(conv, tok):
        conv.consume(spec)
    return handler


ACCENTS = {
    "'": "\N{COMBINING ACUTE ACCENT}", "`": "\N{COMBINING GRAVE ACCENT}",
    "^": "\N{COMBINING CIRCUMFLEX ACCENT}", '"': "\N{COMBINING DIAERESIS}",
    "~": "\N{COMBINING TILDE}", "=": "\N{COMBINING MACRON}",
    ".": "\N{COMBINING DOT ABOVE}", "u": "\N{COMBINING BREVE}", "v": "\N{COMBINING CARON}",
    "H": "\N{COMBINING DOUBLE ACUTE ACCENT}", "c": "\N{COMBINING CEDILLA}",
    "r": "\N{COMBINING RING ABOVE}", "k": "\N{COMBINING OGONEK}",
    "d": "\N{COMBINING DOT BELOW}", "b": "\N{COMBINING MACRON BELOW}",
}
LETTERS = {"i": "ı", "j": "ȷ", "ss": "ß", "o": "ø", "O": "Ø",
           "aa": "å", "AA": "Å", "ae": "æ", "AE": "Æ", "oe": "œ",
           "OE": "Œ", "l": "ł", "L": "Ł"}
DOTLESS = {LETTERS["i"]: "i", LETTERS["j"]: "j"}
SYMBOLS = {
    "%": "%", "&": "&", "$": "$", "#": "#", "_": "_", "{": "{", "}": "}", " ": " ",
    ",": "\N{THIN SPACE}", "thinspace": "\N{THIN SPACE}", ";": " ", ":": " ", ">": " ", "quad": " ",
    "qquad": " ", "enspace": " ", "enskip": " ", "/": "", "@": "", "-": "",
    "ldots": "…", "dots": "…", "textellipsis": "…", "textdegree": "°",
    "textgreater": ">", "textless": "<", "copyright": "©", "textcopyright": "©",
    "S": "§", "P": "¶", "dag": "†", "ddag": "‡", "pounds": "£",
    "texttrademark": "™", "textregistered": "®", "textbackslash": "\\",
    "textasciitilde": "~", "textasciicircum": "^", "textbar": "|", "textbullet": "•",
    "textendash": "–", "textemdash": "—", "textquoteleft": "‘",
    "textquoteright": "’", "textquotedblleft": "“", "textquotedblright": "”",
    "textperiodcentered": "·", "textmu": "µ", "LaTeX": "LaTeX", "TeX": "TeX",
    "textunderscore": "_", "textsection": "§", "textpm": "±", "texttimes": "×",
    "*": "",                              # a discretionary times sign: nothing unless broken
}


def accent(conv, tok):
    arg = conv.read_arg()
    base = ""
    for t in arg:
        if t.kind == CS and t.value in LETTERS:
            base += LETTERS[t.value]
        elif t.kind == TEXT:
            base += t.value
    if not base:
        conv.inline(esc(ACCENTS[tok.value]), tok)
        return
    base = DOTLESS.get(base[0], base[0]) + base[1:]   # \'{\i} is an i with an acute
    conv.inline(esc(unicodedata.normalize("NFC", base[0] + ACCENTS[tok.value] + base[1:])),
                tok)


def letter(conv, tok):
    conv.inline(esc(LETTERS[tok.value]), tok)


def linebreak(conv, tok):
    conv.read_star()
    conv.read_optional()
    conv.sink.linebreak(tok)


def par_command(conv, tok):
    conv.sink.par()


def heading(conv, tok):
    level = LEVELS[tok.value]
    star = conv.read_star()
    conv.read_optional()
    title_tokens = conv.read_arg()
    if conv.preamble:
        return
    if level >= 4:                       # run-in: \paragraph{x} Text...
        conv.sink.par()
        title = conv.render_inline(title_tokens, tok)
        conv.inline("<b>" + title + "</b> ", tok)
        return
    conv.sink.par()
    num = None
    if not star and level >= 0:
        depth = conv.secnumdepth
        if depth is None:
            depth = 2 if conv.numbering == "chapter" else 3
        if level <= depth or level == 0:
            num = conv.refstep(COUNTER_OF_LEVEL[level])
    title = conv.render_inline(title_tokens, tok)
    end = conv.last or tok
    node = Heading(level, num, title, (tok.src, tok.line), (end.src, end.line))
    if num is not None:
        num.node = node
    if conv.sink is conv.top:
        conv.top.nodes.append(node)
        conv.flush_slots()
    else:
        conv.inline("<b>" + title + "</b>", tok)
        conv.sink.linebreak(tok)
    conv.awaiting = node


def label(conv, tok):
    key = conv.read_text_arg()
    if conv.preamble:
        return
    if conv.awaiting is not None and conv.awaiting.label is None:
        conv.awaiting.label = key
    if conv.floats and isinstance(conv.floats[-1], FigCtx):
        ctx = conv.floats[-1]
        if ctx.groups:
            group = ctx.groups[-1]
            if group.panels and group.panels[0].label is None:
                group.panels[0].label = key
        else:
            ctx.slot.labels.append(key)
    conv.add_label(key, tok)


REF_KINDS = ("ref", "eqref", "autoref", "cref", "Cref", "pageref", "vref", "cpageref",
             "Autoref", "nameref")


def ref(conv, tok):
    conv.read_star()
    keys = [k.strip() for k in conv.read_text_arg().split(",") if k.strip()]
    kind = tok.value
    conv.inline(conv.defer(lambda aux, kind=kind, keys=keys, tok=tok:
                           conv.render_ref(kind, keys, tok, aux)), tok)


CITE_COMMANDS = ("cite", "citep", "citet", "citealp", "citealt", "citeauthor", "citeyear",
                 "parencite", "textcite", "autocite", "footcite", "Cite", "Citep", "Citet",
                 "citeyearpar", "nocite", "supercite")


def cite(conv, tok):
    conv.read_star()
    first = conv.read_optional()
    second = conv.read_optional()
    keys = [k.strip() for k in conv.read_text_arg().split(",") if k.strip()]
    if tok.value == "nocite" or conv.preamble:
        return
    pre, post = (first, second) if second is not None else (None, first)
    pre_html = conv.render_inline(pre, tok) if pre else ""
    post_html = conv.render_inline(post, tok) if post else ""
    conv.inline(conv.defer(lambda aux, keys=keys, tok=tok, pre=pre_html, post=post_html:
                           conv.render_cite(keys, pre, post, tok)), tok)


def footnote(conv, tok):
    conv.read_optional()
    arg = conv.read_arg()
    num = conv.refstep("footnote", conv.target_node(None))
    saved = conv.label_target
    body = conv.render_inline(arg, tok)
    conv.label_target = saved
    conv.inline('<sup class="fn">' + conv.number_placeholder(num) + '</sup>'
                '<span class="tex-footnote">' + body + "</span>", tok)


def url(conv, tok):
    t = conv.peek()
    if t is not None and t.kind == RAWARG:
        conv.next()
        target = t.value.strip()
    else:
        target = conv.read_text_arg()
    if safe_href(target):
        conv.inline(f'<a href="{esc(target)}" target="_blank" rel="noopener">{esc(target)}</a>',
                    tok)
    else:
        conv.inline(esc(target), tok)


def href(conv, tok):
    t = conv.peek()
    if t is not None and t.kind == RAWARG:
        conv.next()
        target = t.value.strip()
    else:
        target = conv.read_text_arg()
    body = conv.render_inline(conv.read_arg(), tok)
    if safe_href(target):
        conv.inline(f'<a href="{esc(target)}" target="_blank" rel="noopener">{body}</a>', tok)
    else:
        conv.inline(body, tok)


def textcolor(conv, tok):
    model = conv.read_optional()
    colour = conv.read_text_arg()
    arg = conv.read_arg()
    if model is None and colour in conv.note_colours:
        conv.with_frame(arg, '<span class="tex-note">', "</span>",
                        '<span class="tex-note cont">')
    elif model is None and colour in NAMED_COLOURS:
        conv.with_frame(arg, f'<span class="tex-color" data-color="{colour}">', "</span>")
    else:
        conv.with_frame(arg)


def colorbox(conv, tok):
    conv.read_optional()
    conv.read_arg()
    if tok.value == "fcolorbox":
        conv.read_arg()
    conv.with_frame(conv.read_arg())


def multicolumn_outside(conv, tok):
    conv.read_arg()
    conv.read_arg()
    conv.with_frame(conv.read_arg())


def multirow_outside(conv, tok):
    conv.read_optional()
    conv.read_arg()
    conv.read_optional()
    conv.read_arg()
    conv.read_optional()
    conv.with_frame(conv.read_arg())


def makebox(conv, tok):
    while conv.read_optional() is not None:
        pass
    conv.with_frame(conv.read_arg())



# -- definitions ------------------------------------------------------------------------------

def _cs_name(tokens):
    for t in tokens:
        if t.kind == CS:
            return t.value
    return None


def newcommand(conv, tok):
    conv.read_star()
    name = _cs_name(conv.read_arg())
    nargs = conv.read_optional()
    default = conv.read_optional() if nargs is not None else None
    body = conv.read_arg()
    if name is None:
        return
    if tok.value == "providecommand" and (name in conv.macros or name in conv.commands):
        return
    try:
        n = int(detokenize(nargs).strip()) if nargs is not None else 0
    except ValueError:
        conv.macros[name] = Macro(unsupported="its argument count is not a number")
        return
    conv.macros[name] = Macro(n, default, body)
    conv.aliases.pop(name, None)


def define(conv, tok):
    """\\def\\name#1#2{body} (and \\gdef, \\edef, \\xdef). Delimited parameters are recorded
    as unsupported, and reported only if the macro is used."""
    t = conv.next()
    if t is None or t.kind != CS:
        return
    name = t.value
    params = []
    while True:
        p = conv.peek()
        if p is None or p.kind == BGROUP:
            break
        params.append(conv.next())
    body = conv.read_arg()
    numbered = [p for p in params if p.kind == PARAM]
    plain = all(p.kind == PARAM and p.value == str(i + 1) for i, p in enumerate(params))
    if not plain:
        conv.macros[name] = Macro(unsupported="it has delimited parameters (\\def)")
        return
    conv.macros[name] = Macro(len(numbered), None, body)
    conv.aliases.pop(name, None)


def let(conv, tok):
    t = conv.next()
    if t is None or t.kind != CS:
        return
    conv.skip_spaces()
    nxt = conv.peek()
    if nxt is not None and nxt.kind == TEXT and nxt.value.startswith("="):
        conv.next()
        if len(nxt.value) > 1:
            conv.unread(Token(TEXT, nxt.value[1:], nxt.src, nxt.line))
        conv.skip_spaces()
    target = conv.next()
    if target is None:
        return
    if target.kind == CS:
        if target.value in conv.macros:
            conv.macros[t.value] = conv.macros[target.value]
        else:
            conv.macros.pop(t.value, None)
            conv.aliases[t.value] = conv.aliases.get(target.value, target.value)
    else:
        conv.macros[t.value] = Macro(0, None, [target])


def declare_math_operator(conv, tok):
    star = conv.read_star()
    name = _cs_name(conv.read_arg())
    body = conv.read_arg()
    if name is None:
        return
    op = Token(CS, "operatorname", tok.src, tok.line)
    head = [op, Token(TEXT, "*", tok.src, tok.line)] if star else [op]
    conv.macros[name] = Macro(0, None, head + [Token(BGROUP, "{", tok.src, tok.line), *body,
                                                 Token(EGROUP, "}", tok.src, tok.line)])


def newenvironment(conv, tok):
    conv.read_star()
    name = conv.read_text_arg()
    nargs = conv.read_optional()
    default = conv.read_optional() if nargs is not None else None
    begin = conv.read_arg()
    end = conv.read_arg()
    if tok.value == "provideenvironment" and name in conv.env_macros:
        return
    try:
        n = int(detokenize(nargs).strip()) if nargs is not None else 0
    except ValueError:
        return
    conv.env_macros[name] = EnvMacro(n, default, begin, end)


def graphicspath(conv, tok):
    tokens = conv.expand_all(conv.read_arg())
    conv.graphicspath = []
    i = 0
    while i < len(tokens):
        if tokens[i].kind == BGROUP:
            depth, j = 0, i
            while j < len(tokens):
                if tokens[j].kind == BGROUP:
                    depth += 1
                elif tokens[j].kind == EGROUP:
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            conv.graphicspath.append(detokenize(tokens[i + 1:j]).strip())
            i = j
        i += 1


def bibliography(conv, tok):
    if tok.value == "addbibresource":
        conv.read_optional()
    names = [n.strip() for n in conv.read_text_arg().split(",") if n.strip()]
    for name in names:
        conv.bibliography.append(name if name.endswith(".bib") else name + ".bib")


def setcounter(conv, tok):
    name = conv.read_text_arg()
    value = conv.read_text_arg()
    try:
        n = int(value)
    except ValueError:
        return
    if name == "secnumdepth":
        conv.secnumdepth = n
    elif name in conv.counters and not conv.preamble:
        if tok.value == "setcounter":
            conv.counters[name] = n
        else:
            conv.counters[name] += n


def stepcounter(conv, tok):
    name = conv.read_text_arg()
    if name in conv.counters and not conv.preamble:
        conv.refstep(name)


def appendix(conv, tok):
    conv.appendix = True
    conv.counters[conv.top_counter()] = 0


def input_command(conv, tok):
    name = conv.read_text_arg()
    candidates = resolve_input(name, conv.main_dir)
    if candidates is None:
        conv.problem(tok, f"\\{tok.value}{{{name}}}: an absolute path is not read")
        return
    src, problem = None, None
    for path in candidates:
        src, why = conv.files.load(path)
        problem = problem or why          # report the first candidate (name.tex), not the last
        if src is not None:
            problem = why
            break
    top = (not conv.preamble and conv.file_depth == 0 and conv.split == "file")
    if src is None:
        conv.problem(tok, f"\\{tok.value}{{{name}}}: {problem}")
        if top:
            conv.top.par()
            path = candidates[0]
            conv.top.nodes.append(ItemMark(None, path.name, path, missing=True))
            conv.top.nodes.append(ItemEnd())
        return
    if problem:
        conv.problem(tok, problem)
    if top:
        conv.top.par()
        conv.top.nodes.append(ItemMark(src, conv.files.paths[src].name, conv.files.paths[src]))
    conv.push_file(src, top)


# -- environments -------------------------------------------------------------------------------

def begin(conv, tok):
    name = conv.env_name()
    if name in conv.env_macros:
        env = conv.env_macros[name]
        args = []
        if env.nargs:
            if env.default is not None:
                opt = conv.read_optional()
                args.append(env.default if opt is None else opt)
            while len(args) < env.nargs:
                args.append(conv.read_arg())
        origin = tok.origin or conv.next_origin
        if not tok.origin:
            conv.next_origin += 1

        def end_user(end_tok, env=env, origin=origin):
            conv.stream.push(substitute(env.end, [], end_tok, origin))
        conv.env_stack.append(EnvEntry(name, end_user, tok))
        conv.stream.push(substitute(env.begin, args, tok, origin))
        return
    handler = conv.environments.get(name)
    if handler is not None:
        handler(conv, tok, name)
        return
    if conv.preamble:
        conv.env_stack.append(EnvEntry(name, lambda t: None, tok))
        return
    unknown_env(conv, tok, name)


def end(conv, tok):
    name = conv.env_name()
    if not conv.env_stack:
        conv.problem(tok, f"\\end{{{name}}} without a matching \\begin")
        return
    if conv.env_stack[-1].name != name:
        if any(e.name == name for e in conv.env_stack):
            while conv.env_stack[-1].name != name:
                entry = conv.env_stack.pop()
                conv.problem(entry.tok, f"\\begin{{{entry.name}}} is ended by "
                                        f"\\end{{{name}}}")
                entry.end(tok)
        else:
            conv.problem(tok, f"\\end{{{name}}} without a matching \\begin")
            return
    entry = conv.env_stack.pop()
    entry.end(tok)


def _container(conv, tok, name, node, kind="env"):
    conv.sink.par()
    sink = ContainerSink(conv, kind, tok, node)
    conv.push_sink(sink)

    def finish(end_tok, sink=sink, node=node):
        if sink.list_tag and sink.item_open:
            sink.parts.append("</dd>" if sink.list_tag == "dl" else "</li>")
        if conv.sinks[-1] is sink:
            conv.pop_sink()
        node.inner = sink.html()
        node.end = ((end_tok or tok).src, (end_tok or tok).line)
        if sink.enum_level:
            conv.enum_depth -= 1
        conv.add_block(node)
    conv.env_stack.append(EnvEntry(name, finish, tok))
    return sink


def unknown_env(conv, tok, name):
    node = Block("div", "", (tok.src, tok.line), (tok.src, tok.line),
                 f' class="tex-env" data-env="{esc(name)}"')
    _container(conv, tok, name, node)
    if not conv.quiet:
        entry = conv.unknown_envs.setdefault(name, [0, tok.src, tok.line])
        entry[0] += 1


def quote_env(conv, tok, name):
    _container(conv, tok, name, Block("blockquote", "", (tok.src, tok.line),
                                      (tok.src, tok.line)), "quote")


def transparent_env(spec=""):
    def handler(conv, tok, name):
        conv.consume(spec)
        conv.sink.par()

        def finish(end_tok):
            conv.sink.par()
        conv.env_stack.append(EnvEntry(name, finish, tok))
    return handler


def appendices_env(conv, tok, name):
    appendix(conv, tok)
    transparent_env()(conv, tok, name)


def ignored_env(conv, tok, name):
    conv.collect_env(name, tok)


def list_env(conv, tok, name):
    conv.read_optional()
    tag = {"itemize": "ul", "enumerate": "ol", "description": "dl"}[name]
    node = Block(tag, "", (tok.src, tok.line), (tok.src, tok.line))
    sink = _container(conv, tok, name, node, "list")
    sink.list_tag = tag
    if tag == "ol":
        conv.enum_depth += 1
        sink.enum_level = conv.enum_depth


def item(conv, tok):
    opt = conv.read_optional()
    sink = conv.sink
    if not sink.container or not sink.list_tag:
        conv.inline("• ", tok)
        return
    if sink.item_open:
        sink.parts.append("</dd>" if sink.list_tag == "dl" else "</li>")
    label_html = conv.render_inline(opt, tok) if opt is not None else None
    if sink.list_tag == "dl":
        sink.parts.append("<dt>" + (label_html or "") + "</dt><dd>")
    else:
        sink.parts.append("<li>" + (f"<b>{label_html}</b> " if label_html else ""))
    sink.item_open = True
    sink.fresh = True
    if sink.list_tag == "ol":
        sink.counter += 1
        if sink.enum_level == 1:
            conv.label_target = Numbered("item", str(sink.counter), node=conv.target_node(None))


def math_env(conv, tok, name):
    env_arg = ""
    if name.startswith("alignat"):
        env_arg = "{" + conv.read_text_arg() + "}"
    body = conv.collect_env(name, tok)
    if conv.preamble:
        return
    conv.display_math(name, body, tok, env_arg)


def bracket_math(conv, tok):
    closer_name = ")" if tok.value == "(" else "]"
    body, ok = conv.collect_math(lambda t: t.kind == CS and t.value == closer_name, tok)
    if not ok:
        conv.raw(tok, "\\" + tok.value + detokenize(body))
        conv.problem(tok, f"unterminated math: \\{tok.value} is never closed")
        return
    if tok.value == "(":
        conv.inline_math(body, tok)
    else:
        conv.display_math("equation*", body, tok)


# -- the tables (figures and tables add theirs below) ---------------------------------------

def _fonts():
    out = {
        "textbf": _font("<b>", "</b>"), "textit": _font("<i>", "</i>"),
        "textsl": _font("<i>", "</i>"), "emph": _font("<em>", "</em>"),
        "texttt": _font("<code>", "</code>", True), "textsc": _font('<span class="sc">', "</span>"),
        "underline": _font("<u>", "</u>"), "textsuperscript": _font("<sup>", "</sup>"),
        "textsubscript": _font("<sub>", "</sub>"), "hl": _font("<mark>", "</mark>"),
        "uline": _font("<u>", "</u>"),
        "bfseries": _declaration("<b>", "</b>"), "bf": _declaration("<b>", "</b>"),
        "itshape": _declaration("<i>", "</i>"), "it": _declaration("<i>", "</i>"),
        "slshape": _declaration("<i>", "</i>"), "sl": _declaration("<i>", "</i>"),
        "em": _declaration("<em>", "</em>"), "ttfamily": _declaration("<code>", "</code>", True),
        "tt": _declaration("<code>", "</code>", True),
        "scshape": _declaration('<span class="sc">', "</span>"),
        "sc": _declaration('<span class="sc">', "</span>"),
    }
    for name in ("textrm", "textsf", "textup", "textmd", "textnormal", "mbox", "hbox", "text",
                 "fbox", "centerline", "ensuremath", "protect"):
        out[name] = _plain_arg
    return out


NOOPS = dict.fromkeys(
    ("centering raggedright raggedleft noindent indent clearpage cleardoublepage newpage "
     "pagebreak nopagebreak phantomsection maketitle tableofcontents listoffigures "
     "listoftables smallskip medskip bigskip vfill hfill hfil vfil null relax makeatletter "
     "makeatother frenchspacing nonfrenchspacing sloppy fussy FloatBarrier onecolumn "
     "twocolumn balance tiny scriptsize footnotesize small normalsize large Large LARGE huge "
     "Huge normalfont rmfamily sffamily mdseries upshape hline toprule midrule bottomrule "
     "endhead endfirsthead endfoot endlastfoot strut break allowbreak ignorespaces unskip "
     "hrulefill dotfill appendixpage noappendicestocpagenum addappheadtotoc "
     "preliminarypages frontmatter mainmatter backmatter").split(), "")
NOOPS.update({
    "vspace": "*{}", "hspace": "*{}", "addvspace": "{}", "bibliographystyle": "{}",
    "thispagestyle": "{}", "pagestyle": "{}", "pagenumbering": "{}", "enlargethispage": "*{}",
    "hypersetup": "{}", "captionsetup": "[]{}", "sisetup": "{}", "includeonly": "{}",
    "index": "{}", "glossary": "{}", "markboth": "{}{}", "markright": "{}",
    "pdfbookmark": "[]{}{}", "settowidth": "{}{}", "setlength": "{}{}", "addtolength": "{}{}",
    "addtocontents": "{}{}", "addcontentsline": "{}{}{}", "linespread": "{}", "color": "[]{}",
    "definecolor": "{}{}{}", "usepackage": "[]{}[]", "RequirePackage": "[]{}[]",
    "documentclass": "[]{}[]", "printbibliography": "[]", "newtheorem": "*{}[]{}[]",
    "theoremstyle": "{}", "newlength": "{}", "newcounter": "{}[]", "numberwithin": "{}{}",
    "DeclareGraphicsExtensions": "{}", "title": "[]{}", "author": "[]{}", "date": "{}",
    "thanks": "{}", "keywords": "{}", "cline": "{}", "cmidrule": "[]{}",
    "rule": "[]{}{}", "raisebox": "{}[][]", "vskip": "", "hskip": "", "kern": "",
    "bibentry": "{}", "includepdf": "[]{}", "listfiles": "",
    "newgeometry": "{}", "restoregeometry": "", "geometry": "{}", "AtBeginDocument": "{}",
    "urlstyle": "{}", "setcaptionsubtype": "{}", "captionof": "*[]{}{}",
})

COMMANDS = {
    **_fonts(),
    **{name: _noop(spec) for name, spec in NOOPS.items()},
    **{name: _symbol(text) for name, text in SYMBOLS.items()},
    **{name: accent for name in ACCENTS},
    **{name: letter for name in LETTERS},
    "\\": linebreak, "newline": linebreak, "linebreak": linebreak, "par": par_command,
    **{name: heading for name in LEVELS},
    "label": label, **{name: ref for name in REF_KINDS},
    **{name: cite for name in CITE_COMMANDS},
    "footnote": footnote, "url": url, "path": url, "href": href, "nolinkurl": url,
    "textcolor": textcolor, "colorbox": colorbox, "fcolorbox": colorbox,
    "multicolumn": multicolumn_outside, "multirow": multirow_outside,
    "makebox": makebox, "framebox": makebox, "parbox": makebox,
    "newcommand": newcommand, "renewcommand": newcommand, "providecommand": newcommand,
    "def": define, "gdef": define, "edef": define, "xdef": define, "let": let,
    "DeclareMathOperator": declare_math_operator,
    "newenvironment": newenvironment, "renewenvironment": newenvironment,
    "provideenvironment": newenvironment,
    "graphicspath": graphicspath, "bibliography": bibliography, "addbibresource": bibliography,
    "setcounter": setcounter, "addtocounter": setcounter, "stepcounter": stepcounter,
    "refstepcounter": stepcounter, "appendix": appendix,
    "input": input_command, "include": input_command,
    "begin": begin, "end": end, "item": item,
    "(": bracket_math, "[": bracket_math,
}

ENVIRONMENTS = {
    **{name: math_env for name in mathenv.DISPLAY_ENVS},
    "itemize": list_env, "enumerate": list_env, "description": list_env,
    "quote": quote_env, "quotation": quote_env, "verse": quote_env,
    "center": transparent_env(), "flushleft": transparent_env(),
    "flushright": transparent_env(), "minipage": transparent_env("[][][]{}"),
    "landscape": transparent_env(), "singlespace": transparent_env(),
    "doublespace": transparent_env(), "spacing": transparent_env("{}"),
    "small": transparent_env(), "footnotesize": transparent_env(),
    "appendices": appendices_env, "thebibliography": ignored_env,
}
```

- [ ] **Step 7: Implement the reader and register it**

Create `src/lectern/modules/reviewer/latex/reader.py`:

```python
"""The built-in `latex-documents` reader (P4 spec §2, §3): a LaTeX project -> reviewer documents.

One whole-project parse (items depend on each other through numbering and references) runs in
three phases: convert the preamble and body into nodes (`convert.Converter`), split the nodes
into items and give every block its pid, then resolve every placeholder -- numbers (from a
fresh `.aux` where it has them), references, citations. The parse is cached on the stat
signature of every file it read.
"""
from __future__ import annotations

import fnmatch
import html as html_mod
import re
from dataclasses import dataclass, field
from pathlib import Path

from ....errors import ConfigError
from ....plugins import REQUIRED, read_options, reader
from ..documents import DOC_ID_RE, Block as DocBlock, DocEntry, Document, html_text
from ..figures import Figure
from . import auxfile
from . import bib as bib_mod
from .convert import Converter, Frame, NullSink
from .handlers import COMMANDS, ENVIRONMENTS
from .lexer import BGROUP, CS, EGROUP, TEXT, Token, detokenize
from .nodes import PLACEHOLDER, Block, Heading, ItemEnd, ItemMark, Slot, label_slug, slug
from .sources import FileSet, resolve_input

SPLITS = ("auto", "file", "chapter", "section")
NUMBERINGS = ("auto", "chapter", "global")
RE_NOTE = re.compile(r"^(?:[A-Za-z@]+|textcolor:[A-Za-z]+)$")
RE_RAW_SPAN = re.compile(r'<span class="tex-raw">.*?</span>', re.DOTALL)
RE_INLINE_MATH = re.compile(r'<span class="math" data-display="0">(.*?)</span>', re.DOTALL)


@dataclass
class Item:
    id: str | None
    title: Heading | None = None
    nodes: list = field(default_factory=list)
    mark: ItemMark | None = None
    src: int | None = None
    title_derived: bool = False


@dataclass
class Project:
    entries: list = field(default_factory=list)
    documents: dict = field(default_factory=dict)
    problems: list = field(default_factory=list)
    read: dict = field(default_factory=dict)       # path -> stat signature (None: missing)
    split: str = "file"


def _find_env(tokens, name):
    """Every `\\begin{name}` / `\\end{name}` in `tokens`: [(index, "begin" | "end", index
    after it)]."""
    out = []
    for i, t in enumerate(tokens):
        if t.kind != CS or t.value not in ("begin", "end"):
            continue
        if i + 1 >= len(tokens) or tokens[i + 1].kind != BGROUP:
            continue
        k = i + 2
        while k < len(tokens) and tokens[k].kind != EGROUP:
            k += 1
        if detokenize(tokens[i + 2:k]).strip() == name:
            out.append((i, t.value, k + 1))
    return out


def plain_title(html: str) -> str:
    """A title's text with inline math kept as $source$ (an item title is plain text)."""
    html = RE_INLINE_MATH.sub(lambda m: "$" + html_mod.unescape(m.group(1)) + "$", html)
    return " ".join(html_text(PLACEHOLDER.sub("", html)).split())


@reader("latex-documents", shape="document")
class LatexDocuments:
    source_format = "latex"
    COMMANDS = COMMANDS
    ENVIRONMENTS = ENVIRONMENTS
    OPTIONS = {
        "main": (str, REQUIRED),
        "split": (str, "auto"),
        "id_pattern": (str, r"^(?P<id>.+?)\.tex$"),
        "exclude": (list, []),
        "numbering": (str, "auto"),
        "aux": (str, None),
        "bibliography": (list, None),
        "notes": (list, ["todo"]),
        "ignore_commands": (dict, {}),
    }

    def __init__(self, ctx, options: dict, where: str):
        opts = read_options(options, self.OPTIONS, where)
        self.ctx = ctx
        self.where = where
        self.root = Path(ctx.root)
        main = opts["main"].strip()
        if not main or Path(main).is_absolute() or main.startswith(("/", "\\")):
            raise ConfigError(f"{where}.main: must be a path relative to the project root")
        self.main_rel = main
        self.main = self.root / main
        if opts["split"] not in SPLITS:
            raise ConfigError(f"{where}.split: must be one of {', '.join(SPLITS)}")
        if opts["numbering"] not in NUMBERINGS:
            raise ConfigError(f"{where}.numbering: must be one of {', '.join(NUMBERINGS)}")
        self.split = opts["split"]
        self.numbering = opts["numbering"]
        try:
            self.id_re = re.compile(opts["id_pattern"])
        except re.error as exc:
            raise ConfigError(f"{where}.id_pattern: {exc}") from None
        if "id" not in self.id_re.groupindex:
            raise ConfigError(f"{where}.id_pattern: must have a named group (?P<id>...)")
        for key in ("exclude", "notes"):
            if not all(isinstance(v, str) for v in opts[key]):
                raise ConfigError(f"{where}.{key}: must be a list of strings")
        self.exclude = opts["exclude"]
        bad = [n for n in opts["notes"] if not RE_NOTE.match(n)]
        if bad:
            raise ConfigError(f"{where}.notes: {bad[0]!r} must be a command name or "
                              "textcolor:<colour>")
        self.notes = list(opts["notes"])
        ignore = opts["ignore_commands"]
        if not all(isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool)
                   and v >= 0 for k, v in ignore.items()):
            raise ConfigError(f"{where}.ignore_commands: must map command names to a number "
                              "of arguments (0 or more)")
        self.ignore = dict(ignore)
        bibs = opts["bibliography"]
        if bibs is not None and not all(isinstance(v, str) for v in bibs):
            raise ConfigError(f"{where}.bibliography: must be a list of strings")
        self.bibliography = bibs
        self.aux = opts["aux"]
        self._cache = None

    # -- the cache --------------------------------------------------------------------------
    def project(self) -> Project:
        if self._cache is not None:
            signature, project = self._cache
            if all(FileSet.stat(Path(p)) == sig for p, sig in signature):
                return project
        project = build(self)
        self._cache = (tuple((str(p), sig) for p, sig in project.read.items()), project)
        return project

    def entries(self) -> list:
        return self.project().entries

    def load(self, entry: DocEntry) -> Document:
        return self.project().documents[entry.id]

    def check(self) -> list:
        return list(self.project().problems)

    def guide_rows(self) -> list:
        split = self.project().split
        what = {"file": f"the files `{self.main_rel}` `\\include`s or `\\input`s, one item each",
                "chapter": f"`{self.main_rel}`, one item per chapter",
                "section": f"`{self.main_rel}`, one item per chapter and section"}[split]
        return [("main file", f"`{self.main_rel}`"), ("documents", what)]


# -- phase 1: convert ---------------------------------------------------------------------------

def _scan_includes(files, tokens, depth=0, seen=None):
    """(includes in the main body?, any \\chapter anywhere?) without converting: follows literal
    \\input{x} / \\include{x}, so `auto` can be decided before the pass."""
    seen = set() if seen is None else seen
    includes, chapters = False, False
    for i, t in enumerate(tokens):
        if t.kind != CS:
            continue
        if t.value == "chapter":
            chapters = True
        elif t.value in ("input", "include") and i + 1 < len(tokens) and \
                tokens[i + 1].kind == BGROUP:
            k = i + 2
            parts = []
            while k < len(tokens) and tokens[k].kind != EGROUP:
                parts.append(tokens[k])
                k += 1
            includes = True
            name = detokenize(parts).strip()
            if depth > 20 or name in seen:
                continue
            seen.add(name)
            for path in resolve_input(name, files.main_dir) or []:
                src, _ = files.load(path)
                if src is not None:
                    _, more = _scan_includes(files, files.tokens[src], depth + 1, seen)
                    chapters = chapters or more
                    break
    return includes, chapters


def build(rdr: LatexDocuments) -> Project:
    project = Project()
    files = FileSet(rdr.root, rdr.main.parent)
    src, problem = files.load(rdr.main)
    if src is None:
        project.problems.append(f"main file {rdr.main_rel}: {problem}")
        project.read = dict(files.read)
        return project
    main_problem = problem
    tokens = files.tokens[src]
    begins = [b for b in _find_env(tokens, "document") if b[1] == "begin"]
    ends = [e for e in _find_env(tokens, "document") if e[1] == "end"]
    preamble_problem = None
    if begins:
        preamble = tokens[:begins[0][0]]
        stop = ends[0][0] if ends and ends[0][0] > begins[0][0] else len(tokens)
        body = tokens[begins[0][2]:stop]
    else:
        preamble, body = [], tokens
        preamble_problem = f"{rdr.main_rel}: no \\begin{{document}}; the whole file is read as body"
    includes, chapters = _scan_includes(files, body)
    split = rdr.split if rdr.split != "auto" else ("file" if includes else "section")
    numbering = rdr.numbering if rdr.numbering != "auto" else (
        "chapter" if chapters else "global")
    project.split = split
    conv = Converter(files, files.main_dir, commands=rdr.COMMANDS,
                     environments=rdr.ENVIRONMENTS, notes=rdr.notes, ignore=rdr.ignore,
                     numbering=numbering, split=split)
    # The preamble: definitions and settings only.
    conv.preamble, conv.quiet = True, True
    conv.sinks = [NullSink(conv, "preamble", Token(TEXT, "", src, 1))]
    conv.stream.push(list(preamble))
    conv.run()
    conv.env_stack = []
    conv.frames = [Frame()]
    conv.sinks = [conv.top]
    conv.preamble = False
    conv.quiet = split == "file"
    conv.stream.push(list(body))
    conv.run()
    while conv.env_stack:
        entry = conv.env_stack.pop()
        conv.problem(entry.tok, f"\\begin{{{entry.name}}} is never ended")
        entry.end(entry.tok)
    while len(conv.frames) > 1:
        conv.pop_frame(conv.last)
    conv.top.par()
    conv.flush_slots()

    items, outside = _items(conv, split, rdr, project)
    aux = _aux(rdr, files, conv, project)
    conv.bib = _bib(rdr, files, conv, project)
    _resolve(conv, items, aux, files, project)
    if outside:
        project.problems.append(
            f"{rdr.main_rel}: {outside} paragraph(s) of text outside any included file are "
            "not shown")
    project.problems = ([p for p in (main_problem, preamble_problem) if p] +
                        _format_problems(conv, files) + project.problems)
    project.read = dict(files.read)
    return project


# -- phase 2: items and pids -------------------------------------------------------------------

def _has_text(block: Block) -> bool:
    return bool(html_text(RE_RAW_SPAN.sub("", PLACEHOLDER.sub("", block.html()))).strip())


def _items(conv, split, rdr, project) -> tuple:
    nodes = conv.top.nodes
    items, outside = [], 0
    if split == "file":
        current = None
        for node in nodes:
            if isinstance(node, ItemMark):
                current = Item(None, mark=node, src=node.src)
                items.append(current)
            elif isinstance(node, ItemEnd):
                current = None
            elif current is None:
                if isinstance(node, Block) and _has_text(node):
                    outside += 1
            else:
                current.nodes.append(node)
        for item in items:
            headings = [n for n in item.nodes if isinstance(n, Heading)]
            title = next((h for h in headings if h.level == 0), None) or \
                next((h for h in headings if h.level == 1), None)
            if title is not None:
                item.title = title
                item.nodes.remove(title)
    else:
        levels = (0,) if split == "chapter" else (0, 1)
        current = Item("front")
        items.append(current)
        for node in nodes:
            if isinstance(node, Heading) and node.level in levels:
                current = Item(None, title=node, src=node.start[0])
                items.append(current)
                continue
            if isinstance(node, (ItemMark, ItemEnd)):
                continue
            current.nodes.append(node)
        if not any(isinstance(n, (Block, Slot, Heading)) for n in items[0].nodes):
            items.pop(0)
    kept, seen = [], {}
    for item in items:
        _assign_id(item, split, rdr, conv, project, seen)
        if item.id is not None:
            kept.append(item)
    for item in kept:
        _blocks(item, conv)
    return kept, outside


def _assign_id(item, split, rdr, conv, project, seen):
    if split == "file":
        mark = item.mark
        rel = conv.files.rel_path(mark.path) if mark.path is not None else mark.name
        if mark.path is not None and any(fnmatch.fnmatch(rel, pattern)
                                         for pattern in rdr.exclude):
            return
        m = rdr.id_re.search(mark.name)
        if not m:
            project.problems.append(f"{rel}: file name does not match id_pattern; skipped")
            return
        item_id = m.group("id")
        if not DOC_ID_RE.match(item_id):
            project.problems.append(f"{rel}: id {item_id!r} must match {DOC_ID_RE.pattern}; "
                                    "skipped")
            return
        if item_id in seen:
            project.problems.append(f"{rel}: id {item_id!r} is already used by "
                                    f"{seen[item_id]}; skipped")
            return
        seen[item_id] = rel
        item.id = item_id
        return
    if item.id == "front":
        seen["front"] = "front matter"
        return
    title = item.title
    if title.label:
        base = label_slug(title.label)
    else:
        base = slug(plain_title(title.title).replace("$", ""))
        item.title_derived = True
    item_id, n = base, 1
    while item_id in seen:
        n += 1
        item_id = f"{base}-{n}"
    if n > 1:
        where = conv.files.rel(title.start[0])
        project.problems.append(f"{where}:{title.start[1]}: id {base!r} is used twice; this "
                                f"item is {item_id!r}")
    if item.title_derived:
        where = conv.files.rel(title.start[0])
        project.problems.append(f"{where}:{title.start[1]}: item {item_id!r} takes its id "
                                "from the heading text; add \\label{sec:...} so renaming the "
                                "heading keeps its threads")
    seen[item_id] = item_id
    item.id = item_id


def _blocks(item, conv):
    """Headings become blocks, every block gets its pid, every slot its place."""
    headings = [n for n in item.nodes if isinstance(n, Heading)]
    if item.title is not None:
        base = item.title.level
        item.title.item = item.id
    else:
        base = min((h.level for h in headings), default=1) - 1
    out, n, last_pid = [], 0, None
    for node in item.nodes:
        if isinstance(node, Heading):
            level = max(2, min(4, node.level - base + 1))
            number = ""
            if node.numbered is not None:
                number = conv.number_placeholder(node.numbered) + " "
            node.block = Block(f"h{level}", number + node.title, node.start, node.end)
            node.item = item.id
            node = node.block
        if isinstance(node, Block):
            n += 1
            node.pid = f"{item.id}-p{n}"
            node.item = item.id
            if node.in_figure is None:
                last_pid = node.pid
        elif isinstance(node, Slot):
            node.item = item.id
            node.after_pid = last_pid
        out.append(node)
    item.nodes = out


# -- phase 3: numbers, references, citations ----------------------------------------------------

def _aux(rdr, files, conv, project) -> dict:
    """The labels of a fresh .aux (spec §4.6), and a problem for each one lectern numbers
    differently; {} when there is none, it is turned off, or it is older than the sources."""
    if rdr.aux == "":
        return {}
    path = rdr.root / rdr.aux if rdr.aux else rdr.main.with_suffix(".aux")
    signature = FileSet.stat(path)
    files.read[path] = signature
    if signature is None:
        return {}
    newest = max((sig[0] for p, sig in files.read.items()
                  if sig is not None and p.suffix == ".tex"), default=0)
    if signature[0] < newest:
        project.problems.append(f"{files.rel_path(path)} is older than the sources; numbers "
                                "computed by lectern; recompile to refresh")
        return {}
    labels = auxfile.load(path, files.inside,
                          lambda p: files.read.__setitem__(p, FileSet.stat(p)))
    for key, (num, src, line) in conv.labels.items():
        if num is None or key not in labels:
            continue
        computed = num.computed({}) if callable(num.computed) else num.computed
        if computed != labels[key][0]:
            conv.problem(Token(TEXT, "", src, line),
                         f"\\label{{{key}}}: lectern numbers it {computed}, the .aux says "
                         f"{labels[key][0]}")
    return labels


def _bib(rdr, files, conv, project):
    """{key: description} from the .bib files (spec §4.7), or None when there are none to
    read (then no key is checked)."""
    if rdr.bibliography is not None:
        paths = [rdr.root / name for name in rdr.bibliography]
    else:
        paths = [files.main_dir / name for name in conv.bibliography]
    if not paths:
        return None
    out, any_read = {}, False
    for path in paths:
        files.read[path] = FileSet.stat(path)
        if not files.inside(path) or not path.is_file():
            project.problems.append(f"{files.rel_path(path)}: bibliography file not found")
            continue
        any_read = True
        for key, fields in bib_mod.parse(path.read_text(encoding="utf-8",
                                                        errors="replace")).items():
            out.setdefault(key, bib_mod.describe(fields))
    return out if any_read else None


def _resolve(conv, items, aux, files, project):
    """Resolve every placeholder and build the reviewer's documents."""
    cache = {}

    def value(i):
        if i not in cache:
            cache[i] = ""                # a reference to itself resolves to nothing
            cache[i] = resolve(conv.deferred[i](aux))
        return cache[i]

    def resolve(html):
        return PLACEHOLDER.sub(lambda m: value(int(m.group(1))), html)

    for item in items:
        stub = item.mark is not None and item.mark.missing
        blocks, figures, notes = [], [], 0
        for node in item.nodes:
            if isinstance(node, Block):
                html = resolve(node.html())
                notes += html.count('<span class="tex-note">')
                blocks.append(DocBlock(
                    pid=node.pid, html=html, text=html_text(html), tag=node.tag,
                    source=_source(files, node), in_figure=node.in_figure.fid
                    if node.in_figure is not None else None))
            elif isinstance(node, Slot):
                figures.append(_figure(node, resolve, aux, conv, files))
        title = item.title
        if title is not None:
            text = plain_title(resolve(title.title))
            if title.numbered is not None:
                text = f"{title.numbered.final(aux)} {text}"
        elif item.id == "front":
            text = "Front matter"
        else:
            name = item.mark.path.stem if item.mark and item.mark.path else item.id
            text = name.replace("-", " ").replace("_", " ").title()
        if item.mark is not None and item.mark.path is not None:
            source = item.mark.path
        elif item.src is not None:
            source = files.paths[item.src]
        else:
            source = files.paths[0]
        project.entries.append(DocEntry(item.id, source, text, stub=stub, notes=notes))
        project.documents[item.id] = Document(item.id, text, source, blocks, figures,
                                              notes=notes, stub=stub)


def _source(files, node) -> dict:
    src, start = node.start
    end_src, end = node.end
    if end_src != src or end < start:
        end = start
    return {"path": files.rel(src), "line_start": start, "line_end": end}


def _figure(slot, resolve, aux, conv, files) -> Figure:
    number = None
    if slot.numbered is not None:
        number = slot.numbered.final(aux) + (" (continued)" if slot.continued else "")
    caption_html = resolve(slot.caption.html()) if slot.caption is not None else ""
    panels = [{"letter": p.letter, "raw": p.raw,
               "caption_html": resolve(p.caption_html) if p.caption_html else None}
              for p in slot.panels]
    search = [files.main_dir] + [files.main_dir / d for d in conv.graphicspath]
    return Figure(slot.fid, "", kind="figure", number=number, order=slot.order,
                  after_pid=slot.after_pid, at_start=slot.after_pid is None,
                  caption_pid=slot.caption.pid if slot.caption is not None else None,
                  caption_html=caption_html, panels=panels, search=search,
                  source=_source(files, slot))


def _format_problems(conv, files) -> list:
    out = []
    for src, line, message in conv.problems:
        where = f"{files.rel(src)}:{line}: " if src is not None else ""
        out.append(where + message)
    for kind, table in (("command \\", conv.unknown_commands), ("environment ",
                                                                conv.unknown_envs)):
        for name, (count, src, line) in sorted(table.items()):
            out.append(f"unknown {kind}{name} ({count}×, first at "
                       f"{files.rel(src)}:{line})")
    return out
```

Change `src/lectern/plugins.py`:

```diff
--- a/src/lectern/plugins.py
+++ b/src/lectern/plugins.py
@@ -69,9 +69,10 @@
     from .modules.figures.manifest import FigureManifest
     from .modules.figures.module import FiguresModule
     from .modules.reviewer.documents import MarkdownDocuments
+    from .modules.reviewer.latex.reader import LatexDocuments
     from .modules.reviewer.module import ReviewerModule
     return [CheckpointsModule, MarkdownCheckpoints, FigureManifest, FiguresModule,
-            MarkdownDocuments, ReviewerModule]
+            LatexDocuments, MarkdownDocuments, ReviewerModule]
 
 
 class Registry:
```

- [ ] **Step 8: Run the tests**

Run: `python -m pytest -q`
Expected: all pass. If a test about accents, spaces or quotes fails, check that the escapes in
`handlers.py`, `convert.py` and `lexer.py` were copied as escapes (Global Constraints).

- [ ] **Step 9: Commit**

```bash
git add src/lectern tests
git commit -m "LaTeX reader: conversion engine, handlers, items and pids, .aux numbers, citations"
```

---

### Task 5: Tables and figures

**Files:**
- Create: `src/lectern/modules/reviewer/latex/tables.py`
- Change: `src/lectern/modules/reviewer/latex/handlers.py` (imports; the figures-and-tables
  section appended), `src/lectern/modules/reviewer/figures.py` (`source_slot()`)
- Test: `tests/test_latex_tables.py`, `tests/test_latex_figures.py`

**Interfaces:**
- Consumes: the engine and handlers of Task 4; `graphics.resolve_panel` (Task 3).
- Produces:
  - `tables.parse_spec(spec) -> [Column(align, left, right)]` (`l c r`; `p{} m{} b{} X`
    left-aligned; `|` borders; `@{} !{} >{} <{}` ignored; `*{n}{…}` expanded; a letter's
    `{…}` or `[…]` options skipped), `tables.split_rows(body) -> [Row]` (rules lifted from row
    starts, a `\caption` row of a longtable kept apart), `tables.render(conv, spec, body, tok)`,
    `tables.render_inline(...)` (a tabular nested in a cell: rows joined with `<br>`),
    `tables.convert(conv, spec, body, tok, name)` (HTML, or `<pre class="tex-raw">` and a `check`
    problem on `TableError`).
  - Handlers: `figure_env` (`figure`, `figure*`, `wrapfigure`, `SCfigure`, `sidewaysfigure`),
    `subfigure_env`, `\subfloat`, `\subcaptionbox`, `\includegraphics`, `\caption` (a figure's,
    a subfigure's, a table float's, or plain text elsewhere), `\ContinuedFloat`, `table_env`
    (`table`, `table*`, `sidewaystable`) and `tabular_env` (`tabular`, `tabular*`, `tabularx`,
    `tabulary`, `longtable`, `array`).
  - Figure ids (spec §5.1): the figure-level `\label` with everything up to the first `:` dropped,
    else the first subfigure's label, else the first image's file stem; `-2`, `-3`… for repeats.
    A figure takes its number at `\caption`; `\ContinuedFloat` keeps the current one and continues
    the panel letters; a subfigure's label refers to `<figure number><letter>`, resolved after the
    figure's own caption is read.
  - `figures.source_slot(fig, roots, lookup=None) -> dict`: a manifest slot when the figures
    module knows the id; one `file` slot for a single viewable image with no letter; `placeholder`
    for no image; else `panels` (spec §5.2).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_latex_tables.py`:

```python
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
```

Create `tests/test_latex_figures.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_latex_tables.py tests/test_latex_figures.py -q`
Expected: collection errors, `ModuleNotFoundError: No module named
'lectern.modules.reviewer.latex.tables'` and `ImportError: cannot import name 'source_slot'`.

- [ ] **Step 3: Implement the tables**

Create `src/lectern/modules/reviewer/latex/tables.py`:

```python
"""tabular -> an HTML table (P4 spec §5.3). Rows end at `\\\\`, cells at `&`, both only at the
row's own group level; rules become border classes; `\\multicolumn` and `\\multirow` become
colspan and rowspan. What cannot be placed renders as its source, and `check` says where."""
from __future__ import annotations

from dataclasses import dataclass, field

from .lexer import ALIGN, BGROUP, CS, EGROUP, PAR, SPACE, TEXT, Token, detokenize
from .nodes import esc

RULES = ("hline", "toprule", "midrule", "bottomrule", "cline", "cmidrule", "hdashline",
         "specialrule", "addlinespace", "noalign", "rowcolor", "endhead", "endfirsthead",
         "endfoot", "endlastfoot", "morecmidrules", "cdashline")
ROW_ENDS = ("\\", "tabularnewline")


class TableError(Exception):
    pass


@dataclass
class Column:
    align: str = "l"
    left: bool = False
    right: bool = False


@dataclass
class Row:
    cells: list = field(default_factory=list)       # token lists
    above: set = field(default_factory=set)          # row rule classes
    cell_rules: dict = field(default_factory=dict)   # column -> rule class
    caption: list | None = None


def _group(text: str, i: int) -> int:
    """Index just past the {...} group starting at text[i] (which must be '{')."""
    depth = 0
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise TableError("unbalanced column specification")


def parse_spec(spec: str) -> list:
    cols, i, pending_left = [], 0, False
    spec = spec.replace(" ", "")
    while i < len(spec):
        c = spec[i]
        if c == "|":
            if cols:
                cols[-1].right = True
            else:
                pending_left = True
            i += 1
        elif c in "@!><":
            i = _group(spec, i + 1) if i + 1 < len(spec) and spec[i + 1] == "{" else i + 1
        elif c == "*" and i + 1 < len(spec) and spec[i + 1] == "{":
            j = _group(spec, i + 1)
            k = _group(spec, j)
            try:
                n = int(spec[i + 2:j - 1])
            except ValueError:
                raise TableError("bad *{n}{...} in the column specification") from None
            spec = spec[:i] + spec[j + 1:k - 1] * n + spec[k:]
        elif c in "pmbw" and i + 1 < len(spec) and spec[i + 1] == "{":
            cols.append(Column("l", pending_left))
            pending_left = False
            i = _group(spec, i + 1)
        elif c == "{":
            i = _group(spec, i)
        elif c.isalpha():
            align = c if c in "lcr" else "l"
            cols.append(Column(align, pending_left))
            pending_left = False
            i += 1
            if i < len(spec) and spec[i] == "{":     # S{...}, X{...} options
                i = _group(spec, i)
            elif i < len(spec) and spec[i] == "[":   # S[table-format=2.1]
                close = spec.find("]", i)
                i = len(spec) if close == -1 else close + 1
        else:
            i += 1
    return cols


def _strip(tokens) -> list:
    i, j = 0, len(tokens)
    while i < j and tokens[i].kind in (SPACE, PAR):
        i += 1
    while j > i and tokens[j - 1].kind in (SPACE, PAR):
        j -= 1
    return tokens[i:j]


def _take_group(tokens, i):
    """(group tokens, index after) for tokens[i] == BGROUP; else the single token."""
    while i < len(tokens) and tokens[i].kind == SPACE:
        i += 1
    if i >= len(tokens):
        raise TableError("an argument is missing")
    if tokens[i].kind != BGROUP:
        return [tokens[i]], i + 1
    depth, j = 0, i
    while j < len(tokens):
        if tokens[j].kind == BGROUP:
            depth += 1
        elif tokens[j].kind == EGROUP:
            depth -= 1
            if depth == 0:
                return tokens[i + 1:j], j + 1
        j += 1
    raise TableError("unbalanced braces")


def _take_optional(tokens, i, opener="[", closer="]"):
    while i < len(tokens) and tokens[i].kind == SPACE:
        i += 1
    if i < len(tokens) and tokens[i].kind == TEXT and tokens[i].value.startswith(opener):
        j = i
        while j < len(tokens):
            if tokens[j].kind == TEXT and closer in tokens[j].value:
                return tokens[i:j + 1], j + 1
            j += 1
    return None, i


def _range(text: str):
    a, _, b = text.strip().partition("-")
    try:
        lo = int(a)
        hi = int(b) if b else lo
    except ValueError:
        return None
    return lo, hi


def split_rows(body: list) -> list:
    """Rows of token lists split into cells, rules lifted out of row starts."""
    rows, row, cell = [], Row(), []
    depth, envs, i = 0, 0, 0

    def at_row_start():
        return not row.cells and not _strip(cell)

    while i < len(body):
        t = body[i]
        if t.kind == BGROUP:
            depth += 1
        elif t.kind == EGROUP:
            depth -= 1
        elif t.kind == CS and t.value == "begin":
            envs += 1
        elif t.kind == CS and t.value == "end":
            envs -= 1
        if depth == 0 and envs == 0:
            if t.kind == CS and t.value in RULES and at_row_start():
                i += 1
                name = t.value
                if name in ("cline", "cmidrule", "cdashline"):
                    _, i = _take_optional(body, i)
                    _, i = _take_optional(body, i, "(", ")")
                    group, i = _take_group(body, i)
                    span = _range(detokenize(group))
                    if span:
                        for col in range(span[0] - 1, span[1]):
                            row.cell_rules[col] = "rule-above"
                elif name in ("specialrule",):
                    for _ in range(3):
                        _, i = _take_group(body, i)
                    row.above.add("rule-above")
                elif name == "addlinespace":
                    _, i = _take_optional(body, i)
                elif name in ("noalign", "rowcolor"):
                    _, i = _take_optional(body, i)
                    _, i = _take_group(body, i)
                elif name in ("toprule", "bottomrule"):
                    _, i = _take_optional(body, i)
                    row.above.add("rule-above")
                    row.above.add("thick")
                elif name in ("hline", "midrule", "hdashline"):
                    _, i = _take_optional(body, i)
                    row.above.add("rule-above")
                continue
            if t.kind == CS and t.value == "caption" and at_row_start():
                j = i + 1
                _, j = _take_optional(body, j)
                group, j = _take_group(body, j)
                row.caption = [t, Token(BGROUP, "{", t.src, t.line), *group,
                               Token(EGROUP, "}", t.src, t.line)]
                i = j
                continue
            if t.kind == CS and t.value in ROW_ENDS:
                row.cells.append(cell)
                rows.append(row)
                row, cell = Row(), []
                i += 1
                if i < len(body) and body[i].kind == TEXT and body[i].value == "*":
                    i += 1
                _, i = _take_optional(body, i)
                continue
            if t.kind == ALIGN:
                row.cells.append(cell)
                cell = []
                i += 1
                continue
        cell.append(t)
        i += 1
    if row.cells or _strip(cell) or row.above or row.cell_rules or row.caption:
        row.cells.append(cell)
        rows.append(row)
    return rows


def _cell(conv, tokens, tok):
    """(html, colspan, rowspan, align or None) of one cell."""
    tokens = _strip(tokens)
    colspan, rowspan, align = 1, 1, None
    if tokens and tokens[0].kind == CS and tokens[0].value == "multicolumn":
        n, i = _take_group(tokens, 1)
        spec, i = _take_group(tokens, i)
        content, i = _take_group(tokens, i)
        try:
            colspan = int(detokenize(n).strip())
        except ValueError:
            raise TableError("\\multicolumn needs a number") from None
        cols = parse_spec(detokenize(spec))
        align = cols[0].align if cols else None
        tokens = _strip(content + tokens[i:])
    if tokens and tokens[0].kind == CS and tokens[0].value == "multirow":
        _, i = _take_optional(tokens, 1)
        n, i = _take_group(tokens, i)
        _, i = _take_optional(tokens, i)
        _, i = _take_group(tokens, i)
        _, i = _take_optional(tokens, i)
        content, i = _take_group(tokens, i)
        try:
            rowspan = int(detokenize(n).strip())
        except ValueError:
            raise TableError("\\multirow needs a number") from None
        tokens = _strip(content + tokens[i:])
    html = conv.render_inline(tokens, tok, kind="cell") if tokens else ""
    return html, colspan, max(rowspan, 1), align


def _empty(tokens) -> bool:
    return not _strip(tokens)


def render(conv, spec: str, body: list, tok) -> str:
    cols = parse_spec(spec)
    rows = split_rows(body)
    ncols = max(len(cols), 1)
    remaining = [0] * ncols
    out_rows, captions = [], []
    pending_above, pending_cells = set(), {}
    for row in rows:
        if row.caption is not None:
            captions.append(conv.render_inline(row.caption, tok, kind="cell"))
        content = [c for c in row.cells if not _empty(c)]
        if not content:                  # a rule-only row: it rules the next row (or the last)
            pending_above |= row.above
            pending_cells.update(row.cell_rules)
            continue
        covered = [r > 0 for r in remaining]
        cells_html, col = [], 0
        for cell in row.cells:
            if col < ncols and covered[col]:   # under a \multirow: must be empty, dropped
                if not _empty(cell):
                    raise TableError("a \\multirow covers a cell that is not empty")
                col += 1
                continue
            if col >= ncols:
                if _empty(cell):
                    continue
                raise TableError(f"a row has more cells than the {ncols} columns")
            html, colspan, rowspan, align = _cell(conv, cell, tok)
            column = cols[col] if col < len(cols) else Column()
            last = cols[min(col + colspan - 1, len(cols) - 1)] if cols else Column()
            classes = [f"al-{align or column.align}"]
            if column.left:
                classes.append("bl")
            if last.right:
                classes.append("br")
            if (pending_cells.get(col) or row.cell_rules.get(col)):
                classes.append("rule-above")
            attrs = f' class="{" ".join(classes)}"'
            if colspan > 1:
                attrs += f' colspan="{colspan}"'
            if rowspan > 1:
                attrs += f' rowspan="{rowspan}"'
                for k in range(col, min(col + colspan, ncols)):
                    remaining[k] = max(remaining[k], rowspan)
            cells_html.append(f"<td{attrs}>{html}</td>")
            col += colspan
        remaining = [max(r - 1, 0) for r in remaining]
        out_rows.append((sorted(pending_above | row.above), "".join(cells_html)))
        pending_above, pending_cells = set(), {}
    if pending_above and out_rows:       # rules after the last row
        out_rows[-1][0].extend(sorted("rule-below" if c == "rule-above" else c
                                      for c in pending_above))
    rows_html = "".join((f'<tr class="{" ".join(cls)}">' if cls else "<tr>") + cells + "</tr>"
                        for cls, cells in out_rows)
    table = '<table class="tex-tabular"><tbody>' + rows_html + "</tbody></table>"
    caption_html = "".join(f'<p class="caption">{c}</p>' for c in captions)
    return caption_html + table


def render_inline(conv, body: list, tok) -> str:
    """A tabular nested in a cell: its rows joined with line breaks."""
    lines = []
    for row in split_rows(body):
        cells = [conv.render_inline(_strip(c), tok, kind="cell") for c in row.cells
                 if not _empty(c)]
        if cells:
            lines.append(" ".join(cells))
    return "<br>".join(lines)


def convert(conv, spec: str, body: list, tok, name: str) -> str:
    try:
        if conv.sink.container and conv.sink.kind == "cell":
            return render_inline(conv, body, tok)
        return render(conv, spec, body, tok)
    except TableError as exc:
        conv.problem(tok, f"\\begin{{{name}}}: {exc}; shown as source")
        source = ("\\begin{" + name + "}{" + spec + "}" + detokenize(body) +
                  "\\end{" + name + "}")
        return '<pre class="tex-raw">' + esc(source) + "</pre>"
```

- [ ] **Step 4: Add the figure and table handlers**

Change `src/lectern/modules/reviewer/latex/handlers.py` (the imports, then a section appended at
the end of the file):

```diff
--- a/src/lectern/modules/reviewer/latex/handlers.py
+++ b/src/lectern/modules/reviewer/latex/handlers.py
@@ -5,13 +5,16 @@
 from __future__ import annotations
 
 import unicodedata
+from pathlib import Path
 
 from . import mathenv
-from .convert import COUNTER_OF_LEVEL, LEVELS, ContainerSink, EnvEntry, FigCtx
+from . import tables
+from .convert import (COUNTER_OF_LEVEL, LEVELS, ContainerSink, EnvEntry, FigCtx, NullSink,
+                      SubGroup, TableCtx)
 from .lexer import BGROUP, CS, EGROUP, PARAM, RAWARG, TEXT, Token, detokenize
 from .macros import EnvMacro, Macro, substitute
-from .nodes import (NAMED_COLOURS, Block, Heading, ItemEnd, ItemMark, Numbered, esc,
-                    safe_href)
+from .nodes import (NAMED_COLOURS, Block, Heading, ItemEnd, ItemMark, Numbered, Panel, Slot,
+                    esc, label_slug, letters, safe_href, slug)
 from .sources import resolve_input
 
 
@@ -706,3 +709,259 @@
     "small": transparent_env(), "footnotesize": transparent_env(),
     "appendices": appendices_env, "thebibliography": ignored_env,
 }
+
+
+# -- figures and tables (spec §5) ---------------------------------------------------------------
+
+def figure_env(conv, tok, name):
+    if name == "wrapfigure":
+        conv.consume("[]{}[]{}")
+    elif name == "SCfigure":
+        conv.consume("[][]")
+    else:
+        conv.read_optional()
+    body = conv.collect_env(name, tok)
+    if conv.preamble:
+        return
+    end_tok = conv.last or tok
+    conv.sink.par()
+    slot = Slot((tok.src, tok.line), (end_tok.src, end_tok.line))
+    _run_figure(conv, slot, body, tok)
+
+
+def _run_figure(conv, slot, body, tok):
+    conv.floats.append(FigCtx(slot))
+    sink = NullSink(conv, "figure", tok)
+    conv.push_sink(sink)
+    try:
+        conv.run_tokens(body)
+    finally:
+        conv.pop_sink()
+        conv.floats.pop()
+    if sink.content:
+        conv.problem(tok, "text inside a figure environment is not shown")
+    _finish_slot(conv, slot)
+
+
+def _finish_slot(conv, slot):
+    conv.last_subcount = slot.subcount
+    base = None
+    for key in slot.labels:
+        base = label_slug(key)
+        break
+    if base is None:
+        for panel in slot.panels:
+            if panel.label:
+                base = label_slug(panel.label)
+                break
+    if base is None:
+        for panel in slot.panels:
+            if panel.raw:
+                base = slug(Path(panel.raw.replace("\\", "/")).stem)
+                break
+    base = base or "figure"
+    fid, n = base, 1
+    while fid in conv.fids:
+        n += 1
+        fid = f"{base}-{n}"
+    conv.fids.add(fid)
+    slot.fid = fid
+    slot.order = len(conv.slots)
+    conv.slots.append(slot)
+    if conv.sink is conv.top:
+        conv.top.par()
+        conv.top.nodes.append(slot)
+        if slot.caption is not None:
+            conv.top.nodes.append(slot.caption)
+    else:
+        conv.pending_slots.append(slot)
+
+
+def _fig_ctx(conv):
+    return conv.floats[-1] if conv.floats and isinstance(conv.floats[-1], FigCtx) else None
+
+
+def includegraphics(conv, tok):
+    conv.read_star()
+    conv.read_optional()
+    conv.read_optional()
+    raw = conv.read_text_arg().replace("{", "").replace("}", "").strip()
+    ctx = _fig_ctx(conv)
+    if conv.preamble:
+        return
+    if ctx is None:                      # outside a figure: a slot of its own, no caption
+        conv.sink.par()
+        slot = Slot((tok.src, tok.line), (tok.src, tok.line), [Panel(raw)])
+        _finish_slot(conv, slot)
+        return
+    panel = Panel(raw)
+    ctx.slot.panels.append(panel)
+    if ctx.groups:
+        group = ctx.groups[-1]
+        if not group.panels and group.letter is not None:
+            panel.letter, panel.caption_html = group.letter, group.caption_html
+        group.panels.append(panel)
+
+
+def caption(conv, tok):
+    conv.read_optional()
+    arg = conv.read_arg()
+    if conv.preamble:
+        return
+    ctx = conv.floats[-1] if conv.floats else None
+    if isinstance(ctx, FigCtx):
+        if ctx.groups:                   # a subfigure's caption
+            _subcaption(conv, ctx, arg, tok)
+            return
+        slot = ctx.slot
+        if slot.continued:
+            num = Numbered("figure", conv.number_of("figure"), node=slot)
+            conv.label_target = num
+        else:
+            num = conv.refstep("figure", slot)
+        slot.numbered = num
+        caption_block = Block("span", "", (tok.src, tok.line), (tok.src, tok.line),
+                              ' class="caption-text"', in_figure=slot)
+        caption_block.inner = conv.render_inline(arg, tok, caption_block)
+        end_tok = conv.last or tok
+        caption_block.end = (end_tok.src, end_tok.line)
+        slot.caption = caption_block
+        conv.label_target = num
+        return
+    if isinstance(ctx, TableCtx):
+        num = conv.refstep("table", ctx.node)
+        body = conv.render_inline(arg, tok, ctx.node)
+        conv.label_target = num
+        conv.inline('<p class="caption"><b>Table ' + conv.number_placeholder(num) + "</b> "
+                    + body + "</p>", tok)
+        return
+    conv.inline(conv.render_inline(arg, tok), tok)
+
+
+def _subcaption(conv, ctx, arg, tok):
+    """A subfigure's caption: the next letter, shown on the subfigure's first image. A label
+    after it names "<figure number><letter>", known once the figure's own caption is read."""
+    slot = ctx.slot
+    group = ctx.groups[-1]
+    slot.subcount += 1
+    group.letter = letters(slot.subcount).lower()
+    group.caption_html = conv.render_inline(arg, tok)
+    if group.panels:
+        group.panels[0].letter = group.letter
+        group.panels[0].caption_html = group.caption_html
+    letter_ = group.letter
+    conv.label_target = Numbered(
+        "subfigure", lambda aux, slot=slot, letter_=letter_:
+        (slot.numbered.final(aux) if slot.numbered else "") + letter_, node=slot)
+
+
+def _close_group(ctx):
+    """End a subfigure; one that held no image but has a caption still shows as a panel."""
+    group = ctx.groups.pop()
+    if not group.panels and group.letter is not None:
+        ctx.slot.panels.append(Panel(None, group.letter, group.caption_html))
+
+
+def continued_float(conv, tok):
+    ctx = _fig_ctx(conv)
+    if ctx is not None:
+        ctx.slot.continued = True
+        ctx.slot.subcount = conv.last_subcount
+
+
+def subfigure_env(conv, tok, name):
+    ctx = _fig_ctx(conv)
+    conv.read_optional()
+    conv.read_optional()
+    conv.read_arg()
+    if ctx is None:
+        transparent_env()(conv, tok, name)
+        return
+    ctx.groups.append(SubGroup())
+
+    def finish(end_tok, ctx=ctx):
+        _close_group(ctx)
+    conv.env_stack.append(EnvEntry(name, finish, tok))
+
+
+def subfloat(conv, tok):
+    first = conv.read_optional()
+    second = conv.read_optional()
+    body = conv.read_arg()
+    cap = second if second is not None else first
+    ctx = _fig_ctx(conv)
+    if ctx is None:
+        conv.with_frame(body)
+        return
+    ctx.groups.append(SubGroup())
+    if cap is not None:
+        _subcaption(conv, ctx, cap, tok)
+    conv.run_tokens(body)
+    _close_group(ctx)
+
+
+def subcaptionbox(conv, tok):
+    conv.read_optional()
+    cap = conv.read_arg()
+    conv.read_optional()
+    conv.read_optional()
+    body = conv.read_arg()
+    ctx = _fig_ctx(conv)
+    if ctx is None:
+        conv.with_frame(body)
+        return
+    ctx.groups.append(SubGroup())
+    _subcaption(conv, ctx, cap, tok)
+    conv.run_tokens(body)
+    _close_group(ctx)
+
+
+def table_env(conv, tok, name):
+    conv.read_optional()
+    body = conv.collect_env(name, tok)
+    if conv.preamble:
+        return
+    end_tok = conv.last or tok
+    conv.sink.par()
+    node = Block("div", "", (tok.src, tok.line), (end_tok.src, end_tok.line),
+                 ' class="tex-table"')
+    sink = ContainerSink(conv, "table", tok, node)
+    conv.floats.append(TableCtx(node))
+    conv.push_sink(sink)
+    try:
+        conv.run_tokens(body)
+    finally:
+        conv.pop_sink()
+        conv.floats.pop()
+    node.inner = sink.html()
+    conv.add_block(node)
+
+
+def tabular_env(conv, tok, name):
+    if name in ("tabular*", "tabularx", "tabulary"):
+        conv.read_arg()
+    conv.read_optional()
+    spec = conv.read_arg()
+    body = conv.collect_env(name, tok)
+    if conv.preamble:
+        return
+    html = tables.convert(conv, conv.text_of(spec), body, tok, name)
+    if conv.sink is conv.top:
+        end_tok = conv.last or tok
+        conv.add_block(Block("div", html, (tok.src, tok.line), (end_tok.src, end_tok.line),
+                             ' class="tex-table"'))
+    else:
+        conv.inline(html, tok)
+
+
+COMMANDS.update({
+    "includegraphics": includegraphics, "caption": caption, "ContinuedFloat": continued_float,
+    "subfloat": subfloat, "subcaptionbox": subcaptionbox,
+})
+ENVIRONMENTS.update({
+    "figure": figure_env, "figure*": figure_env, "wrapfigure": figure_env,
+    "SCfigure": figure_env, "sidewaysfigure": figure_env, "subfigure": subfigure_env,
+    "table": table_env, "table*": table_env, "sidewaystable": table_env,
+    "tabular": tabular_env, "tabular*": tabular_env, "tabularx": tabular_env,
+    "tabulary": tabular_env, "longtable": tabular_env, "array": tabular_env,
+})
```

- [ ] **Step 5: Add `source_slot`**

Change `src/lectern/modules/reviewer/figures.py`:

```diff
--- a/src/lectern/modules/reviewer/figures.py
+++ b/src/lectern/modules/reviewer/figures.py
@@ -233,3 +233,34 @@
     else:
         out["kind"] = "table" if fig.kind == "table" else "placeholder"
     return out
+
+
+def source_slot(fig: Figure, roots, lookup=None) -> dict:
+    """A figure the reader placed and numbered itself (LaTeX, P4 spec §5.2): a manifest slot when
+    the figures module knows its id, one `file` when it is a single viewable image, else
+    `panels` (several images, or any that cannot be shown)."""
+    from .latex.graphics import resolve_panel
+    out = {
+        "fid": fig.fid, "number": fig.number, "order": fig.order,
+        "caption_html": fig.caption_html or "", "caption_pid": fig.caption_pid,
+        "parsed": True, "after_pid": fig.after_pid, "at_start": fig.at_start,
+        "kind_of": "figure", "source": fig.source,
+    }
+    if lookup is not None:
+        found = lookup(fig.fid)
+        if found is not None:
+            out.update(kind="manifest", address=f"figures/{fig.fid}", figure=found)
+            return out
+    panels = []
+    for p in fig.panels or []:
+        resolved = resolve_panel(p["raw"], fig.search, roots)
+        panels.append({"letter": p["letter"], "src": resolved["src"], "name": resolved["name"],
+                       "wanted": p["raw"] or "", "caption_html": p["caption_html"],
+                       "error": resolved["error"], "href": resolved["href"]})
+    if not panels:
+        out.update(kind="placeholder", wanted="no \\includegraphics in this figure")
+    elif len(panels) == 1 and panels[0]["src"] and not panels[0]["letter"]:
+        out.update(kind="file", src=panels[0]["src"], wanted=panels[0]["wanted"])
+    else:
+        out.update(kind="panels", panels=panels)
+    return out
```

- [ ] **Step 6: Run the tests**

Run: `python -m pytest -q`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add src/lectern tests
git commit -m "LaTeX tables and figures: HTML tables, subfigure panels, continued floats, slots"
```

---

### Task 6: The reviewer module, thread sources and the LaTeX example project

**Files:**
- Change: `src/lectern/modules/reviewer/module.py`, `src/lectern/modules/figures/module.py`,
  `src/lectern/threads/service.py`, `src/lectern/cli.py` (the `threads` text output only),
  `tests/conftest.py`, `tests/test_figures_module.py`
- Create: the example project `tests/fixtures/example-latex-project/` (below)
- Test: `tests/test_latex_example.py`

**Interfaces:**
- Consumes: Tasks 4–5; `threads.anchors.resolve`.
- Produces:
  - Reviewer item JSON: blocks carry `source` and `in_figure` when the reader sets them; slots of
    reader-placed figures come from `source_slot()`; `stub` is true for a reader stub; item
    summaries carry a `{kind: "notes", count}` badge.
  - `ReviewerModule.figure_uses()` entries: `{address, title, number, order, strict}` (markdown
    `**Figure <id>**`: strict; captioned LaTeX figures: not strict).
  - `ReviewerModule.source_location(item_id, anchor) -> {path, line_start, line_end} | None`
    (spec §6; markdown: the file with null lines; a stub: its file with null lines).
  - `ReviewerModule.check()` adds the figure problems of spec §17.2.
  - `FiguresModule`: placed figures ordered by (document, `order`); "cites Figure X, which the
    manifest lacks" for strict uses only.
  - Thread JSON gains `source` (null where the module has no `source_location`); `lectern threads`
    prints `    at <path>[:<start>[-<end>]]` under each thread with a source.
  - Fixture `example_latex_project` (a copy per test).

- [ ] **Step 1: Create the example project**

`tests/fixtures/example-latex-project/` is the markdown example's lake-ice study written as a
report-class LaTeX project. Copy its images and its meta plugin from the markdown example:

```bash
E=tests/fixtures/example-project; L=tests/fixtures/example-latex-project
mkdir -p $L/figures/maps $L/figures/current $L/figures/sweep $L/figures/reference $L/.lectern/plugins
cp $E/figures/maps/sites.png $L/figures/maps/
cp $E/figures/current/onset-map.png $E/figures/current/onset-map.svg $L/figures/current/
cp $E/figures/sweep/a-cover.png $E/figures/sweep/b-cover.png $L/figures/sweep/
cp $E/figures/reference/onset-map-2019.png $E/figures/reference/trend-2019.png \
   $E/figures/reference/cover-2019.png $L/figures/reference/
cp $E/.lectern/plugins/status.py $L/.lectern/plugins/
```

Create `tests/fixtures/example-latex-project/figures/reference/cover-2019.pdf` (a placeholder: the
PNG beside it is what the browser is shown):

```
%PDF-1.4
% placeholder: the PNG beside it is what the browser shows
%%EOF
```

Create `tests/fixtures/example-latex-project/lectern.toml`:

```toml
[project]
title = "Lake ice onset study (LaTeX)"
plugins = ".lectern/plugins"

[people.AB]
name = "A. Researcher"
role = "reviewer"

[people.AI]
name = "Assistant"
role = "agent"

[roots]
project = "."
figures = "figures"

[modules.reviewer]
enabled = true
reader = "latex-documents"
main = "main.tex"
split = "file"
notes = ["todo", "textcolor:red"]

[modules.reviewer.meta]
reader = "status-table"
source = "status.md"

[modules.figures]
enabled = true
manifest = "figures/manifest.md"
scan = ["figures:"]
```

Create `tests/fixtures/example-latex-project/main.tex`:

```latex
% The example project in LaTeX: invented content, invented people (see AGENTS.md).
\documentclass[11pt]{report}
\usepackage{amsmath}
\usepackage{graphicx}
\usepackage{subcaption}
\usepackage{booktabs}
\usepackage{multirow}
\usepackage{xcolor}
\usepackage{todonotes}
\usepackage{natbib}
\usepackage{hyperref}
\input{macros}
\graphicspath{{figures/}}

\title{Lake ice onset study}
\author{A. Researcher}

\begin{document}
\maketitle

\include{chapters/intro}
\include{chapters/method}
\include{chapters/results}
\include{chapters/discussion}

\appendix
\include{chapters/appendix}

\bibliographystyle{plainnat}
\bibliography{refs}
\end{document}
```

Create `tests/fixtures/example-latex-project/macros.tex`:

```latex
% Project macros: a text macro, a math macro with an argument, an operator, a path.
\newcommand{\lakes}{six lakes}
\newcommand{\score}[1]{s_{\mathrm{#1}}}
\DeclareMathOperator{\onset}{onset}
\newcommand{\figdir}{figures}
```

Create `tests/fixtures/example-latex-project/chapters/intro.tex`:

```latex
\chapter{Introduction}
\label{ch:intro}

Lake ice forms each autumn on the \lakes{} of the study region, and the date on which a lake
first freezes over is a simple, long-recorded measure of the season. This study records that
date with fixed cameras rather than with observers on the shore.

Earlier records relied on a single observer at each lake \citep{shore_1990}, and the dates they
report are hard to compare across lakes because each observer used a slightly different rule
\citep{shore_1990,survey_2004}. We fix one rule for every lake (Section~\ref{sec:onset-rule}).

Observers also differ in how they treat a lake that freezes, opens again, and freezes a
second time. Some records give the first date, some the last, and a few give both without
saying which is which.

A camera does not tire, does not travel, and records the same view every hour of the season.
It cannot, however, see through fog or snow on the lens, and the method has to say what happens
on those days.

The cameras were installed over two seasons. Station details are in
Appendix~\ref{app:stations}, and the main results are in Chapter~\ref{ch:results}.\footnote{A
first look at the data was shown at a regional meeting.}

\section{Scope}
\label{sec:scope}

This chapter sets out what the study covers and what it leaves to other work. The choices were
made before the first season of photographs was read, and they are not revisited later.

The study covers the period from the first of October to the end of January in each season.
Lakes that freeze after January are rare in the region and are left out of the main analysis.

We report onset dates only; the date of break-up in spring is outside the scope of this work.
\todo{Say why break-up is excluded.}

\begin{itemize}
  \item six lakes, each with one camera;
  \item hourly photographs, classified once a day;
  \item an onset rule fixed before the data were read.
\end{itemize}
```

Create `tests/fixtures/example-latex-project/chapters/method.tex`:

```latex
\chapter{Method}
\label{ch:method}

Each station is a weatherproof camera on a short mast, aimed across the lake so that the far
shore sits near the top of the frame. The layout of the stations is shown in
Figure~\ref{fig:camera-map}.

\begin{figure}[htbp]
  \centering
  \includegraphics[width=0.8\linewidth]{maps/sites}
  \caption{Map of the camera sites, with the reference lake marked at $x_0$.}
  \label{fig:camera-map}
\end{figure}

Photographs are taken on the hour from the first of October to the end of January. A
classifier labels every image as open water, partial ice, full ice, or unusable; unusable
images are those with fog, snow on the lens, or darkness.

\section{The ice score}
\label{sec:score}

The score for each image is the fraction of the visible surface that the classifier marks as
ice:
\begin{equation}
  \score{ice} = \frac{A_{\mathrm{ice}}}{A_{\mathrm{visible}}},
  \label{eq:score}
\end{equation}
and an image counts as full ice when \eqref{eq:score} exceeds 0.9. The classes and their score
ranges are listed in Table~\ref{tab:classes}.

\input{chapters/method-table}

The two thresholds were chosen before looking at the onset dates. Moving either threshold by a
small amount shifts individual onset dates by at most one day, which is below the resolution we
claim.

\section{The onset rule}
\label{sec:onset-rule}

The onset date is the first day on which every usable image is labelled full ice, provided the
same holds for the following two days:
\begin{align}
  d_{\onset} &= \min\{d : f(d) = f(d+1) = f(d+2) = 1\} \label{eq:onset} \\
  f(d) &= \prod_{i \in d} [\score{i} > 0.9] \nonumber
\end{align}
A single day of full ice followed by open water is recorded as a short freeze, not as onset.
\textcolor{red}{Check the two-day rule against the 2019 report.}

Two stations lost power for part of one winter. For those gaps we report no onset date at all
rather than filling them from nearby lakes, because nearby lakes can freeze on quite different
days.
```

Create `tests/fixtures/example-latex-project/chapters/method-table.tex`:

```latex
\begin{table}[htbp]
  \centering
  \caption{Image classes and their score ranges.}
  \label{tab:classes}
  \begin{tabular}{lcc}
    \toprule
    Class & \multicolumn{2}{c}{Score range} \\
    \cmidrule(lr){2-3}
          & from & to \\
    \midrule
    open water & 0 & 0.1 \\
    \multirow{2}{*}{ice} & 0.1 & 0.9 \\
          & 0.9 & 1 \\
    \bottomrule
  \end{tabular}
\end{table}
```

Create `tests/fixtures/example-latex-project/chapters/results.tex`:

```latex
\chapter{Results}
\label{ch:results}

Onset dates for every lake and season are mapped in Figure~\ref{fig:onset-map}. The earliest
onset in the record falls in the third week of November and the latest in the second week of
January.

\begin{figure}[htbp]
  \centering
  \includegraphics{current/onset-map}
  \caption{Onset date by lake, 2025 season.}
  \label{fig:onset-map}
\end{figure}

The ice cover against the score threshold is shown for two candidate thresholds in
Figure~\ref{fig:cover}, with the higher one in Figure~\ref{fig:cover-b}.

\begin{figure}[htbp]
  \centering
  \begin{subfigure}{0.48\linewidth}
    \includegraphics[width=\linewidth]{sweep/a-cover.png}
    \caption{Threshold 0.8.}
    \label{fig:cover-a}
  \end{subfigure}
  \hfill
  \begin{subfigure}{0.48\linewidth}
    \includegraphics[width=\linewidth]{sweep/b-cover.png}
    \caption{Threshold 0.9.}
    \label{fig:cover-b}
  \end{subfigure}
  \caption{Ice cover against the score threshold.}
  \label{fig:cover}
\end{figure}

\begin{figure}[htbp]\ContinuedFloat
  \centering
  \begin{subfigure}{0.48\linewidth}
    \includegraphics[width=\linewidth]{\figdir/reference/cover-2019.pdf}
    \caption{Threshold of the 2019 report.}
  \end{subfigure}
  \caption{The same, with the threshold of the 2019 report.}
  \label{fig:cover-compare}
\end{figure}

The trend in onset date over the whole record has not been plotted yet; it waits for the 2025
season to close.

\begin{figure}[htbp]
  \centering
  \includegraphics{current/melt-trend}
  \caption{Onset trend, 1990--2025.}
  \label{fig:melt-trend}
\end{figure}

Across all lakes, onset came later in the second half of the record than in the first. The
difference is larger on the shallow lakes than on the deep ones, which is the pattern a warming
autumn would produce.

The two lakes nearest the coast show the smallest change, and their onset dates also vary the
least from one season to the next.
```

Create `tests/fixtures/example-latex-project/chapters/appendix.tex`:

```latex
\chapter{Station details}
\label{app:stations}

Each station was visited twice a season. The visits are listed below.

\begin{description}
  \item[Autumn visit] cleaning the lens and checking the mast;
  \item[Winter visit] replacing the battery.
\end{description}

The station code is printed on the mast, for example \verb|ST-04|, and the configuration file
of that station reads:
\begin{verbatim}
station = ST-04
interval = 60
\end{verbatim}

Readings were cross-checked against \citet[p.~12]{survey_2004} and against a source missing
from the bibliography \citep{missing_key}. The cross-check uses the score of \autoref{sec:score};
see also Section~\ref{sec:nowhere}.

\begin{note}
The 2023 season was shortened by a power failure.
\end{note}

\SI{12}{\volt} batteries were used throughout.

\begin{tabular}{ll}
  mast & 2 m \\
  lens & wide & heated \\
\end{tabular}
```

Create `tests/fixtures/example-latex-project/refs.bib`:

```bibtex
@string{jls = "Journal of Lake Studies"}

@book{shore_1990,
  author    = {Shore, Ada and Banks, Bo},
  title     = {Lake Ice Records of the Northern Shore},
  year      = {1990},
  publisher = {Lakeside Press}
}

@article{survey_2004,
  author  = {Survey, Cara and Field, Dan and Moss, Eli},
  title   = {A Regional Survey of {Lake} Freeze Dates},
  journal = jls,
  year    = 2004
}
```

Create `tests/fixtures/example-latex-project/status.md`:

```markdown
# Status

| id | title | status | touched | owner |
|----|-------|--------|---------|-------|
| intro | Introduction | review | 2026-09-28 | AI |
| method | Method | drafting | 2026-10-01 | AI |
| results | Results | drafting | 2026-10-02 | AI, with the station notes from AB; loop in the other reviewers before this chapter is called final |
| discussion | Discussion | planned | — | AI |
| appendix | Station details | review | 2026-09-30 | AB |
```

Create `tests/fixtures/example-latex-project/figures/manifest.md`:

```markdown
# Figure manifest

One entry per figure; a LaTeX figure is this entry when its `\label{fig:<id>}` names the id.

## Results

### onset-map: Onset date by lake
- **Status:** final
- **Key:** yes
- **Reference:** `figures:reference/onset-map-2019.png` (2019 report, Fig. 3)
- **Final:** `figures:current/onset-map.png`
- **Made by:** `scripts/map.py --season 2025`

### melt-trend: Onset trend, 1990–2025
- **Status:** to-make
- **Reference:** `figures:reference/trend-2019.png`
- **To make:** needs the 2025 season; `scripts/trend.py`

## Not placed yet

### archive-photo: Archive photo of the north shore
- **Status:** to-make
- **To make:** scan the print from the archive
```

Create `tests/fixtures/example-latex-project/reviews/reviewer/method.md`:

```markdown
# Threads for reviewer/method

## ¶2 · "weatherproof camera on a short mast"
<!-- anchor: {"pid": "method-p1", "quote": "weatherproof camera on a short mast", "prefix": "Each station is a ", "suffix": ", aimed across the lake so that "} -->

**AB:** How high is the mast? The height matters for the field of view.
```

`chapters/discussion.tex` is deliberately absent (a stub item), and the example gets seven things
wrong on purpose (the `check` test below lists them).

Change `tests/conftest.py`:

```diff
--- a/tests/conftest.py
+++ b/tests/conftest.py
@@ -84,3 +84,10 @@
     dest = tmp_path / "example-project"
     shutil.copytree(FIXTURES / "example-project", dest)
     return dest
+
+
+@pytest.fixture
+def example_latex_project(tmp_path) -> Path:
+    dest = tmp_path / "example-latex-project"
+    shutil.copytree(FIXTURES / "example-latex-project", dest)
+    return dest
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_latex_example.py`:

```python
"""The LaTeX example project end to end: the reviewer module, threads, check, the guide, and the
browser-facing guarantees (block text the browser agrees with, math KaTeX renders)."""
import html
import re

from jsharness import run_node
from lectern.check import check_project
from lectern.cli import main
from lectern.context import load_context
from lectern.modules.reviewer.documents import html_text

MATH = re.compile(r'<span class="math" data-display="([01])">(.*?)</span>', re.DOTALL)


def test_items_badges_and_stubs(example_latex_project):
    items = load_context(example_latex_project).module("reviewer").items()
    assert [(s["id"], s["stub"]) for s in items] == [
        ("intro", False), ("method", False), ("results", False), ("discussion", True),
        ("appendix", False)]
    assert items[0]["badges"] == [{"kind": "notes", "count": 1}]
    assert items[1]["badges"] == [{"kind": "open-threads", "count": 1},
                                  {"kind": "notes", "count": 1}]


def test_blocks_carry_their_source_and_captions_their_figure(example_latex_project):
    item = load_context(example_latex_project).module("reviewer").item("method")
    first, caption = item["blocks"][:2]
    assert first["source"] == {"path": "chapters/method.tex", "line_start": 4, "line_end": 6}
    assert caption["in_figure"] == "camera-map" and caption["tag"] == "span"
    table = next(b for b in item["blocks"] if b["html"].startswith('<div class="tex-table"'))
    assert table["source"] == {"path": "chapters/method-table.tex", "line_start": 1,
                               "line_end": 16}
    (fig,) = item["figures"]
    assert (fig["kind"], fig["number"], fig["after_pid"], fig["src"]) == (
        "file", "2.1", "method-p1", "/files/project/figures/maps/sites.png")


def test_results_slots(example_latex_project):
    item = load_context(example_latex_project).module("reviewer").item("results")
    kinds = [(f["fid"], f["kind"], f["number"]) for f in item["figures"]]
    assert kinds == [("onset-map", "manifest", "3.1"), ("cover", "panels", "3.2"),
                     ("cover-compare", "panels", "3.2 (continued)"),
                     ("melt-trend", "manifest", "3.3")]
    cover, compare = item["figures"][1:3]
    assert [(p["letter"], p["src"]) for p in cover["panels"]] == [
        ("a", "/files/project/figures/sweep/a-cover.png"),
        ("b", "/files/project/figures/sweep/b-cover.png")]
    # The PDF has a PNG beside it: the browser is shown the PNG.
    assert compare["panels"][0]["src"] == "/files/project/figures/reference/cover-2019.png"
    assert item["figures"][0]["figure"]["status"] == "final"
    assert item["figures"][0]["open_threads"] == 0


def test_check_lists_what_the_example_gets_wrong_on_purpose(example_latex_project):
    assert check_project(load_context(example_latex_project)) == [
        "modules.reviewer: main.tex:24: \\include{chapters/discussion}: chapters/discussion.tex "
        "not found",
        "modules.reviewer: chapters/appendix.tex:28: \\begin{tabular}: a row has more cells "
        "than the 2 columns; shown as source",
        "modules.reviewer: chapters/appendix.tex:19: cite key 'missing_key' is in no .bib file",
        "modules.reviewer: chapters/appendix.tex:20: \\ref{sec:nowhere}: unresolved",
        "modules.reviewer: unknown command \\SI (1×, first at chapters/appendix.tex:26)",
        "modules.reviewer: unknown environment note (1×, first at chapters/appendix.tex:22)",
        "modules.reviewer: chapters/results.tex:48: figure melt-trend: missing: "
        "current/melt-trend",
    ]


def _all_blocks(ctx):
    module = ctx.module("reviewer")
    return [b for item_id in module.item_ids() for b in module.item(item_id)["blocks"]]


def test_block_text_is_what_the_browser_reads(example_latex_project):
    for block in _all_blocks(load_context(example_latex_project)):
        assert block["text"] == html_text(block["html"])
        assert "aria-hidden" not in block["html"] and "katex-mathml" not in block["html"]


KATEX_DRIVER = r"""
import fs from "fs";
import { createRequire } from "module";
const katex = createRequire(import.meta.url)("./katex.cjs");
const formulas = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const failed = [];
for (const [display, src] of formulas) {
  try { katex.renderToString(src, { displayMode: display, throwOnError: true, output: "html" }); }
  catch (e) { failed.push([src, String(e.message).slice(0, 120)]); }
}
console.log(JSON.stringify(failed));
"""


def _formulas(html_text_):
    return [(m.group(1) == "1", html.unescape(m.group(2))) for m in MATH.finditer(html_text_)]


def test_katex_renders_every_formula_of_the_example(example_latex_project, tmp_path):
    ctx = load_context(example_latex_project)
    formulas = [f for b in _all_blocks(ctx) for f in _formulas(b["html"])]
    assert len(formulas) == 3
    assert run_node(tmp_path, KATEX_DRIVER, formulas) == []


def test_katex_renders_every_rewritten_environment(tmp_path):
    from latexkit import blocks, reader
    body = "\n".join(f"\\begin{{{env}}}{src}\\end{{{env}}}" for env, src in (
        ("equation", "a=b\\label{e1}"), ("equation", "\\begin{split}a&=b\\\\c&=d\\end{split}"),
        ("align", "a&=b\\\\c&=d\\nonumber"), ("align*", "a&=b"), ("flalign", "a&=b"),
        ("gather", "a\\\\b"), ("alignat", "{2}a&=b&c&=d"), ("multline", "a\\\\b"),
        ("eqnarray", "a&=&b\\\\c&<&d"), ("displaymath", "x"), ("align", "x&=1\\tag{A}")))
    body += "\n\\[ y^2 \\] $$ z $$ $30\\textdegree$"
    rdr = reader(tmp_path / "project", body)
    formulas = [f for b in blocks(rdr) for f in _formulas(b.html)]
    assert len(formulas) == 14
    assert run_node(tmp_path / "node", KATEX_DRIVER, formulas) == []


def test_threads_carry_their_source(example_latex_project, capsys):
    ctx = load_context(example_latex_project)
    (thread,) = ctx.threads.list_threads(targets=["reviewer/method"])["threads"]
    assert thread["source"] == {"path": "chapters/method.tex", "line_start": 4, "line_end": 6}
    assert main(["--root", str(example_latex_project), "threads",
                 "--target", "reviewer/method"]) == 0
    assert "    at chapters/method.tex:4-6\n" in capsys.readouterr().out


def test_source_location_for_every_kind_of_anchor(example_latex_project):
    module = load_context(example_latex_project).module("reviewer")
    caption = {"path": "chapters/method.tex", "line_start": 11, "line_end": 11}
    assert module.source_location("method", {"pid": "method-p2", "quote": ""}) == caption
    moved = {"pid": "method-p9", "quote": "Map of the camera sites", "prefix": "",
             "suffix": ""}
    assert module.source_location("method", moved) == caption
    orphan = {"pid": "method-p2", "quote": "no such words", "prefix": "", "suffix": ""}
    assert module.source_location("method", orphan) == caption
    assert module.source_location("method", None) == {"path": "chapters/method.tex",
                                                      "line_start": 4, "line_end": 51}
    # A stub item has no lines, but its file says where it should be written.
    assert module.source_location("discussion", None) == {
        "path": "chapters/discussion.tex", "line_start": None, "line_end": None}


def test_markdown_items_give_their_file_only(example_project):
    module = load_context(example_project).module("reviewer")
    assert module.source_location("02", {"pid": "02-p1", "quote": ""}) == {
        "path": "docs/02-methods.md", "line_start": None, "line_end": None}


def test_figures_module_order_and_no_strict_misses(example_latex_project):
    ctx = load_context(example_latex_project)
    figures = ctx.module("figures")
    assert [s["id"] for s in figures.items()] == ["onset-map", "melt-trend", "archive-photo"]
    assert figures.item("onset-map")["used_in"] == [
        {"address": "reviewer/results", "title": "results Results", "number": "3.1",
         "order": 1, "strict": False}]
    assert figures.check() == []
```

Change `tests/test_figures_module.py` (figure uses gain `order` and `strict`):

```diff
--- a/tests/test_figures_module.py
+++ b/tests/test_figures_module.py
@@ -225,9 +225,12 @@
     (project / "docs" / "02-methods.md").write_text(DOC2, encoding="utf-8")
     ctx = load_context(project)
     uses = ctx.module("reviewer").figure_uses()
-    assert uses["done"] == [{"address": "reviewer/01", "title": "01 Results", "number": 1},
-                            {"address": "reviewer/02", "title": "02 Methods", "number": 2}]
-    assert uses["pick"] == [{"address": "reviewer/02", "title": "02 Methods", "number": 1}]
+    assert uses["done"] == [{"address": "reviewer/01", "title": "01 Results", "number": 1,
+                             "order": 0, "strict": True},
+                            {"address": "reviewer/02", "title": "02 Methods", "number": 2,
+                             "order": 2, "strict": True}]
+    assert uses["pick"] == [{"address": "reviewer/02", "title": "02 Methods", "number": 1,
+                             "order": 1, "strict": True}]
     assert "ghost" in uses
     fig = ctx.module("figures")
     assert [s["id"] for s in fig.items()] == ["done", "pick", "later"]
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `python -m pytest tests/test_latex_example.py tests/test_figures_module.py -q`
Expected: failures: items without `source`, LaTeX figures drawn by the markdown `slot()` (an
`AttributeError` or wrong kinds), no `source_location`, uses without `order`/`strict`.

- [ ] **Step 4: Implement the reviewer module changes**

Change `src/lectern/modules/reviewer/module.py`:

```diff
--- a/src/lectern/modules/reviewer/module.py
+++ b/src/lectern/modules/reviewer/module.py
@@ -6,11 +6,21 @@
 from ...address import valid_item_id
 from ...errors import ConfigError, NotFound
 from ...files import relative_to_root
+from ...threads.anchors import resolve as resolve_anchor
 from ...plugins import module
 from ..base import Module
-from .figures import slot, slug
+from .figures import slot, slug, source_slot
 
 MODULE_KEYS = ("reader", "meta", "threads", "figure_roots")
+
+
+def _stem(path: Path) -> str:
+    """A file's resolved path without its extension: x.pdf and its x.png sibling are one
+    figure."""
+    try:
+        return str(path.resolve().with_suffix(""))
+    except (OSError, RuntimeError, ValueError):
+        return str(path.with_suffix(""))
 
 
 @module
@@ -100,21 +110,26 @@
             m = self._meta_json(meta)
             count = self.ctx.threads.open_count(self, item_id)
             title = (meta or {}).get("title") or (doc.title if doc else item_id)
+            badges = [{"kind": "open-threads", "count": count}] if count else []
+            notes = getattr(doc, "notes", 0) if doc else 0
+            if notes:
+                badges.append({"kind": "notes", "count": notes})
             out.append({
                 "address": f"reviewer/{item_id}", "module": "reviewer", "id": item_id,
                 "title": str(title), "status": m["status"], "date": m["touched"],
-                "stub": doc is None,
-                "badges": [{"kind": "open-threads", "count": count}] if count else [],
+                "stub": doc is None or getattr(doc, "stub", False),
+                "badges": badges,
             })
         return out
 
     def item(self, item_id: str) -> dict:
         item_id, doc, meta = self._find(item_id)
         loaded = self.reader.load(doc) if doc else None
+        if loaded is not None and loaded.stub:
+            loaded = None
         blocks, figures = [], []
         if loaded is not None:
-            blocks = [{"pid": b.pid, "tag": b.tag, "html": b.html, "text": b.text}
-                      for b in loaded.blocks]
+            blocks = [self._block_json(b) for b in loaded.blocks]
             first_ref = {}
             for b in loaded.blocks:
                 for ref in b.figure_refs:
@@ -123,9 +138,12 @@
             lookup = figures_module.lookup() if figures_module is not None else None
             counters = {"figure": 0, "table": 0}
             for fig in loaded.figures:
-                counters[fig.kind] += 1
-                entry = slot(fig, counters[fig.kind], self.figure_roots,
-                             first_ref.get(fig.fid), lookup)
+                if fig.panels is not None:
+                    entry = source_slot(fig, self.figure_roots, lookup)
+                else:
+                    counters[fig.kind] += 1
+                    entry = slot(fig, counters[fig.kind], self.figure_roots,
+                                 first_ref.get(fig.fid), lookup)
                 if entry["kind"] == "manifest":
                     entry["open_threads"] = self.ctx.threads.open_count(figures_module,
                                                                         fig.fid)
@@ -138,11 +156,23 @@
             "meta": self._meta_json(meta), "blocks": blocks, "figures": figures,
         }
 
+    @staticmethod
+    def _block_json(b) -> dict:
+        out = {"pid": b.pid, "tag": b.tag, "html": b.html, "text": b.text}
+        if b.source is not None:
+            out["source"] = b.source
+        if b.in_figure is not None:
+            out["in_figure"] = b.in_figure
+        return out
+
     def figure_uses(self) -> dict:
-        """{figure id: [{address, title, number}]} for every `**Figure <id>**` entry in every
-        document's figure list, in document order; `number` is the figure's number there (P3
-        spec §4.1). Documents are loaded without asking the figures module anything, so the
-        figures module can call this without recursion."""
+        """{figure id: [{address, title, number, order, strict}]} for every figure a document
+        names, in document order (P3 spec §4.1, P4 spec §5.2). A markdown `**Figure <id>**`
+        entry is a strict use (the manifest must know the id); a captioned LaTeX figure is not
+        (its label is a manifest id only when the author makes it one). `number` is the
+        figure's number in that document, `order` its position among the document's figures.
+        Documents are loaded without asking the figures module anything, so the figures module
+        can call this without recursion."""
         uses = {}
         for item_id, doc, meta in self._catalog():
             if doc is None:
@@ -150,15 +180,49 @@
             loaded = self.reader.load(doc)
             title = (meta or {}).get("title") or loaded.title
             number = 0
-            for fig in loaded.figures:
+            for order, fig in enumerate(loaded.figures):
                 if fig.kind != "figure":
+                    continue
+                use = {"address": f"reviewer/{item_id}", "title": f"{item_id} {title}"}
+                if fig.panels is not None:
+                    if fig.number is not None:
+                        uses.setdefault(fig.fid, []).append(
+                            dict(use, number=fig.number, order=fig.order, strict=False))
                     continue
                 number += 1
                 if fig.named:
                     uses.setdefault(fig.fid, []).append(
-                        {"address": f"reviewer/{item_id}", "title": f"{item_id} {title}",
-                         "number": number})
+                        dict(use, number=number, order=order, strict=True))
         return uses
+
+    def source_location(self, item_id: str, anchor) -> dict | None:
+        """Where a thread on reviewer/<item_id> points in the sources (P4 spec §6): the block
+        its anchor resolves to now, else the block its pid names, else the whole item (its file
+        and the item's first and last lines). Markdown blocks carry no lines yet, so a
+        markdown item gives its file alone."""
+        try:
+            _id, doc, _meta = self._find(item_id)
+        except NotFound:
+            return None
+        if doc is None:
+            return None
+        loaded = self.reader.load(doc)
+        path = self._rel(doc.source)
+        lined = [b for b in loaded.blocks if b.source is not None]
+        if not lined:
+            return {"path": path, "line_start": None, "line_end": None}
+        anchor = anchor or {}
+        pid = anchor.get("pid")
+        if anchor.get("quote"):
+            res = resolve_anchor(anchor, [(b.pid, b.text) for b in loaded.blocks])
+            pid = res.pid or pid
+        block = next((b for b in lined if b.pid == pid), None)
+        if block is not None:
+            return dict(block.source)
+        same = [b.source for b in lined if b.source["path"] == path] or \
+            [b.source for b in lined]
+        return {"path": same[0]["path"], "line_start": min(s["line_start"] for s in same),
+                "line_end": max(s["line_end"] for s in same)}
 
     def home_card(self) -> dict:
         """One row per document: its status and open-thread badge."""
@@ -166,8 +230,42 @@
                  "address": s["address"], "badges": s["badges"]} for s in self.items()]
         return {"module": "reviewer", "title": self.title, "rows": rows}
 
+    def _figure_problems(self) -> list:
+        """Images of reader-placed (LaTeX) figures that cannot be shown, and figures whose
+        \\includegraphics differs from their manifest entry's Final (P4 spec §5.1, §5.2)."""
+        from .latex.graphics import resolve_panel
+        problems = []
+        figures_module = self.ctx.modules.get("figures")
+        lookup = figures_module.lookup() if figures_module is not None else None
+        for item_id, doc, _meta in self._catalog():
+            if doc is None:
+                continue
+            for fig in self.reader.load(doc).figures:
+                if fig.panels is None:
+                    continue
+                where = (f"{fig.source['path']}:{fig.source['line_start']}" if fig.source
+                         else f"reviewer/{item_id}")
+                shown = []
+                for panel in fig.panels:
+                    if not panel["raw"]:
+                        continue
+                    got = resolve_panel(panel["raw"], fig.search, self.figure_roots)
+                    if got["error"]:
+                        problems.append(f"{where}: figure {fig.fid}: {got['error']}")
+                    if got["path"] is not None:
+                        shown.append(_stem(got["path"]))
+                found = lookup(fig.fid) if lookup is not None else None
+                final = (found or {}).get("final")
+                if final and final.get("src") and shown and \
+                        _stem(Path(self.ctx.roots[final["root"]]) / final["path"]) not in shown:
+                    raws = ", ".join(p["raw"] for p in fig.panels if p["raw"])
+                    problems.append(f"{where}: figure {fig.fid} includes {raws} but its "
+                                    f"manifest Final is {final['root']}:{final['path']}")
+        return problems
+
     def check(self) -> list:
         problems = list(self.reader.check())
+        problems.extend(self._figure_problems())
         if self.meta_reader is not None:
             problems.extend(self.meta_reader.check())
             for meta in self.meta_reader.entries():
```

- [ ] **Step 5: Implement the figures module changes**

Change `src/lectern/modules/figures/module.py`:

```diff
--- a/src/lectern/modules/figures/module.py
+++ b/src/lectern/modules/figures/module.py
@@ -111,8 +111,8 @@
         return get
 
     def _all_uses(self) -> dict:
-        """Every `**Figure <id>**` citation in the reviewer's documents, known to the manifest
-        or not ({} when the reviewer is off)."""
+        """Every figure the reviewer's documents name, known to the manifest or not ({} when
+        the reviewer is off). Strict uses are markdown `**Figure <id>**` citations."""
         reviewer = self.ctx.modules.get("reviewer")
         if reviewer is None or not hasattr(reviewer, "figure_uses"):
             return {}
@@ -135,8 +135,8 @@
             placed = uses.get(entry.id)
             if placed:
                 first = placed[0]
-                return (0, doc_order.get(first["address"], len(doc_order)), first["number"],
-                        index)
+                return (0, doc_order.get(first["address"], len(doc_order)),
+                        first.get("order", 0), index)
             return (1, 0, 0, index)
         return [e for _i, e in sorted(enumerate(entries), key=key)]
 
@@ -272,6 +272,8 @@
         for fid, uses in sorted(self._all_uses().items()):
             if fid not in known:
                 for use in uses:
+                    if not use.get("strict", True):
+                        continue      # a LaTeX label that is not a manifest id: normal
                     problems.append(f"{use['address']} cites Figure {fid}, which the manifest "
                                     "lacks")
         return problems
```

- [ ] **Step 6: Thread sources in the service and the CLI**

Change `src/lectern/threads/service.py`:

```diff
--- a/src/lectern/threads/service.py
+++ b/src/lectern/threads/service.py
@@ -77,7 +77,8 @@
             raise NotFound(f"no item {address!r}")
         return addr, module
 
-    def _thread_json(self, thread, address: str, index: int, rel: str, sha: str) -> dict:
+    def _thread_json(self, thread, address: str, index: int, rel: str, sha: str,
+                     source=None) -> dict:
         prefix = "a" if thread.archived else ""
         return {
             "thread_id": f"{address}#{prefix}{index}",
@@ -92,6 +93,7 @@
             "waiting_on": compute_waiting_on(thread, self.ctx.people),
             "file": rel,
             "sha": sha,
+            "source": source,
         }
 
     def load_item(self, module, item_id: str) -> tuple:
@@ -108,8 +110,11 @@
             if not archived:
                 target = {"address": address, "file": rel, "sha": sha}
             parsed = mdstore.parse(text, self.speakers, archived=archived)
-            threads.extend(self._thread_json(t, address, i, rel, sha)
-                           for i, t in enumerate(parsed.threads))
+            locate = getattr(module, "source_location", None)
+            threads.extend(self._thread_json(
+                t, address, i, rel, sha,
+                locate(item_id, t.anchor) if locate is not None else None)
+                for i, t in enumerate(parsed.threads))
         return threads, target
 
     def target(self, address: str) -> dict:
```

Change `src/lectern/cli.py`:

```diff
--- a/src/lectern/cli.py
+++ b/src/lectern/cli.py
@@ -56,6 +56,14 @@
     for t in data["threads"]:
         status = ("waiting on " + ", ".join(t["waiting_on"])) if t["waiting_on"] else t["state"]
         print(f"{t['thread_id']}  {status}  {t['header']}  ({t['file']})")
+        source = t.get("source")
+        if source:
+            lines = ""
+            if source.get("line_start"):
+                lines = f":{source['line_start']}"
+                if source.get("line_end") and source["line_end"] != source["line_start"]:
+                    lines += f"-{source['line_end']}"
+            print(f"    at {source['path']}{lines}")
         if t["entries"]:
             last = t["entries"][-1]
             print(f"    {last['speaker']}: {' '.join(last['text'].split())[:100]}")
```

- [ ] **Step 7: Run the tests**

Run: `python -m pytest -q`
Expected: all pass, the KaTeX tests included (they need `node`).

- [ ] **Step 8: Commit**

```bash
git add src/lectern tests
git commit -m "Reviewer: LaTeX slots, notes badges, thread source locations; the LaTeX example project"
```

---

### Task 7: Thread files that belong to no item

**Files:**
- Change: `src/lectern/check.py`
- Test: `tests/test_check_orphans.py`

**Interfaces:**
- Produces: `check.orphan_thread_files(ctx, module, store, item_ids) -> [problem]`, run by
  `check_project` for every module: a file matching the module's `live` glob (with `{item}` as
  `*`) that is no current item's live file. A `live` pattern using `{stem}` cannot be reversed and
  is skipped (spec §9).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_check_orphans.py`:

```python
"""`lectern check` reports thread files that belong to no current item (P4 spec §9)."""
from lectern.check import check_project
from lectern.context import load_context


def test_a_thread_file_whose_item_is_gone_is_reported(example_project):
    assert not any("belongs to no" in p for p in check_project(load_context(example_project)))
    (example_project / "reviews" / "09-renamed-review.md").write_text(
        "## General comment\n\n**AB:** stranded\n", encoding="utf-8")
    problems = check_project(load_context(example_project))
    assert ("modules.reviewer: reviews/09-renamed-review.md matches "
            "modules.reviewer.threads.live but belongs to no reviewer item; its threads are not "
            "shown (rename it, or restore the item's id)") in problems


def test_stem_patterns_are_not_reversed(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") +
                   '\n[modules.notes.threads]\nlive = "reviews/{stem}.md"\n', encoding="utf-8")
    (notes_project / "reviews").mkdir()
    (notes_project / "reviews" / "whatever.md").write_text("x\n", encoding="utf-8")
    assert not any("belongs to no" in p for p in check_project(load_context(notes_project)))


def test_latex_items_renamed_in_section_mode(tmp_path):
    (tmp_path / "lectern.toml").write_text(
        '[people.AB]\nname = "A"\nrole = "reviewer"\n\n[people.AI]\nname = "B"\nrole = "agent"\n'
        '\n[modules.reviewer]\nreader = "latex-documents"\nmain = "main.tex"\n',
        encoding="utf-8")
    (tmp_path / "main.tex").write_text(
        "\\begin{document}\\section{Renamed}\\label{sec:new}Text.\\end{document}",
        encoding="utf-8")
    (tmp_path / "reviews" / "reviewer").mkdir(parents=True)
    (tmp_path / "reviews" / "reviewer" / "old.md").write_text("x\n", encoding="utf-8")
    (tmp_path / "reviews" / "reviewer" / "new.md").write_text("x\n", encoding="utf-8")
    problems = check_project(load_context(tmp_path))
    assert [p for p in problems if "belongs to no" in p] == [
        "modules.reviewer: reviews/reviewer/old.md matches modules.reviewer.threads.live but "
        "belongs to no reviewer item; its threads are not shown (rename it, or restore the "
        "item's id)"]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_check_orphans.py -q`
Expected: `test_a_thread_file_whose_item_is_gone_is_reported` and
`test_latex_items_renamed_in_section_mode` fail (no such problem in the list);
`test_stem_patterns_are_not_reversed` passes.

- [ ] **Step 3: Implement**

Change `src/lectern/check.py`:

```diff
--- a/src/lectern/check.py
+++ b/src/lectern/check.py
@@ -3,7 +3,7 @@
 
 from . import safewrite
 from .errors import LecternError
-from .files import resolve_file_url
+from .files import relative_to_root, resolve_file_url
 from .threads import mdstore
 
 
@@ -15,6 +15,29 @@
         return
     if mdstore.parse(text, speakers).serialize() != text:
         problems.append(f"{label}: {path.name} does not round-trip losslessly")
+
+
+def orphan_thread_files(ctx, module, store, item_ids) -> list:
+    """Files the module's `live` pattern matches that belong to no current item (P4 spec §9):
+    threads left behind when an item's id changed. A `{stem}` pattern cannot be reversed, so
+    it is skipped."""
+    if "{item}" not in store.live or "{stem}" in store.live:
+        return []
+    owned = set()
+    for item_id in item_ids:
+        try:
+            path = store.live_path(item_id)
+        except LecternError:
+            continue
+        if path is not None:
+            owned.add(path.resolve())
+    problems = []
+    for path in sorted(ctx.root.glob(store.live.replace("{item}", "*"))):
+        if path.is_file() and path.resolve() not in owned:
+            problems.append(f"{relative_to_root(path, ctx.root)} matches {store.where}.live but "
+                            f"belongs to no {module.name} item; its threads are not shown "
+                            "(rename it, or restore the item's id)")
+    return problems
 
 
 def check_project(ctx) -> list:
@@ -32,6 +55,8 @@
             problems.append(f"{where}: {exc}")
             continue
         store = module.thread_store()
+        problems.extend(f"{where}: {p}" for p in orphan_thread_files(ctx, module, store,
+                                                                      item_ids))
         for item_id in item_ids:
             label = f"{module.name}/{item_id}"
             if not store.create_matches_live(item_id):
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest -q`
Expected: all pass (neither example project has an orphaned thread file).

- [ ] **Step 5: Commit**

```bash
git add src/lectern/check.py tests/test_check_orphans.py
git commit -m "check: thread files that belong to no current item"
```

---

### Task 8: The front end

**Files:**
- Change: `src/lectern/web/figure.js`, `src/lectern/modules/reviewer/static/view.js`,
  `src/lectern/modules/reviewer/static/view.css`, `src/lectern/web/home.js`
- Test: `tests/test_web_latex.py`

**Interfaces:**
- Consumes: the item JSON of Task 6.
- Produces:
  - `figure.js`: `slotLabel(noun, number)` ("Figure" alone for a null number), `panelsSlotHtml(slot)`;
    every builder prints a string or integer number as given.
  - `view.js`: `figureHtml` handles `panels` and null numbers; `renderItem` draws `at_start` slots
    first and skips `in_figure` blocks (their HTML is the slot's `caption_html`); the table of
    contents shows the notes badge; `wireRefs(doc)`: a plain click on `a.ref` expands the target's
    section, scrolls the document pane to the target with `scrollToCenter` (never
    `scrollIntoView`), flashes it and updates the URL with `replaceState`.
  - `view.css`: styles for equations, LaTeX tables and their rules, raw source, notes, colours
    (the 19 base xcolor names, readable in both themes), environments, references, footnotes,
    panels, small caps; the notes count is marked with a pencil (spec §17.7).
  - `home.js`: the `notes` badge is titled "notes".

- [ ] **Step 1: Write the failing tests**

Create `tests/test_web_latex.py`:

```python
"""The browser half of P4 that runs without a DOM: slot builders and figure targets."""
from jsharness import run_node

DRIVER = r"""
import fs from "fs";
const v = await import("./modules/reviewer/view.js");
const f = await import("./web/figure.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
console.log(JSON.stringify({
  html: input.slots.map((s) => v.figureHtml(s)),
  targets: v.figureTargets(input.items),
  label: [f.slotLabel("Figure", null), f.slotLabel("Figure", "3.2"), f.slotLabel("Table", 4)],
}));
"""

PANELS = {"kind": "panels", "kind_of": "figure", "fid": "cover", "number": "3.2",
          "caption_html": '<span class="caption-text" data-pid="r-p4">Both.</span>',
          "panels": [{"letter": "a", "src": "/files/p/a.png", "name": "a.png",
                      "caption_html": "Left.", "error": None, "href": None, "wanted": "a"},
                     {"letter": None, "src": None, "name": "d.pdf", "caption_html": None,
                      "error": "PDF with no browser-viewable SVG, PNG or JPG beside it",
                      "href": "/files/p/d.pdf", "wanted": "d.pdf"}]}
UNNUMBERED = {"kind": "file", "kind_of": "figure", "fid": "logo", "number": None,
              "src": "/files/p/logo.png", "caption_html": "", "parsed": True}


def test_slot_builders(tmp_path):
    manifest = {"kind": "manifest", "fid": "m", "number": "1.1", "address": "figures/m",
                "caption_html": "", "open_threads": 0,
                "figure": {"id": "m", "title": "M", "status": "final", "key": False,
                           "labels": {"reference": "Reference", "current": "Current"},
                           "reference": [], "current": {"mode": "to-make", "images": []},
                           "to_make": None}}
    items = [{"address": "reviewer/r", "id": "r", "title": "R", "figures": [manifest]}]
    got = run_node(tmp_path, DRIVER, {"slots": [PANELS, UNNUMBERED, manifest],
                                      "items": items})
    panels, unnumbered, manifest_html = got["html"]
    assert panels.startswith('<figure class="figure panels" data-fid="cover">'
                             '<div class="panel-grid multi">')
    assert '<img loading="lazy" src="/files/p/a.png" alt="a.png">' in panels
    assert "<figcaption>(a) Left.</figcaption>" in panels
    assert ('<div class="fig-tile fig-error"><a href="/files/p/d.pdf" target="_blank" '
            'rel="noopener">PDF with no browser-viewable SVG, PNG or JPG beside it</a></div>') \
        in panels
    assert panels.endswith("<figcaption><b>Figure 3.2</b> "
                           '<span class="caption-text" data-pid="r-p4">Both.</span>'
                           "</figcaption></figure>")
    assert "figcaption" not in unnumbered and "Figure" not in unnumbered
    assert '<b class="fig-num">Figure 1.1</b>' in manifest_html
    assert got["targets"][1] == {"address": "figures/m", "title": "Figure 1.1: M"}
    assert got["label"] == ["Figure", "Figure 3.2", "Table 4"]


def test_view_handles_latex_blocks_and_refs():
    from lectern.modules.reviewer.module import ReviewerModule
    js = (ReviewerModule.static_dir / "view.js").read_text(encoding="utf-8")
    for needed in ("b.in_figure", "f.at_start", "wireRefs(doc)", "scrollToCenter(target)",
                   "flash(target)", 'kind === "notes"'):
        assert needed in js, needed
    assert "scrollIntoView" not in js
    css = (ReviewerModule.static_dir / "view.css").read_text(encoding="utf-8")
    for selector in (".tex-raw", ".tex-note", ".tex-env::before", ".equation", "a.ref",
                     ".panel-grid", '.tex-color[data-color="red"]', ".figure.flash"):
        assert selector in css, selector
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_web_latex.py -q`
Expected: failures: `v.figureHtml` has no `panels` branch (the driver throws on `f.slotLabel`,
which does not exist yet) and `view.js` lacks `wireRefs`.

- [ ] **Step 3: Implement the builders**

Change `src/lectern/web/figure.js`:

```diff
--- a/src/lectern/web/figure.js
+++ b/src/lectern/web/figure.js
@@ -66,9 +66,16 @@
   return '<span class="fig-threads">' + n + (n === 1 ? " thread" : " threads") + "</span>";
 }
 
+/* "Figure N" for a slot, or "Figure" alone when the slot has no number (a LaTeX figure without
+   a caption, P4 spec §5.2). Numbers are integers (markdown) or strings ("3.2"). */
+export function slotLabel(noun, number) {
+  return number === null || number === undefined ? noun : noun + " " + esc(number);
+}
+
 export function manifestSlotHtml(slot) {
   const f = slot.figure;
-  const head = '<header class="fig-head"><b class="fig-num">Figure ' + slot.number + "</b>" +
+  const head = '<header class="fig-head"><b class="fig-num">' + slotLabel("Figure", slot.number) +
+    "</b>" +
     statusChip(f.status) + keyStar(f) + '<a class="fig-id" href="#/figures/' +
     encodeURIComponent(f.id) + '">' + esc(f.id) + "</a>" + threadCount(slot.open_threads) +
     '<button type="button" class="fig-comment" data-address="' + esc(slot.address) +
@@ -80,15 +87,42 @@
 
 export function tableSlotHtml(slot) {
   return '<figure class="figure table-slot" data-fid="' + esc(slot.fid) + '">' +
-    '<div class="table-box">Table ' + slot.number + "</div><figcaption><b>Table " +
-    slot.number + "</b> " + slot.caption_html + "</figcaption></figure>";
+    '<div class="table-box">' + slotLabel("Table", slot.number) + "</div><figcaption><b>" +
+    slotLabel("Table", slot.number) + "</b> " + slot.caption_html + "</figcaption></figure>";
 }
 
 export function missingSlotHtml(slot) {
   return '<figure class="figure placeholder missing" data-fid="' + esc(slot.fid) + '">' +
     '<div class="figure-placeholder">Figure “' + esc(slot.wanted) +
-    "” is not in the manifest</div><figcaption><b>Figure " + slot.number + "</b> " +
-    slot.caption_html + "</figcaption></figure>";
+    "” is not in the manifest</div><figcaption><b>" + slotLabel("Figure", slot.number) +
+    "</b> " + slot.caption_html + "</figcaption></figure>";
+}
+
+/* One image of a `panels` slot: the image, or an error tile naming what is wanted (linking the
+   file when it exists but a browser cannot show it, e.g. a PDF), then the panel's letter and
+   subcaption. */
+function panelHtml(p) {
+  const body = p.src
+    ? '<a class="fig-open" href="' + esc(p.src) + '" target="_blank" rel="noopener">' +
+      '<img loading="lazy" src="' + esc(p.src) + '" alt="' + esc(p.name) + '"></a>'
+    : '<div class="fig-tile fig-error">' +
+      (p.href ? '<a href="' + esc(p.href) + '" target="_blank" rel="noopener">' + esc(p.error) +
+       "</a>" : esc(p.error)) + "</div>";
+  const cap = (p.letter ? "(" + esc(p.letter) + ") " : "") + (p.caption_html || "");
+  return '<figure class="panel">' + body + (cap ? '<figcaption>' + cap + "</figcaption>" : "") +
+    "</figure>";
+}
+
+/* Several images of one figure (LaTeX subfigures, or any image that cannot be shown; P4 spec
+   §5.2), then the figure's own caption. */
+export function panelsSlotHtml(slot) {
+  const label = slot.number === null || slot.number === undefined
+    ? "" : "<b>" + slotLabel("Figure", slot.number) + "</b> ";
+  const caption = label || slot.caption_html
+    ? "<figcaption>" + label + slot.caption_html + "</figcaption>" : "";
+  return '<figure class="figure panels" data-fid="' + esc(slot.fid) + '"><div class="panel-grid' +
+    (slot.panels.length > 1 ? " multi" : "") + '">' + slot.panels.map(panelHtml).join("") +
+    "</div>" + caption + "</figure>";
 }
 
 function thumb(im) {
```

- [ ] **Step 4: Implement the view**

Change `src/lectern/modules/reviewer/static/view.js`:

```diff
--- a/src/lectern/modules/reviewer/static/view.js
+++ b/src/lectern/modules/reviewer/static/view.js
@@ -2,7 +2,9 @@
    the middle (collapsible items, typeset math, figure slots), threads in the shared panel. */
 import { NO_POSITION, pidOrdinal, resolveAnchor, threadSortKey } from "../../web/anchors.js";
 import { anchorFromSelection, rangeFor, sectionBlocks } from "../../web/text.js";
-import { FIGURE_CSS, manifestSlotHtml, missingSlotHtml, tableSlotHtml } from "../../web/figure.js";
+import { FIGURE_CSS, manifestSlotHtml, missingSlotHtml, panelsSlotHtml, slotLabel,
+         tableSlotHtml } from "../../web/figure.js";
+import { flash, scrollToCenter } from "../../web/threads.js";
 
 function h(tag, cls, text) {
   const el = document.createElement(tag);
@@ -39,9 +41,12 @@
   if (f.kind === "manifest") return manifestSlotHtml(f);
   if (f.kind === "table") return tableSlotHtml(f);
   if (f.kind === "missing") return missingSlotHtml(f);
+  if (f.kind === "panels") return panelsSlotHtml(f);
   const noun = f.kind_of === "table" ? "Table" : "Figure";
-  const caption = "<figcaption><b>" + noun + " " + f.number + "</b> " + f.caption_html +
-    "</figcaption>";
+  const label = f.number === null || f.number === undefined
+    ? "" : "<b>" + slotLabel(noun, f.number) + "</b> ";
+  const caption = label || f.caption_html
+    ? "<figcaption>" + label + f.caption_html + "</figcaption>" : "";
   if (f.kind === "file") {
     return '<figure class="figure" data-fid="' + esc(f.fid) + '"><img src="' + esc(f.src) +
       '" alt="' + esc(f.fid) + '">' + caption + "</figure>";
@@ -70,7 +75,8 @@
     for (const f of item.figures || []) {
       if (f.kind !== "manifest" || seen.has(f.address)) continue;
       seen.add(f.address);
-      out.push({ address: f.address, title: "Figure " + f.number + ": " + f.figure.title });
+      out.push({ address: f.address,
+                 title: slotLabel("Figure", f.number) + ": " + f.figure.title });
     }
   }
   return out;
@@ -139,6 +145,7 @@
     this.wireCollapse();
     this.wireDblclick(doc);
     this.wireFigureComments(doc);
+    this.wireRefs(doc);
     await ctx.imagesSettled(doc);
     if (route.item) this.scrollToItem(route.item, false);
   },
@@ -151,6 +158,12 @@
     a.append(h("span", "toc-id", item.id), " ", h("span", "toc-title", item.title));
     const open = badges.find((b) => b.kind === "open-threads");
     if (open && open.count) a.appendChild(h("span", "count", String(open.count)));
+    const notes = badges.find((b) => b.kind === "notes");
+    if (notes && notes.count) {
+      const n = h("span", "count notes", String(notes.count));
+      n.title = notes.count === 1 ? "1 note" : notes.count + " notes";
+      a.appendChild(n);
+    }
     // replaceState, not a hash change: the page stays rendered, the URL still bookmarks.
     a.addEventListener("click", (ev) => {
       ev.preventDefault();
@@ -198,20 +211,25 @@
       sec.appendChild(h("p", "stub-note", "Not drafted yet."));
       return sec;
     }
-    // Figures go after the block that first refers to them; the rest at the end, in order.
+    // Figures go after the block that first refers to them (markdown) or that precedes them in
+    // the source (LaTeX, which may also place one at the very start); the rest at the end, in
+    // order. A LaTeX caption is a block of its own, drawn inside its figure, not on its own.
     const after = new Map();
+    const start = [];
     const tail = [];
     for (const f of item.figures) {
-      if (f.after_pid) {
+      if (f.at_start) {
+        start.push(f);
+      } else if (f.after_pid) {
         if (!after.has(f.after_pid)) after.set(f.after_pid, []);
         after.get(f.after_pid).push(f);
       } else {
         tail.push(f);
       }
     }
-    let html = "";
+    let html = start.map(figureHtml).join("");
     for (const b of item.blocks) {
-      html += b.html;
+      if (!b.in_figure) html += b.html;
       for (const f of after.get(b.pid) || []) html += figureHtml(f);
     }
     for (const f of tail) html += figureHtml(f);
@@ -301,6 +319,33 @@
     });
   },
 
+  /* A click on a resolved LaTeX reference (P4 spec §8) expands the target's section, scrolls
+     the document pane to the target block or figure and flashes it; the URL follows with
+     replaceState. A modified click (new tab, ...) is left to the browser. */
+  wireRefs(doc) {
+    doc.addEventListener("click", (ev) => {
+      const a = ev.target.closest("a.ref");
+      if (!a || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
+      const m = /^#\/reviewer\/(.+)$/.exec(a.getAttribute("href") || "");
+      if (!m) return;
+      ev.preventDefault();
+      const address = "reviewer/" + decodeURIComponent(m[1]);
+      this.reveal(address);
+      const sec = this.section(address);
+      if (!sec) return;
+      let target = null;
+      if (a.dataset.targetPid) {
+        target = sec.querySelector('[data-pid="' + CSS.escape(a.dataset.targetPid) + '"]');
+      } else if (a.dataset.targetFid) {
+        target = sec.querySelector('figure[data-fid="' + CSS.escape(a.dataset.targetFid) + '"]');
+      }
+      target = target || sec.querySelector(".item-head");
+      scrollToCenter(target);
+      flash(target);
+      history.replaceState(null, "", a.getAttribute("href"));
+    });
+  },
+
   section(address) {
     return this.el && this.el.querySelector(
       'section.doc-item[data-address="' + CSS.escape(address) + '"]');
```

Change `src/lectern/modules/reviewer/static/view.css` (appended):

```diff
--- a/src/lectern/modules/reviewer/static/view.css
+++ b/src/lectern/modules/reviewer/static/view.css
@@ -106,3 +106,68 @@
   .reviewer { grid-template-columns: minmax(0, 1fr); height: auto; }
   .reviewer .toc, .reviewer .doc { overflow: visible; padding: 0; }
 }
+
+/* ---- LaTeX documents (P4) ---- */
+.toc .count.notes { color: var(--warn); margin-right: 6px; }
+.toc .count.notes::before { content: "\270E\00A0"; }   /* a pencil: notes, not threads */
+.prose h4 { font: 600 15px/1.4 var(--sans); margin: 1.5em 0 .6em; }
+.prose .equation { margin: 1em 0; }
+.prose .tex-table { margin: 1.2em 0; overflow-x: auto; }
+.prose .tex-table .caption, .prose .tex-table p.caption {
+  font: 13px/1.5 var(--sans); color: var(--ink-soft); margin: 0 0 8px; text-align: left; }
+.prose table.tex-tabular td { border: 0; padding: 3px 9px; vertical-align: top; }
+.prose table.tex-tabular td.al-c { text-align: center; }
+.prose table.tex-tabular td.al-r { text-align: right; }
+.prose table.tex-tabular td.bl { border-left: 1px solid var(--line); }
+.prose table.tex-tabular td.br { border-right: 1px solid var(--line); }
+.prose table.tex-tabular tr.rule-above > td, .prose table.tex-tabular td.rule-above {
+  border-top: 1px solid var(--ink-dim); }
+.prose table.tex-tabular tr.rule-above.thick > td { border-top-width: 2px; }
+.prose table.tex-tabular tr.rule-below > td { border-bottom: 1px solid var(--ink-dim); }
+.prose table.tex-tabular tr.rule-below.thick > td { border-bottom-width: 2px; }
+.tex-raw { font: .86em var(--mono); color: var(--ink-soft); outline: 1px dotted var(--ink-dim);
+  outline-offset: 1px; border-radius: 2px; }
+pre.tex-raw { display: block; white-space: pre-wrap; padding: 8px; text-align: left; }
+.prose pre { font: 13px/1.5 var(--mono); white-space: pre-wrap; text-align: left;
+  background: var(--panel-2); padding: 10px 12px; border-radius: 4px; }
+.tex-note { background: var(--warn-bg); color: var(--warn); border-radius: 3px;
+  box-decoration-break: clone; -webkit-box-decoration-break: clone; padding: 0 2px; }
+.tex-env { border-left: 2px solid var(--line); padding-left: 12px; margin: 0 0 1.05em; }
+.tex-env::before { content: attr(data-env); display: block; font: 11px/1.4 var(--mono);
+  color: var(--ink-dim); margin-bottom: 2px; }
+.prose blockquote { margin: 0 0 1.05em 1.5em; color: var(--ink-soft); }
+.prose dl dt { font-weight: 600; }
+.prose dl dd { margin: 0 0 .4em 1.5em; }
+a.ref { color: inherit; text-decoration: underline dotted; text-underline-offset: 2px; }
+.ref.unresolved, .cite.missing { color: var(--warn); background: var(--warn-bg);
+  border-radius: 3px; padding: 0 2px; }
+sup.fn { font-size: .75em; }
+.tex-footnote { font-size: .85em; color: var(--ink-soft); }
+.tex-footnote::before { content: " ["; }
+.tex-footnote::after { content: "]"; }
+.sc { font-variant: small-caps; }
+.figure.flash { animation: flash-bg 1.2s ease-out; }
+.figure.panels { max-width: 56em; }
+.panel-grid { display: grid; gap: 12px; }
+.panel-grid.multi { grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }
+.panel { margin: 0; }
+.panel figcaption { font: 12.5px/1.5 var(--sans); color: var(--ink-soft); margin-top: 4px; }
+.tex-color[data-color="black"] { color: var(--ink); }
+.tex-color[data-color="white"] { color: var(--ink-dim); }
+.tex-color[data-color="blue"] { color: #2f6fd6; }
+.tex-color[data-color="brown"] { color: #9a6a3a; }
+.tex-color[data-color="cyan"] { color: #1a9fb0; }
+.tex-color[data-color="darkgray"] { color: #6b6b6b; }
+.tex-color[data-color="gray"] { color: #8a8a8a; }
+.tex-color[data-color="green"] { color: #2e8b3e; }
+.tex-color[data-color="lightgray"] { color: #a8a8a8; }
+.tex-color[data-color="lime"] { color: #6aa51c; }
+.tex-color[data-color="magenta"] { color: #c2389e; }
+.tex-color[data-color="olive"] { color: #7d7d1f; }
+.tex-color[data-color="orange"] { color: #d9731a; }
+.tex-color[data-color="pink"] { color: #d6668c; }
+.tex-color[data-color="purple"] { color: #8040b0; }
+.tex-color[data-color="red"] { color: #cf3a2f; }
+.tex-color[data-color="teal"] { color: #1f8a85; }
+.tex-color[data-color="violet"] { color: #7a52c7; }
+.tex-color[data-color="yellow"] { color: #b39200; }
```

Change `src/lectern/web/home.js`:

```diff
--- a/src/lectern/web/home.js
+++ b/src/lectern/web/home.js
@@ -19,7 +19,8 @@
   return el;
 }
 
-const BADGE_TITLES = { "open-threads": "open threads", "pending-decisions": "decisions to make" };
+const BADGE_TITLES = { "open-threads": "open threads", "pending-decisions": "decisions to make",
+                       notes: "notes" };
 
 function badgeEls(badges) {
   return (badges || []).filter((b) => b.count).map((b) => {
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest -q`
Expected: all pass. (The browser check, which drives these in a real page, is Task 10.)

- [ ] **Step 6: Commit**

```bash
git add src/lectern tests/test_web_latex.py
git commit -m "Reviewer view: panels, captions in slots, notes badges, reference clicks"
```

---

### Task 9: `init --format latex` and the agent guide

**Files:**
- Change: `src/lectern/cli.py` (`init`), `src/lectern/guide.py`,
  `src/lectern/templates/config.toml`, `src/lectern/templates/agent-guide.md`
- Create: `src/lectern/templates/agent-guide-figures-latex.md`
- Test: `tests/test_init_latex.py`

**Interfaces:**
- Produces:
  - `lectern init [--format markdown|latex] [--main FILE]`; `cli.find_main(root)`: the only
    `*.tex` file directly in `root` with an uncommented `\documentclass`, else None (then the config
    says `main = "main.tex"` with a comment to change it).
  - `guide.render_config(title, fmt="markdown", main=None)`; `guide.latex_source(main)`;
    `guide.source_format(ctx)` ("latex" when the reviewer's reader says so); the starter config's
    `{{reviewer_source}}` and `{{figure_cite}}` placeholders. The markdown starter config is byte
    for byte what it was.
  - The guide: the file map takes the reviewer's rows from the reader's `guide_rows()` when it has
    one; a `## Documents` section for LaTeX (`{{documents}}` in the template); a Threads bullet
    about `source` for both formats; the LaTeX variant of the figure actions (and of the legacy
    action without the figures module).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_init_latex.py`:

```python
"""`lectern init --format latex` (P4 spec §2.3) and the LaTeX agent-guide variants (§10)."""
import tomllib

from lectern.cli import main
from lectern.context import load_context
from lectern.guide import render_agent_guide, render_config

PAPER = "% a comment: \\documentclass{fake}\n\\documentclass{article}\n\\begin{document}\nHi.\n" \
        "\\end{document}\n"


def test_render_config_markdown_is_unchanged_and_latex_names_main():
    markdown = render_config("T")
    assert 'reader = "markdown-documents"\ndocuments = "docs/*.md"\nexclude = []\n' in markdown
    assert "# **Figure <id>**. Uncomment to enable." in markdown
    latex = render_config("T", "latex", "paper.tex")
    data = tomllib.loads(latex)
    assert data["modules"]["reviewer"] == {"enabled": True, "reader": "latex-documents",
                                           "main": "paper.tex", "threads": {
                                               "live": "reviews/reviewer/{item}.md"}}
    assert "# \\label{fig:<id>} in the figure environment. Uncomment to enable." in latex
    assert tomllib.loads(render_config("T", "latex"))["modules"]["reviewer"]["main"] == \
        "main.tex"


def test_init_latex_finds_the_main_file(tmp_path, capsys):
    (tmp_path / "paper.tex").write_text(PAPER, encoding="utf-8")
    (tmp_path / "notes.tex").write_text("% \\documentclass only in a comment\n",
                                        encoding="utf-8")
    assert main(["--root", str(tmp_path), "init", "--format", "latex"]) == 0
    assert "wrote lectern.toml" in capsys.readouterr().out
    ctx = load_context(tmp_path)
    assert ctx.module("reviewer").reader.main_rel == "paper.tex"
    assert ctx.module("reviewer").item("front")["blocks"][0]["text"] == "Hi."
    guide = (tmp_path / "LECTERN.md").read_text(encoding="utf-8")
    assert "| Reviewer: main file | `paper.tex` |" in guide and "## Documents" in guide
    assert "2. Include it with `\\includegraphics` from a path under one of the file roots." \
        in guide


def test_init_latex_without_a_single_main(tmp_path, capsys):
    (tmp_path / "a.tex").write_text(PAPER, encoding="utf-8")
    (tmp_path / "b.tex").write_text(PAPER, encoding="utf-8")
    assert main(["--root", str(tmp_path), "init", "--format", "latex"]) == 0
    out = capsys.readouterr().out
    assert "no single *.tex file with \\documentclass here; set main in lectern.toml" in out
    text = (tmp_path / "lectern.toml").read_text(encoding="utf-8")
    assert 'main = "main.tex"' in text and "change to your main file" in text


def test_init_latex_with_an_explicit_main(tmp_path):
    (tmp_path / "thesis").mkdir()
    (tmp_path / "thesis" / "t.tex").write_text(PAPER, encoding="utf-8")
    assert main(["--root", str(tmp_path), "init", "--format", "latex",
                 "--main", "thesis/t.tex"]) == 0
    assert load_context(tmp_path).module("reviewer").reader.main_rel == "thesis/t.tex"


def test_markdown_guides_do_not_change_shape(example_project):
    guide = render_agent_guide(load_context(example_project))
    assert "## Documents" not in guide
    assert "| Reviewer: documents | `docs/*.md` |" in guide
    assert "gives each reviewer thread a `source`" in guide


def test_agent_guide_for_a_latex_project(example_latex_project):
    guide = render_agent_guide(load_context(example_latex_project))
    for expected in ("| Reviewer: main file | `main.tex` |",
                     "| Reviewer: documents | the files `main.tex` `\\include`s or `\\input`s, "
                     "one item each |",
                     "## Documents\n\nThe documents are LaTeX, rendered for review; lectern "
                     "never compiles them.",
                     "Note markers (`\\todo{…}`, `\\textcolor{red}{…}`) are highlighted",
                     "gives each reviewer thread a `source`",
                     "in a `figure` environment with `\\label{fig:<id>}`"):
        assert expected in guide, expected
    assert "**Figure <id>**" not in guide
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_init_latex.py -q`
Expected: failures: `render_config` takes no format, `init` has no `--format`, the guide has no
Documents section.

- [ ] **Step 3: Implement the templates**

Change `src/lectern/templates/config.toml`:

```diff
--- a/src/lectern/templates/config.toml
+++ b/src/lectern/templates/config.toml
@@ -26,15 +26,13 @@
 
 [modules.reviewer]
 enabled = true
-reader = "markdown-documents"
-documents = "docs/*.md"
-exclude = []
+{{reviewer_source}}
 
 [modules.reviewer.threads]
 live = "reviews/reviewer/{item}.md"
 
 # Figures: a manifest of the project's figures (reference | current), cited from documents as
-# **Figure <id>**. Uncomment to enable.
+# {{figure_cite}}. Uncomment to enable.
 # [modules.figures]
 # enabled = true
 # manifest = "figures/manifest.md"
```

Change `src/lectern/templates/agent-guide.md`:

```diff
--- a/src/lectern/templates/agent-guide.md
+++ b/src/lectern/templates/agent-guide.md
@@ -16,7 +16,7 @@
 |---|---|
 {{files}}
 
-## Threads
+{{documents}}## Threads
 
 Every comment is a thread in a markdown file (see "Where things live"):
 
@@ -44,6 +44,9 @@
   could have shifted.
 - {{name}} never edits documents. When a thread asks for a change, make it in the document
   yourself, then reply in the thread saying what changed.
+- `{{name}} threads --json` gives each reviewer thread a `source`: the file and, where the
+  reader knows them, the lines its anchor points at now. Look there: the quoted text is what
+  the page shows, which can differ from the source (rendered references, math, escapes).
 - A `*.md.lock` file next to a thread file is transient (created and removed around each
   write); projects may add `*.md.lock` to `.gitignore`.
 
```

Create `src/lectern/templates/agent-guide-figures-latex.md`:

```markdown
### Add a figure

Trigger: you make or update a plot.

1. Save a **new** plot as SVG and as PNG, side by side, with the same name, so a person can edit
   the SVG without asking for a regeneration. Existing PNG-only plots are fine as they are.
2. Add or update its entry in the figure manifest (`{{manifest}}`): `Status`, the paths
   (`Reference`, `Candidates`, `Final`, each a backticked `root:path`), `Made by`.
3. Place it in the document in a `figure` environment with `\label{fig:<id>}`, where
   `<id>` is the manifest id, and `\includegraphics` of the manifest's `Final` file. The
   caption lives in `\caption`; everything else about the figure lives in the manifest.

Manifest entry format (`<id>` is a slug: lowercase letters, digits and hyphens; an entry with any
other id is skipped):

    ### <id>: <short title>
    - **Status:** to-make | candidate | final
    - **Key:** yes | no
    - **Reference:** `root:path` (note)
    - **Candidates:**
      - `root:path/` — a directory is a gallery
    - **Final:** `root:path`
    - **Made by:** script, arguments, input
    - **To make:** what would make it, and what it waits on
    - **Notes:** …

### Act on a figure thread

Trigger: a thread on `figures/<id>` waits on you (it is listed by
`threads --waiting-on {{agent}}`).

1. Read the thread: it asks for a manifest change (status, key plot, which candidate is final) or
   a remake.
2. Edit the manifest entry, or record the remake under `To make`. {{name}} never edits the
   manifest itself.
3. Reply with what changed, passing the thread file's current `--sha`.
```

- [ ] **Step 4: Implement the guide and `init`**

Change `src/lectern/guide.py`:

```diff
--- a/src/lectern/guide.py
+++ b/src/lectern/guide.py
@@ -14,10 +14,41 @@
     return (resources.files(__package__) / "templates" / name).read_text(encoding="utf-8")
 
 
-def render_config(title: str) -> str:
+FORMATS = ("markdown", "latex")
+MARKDOWN_SOURCE = 'reader = "markdown-documents"\ndocuments = "docs/*.md"\nexclude = []'
+
+
+def latex_source(main: str | None) -> str:
+    """The reviewer's source lines for a LaTeX project (P4 spec §2.3)."""
+    if main is None:
+        line = ('main = "main.tex"                  # change to your main file (the one with '
+                '\\documentclass)')
+    else:
+        line = f"main = {json.dumps(main, ensure_ascii=False)}"
+        line += " " * max(1, 35 - len(line)) + "# the file with \\documentclass"
+    return "\n".join([
+        'reader = "latex-documents"', line,
+        '# split = "auto"                   # what one item is: auto | file | chapter | section',
+        '# notes = ["todo"]                 # note markers: command names, or '
+        '"textcolor:<colour>"'])
+
+
+def render_config(title: str, fmt: str = "markdown", main: str | None = None) -> str:
     # A JSON string literal is a valid TOML basic string for any title.
+    source = latex_source(main) if fmt == "latex" else MARKDOWN_SOURCE
+    cite = ("\\label{fig:<id>} in the figure environment" if fmt == "latex"
+            else "**Figure <id>**")
     return (_template("config.toml").replace("{{name}}", NAME)
-            .replace("{{title}}", json.dumps(title, ensure_ascii=False)))
+            .replace("{{title}}", json.dumps(title, ensure_ascii=False))
+            .replace("{{reviewer_source}}", source)
+            .replace("{{figure_cite}}", cite))
+
+
+def source_format(ctx) -> str:
+    """"latex" when the reviewer reads LaTeX, else "markdown" (P4 spec §7)."""
+    reviewer = ctx.modules.get("reviewer")
+    reader_ = getattr(reviewer, "reader", None)
+    return getattr(reader_, "source_format", "markdown")
 
 
 def _rel(ctx, path: Path) -> str:
@@ -30,13 +61,18 @@
     "1. Save it as SVG and as PNG, side by side, with the same name, so a person can edit the SVG\n"
     "   without asking for a regeneration.\n"
     "2. Reference it from the document's figure list by a path under one of the file roots.")
+LEGACY_FIGURE_ACTION_LATEX = LEGACY_FIGURE_ACTION.replace(
+    "2. Reference it from the document's figure list by a path under one of the file roots.",
+    "2. Include it with `\\includegraphics` from a path under one of the file roots.")
 
 
 def _figure_actions(ctx, agent: str) -> str:
     module = ctx.modules.get("figures")
+    latex = source_format(ctx) == "latex"
     if module is None:
-        return LEGACY_FIGURE_ACTION
-    return (_template("agent-guide-figures.md")
+        return LEGACY_FIGURE_ACTION_LATEX if latex else LEGACY_FIGURE_ACTION
+    name = "agent-guide-figures-latex.md" if latex else "agent-guide-figures.md"
+    return (_template(name)
             .replace("{{name}}", NAME)
             .replace("{{agent}}", agent)
             .replace("{{manifest}}", getattr(module, "manifest_rel", None) or "the manifest")
@@ -76,6 +112,30 @@
     return {"session": session, "commands": commands, "actions": actions}
 
 
+def _documents_section(ctx) -> str:
+    """The guide's "Documents" section: LaTeX only (P4 spec §10)."""
+    if source_format(ctx) != "latex":
+        return ""
+    reader_ = ctx.modules["reviewer"].reader
+    markers = []
+    for note in getattr(reader_, "notes", []):
+        if note.startswith("textcolor:"):
+            markers.append(f"`\\textcolor{{{note.split(':', 1)[1]}}}{{…}}`")
+        else:
+            markers.append(f"`\\{note}{{…}}`")
+    lines = ["## Documents", "",
+             f"The documents are LaTeX, rendered for review; {NAME} never compiles them.", "",
+             "- Numbers (sections, figures, tables, equations) come from the last compile's",
+             "  `.aux` when it is newer than every source file; otherwise they are computed.",
+             "  Recompile to refresh them."]
+    if markers:
+        lines.append(f"- Note markers ({', '.join(markers)}) are highlighted, with a count per "
+                     "item.")
+    lines.append(f"- What {NAME} cannot render shows as source, and `python -m {NAME} check` "
+                 "lists it.")
+    return "\n".join(lines) + "\n\n"
+
+
 def render_agent_guide(ctx) -> str:
     cfg = ctx.config
     agents = [p for p in cfg.people.values() if p.role == "agent"]
@@ -88,8 +148,11 @@
     for name, path in ctx.roots.items():
         rows.append(f"| File root `{name}`, served at `/files/{name}/` | `{_rel(ctx, path)}` |")
     for module in ctx.modules.values():
+        guide_rows = getattr(getattr(module, "reader", None), "guide_rows", None)
         documents = module.options.get("documents")
-        if isinstance(documents, str):
+        if guide_rows is not None:
+            rows.extend(f"| {module.title}: {label} | {value} |" for label, value in guide_rows())
+        elif isinstance(documents, str):
             rows.append(f"| {module.title}: documents | `{documents}` |")
         records = getattr(module, "records_dir", None)
         if isinstance(records, str):
@@ -109,6 +172,7 @@
             .replace("{{checkpoint_commands}}", parts["commands"])
             .replace("{{checkpoint_actions}}", parts["actions"])
             .replace("{{figure_actions}}", _figure_actions(ctx, agent))
+            .replace("{{documents}}", _documents_section(ctx))
             .replace("{{name}}", NAME)
             .replace("{{title}}", cfg.title)
             .replace("{{people}}", people)
```

Change `src/lectern/cli.py`:

```diff
--- a/src/lectern/cli.py
+++ b/src/lectern/cli.py
@@ -4,6 +4,7 @@
 import argparse
 import io
 import json
+import re
 import sys
 from pathlib import Path
 
@@ -340,6 +341,19 @@
     p.set_defaults(func=cmd_checkpoint_applied)
 
 
+def find_main(root: Path):
+    """The only *.tex file directly in `root` that has an uncommented \\documentclass, or None."""
+    found = []
+    for path in sorted(root.glob("*.tex")):
+        try:
+            text = path.read_text(encoding="utf-8", errors="replace")
+        except OSError:
+            continue
+        if re.search(r"^[^%\n]*\\documentclass", text, re.MULTILINE):
+            found.append(path.name)
+    return found[0] if len(found) == 1 else None
+
+
 def cmd_init(args) -> int:
     from .config import AGENT_GUIDE_FILENAME, CONFIG_FILENAME
     from .guide import render_agent_guide, render_config
@@ -350,7 +364,14 @@
     if config.exists():
         print(f"{CONFIG_FILENAME} exists; left unchanged")
     else:
-        config.write_text(render_config(root.resolve().name), encoding="utf-8", newline="\n")
+        main = args.main
+        if args.format == "latex" and main is None:
+            main = find_main(root)
+            if main is None:
+                print("no single *.tex file with \\documentclass here; set main in "
+                      f"{CONFIG_FILENAME}")
+        config.write_text(render_config(root.resolve().name, args.format, main),
+                          encoding="utf-8", newline="\n")
         print(f"wrote {CONFIG_FILENAME}")
     guide = root / AGENT_GUIDE_FILENAME
     if guide.exists():
@@ -371,6 +392,10 @@
 
     p = sub.add_parser("init", help=f"write {NAME}.toml and the agent guide "
                                      "(never overwrites)")
+    p.add_argument("--format", choices=("markdown", "latex"), default="markdown",
+                   help="what the documents are written in (default: markdown)")
+    p.add_argument("--main", help="LaTeX: the main file, relative to the project (default: the "
+                                  "only *.tex file here with \\documentclass)")
     p.set_defaults(func=cmd_init)
 
     p = sub.add_parser("serve", help="run the local server on 127.0.0.1")
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest -q`
Expected: all pass; `tests/test_init.py` (the markdown init) unchanged and green.

- [ ] **Step 6: Commit**

```bash
git add src/lectern tests/test_init_latex.py
git commit -m "init --format latex, a LaTeX starter config, the guide's Documents section"
```

---

### Task 10: The browser check, and acceptance on the reference project

**Files:**
- Change: `tests/browser/run_check.py`, `tests/browser/check.js`

**Interfaces:**
- `run_check.py`: `--example markdown|latex` (default `markdown`; the LaTeX example's primary and
  secondary items are `results` and `method`); `--config FILE` (that config replaces the project's
  own in the throwaway copy, and the original project is never written; roots still resolve
  against the original); `--primary`/`--secondary` default per example.
- `check.js`:
  - the P4 checks run when any reviewer block carries source lines: (4a) every block's
    `blockText()` on the page equals the server's `text`; (4b) a selection in a figure caption
    opens a draft on that caption's pid; (4c) a double-click on a display equation opens a draft on
    its pid; (4d) clicking a reference scrolls to its target and flashes it, and the URL follows;
    (4e) the first panels slot shows one tile per API panel with the API's letters, the contents'
    notes counts match the badges, and the home page shows a notes badge. They open and cancel
    drafts; they never save.
  - robustness (spec §17.8): `__rc.settle(pane)` waits until a pane's scroll position has held for
    300 ms (at most 5 s) and replaces the fixed waits of (c) and (p); (t) returns
    `{skip: ...}` when no item has an owner, and the runner prints `SKIP`; (i) asks the panel for a
    scroll position it can hold.

- [ ] **Step 1: Implement**

Change `tests/browser/run_check.py`:

```diff
--- a/tests/browser/run_check.py
+++ b/tests/browser/run_check.py
@@ -2,13 +2,14 @@
 """End-to-end browser check of the reviewer view, the shared thread panel, the home page and
 (when the project enables them) the checkpoint views and the figures views.
 
-    python tests/browser/run_check.py [--out DIR] [--keep]
+    python tests/browser/run_check.py [--example markdown|latex] [--out DIR] [--keep]
     python tests/browser/run_check.py --project DIR --copy PATH [PATH ...] \\
-        --primary ID --secondary ID
+        --primary ID --secondary ID [--config FILE]
 
 Copies a project into a temp directory -- by default the example project, whole; with
 --project, its config plus the --copy paths, with every [roots] entry still pointing at the
-original project so figures resolve -- adds synthetic anchored threads to two reviewer items,
+original project so figures resolve; with --config, that file instead of the project's own
+config (for a project that has none) -- adds synthetic anchored threads to two reviewer items,
 serves the copy on 127.0.0.1 and drives headless Edge/Chrome through check.js. Never writes to
 the original project. Needs node 22+ and Edge or Chrome (CHECK_BROWSER overrides the path).
 """
@@ -29,6 +30,8 @@
 
 HERE = Path(__file__).resolve().parent
 EXAMPLE = HERE.parent / "fixtures" / "example-project"
+EXAMPLES = {"markdown": (EXAMPLE, "03", "02"),
+            "latex": (HERE.parent / "fixtures" / "example-latex-project", "results", "method")}
 
 # Plain prose only: rendered math contributes no text in the browser.
 SAFE_QUOTE = re.compile(r"[A-Za-z0-9 ,.;:()'-]{40}")
@@ -83,12 +86,16 @@
                               verdict="approved")
 
 
-def copy_project(source: Path, dest: Path, paths):
+def copy_project(source: Path, dest: Path, paths, config=None):
+    """Copy the project (or only `paths` of it) to `dest`. `config` replaces the project's own
+    config file in the copy; the original is never written."""
+    config = Path(config) if config else source / CONFIG_FILENAME
     if paths is None:
         shutil.copytree(source, dest)
+        shutil.copy2(config, dest / CONFIG_FILENAME)
         return None
     dest.mkdir(parents=True)
-    shutil.copy2(source / CONFIG_FILENAME, dest / CONFIG_FILENAME)
+    shutil.copy2(config, dest / CONFIG_FILENAME)
     for rel in paths:
         src = source / rel
         if src.is_dir():
@@ -96,16 +103,23 @@
         else:
             (dest / rel).parent.mkdir(parents=True, exist_ok=True)
             shutil.copy2(src, dest / rel)
-    return dict(load_config(source / CONFIG_FILENAME).roots)
+    # Roots resolve against the original project, wherever the config came from.
+    roots = load_config(dest / CONFIG_FILENAME).roots
+    return {name: source / path.relative_to(dest) for name, path in roots.items()}
 
 
 def main(argv=None) -> int:
     ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
-    ap.add_argument("--project", type=Path, help="project to check (default: the example project)")
+    ap.add_argument("--project", type=Path, help="project to check (default: an example project)")
+    ap.add_argument("--example", choices=sorted(EXAMPLES), default="markdown",
+                    help="which example project, without --project (default: markdown)")
     ap.add_argument("--copy", nargs="+", default=None,
                     help="paths under --project to copy (default: the whole project)")
-    ap.add_argument("--primary", default="03")
-    ap.add_argument("--secondary", default="02")
+    ap.add_argument("--config", type=Path, default=None,
+                    help="use this config instead of the project's own (it is not written "
+                         "into the project)")
+    ap.add_argument("--primary", default=None)
+    ap.add_argument("--secondary", default=None)
     ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "lectern-browser-check"),
                     help="screenshot directory (default: %(default)s)")
     ap.add_argument("--keep", action="store_true", help="keep the throwaway project")
@@ -113,12 +127,15 @@
     if shutil.which("node") is None:
         print("node is not on PATH")
         return 2
-    source = (args.project or EXAMPLE).resolve()
+    example, primary, secondary = EXAMPLES[args.example]
+    source = (args.project or example).resolve()
+    args.primary = args.primary or primary
+    args.secondary = args.secondary or secondary
     tmp = Path(tempfile.mkdtemp(prefix="lectern-check-"))
     srv = None
     try:
         project = tmp / "project"
-        roots_override = copy_project(source, project, args.copy)
+        roots_override = copy_project(source, project, args.copy, args.config)
         ctx = load_context(project, roots_override=roots_override)
         build_threads(ctx, args.primary, args.secondary)
         srv = make_server(ctx, port=0)
```

Change `tests/browser/check.js`:

```diff
--- a/tests/browser/check.js
+++ b/tests/browser/check.js
@@ -46,6 +46,12 @@
           unclaimed images                                   (3a-3e: only when the project
      (3e) a figure's own page: columns, fields, its thread group   enables the figures module)
      (3f) the home page has the figures card
+     (4a) every block's text on the page is the server's text      (4a-4e: only when the
+     (4b) a selection in a figure caption comments on that caption    reviewer reads LaTeX)
+     (4c) a double-click on an equation opens a draft on that equation
+     (4d) clicking a reference scrolls to its target and flashes it
+     (4e) subfigures show as lettered panels; note counts show in the contents and on the
+          home page
      (g) under 1100 px: one column, a card click scrolls the window
      (no uncaught page errors: reviewer, home, list and record pages)
 
@@ -257,6 +263,15 @@
   group(id) { return document.querySelector('.thread-group[data-address="reviewer/' + id + '"]'); },
   anchorOf(card) { try { return JSON.parse(card.dataset.anchor || '{}') || {}; } catch (e) { return {}; } },
   reset() { getSelection().removeAllRanges(); document.getElementById('expand-all').click(); },
+  // Smooth scrolling over a long document (tens of thousands of px) takes longer than a fixed
+  // wait: settle until the pane's position has held still for 300 ms (at most 5 s).
+  async settle(pane) {
+    let last = -1, still = 0;
+    for (let i = 0; i < 100 && still < 6; i++) {
+      await new Promise(r => setTimeout(r, 50));
+      if (pane.scrollTop === last) still++; else { still = 0; last = pane.scrollTop; }
+    }
+  },
 };
 window.__cp = {
   async until(fn, ms) {
@@ -305,6 +320,8 @@
     head.scrollIntoView({ block: 'center' }); await sleep(200);
     const doc = document.querySelector('.reviewer .doc');
     const owner = head.querySelector('.owner');
+    if (!document.querySelector('.item-head .owner'))
+      return { skip: 'no item in this project has an owner in its meta' };
     const detail = {
       ownerTextLength: owner ? owner.textContent.trim().length : 0,
       ownerOverflow: owner ? owner.scrollWidth - owner.clientWidth : null,
@@ -357,7 +374,7 @@
     const gutBefore = gut.scrollTop;
     card.querySelector('.thread-head').click(); await sleep(450);
     const flashed = hl.classList.contains('flash');
-    await sleep(900);
+    await __rc.settle(doc);
     const f = frac(doc, hl);
     const detail = { flashed, frac: +f.toFixed(2), gutMoved: Math.abs(gut.scrollTop - gutBefore) >= 2 };
     return { ok: flashed && f > 0.3 && f < 0.7 && !detail.gutMoved, detail };
@@ -650,7 +667,7 @@
     await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: setup.x, y: setup.y, button: 'left', buttons: 0, clickCount: 1 });
     await sleep(450);
     const flashed = await evaluate(cdp, `__rc.hlsOf(window.__rcCard)[0].classList.contains('flash')`);
-    await sleep(900);
+    await evaluate(cdp, `__rc.settle(__rc.doc)`);
     const res = await evaluate(cdp, `(() => {
       const { doc, gut, frac, hlsOf } = __rc;
       const f = frac(doc, hlsOf(window.__rcCard)[0]);
@@ -673,7 +690,10 @@
       const { doc, gut } = __rc;
       if (${withItemInUrl}) history.replaceState(null, '', location.pathname + location.search + '#/reviewer/' + ${S});
       const toc = document.querySelector('nav.toc');
-      doc.scrollTop = 3000; gut.scrollTop = 1500; if (toc) toc.scrollTop = 0;
+      // A short panel (few threads) cannot hold 1500 px; ask for one it can hold.
+      doc.scrollTop = 3000;
+      gut.scrollTop = Math.min(1500, Math.floor((gut.scrollHeight - gut.clientHeight) / 2));
+      if (toc) toc.scrollTop = 0;
       return { doc: doc.scrollTop, gut: gut.scrollTop, toc: toc ? toc.scrollTop : null, hash: location.hash };
     })()`);
     await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
@@ -1675,6 +1695,129 @@
   }
 }
 
+/* ---- P4: LaTeX documents ----
+   Run when the reviewer's blocks carry source lines (a LaTeX reader). They open drafts and
+   cancel them; they never save. */
+
+async function latexProject(cdp) {
+  return evaluate(cdp, `(async () => {
+    for (const s of await (await fetch('/api/reviewer/items')).json()) {
+      const item = await (await fetch('/api/reviewer/items/' + encodeURIComponent(s.id))).json();
+      if (item.blocks.some(b => b.source && b.source.line_start)) return true;
+    }
+    return false;
+  })()`);
+}
+
+async function checkLatex(cdp, report) {
+  const checks = [
+    ['(4a) every block\'s text on the page is the server\'s text', `(async () => {
+      const { blockText } = await import('/web/text.js');
+      const bad = []; let n = 0;
+      for (const s of await (await fetch('/api/reviewer/items')).json()) {
+        const item = await (await fetch('/api/reviewer/items/' + encodeURIComponent(s.id))).json();
+        for (const b of item.blocks) {
+          const el = document.querySelector('[data-pid="' + CSS.escape(b.pid) + '"]');
+          if (!el) { bad.push({ pid: b.pid, missing: true }); continue; }
+          n++;
+          const got = blockText(el).text;
+          if (got !== b.text) bad.push({ pid: b.pid, got: got.slice(0, 80), want: b.text.slice(0, 80) });
+        }
+      }
+      return { ok: n >= 20 && bad.length === 0, detail: { blocks: n, bad: bad.slice(0, 5) } };
+    })()`],
+    ['(4b) a selection in a figure caption comments on that caption', `(async () => {
+      const { gut, sleep } = __rc; __rc.reset(); await sleep(200);
+      const cap = [...document.querySelectorAll('.figure span.caption-text[data-pid]')]
+        .find(c => [...c.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim().length > 12));
+      if (!cap) return { ok: false, detail: 'no figure caption with plain text' };
+      cap.scrollIntoView({ block: 'center' }); await sleep(200);
+      const tn = [...cap.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 12);
+      const r = document.createRange(); r.setStart(tn, 0); r.setEnd(tn, 10);
+      getSelection().removeAllRanges(); getSelection().addRange(r);
+      document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
+      const btn = document.getElementById('comment-button');
+      const btnShown = !btn.hidden;
+      btn.click(); await sleep(600);
+      const draft = gut.querySelector('.thread.draft');
+      const sec = cap.closest('section.doc-item');
+      const detail = { btnShown, draft: !!draft, pid: draft && draft.dataset.targetPid,
+                       want: cap.dataset.pid, address: draft && draft.dataset.address };
+      if (draft) draft.querySelector('.cancel').click();          // NEVER Save
+      await sleep(100);
+      return { ok: btnShown && !!draft && detail.pid === cap.dataset.pid &&
+                   detail.address === sec.dataset.address && !gut.querySelector('.thread.draft'),
+               detail };
+    })()`],
+    ['(4c) a double-click on an equation opens a draft on that equation', `(async () => {
+      const { gut, sleep } = __rc; __rc.reset(); await sleep(200);
+      const eq = document.querySelector('.prose .equation[data-pid]');
+      if (!eq) return { ok: false, detail: 'no display equation' };
+      eq.scrollIntoView({ block: 'center' }); await sleep(200);
+      eq.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
+      const draft = await __cp.until(() => gut.querySelector('.thread.draft'));
+      const detail = { draft: !!draft, pid: draft && draft.dataset.targetPid, want: eq.dataset.pid };
+      if (draft) draft.querySelector('.cancel').click();          // NEVER Save
+      await sleep(100);
+      return { ok: !!draft && detail.pid === eq.dataset.pid, detail };
+    })()`],
+    ['(4d) clicking a reference scrolls to its target and flashes it', `(async () => {
+      const { doc, sleep, visibleIn } = __rc; __rc.reset(); await sleep(200);
+      const a = document.querySelector('a.ref[data-target-pid]');
+      if (!a) return { ok: false, detail: 'no resolved reference to a block' };
+      const target = document.querySelector('[data-pid="' + CSS.escape(a.dataset.targetPid) + '"]');
+      a.scrollIntoView({ block: 'center' }); await sleep(200);
+      doc.scrollTop = doc.scrollHeight; await sleep(300);
+      a.click(); await sleep(150);
+      const flashed = target.classList.contains('flash');
+      await __rc.settle(doc);
+      const detail = { flashed, visible: visibleIn(doc, target), hash: location.hash,
+                       href: a.getAttribute('href') };
+      return { ok: flashed && detail.visible && detail.hash === detail.href, detail };
+    })()`],
+    ['(4e) subfigures show as lettered panels; note counts show in the contents', `(async () => {
+      const panels = document.querySelector('figure.panels');
+      if (!panels) return { ok: false, detail: 'no panels slot' };
+      const sec = panels.closest('section.doc-item');
+      const owner = await (await fetch('/api/reviewer/items/' + encodeURIComponent(sec.dataset.item))).json();
+      const slot = owner.figures.find(f => f.fid === panels.dataset.fid);
+      const tiles = panels.querySelectorAll('.panel').length;
+      const letters = [...panels.querySelectorAll('.panel figcaption')]
+        .map(c => (/^\\(([a-z])\\)/.exec(c.textContent) || [])[1]).filter(Boolean);
+      const wantLetters = slot.panels.map(p => p.letter).filter(Boolean);
+      const items = await (await fetch('/api/reviewer/items')).json();
+      const want = items.map(s => (s.badges.find(b => b.kind === 'notes') || {}).count || 0);
+      const got = items.map(s => {
+        const n = document.querySelector('.toc a[data-item="' + s.id + '"] .count.notes');
+        return n ? +n.textContent : 0;
+      });
+      const detail = { tiles, panels: slot.panels.length, letters, wantLetters, want, got };
+      return { ok: tiles === slot.panels.length &&
+                   JSON.stringify(letters) === JSON.stringify(wantLetters) &&
+                   want.some(Boolean) && JSON.stringify(got) === JSON.stringify(want), detail };
+    })()`],
+  ];
+  await go(cdp, '#/reviewer');
+  await ensureSettled(cdp);
+  for (const [name, expr] of checks) {
+    let res;
+    try { res = await evaluate(cdp, expr); } catch (e) { res = { ok: false, detail: String(e) }; }
+    report(name, res);
+  }
+  await shot(cdp, '4-latex.png');
+  const name = '(4e) note counts show on the home page';
+  try {
+    await go(cdp, '#/');
+    const res = await evaluate(cdp, `(async () => {
+      const row = await __cp.until(() => document.querySelector('.card .count[data-kind="notes"]'));
+      return { ok: !!row && row.title === 'notes', detail: { found: !!row } };
+    })()`);
+    report(name, res);
+  } catch (e) {
+    report(name, { ok: false, detail: String(e) });
+  }
+}
+
 (async () => {
   fs.mkdirSync(outDir, { recursive: true });
   const { proc, profile, wsUrl } = await launch();
@@ -1687,6 +1830,7 @@
   const run = async ([name, expr, after]) => {
     let res;
     try { res = await evaluate(cdp, expr); } catch (e) { res = { ok: false, detail: String(e) }; }
+    if (res && res.skip) { console.log('SKIP  ' + name + '  ' + res.skip); return; }
     report(name, res);
     if (after) await shot(cdp, after);
   };
@@ -1740,6 +1884,12 @@
     } else {
       console.log('SKIP  (3a)-(3f) the figures module is not enabled in this project');
     }
+    // P4: LaTeX documents, where the reviewer reads them.
+    if (await latexProject(cdp)) {
+      await checkLatex(cdp, report);
+    } else {
+      console.log('SKIP  (4a)-(4e) the reviewer reads no LaTeX in this project');
+    }
     // Back to the reviewer, freshly loaded, for the dark screenshot and the narrow check.
     await go(cdp, '#/reviewer');
     await ensureSettled(cdp);
```

Run: `node --check tests/browser/check.js`
Expected: no output (the file parses).

- [ ] **Step 2: Run the browser check on both example projects**

Run: `python tests/browser/run_check.py`
Expected: ends `OK`, with `SKIP  (4a)-(4e) the reviewer reads no LaTeX in this project`.

Run: `python tests/browser/run_check.py --example latex`
Expected: ends `OK`; (4a)–(4e) all `PASS`; `SKIP  (2b)-(2h)` (the LaTeX example has no
checkpoints module).

- [ ] **Step 3: Acceptance on the reference project**

The reference project (a real report-class thesis) is named only in the owner's `CLAUDE.local.md`,
with its path, the config to use (saved outside both repositories) and the expected results. It has
no `lectern.toml`; never write one into it. Run, with the path and config from there:

```bash
python tests/browser/run_check.py --project <reference project> --config <its config> \
    --primary chapter3 --secondary chapter2
```

Expected: ends `OK`, with (t), (2b)–(2h) and (3a)–(3f) skipped (no owner meta, no checkpoints, no
figures module). Then check it from a throwaway copy:

```bash
TMP=$(mktemp -d) && cp -r <reference project>/. "$TMP" && cp <its config> "$TMP/lectern.toml"
(cd "$TMP" && python -m lectern check); rm -rf "$TMP"
```

Expected: only genuine problems in the thesis itself, each verified by hand against its source
(at planning time: three, listed in `CLAUDE.local.md`). Confirm the reference project's directory
holds no new file afterwards.

- [ ] **Step 4: The adopting project's parity check**

Run the markdown adopting project's parity check as `CLAUDE.local.md` describes (a throwaway copy
of its real content). At planning time six of its checks ((2h), (2d), (3a)–(3e)) failed on `main`
already, because its content has no proposed decision and no placed manifest figure
(`docs/backlog.md`). Expected: the same result as on `main`, no new failure.

- [ ] **Step 5: Commit**

```bash
git add tests/browser
git commit -m "Browser check: the LaTeX example, --config, checks 4a-4e, settle instead of fixed waits"
```

---

### Task 11: Documentation

**Files:**
- Change: `docs/api.md`, `README.md`, `docs/backlog.md`, `AGENTS.md`

- [ ] **Step 1: The API reference and the README**

Change `docs/api.md`:

````diff
--- a/docs/api.md
+++ b/docs/api.md
@@ -19,15 +19,19 @@
 | `GET /api/project` | `{name, title, reviewer, people: [{key, name, role}], modules: [{name, title}]}` |
 | `GET /api/status` | who owes what: `{people: [{key, name, role, owes: [{kind, what, address, count?, n?}]}]}` |
 | `GET /api/home` | `{status, cards: [card]}`: the status above plus one card per enabled module that has one, in nav order |
-| `GET /api/<module>/items` | `[{address, module, id, title, status?, date?, stub?, badges: []}]` |
-| `GET /api/<module>/items/<id>` | the module's item (reviewer: `{address, module, id, title, stub, source, meta: {status, touched, owner, links: [{label, href}]}, blocks: [{pid, tag, html, text}], figures: [...]}`) |
+| `GET /api/<module>/items` | `[{address, module, id, title, status?, date?, stub?, badges: []}]` (badge kinds: `open-threads`, `pending-decisions`, `notes`) |
+| `GET /api/<module>/items/<id>` | the module's item (reviewer: `{address, module, id, title, stub, source, meta: {status, touched, owner, links: [{label, href}]}, blocks: [{pid, tag, html, text, source?, in_figure?}], figures: [...]}`; see "LaTeX documents" for `source`, `in_figure` and the LaTeX slots) |
 | `GET /api/threads?target=A&target=B&waiting_on=P&state=open\|resolved\|all` | `{threads: [Thread], targets: [{address, file, sha}]}` (no `target`: every item of every module) |
 | `GET /files/<root>/<path>` | a file inside a configured root (containment checked after resolving links) |
 | `GET /`, `/web/...`, `/modules/<name>/...` | the shell and module assets |
 
 Thread: `{thread_id, address, index, header, anchor, entries: [{speaker, text, verdict?}],
-state, archived, pending, waiting_on: [person], file, sha}`. `thread_id` is `module/item#N`
-for live threads and `module/item#aN` for archived (read-only) ones.
+state, archived, pending, waiting_on: [person], file, sha, source}`. `thread_id` is
+`module/item#N` for live threads and `module/item#aN` for archived (read-only) ones. `source` is
+where the thread points in the sources now, `{path, line_start, line_end}`, or null for a module
+that cannot say: the reviewer resolves the anchor against the current blocks (the block its quote
+is found in, else the block its pid names, else the whole item). Markdown documents give their
+file with null lines; a LaTeX block gives its lines.
 
 ## Writes
 
@@ -91,7 +95,8 @@
 ## Figures
 
 The `figures` module reads a manifest of the project's figures (format:
-`docs/specs/2026-09-26-p3-figures-design.md` §2), cited from documents as `**Figure <id>**`.
+`docs/specs/2026-09-26-p3-figures-design.md` §2), cited from markdown documents as
+`**Figure <id>**` and from LaTeX ones by `\label{fig:<id>}` in the figure environment.
 `GET /api/figures/items` lists summary items; `GET /api/figures/items/<id>` returns the full item.
 
 **Resolved image:** `{root, path, note, note_html, name, src | null, svg_src | null,
@@ -103,7 +108,8 @@
 **Summary item:**
 
 ```
-{address, module: "figures", id, title, status, key, used_in: [{address, title, number}],
+{address, module: "figures", id, title, status, key,
+ used_in: [{address, title, number, order, strict}],
  thumb: {reference: image | null, current: image | null}, problems: n, badges}
 ```
 
@@ -115,15 +121,46 @@
  reference: [image], candidates: [image], final: image | null,
  current: {mode: "final" | "candidates" | "to-make", images: [image]},
  made_by, to_make, notes,            # rendered html strings, or null
- used_in: [{address, title, number}], problems: [str]}
-```
-
-`used_in` is derived, never written: the reviewer module (when enabled) reports which documents'
-figure lists cite each id, with the slot number there.
+ used_in: [{address, title, number, order, strict}], problems: [str]}
+```
+
+`used_in` is derived, never written: the reviewer module (when enabled) reports which documents
+cite each id, with the figure's number there (an integer for markdown, a string such as `"3.2"`
+for LaTeX) and its `order` among the document's figures. A `strict` use (markdown
+`**Figure <id>**`) of an id the manifest lacks is a `check` problem; a LaTeX label that is not a
+manifest id is normal.
 
 | Request | Returns |
 |---|---|
 | `GET /api/figures/unclaimed` | `{groups: [{dir, images: [image]}], truncated: bool}`: every image under the module's configured `scan` directories that no manifest path names, grouped by directory (computed on request, not cached; stops after listing 5000 unclaimed images, with `truncated: true` past the cap) |
+
+## LaTeX documents
+
+With `reader = "latex-documents"` (spec `docs/specs/2026-10-05-p4-latex-documents-design.md`), the
+reviewer's item has the same shape, with these additions:
+
+- **Blocks** carry `source: {path, line_start, line_end}` (project-relative path; 1-based,
+  inclusive lines) and, for a figure caption, `in_figure: <fid>` (the view draws the caption inside
+  its figure, not on its own). `text` is what the browser's text layer reads: rendered math
+  contributes nothing.
+- **References** in block HTML are `<a class="ref" href="#/reviewer/<item>"
+  data-target-pid|data-target-fid="…">3.2</a>`; an unresolved one is
+  `<span class="ref unresolved">??</span>`. Citations are `<span class="cite" data-key="k1,k2"
+  title="Surname et al. (Year). Title.">[k1, k2]</span>` (`cite missing` for a key in no .bib).
+- **Figure slots** of a LaTeX document carry `number` (a string, `"3.2 (continued)"` for a
+  continued float, null for a figure without a caption), `order`, `caption_pid`, `at_start`
+  (drawn before the item's first block) and `source`. Besides the existing kinds a slot may be
+  `panels`:
+
+```
+{fid, number, kind: "panels", kind_of: "figure", caption_html, caption_pid, after_pid, at_start,
+ order, source, panels: [{letter | null, src | null, name, wanted, caption_html | null,
+                          error | null, href | null}]}
+```
+
+  A panel with no `src` is shown as an error tile; `href`, when set, links a file the browser
+  cannot show inline (a PDF).
+- **Item summaries** carry a `{kind: "notes", count}` badge for the note markers in the item.
 
 ## CLI
 
@@ -132,10 +169,10 @@
 
 | Command | Does |
 |---|---|
-| `lectern init` | write `lectern.toml` and `LECTERN.md` if absent; never overwrites |
+| `lectern init [--format markdown\|latex] [--main FILE]` | write `lectern.toml` and `LECTERN.md` if absent; never overwrites. `--format latex` writes a LaTeX reviewer (`--main`: the main file; default: the only `*.tex` file there with `\documentclass`) |
 | `lectern serve [--port N] [--open]` | run the server (default port 8765) |
 | `lectern check` | validate config, readers, paths and links; exit 1 on problems |
-| `lectern threads [--target A]... [--waiting-on P] [--state S] [--json]` | list threads; `--json` prints the API object |
+| `lectern threads [--target A]... [--waiting-on P] [--state S] [--json]` | list threads; `--json` prints the API object; the text output adds `at <path>[:<lines>]` under each thread with a source |
 | `lectern reply THREAD_ID --as P [--text T] [--verdict approved\|rejected] [--sha SHA] [--json]` | reply or give a verdict |
 | `lectern comment ADDRESS --as P --text T [--pid PID [--quote Q]] [--header H] [--sha SHA] [--json]` | start a thread |
 | `lectern status [--json]` | who owes what (`--json`: the `/api/status` object) |
````

Change `README.md`:

```diff
--- a/README.md
+++ b/README.md
@@ -9,15 +9,22 @@
 acknowledges it and approves or rejects each proposed decision; `lectern status` tells an agent
 what it owes as a result.
 
+Documents are markdown or LaTeX. For LaTeX, `lectern init --format latex` points the reviewer at
+the main file; lectern renders it for review (it never compiles), numbers headings, figures,
+tables and equations (from the last compile's `.aux` when it is up to date), resolves references
+and citations, and tells an agent which source lines a comment is about.
+
 A project can also enable a `figures` module: a manifest of the project's figures (a reference
-image, candidates, and a final pick), cited from documents as `**Figure <id>**`. Comments on a
-figure are threads like any other; an agent updates the manifest, never the images themselves.
+image, candidates, and a final pick), cited from documents as `**Figure <id>**` (markdown) or by
+`\label{fig:<id>}` (LaTeX). Comments on a figure are threads like any other; an agent updates the
+manifest, never the images themselves.
 
 ## Quick start
 
     pip install -e <path-to-lectern>
     cd <your project>
-    python -m lectern init        # writes lectern.toml and LECTERN.md (never overwrites)
+    python -m lectern init        # writes lectern.toml and LECTERN.md (never overwrites);
+                                  # --format latex for a LaTeX project
     python -m lectern check       # validates the config, readers and paths
     python -m lectern serve --open
 
```

- [ ] **Step 2: The backlog**

Change `docs/backlog.md` (a new section at the top, newest phase first):

```diff
--- a/docs/backlog.md
+++ b/docs/backlog.md
@@ -2,6 +2,34 @@
 
 Known follow-ups from the P1 reviews, not yet scheduled. Newest phase first. Each item names where the
 problem is and the proposed fix. Promote an item into a phase plan when it is picked up.
+
+## From P4 LaTeX documents (2026-10-05)
+
+### Deferred by the spec (§15)
+
+- **Source lines for markdown blocks.** A markdown thread's `source` gives its file only.
+- **Matching figures to manifest entries by graphics path**, not only by `\label{fig:<id>}`.
+- **`\import`, `\subimport`, `\subfile`, and the unbraced `\input file`.**
+- **Theorem-like environments declared by `\newtheorem`**, with their numbers; they render as
+  unknown environments (labelled boxes) meanwhile.
+- **Commentable subfigure captions** (a figure's own caption is commentable; a subcaption is not).
+- **Citation text in a bibliography style** (author–year) instead of keys; reading `.bbl` files.
+- **SyncTeX, or a PDF pane.**
+
+### Found while planning
+
+- **Text inside a figure environment is dropped** with a check note (spec §5.1), so a "figure"
+  that is a tabular or a quotation shows nothing. Render a figure body that holds no
+  `\includegraphics` as a block inside the slot.
+- **A user environment that wraps a float** (`\newenvironment{myfig}{\begin{figure}}{\end{figure}}`)
+  is not supported: the float's body is collected up to a literal `\end{figure}`, which never
+  comes, so the rest of that file is lost (and reported). Expand user environments before
+  collecting a float's body.
+- **The adopting project's browser parity check fails 6 content-dependent checks at HEAD**
+  ((2h), (2d), (3a)–(3e)): its content currently has no proposed decision and no placed manifest
+  figure. Make those checks skip, as (t) now does, when the project lacks what they need.
+- **`tests/test_http.py::test_write_guards` flaked once** (status `None`: the connection was
+  dropped) during the P4 prototype runs; it passed on every rerun.
 
 ## From P3 figures (2026-09-27)
 
```

- [ ] **Step 3: `AGENTS.md`**

Make these edits by hand (the file may carry unrelated edits, so no diff is given):

1. **Where things stand:** P4 (LaTeX documents) has shipped; P5 (`artifacts`) and P6 (the
   `questions` add-on, off by default) are next.
2. **Layout**, in the `modules/` bullet, after `reviewer/` (documents, math/cite protection,
   figure slots): add `reviewer/latex/` — the `latex-documents` reader: `lexer.py`, `macros.py`,
   `mathenv.py` (display math for KaTeX), `convert.py` (the engine), `handlers.py` (what each
   command and environment does), `tables.py`, `graphics.py`, `auxfile.py`, `bib.py`, `nodes.py`,
   `sources.py`, `reader.py`.
3. **Layout**, the `tests/` bullet: `tests/fixtures/example-latex-project/` is the LaTeX example
   project (the same invented study, as a report-class LaTeX project).
4. **Tests:** after `python tests/browser/run_check.py`, add the line
   `python tests/browser/run_check.py --example latex   # the LaTeX example, same rule`.
5. **Conventions**, two new bullets:
   - "Every `[data-pid]` element in the reviewer is a commentable block. Markup that points at a
     block uses `data-target-pid` / `data-target-fid`."
   - "Never name a file after a Windows device (`aux`, `con`, `prn`, `nul`, `com1`…, `lpt1`…, with
     any extension): git on Windows cannot index it."
6. **Adding a reader or a module:** add "A document reader may define `guide_rows()` (the agent
   guide's file-map rows) and `source_format` (`"latex"` selects the guide's LaTeX variants); the
   LaTeX reader's handler tables are its `COMMANDS` and `ENVIRONMENTS` class attributes, which a
   plugin subclass may extend."

- [ ] **Step 4: Check and commit**

Run: `python -m pytest -q`
Expected: all pass.

```bash
git add docs/api.md README.md docs/backlog.md AGENTS.md
git commit -m "Docs: LaTeX documents in the API reference, README, AGENTS.md and backlog"
```

---

## Final verification (after Task 11)

- [ ] `python -m pytest -q`: all pass.
- [ ] `python tests/browser/run_check.py` and `python tests/browser/run_check.py --example latex`:
  both end `OK`.
- [ ] No raw invisible characters anywhere in the new code:

```bash
python -c "import pathlib,unicodedata,sys; bad=[f'{p}:{i}' for d in ('src','tests') for p in pathlib.Path(d).rglob('*.py') for i,l in enumerate(p.read_text(encoding='utf-8').split(chr(10)),1) if any(ord(c)>127 and unicodedata.category(c) in ('Mn','Cf','Zs','Zl','Zp') for c in l)]; print(bad or 'clean'); sys.exit(1 if bad else 0)"
```

  Expected: `clean`.
- [ ] `python -m lectern check` from a copy of `tests/fixtures/example-latex-project` lists exactly
  the seven deliberate problems of `tests/test_latex_example.py`, and from a copy of
  `tests/fixtures/example-project` exactly what it listed before P4.
- [ ] The acceptance of Task 10, Step 3 passes on the reference project.
- [ ] `AGENTS.md`'s "Where things stand" says P4 has shipped; `docs/specs/2026-09-24-architecture.md`
  §13 already lists P4 as LaTeX documents.
- [ ] The branch is ready for review: `git log main..p4-latex --oneline` shows the eleven task
  commits.
