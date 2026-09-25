import pytest

from lectern.context import load_context
from lectern.errors import ConfigError, NotFound


def test_load_context_from_dir_subdir_and_file(notes_project):
    for start in (notes_project, notes_project / "data", notes_project / "lectern.toml"):
        ctx = load_context(start)
        assert ctx.root == notes_project.resolve()
        assert list(ctx.modules) == ["notes"]
        assert ctx.module("notes").item("alpha")["body"] == "The alpha note."
    with pytest.raises(NotFound):
        ctx.module("reviewer")


def test_module_defaults_and_disabling(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("enabled = true", "enabled = false"),
                   encoding="utf-8")
    assert load_context(notes_project).modules == {}


def test_unknown_module_is_a_config_error(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "\n[modules.nonesuch]\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="nonesuch"):
        load_context(notes_project)


def test_unknown_module_explicitly_disabled_loads_without_error(notes_project):
    """The architecture spec's own §4 example ([modules.questions] enabled = false) names a
    module no plugin registers in P1 -- an explicit `enabled = false` must not need the class
    to exist at all, unlike an enabled (or unspecified) module naming an unknown class."""
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") +
                   "\n[modules.nonesuch]\nenabled = false\n", encoding="utf-8")
    ctx = load_context(notes_project)
    assert "nonesuch" not in ctx.modules
    assert list(ctx.modules) == ["notes"]


def test_unknown_module_explicitly_enabled_is_still_a_config_error(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") +
                   "\n[modules.nonesuch]\nenabled = true\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="nonesuch"):
        load_context(notes_project)


def test_missing_plugins_dir_is_a_config_error(notes_project):
    import shutil
    shutil.rmtree(notes_project / ".lectern")
    with pytest.raises(ConfigError, match="project.plugins"):
        load_context(notes_project)


def test_roots_override(notes_project, tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()
    ctx = load_context(notes_project, roots_override={"data": other})
    assert ctx.roots["data"] == other
    assert ctx.roots["project"] == notes_project.resolve()


def test_module_thread_store_uses_default_mapping(notes_project):
    ctx = load_context(notes_project)
    store = ctx.module("notes").thread_store()
    assert store.create_path("alpha") == notes_project.resolve() / "reviews" / "notes" / "alpha.md"
    assert ctx.module("notes").item_ids() == ["alpha", "beta"]
    assert ctx.module("notes").has_item("beta") and not ctx.module("notes").has_item("gamma")
