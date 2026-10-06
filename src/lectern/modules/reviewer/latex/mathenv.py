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
