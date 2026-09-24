import pytest

from lectern.errors import ConfigError
from lectern.plugins import REQUIRED, Registry, load_plugins, module, read_options, reader


def test_markers():
    @reader("x-docs", shape="document")
    class R:
        pass

    assert (R.reader_name, R.reader_shape) == ("x-docs", "document")
    with pytest.raises(ValueError):
        reader("bad", shape="nonsense")

    @module
    class M:
        name = "m"

    assert M.is_lectern_module is True


def test_read_options():
    schema = {"documents": (str, REQUIRED), "exclude": (list, []), "flag": (bool, False)}
    assert read_options({"documents": "a/*.md"}, schema, "modules.x") == \
        {"documents": "a/*.md", "exclude": [], "flag": False}
    with pytest.raises(ConfigError, match="modules.x.documents: required"):
        read_options({}, schema, "modules.x")
    with pytest.raises(ConfigError, match="modules.x.colour: unknown option"):
        read_options({"documents": "a", "colour": 1}, schema, "modules.x")
    with pytest.raises(ConfigError, match="modules.x.exclude: must be list"):
        read_options({"documents": "a", "exclude": "b"}, schema, "modules.x")


def test_load_plugins_registers_readers_and_modules(notes_project):
    registry = Registry.with_builtins()
    loaded = load_plugins(notes_project / ".lectern" / "plugins", registry)
    assert [p.name for p in loaded] == ["notes.py"]
    assert registry.module("notes").title == "Notes"
    assert registry.reader("notes-meta", "document-meta").__name__ == "NotesMeta"
    with pytest.raises(ConfigError, match="shape"):
        registry.reader("notes-meta", "document")
    with pytest.raises(ConfigError, match="no reader named"):
        registry.reader("missing", "document")
    with pytest.raises(ConfigError, match="no module named"):
        registry.module("missing")


def test_duplicate_registration_is_an_error(notes_project):
    registry = Registry()
    load_plugins(notes_project / ".lectern" / "plugins", registry)
    with pytest.raises(ConfigError, match="already registered"):
        load_plugins(notes_project / ".lectern" / "plugins", registry)


def test_imported_classes_are_not_registered_twice(tmp_path, notes_project):
    registry = Registry()
    load_plugins(notes_project / ".lectern" / "plugins", registry)
    extra = tmp_path / "extra"
    extra.mkdir()
    (extra / "reuse.py").write_text(
        "from lectern.modules.base import Module\nX = Module\n", encoding="utf-8")
    load_plugins(extra, registry)  # Module is imported, not defined here: nothing to add
    assert list(registry.modules) == ["notes"]


def test_broken_plugin_reports_its_file(tmp_path):
    (tmp_path / "broken.py").write_text("raise RuntimeError('boom')\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="broken.py"):
        load_plugins(tmp_path, Registry())
