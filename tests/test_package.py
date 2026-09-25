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
