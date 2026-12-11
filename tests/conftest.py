import shutil
from pathlib import Path

import pytest

from lectern.registry import HOME_ENV


@pytest.fixture(autouse=True)
def lectern_home(tmp_path, monkeypatch) -> Path:
    """Every test gets its own registry home, so none ever reads or writes the real one
    (`~/.lectern`). Child processes inherit it through the environment."""
    home = tmp_path / "lectern-home"
    monkeypatch.setenv(HOME_ENV, str(home))
    return home

NOTES_CONFIG = """\
[project]
title = "Notes test"
plugins = ".lectern/plugins"

[people.AB]
name = "A. Researcher"
role = "reviewer"

[people.AI]
name = "Assistant"
role = "agent"

[roots]
project = "."
data = "data"

[modules.notes]
enabled = true
"""

NOTES_PLUGIN = '''\
"""A tiny test module: two items, no text blocks."""
from pathlib import Path

from lectern.errors import NotFound
from lectern.modules.base import Module
from lectern.plugins import module, reader


@module
class NotesModule(Module):
    name = "notes"
    title = "Notes"
    static_dir = Path(__file__).parent / "notes_static"

    def items(self):
        return [{"address": f"notes/{i}", "module": "notes", "id": i, "title": i.title(),
                 "badges": []} for i in ("alpha", "beta")]

    def item(self, item_id):
        for summary in self.items():
            if summary["id"] == item_id:
                return dict(summary, body=f"The {item_id} note.")
        raise NotFound(f"no note {item_id!r}")


@reader("notes-meta", shape="document-meta")
class NotesMeta:
    def __init__(self, ctx, options, where):
        self.options = options

    def entries(self):
        return []

    def check(self):
        return []
'''


@pytest.fixture
def notes_project(tmp_path) -> Path:
    root = tmp_path / "notes-project"
    plugins = root / ".lectern" / "plugins"
    (plugins / "notes_static").mkdir(parents=True)
    (root / "data").mkdir()
    (root / "data" / "table.csv").write_bytes(b"a,b\n1,2\n")
    (root / "lectern.toml").write_text(NOTES_CONFIG, encoding="utf-8")
    (plugins / "notes.py").write_text(NOTES_PLUGIN, encoding="utf-8")
    (plugins / "notes_static" / "view.js").write_text("export default {};\n", encoding="utf-8")
    return root


FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def example_project(tmp_path) -> Path:
    dest = tmp_path / "example-project"
    shutil.copytree(FIXTURES / "example-project", dest)
    return dest


@pytest.fixture
def example_latex_project(tmp_path) -> Path:
    dest = tmp_path / "example-latex-project"
    shutil.copytree(FIXTURES / "example-latex-project", dest)
    return dest
