import subprocess
import sys
from pathlib import Path

import pytest

from lectern.files import file_url, relative_to_root, resolve_in_root


def test_resolve_in_root(tmp_path):
    root = tmp_path / "root"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "a b.png").write_bytes(b"x")
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")
    assert resolve_in_root(root, "sub/a b.png") == (root / "sub" / "a b.png").resolve()
    assert resolve_in_root(root, "sub") == (root / "sub").resolve()
    assert resolve_in_root(root, "../secret.txt") is None
    assert resolve_in_root(root, "sub/../../secret.txt") is None
    assert resolve_in_root(root, str(tmp_path / "secret.txt")) is None
    assert resolve_in_root(root, "missing.png") is None
    assert resolve_in_root(root, "") is None
    assert resolve_in_root(root, "a\x00b") is None


ABSOLUTE_SHAPES = [
    r"\\host\share\x",
    "//host/share/x",
    "C:/x",
    "x:y",
]


@pytest.mark.parametrize("rel", ABSOLUTE_SHAPES)
def test_resolve_in_root_rejects_absolute_unc_and_drive_paths_without_touching_disk(
        tmp_path, monkeypatch, rel):
    root = tmp_path / "root"
    root.mkdir()
    touched = []
    real_resolve, real_exists = Path.resolve, Path.exists

    def tracked_resolve(self, *a, **k):
        touched.append(("resolve", self))
        return real_resolve(self, *a, **k)

    def tracked_exists(self, *a, **k):
        touched.append(("exists", self))
        return real_exists(self, *a, **k)

    monkeypatch.setattr(Path, "resolve", tracked_resolve)
    monkeypatch.setattr(Path, "exists", tracked_exists)
    assert resolve_in_root(root, rel) is None
    assert touched == [], f"filesystem was touched for rejected path {rel!r}: {touched}"


def make_link(link, target):
    if sys.platform == "win32":
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              capture_output=True)
        return done.returncode == 0
    link.symlink_to(target, target_is_directory=True)
    return True


def test_containment_is_per_root_after_resolving_a_junction(tmp_path):
    outside = tmp_path / "sibling-repo"
    (outside / "figs").mkdir(parents=True)
    (outside / "figs" / "plot.png").write_bytes(b"png")
    project = tmp_path / "project"
    project.mkdir()
    if not make_link(project / "linked", outside):
        pytest.fail("could not create a junction/symlink for this test")
    # Through the project root the junction leaves the root: refused.
    assert resolve_in_root(project, "linked/figs/plot.png") is None
    # With the junction as its own root, the same file is inside: allowed.
    assert resolve_in_root(project / "linked", "figs/plot.png") == \
        (outside / "figs" / "plot.png").resolve()
    assert resolve_in_root(project / "linked", "../project") is None


def test_file_url_quotes_segments():
    assert file_url("code", "out/a b#1.png") == "/files/code/out/a%20b%231.png"


def test_relative_to_root_plain_nesting_and_root_itself(tmp_path):
    root = tmp_path / "project"
    (root / "sub").mkdir(parents=True)
    assert relative_to_root(root / "sub" / "file.md", root) == "sub/file.md"
    assert relative_to_root(root, root) == "."


def test_relative_to_root_unresolved_first_so_a_junction_root_shows_its_own_name(tmp_path):
    """A root that is itself a junction/symlink into a sibling directory (e.g. `roots.figures =
    "figures"` linking outside the repo) must display as its own project-relative name, not as
    an absolute path to wherever it points -- resolving both sides first (the old behaviour in
    all three duplicated _rel() helpers) would follow the junction out of the project and then
    fail the containment check, falling through to an absolute path."""
    outside = tmp_path / "sibling-repo"
    outside.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    if not make_link(project / "linked", outside):
        pytest.fail("could not create a junction/symlink for this test")
    assert relative_to_root(project / "linked", project) == "linked"


def test_relative_to_root_falls_back_to_resolving_both_sides(tmp_path):
    """A path reachable only once a symlink/junction *on the root side* is followed (the root
    itself is given via an alias, the path via its real location) is still found nested --
    this is the second tier, tried only after the unresolved check fails."""
    real_root = tmp_path / "real-project"
    (real_root / "sub").mkdir(parents=True)
    project = tmp_path / "project"
    project.mkdir()
    if not make_link(project / "alias-root", real_root):
        pytest.fail("could not create a junction/symlink for this test")
    assert relative_to_root(real_root / "sub" / "file.md", project / "alias-root") == \
        "sub/file.md"


def test_relative_to_root_falls_back_to_absolute_when_truly_outside(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    outside = tmp_path / "elsewhere" / "file.md"
    assert relative_to_root(outside, root) == outside.resolve().as_posix()
