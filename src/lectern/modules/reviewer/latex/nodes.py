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
