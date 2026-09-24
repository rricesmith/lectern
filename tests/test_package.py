import subprocess
import sys

import pytest

import lectern
from lectern import errors
from lectern.cli import main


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
