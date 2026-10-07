"""Small LaTeX projects in a temp directory, read with the `latex-documents` reader."""
from __future__ import annotations

import html.parser
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import lectern
from lectern.modules.reviewer.latex.reader import LatexDocuments

READER_ARGS = ("preamble", "cls", "files", "main_text")
CHILD = """\
import json, sys
from pathlib import Path
from types import SimpleNamespace
from lectern.modules.reviewer.latex.reader import LatexDocuments
root, options = json.loads(sys.argv[1])
rdr = LatexDocuments(SimpleNamespace(root=Path(root)), options, "modules.reviewer")
docs = [rdr.load(entry) for entry in rdr.entries()]
print(json.dumps({"check": rdr.check(), "documents": [
    {"id": d.id, "title": d.title,
     "blocks": [{"tag": b.tag, "html": b.html, "text": b.text, "source": b.source}
                for b in d.blocks]} for d in docs]}))
"""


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


def bounded(root, body: str = "", *, seconds: float = 30, **kwargs) -> dict:
    """Like reader(), but the project is parsed in a child process that is killed after
    `seconds`, so a parse that never ends fails the test instead of hanging the suite.
    {"check": [...], "documents": [{"id", "title", "blocks": [{"tag", "html", "text",
    "source"}]}]}"""
    reader(root, body, **kwargs)                   # writes the files
    options = {"main": "main.tex", **{k: v for k, v in kwargs.items() if k not in READER_ARGS}}
    return in_child(CHILD, json.dumps([str(root), options]), seconds=seconds)


def in_child(code: str, *args: str, seconds: float = 30):
    """What Python `code` prints as JSON, run with `args` in a child process that is killed
    after `seconds`: a parse that never ends fails the test instead of hanging the suite, and
    one that raises fails it with the child's traceback."""
    env = dict(os.environ)
    paths = [str(Path(lectern.__file__).resolve().parents[1]), env.get("PYTHONPATH", "")]
    env["PYTHONPATH"] = os.pathsep.join(p for p in paths if p)
    try:
        done = subprocess.run([sys.executable, "-c", code, *args], capture_output=True,
                              text=True, encoding="utf-8", env=env, timeout=seconds)
    except subprocess.TimeoutExpired:
        done = None
    if done is None:
        pytest.fail(f"the parse did not finish in {seconds} s")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


class _TagStack(html.parser.HTMLParser):
    VOID = {"area", "br", "col", "hr", "img", "input", "link", "meta", "source", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.errors = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
            return
        self.errors.append(f"</{tag}> while {self.stack[-3:]} are open")
        if tag in self.stack:            # carry on as if the elements inside it were closed
            while self.stack.pop() != tag:
                pass


def unbalanced(html_: str) -> list:
    """What is wrong with the nesting of `html_`'s tags: an end tag that does not close the
    innermost open element, and the elements still open at the end. [] when balanced (a browser
    would otherwise carry an open `<b>` into everything after it)."""
    parser = _TagStack()
    parser.feed(html_)
    parser.close()
    return parser.errors + [f"<{tag}> never closed" for tag in parser.stack]


def documents(rdr) -> list:
    return [rdr.load(entry) for entry in rdr.entries()]


def blocks(rdr) -> list:
    return [b for doc in documents(rdr) for b in doc.blocks]


def html(rdr) -> str:
    return "\n".join(b.html for b in blocks(rdr))


def text(rdr) -> str:
    return "\n".join(b.text for b in blocks(rdr))
