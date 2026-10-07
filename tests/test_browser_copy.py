"""The browser check's project copy (tests/browser/run_check.py), hermetically: the check itself
drives a browser, but where it points the copy's roots needs none."""
import importlib.util
from pathlib import Path

from test_figures_module import make_junction

RUN_CHECK = Path(__file__).resolve().parent / "browser" / "run_check.py"
EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "example-latex-project"


def _run_check():
    spec = importlib.util.spec_from_file_location("run_check", RUN_CHECK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_roots_point_back_at_the_original_through_a_linked_temp_dir(tmp_path):
    """The copy's config resolves its roots through links (and Windows 8.3 short names) while
    the copy's own path may not: the roots still map back onto the original project."""
    real = tmp_path / "real"
    real.mkdir()
    make_junction(tmp_path / "link", real)
    roots = _run_check().copy_project(EXAMPLE, tmp_path / "link" / "copy", ["chapters"])
    assert roots == {"project": EXAMPLE, "figures": EXAMPLE / "figures"}
    assert (real / "copy" / "chapters" / "method.tex").is_file()
