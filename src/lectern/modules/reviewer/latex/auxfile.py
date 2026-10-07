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
    """({label: (number, page)}, [aux files named by \\@input]). A NUL reads as U+FFFD, as in
    the sources: the converter's placeholders are delimited by NULs."""
    text = text.replace("\x00", "\N{REPLACEMENT CHARACTER}")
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
