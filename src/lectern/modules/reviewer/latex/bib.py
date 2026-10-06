"""BibTeX files -> {key: "Surname et al. (Year). Title."} for citation tooltips and the missing-key
check (P4 spec §4.7). Entries, @string macros and `#` concatenation are read; @comment and
@preamble are skipped; crossref is not followed."""
from __future__ import annotations

import re
import unicodedata

RE_ENTRY = re.compile(r"@\s*([A-Za-z]+)\s*([{(])")
RE_FIELD = re.compile(r"\s*([A-Za-z][A-Za-z0-9_:.+-]*)\s*=\s*")
RE_ACCENT = re.compile(r"\\([`'^\"~=.]|[uvHcrk](?![A-Za-z]))\s*\{?\s*([A-Za-z])\s*\}?")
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


def _stop(text: str) -> str:
    """Return text unchanged if it ends in `.`, `?`, or `!`, else add a period."""
    if text and text[-1] in ".?!":
        return text
    return text + "." if text else ""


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
    head = f"{who} ({year})." if who and year else (_stop(who) if who else
                                                    (f"({year})." if year else ""))
    return " ".join(p for p in (head, _stop(title) if title else "") if p)
