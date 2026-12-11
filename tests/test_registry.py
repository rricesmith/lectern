import json

import pytest

from lectern import registry
from lectern.errors import BadRequest, ConfigError


def make_project(parent, name):
    root = parent / name
    root.mkdir()
    (root / "lectern.toml").write_text('[project]\ntitle = "x"\n', encoding="utf-8")
    return root


def test_home_follows_the_environment(lectern_home):
    assert registry.home() == lectern_home
    assert registry.registry_path() == lectern_home / "projects.json"
    assert registry.load() == []
    assert not registry.registry_path().exists()   # reading creates nothing


def test_register_is_idempotent_and_assigns_ports(tmp_path):
    a, b = make_project(tmp_path, "a"), make_project(tmp_path, "b")
    entry, added = registry.register(a)
    assert added and entry == {"path": str(a.resolve()), "port": registry.FIRST_PORT}
    # Another spelling of the same folder is the same project.
    again, added = registry.register(a / "." / ".." / "a")
    assert not added and again == entry
    entry_b, added = registry.register(b)
    assert added and entry_b["port"] == registry.FIRST_PORT + 1
    assert [e["path"] for e in registry.load()] == [str(a.resolve()), str(b.resolve())]
    raw = registry.registry_path().read_bytes()
    assert b"\r\n" not in raw and raw.endswith(b"\n")
    assert json.loads(raw)["projects"][1]["port"] == registry.FIRST_PORT + 1


def test_a_freed_port_is_reused(tmp_path):
    a, b, c = (make_project(tmp_path, n) for n in "abc")
    registry.register(a)
    registry.register(b)
    removed = registry.unregister(a)
    assert removed["port"] == registry.FIRST_PORT
    assert registry.register(c)[0]["port"] == registry.FIRST_PORT
    assert registry.unregister(a) is None    # no longer registered


def test_a_missing_folder_stays_listed_and_can_be_unregistered(tmp_path):
    import shutil
    a = make_project(tmp_path, "a")
    registry.register(a)
    shutil.rmtree(a)
    assert [e["path"] for e in registry.load()] == [str(a.resolve())]
    assert registry.unregister(a)["path"] == str(a.resolve())
    assert registry.load() == []


def test_only_a_project_can_be_registered(tmp_path):
    with pytest.raises(BadRequest):
        registry.register(tmp_path)
    assert not registry.registry_path().exists()


def test_a_broken_registry_is_reported(tmp_path):
    registry.registry_path().parent.mkdir(parents=True)
    registry.registry_path().write_text("{nope", encoding="utf-8")
    with pytest.raises(ConfigError):
        registry.load()
    registry.registry_path().write_text('{"projects": [{"path": 3}]}', encoding="utf-8")
    with pytest.raises(ConfigError):
        registry.load()
