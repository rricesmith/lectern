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
