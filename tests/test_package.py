import re
import subprocess
import sys
from pathlib import Path

import pytest

import lectern
from lectern import errors
from lectern.cli import main

REPO_ROOT = Path(lectern.__file__).resolve().parent.parent.parent
_INVISIBLE = {"\ufeff": "U+FEFF (BOM)", "\u2028": "U+2028 (LINE SEPARATOR)",
             "\u2029": "U+2029 (PARAGRAPH SEPARATOR)"}
# A pointer into development notes that are not part of the package: a phase ("P4"), a design
# document's section ("spec", a section sign, a number), a plan task or a review finding
# ("(F3)", "F2:"). \u00a7 is the section sign.
_CITATION = re.compile(r"\bP\d{1,2}\b|\bspecs?\s+\u00a7|docs/(?:specs|plans)|backlog\.md|"
                       r"\binternal/|\b[Tt]ask \d+\b|\bfinal review\b|"
                       r"\((?:[^()\n]*,\s*)?[FI]\d+\)|\b[FI]\d+:|\bgutter v2\b")
_TEXT_SUFFIXES = {".py", ".js", ".css", ".html", ".md", ".toml", ".tex", ".bib", ".txt"}


def test_name_constant():
    assert lectern.NAME == "lectern"
    assert lectern.__version__ == "0.1.0"


def test_error_statuses():
    assert errors.LecternError.status == 500
    assert errors.ConfigError.status == 500
    assert errors.BadRequest.status == 400
    assert errors.Forbidden.status == 403
    assert errors.NotFound.status == 404
    assert errors.Conflict.status == 409
    assert issubclass(errors.Conflict, errors.LecternError)


def test_version_flag():
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0


def test_module_entry_point():
    out = subprocess.run([sys.executable, "-m", "lectern", "--version"],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0
    assert out.stdout.strip() == "lectern 0.1.0"


def test_no_raw_invisible_characters_in_source():
    """A BOM, line separator or paragraph separator embedded literally in a .py or .js file is
    hard to see, easy to reintroduce by copy-paste, and behaves differently across tools (an
    editor, a shell, str.splitlines()) than the same character written as a \\u escape. Source
    that needs one of these code points writes it as an escape (a real string literal in Python,
    or the JS whitespace/line-splitting constants in web/anchors.js and figures.py) instead."""
    offenders = []
    for sub in ("src", "tests"):
        for pattern in ("*.py", "*.js"):
            for path in (REPO_ROOT / sub).rglob(pattern):
                if "__pycache__" in path.parts:
                    continue
                try:
                    text = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue  # not a text file we can/should scan this way
                for ch, name in _INVISIBLE.items():
                    if ch in text:
                        offenders.append(f"{path.relative_to(REPO_ROOT)}: raw {name}")
    assert offenders == []


def test_no_citations_of_development_notes():
    """Comments, docstrings, fixtures and the shipped docs explain themselves: they never point
    at design documents, phases, plan tasks or review findings, which are not part of the
    package. Feature text that looks similar ("§03" as a reference pattern, "decision 2" of a
    checkpoint) does not match."""
    paths = [*(REPO_ROOT / "src").rglob("*"), *(REPO_ROOT / "tests").rglob("*"),
             *(REPO_ROOT / "docs").rglob("*"),
             *(REPO_ROOT / name for name in ("README.md", "AGENTS.md", "pyproject.toml"))]
    offenders = []
    for path in paths:
        if (not path.is_file() or path.suffix not in _TEXT_SUFFIXES
                or {"katex", "__pycache__"} & set(path.parts)
                or path.resolve() == Path(__file__).resolve()):    # it spells the patterns out
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            for m in _CITATION.finditer(line):
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{n}: {m.group(0)!r}")
    assert offenders == []
