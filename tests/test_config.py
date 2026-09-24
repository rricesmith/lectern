import pytest

from lectern.config import (AGENT_GUIDE_FILENAME, CONFIG_FILENAME, find_config,
                            load_config)
from lectern.errors import ConfigError

GOOD = """
[project]
title = "Example"
plugins = ".lectern/plugins"

[people.AB]
name = "A. Researcher"
role = "reviewer"

[people.AI]
name = "Assistant"
role = "agent"

[roots]
project = "."
figures = "figures"

[modules.reviewer]
reader = "markdown-documents"
documents = "docs/*.md"

[modules.reviewer.threads]
live = "reviews/{item}.md"

[modules.questions]
enabled = false
"""


def write(tmp_path, text):
    p = tmp_path / CONFIG_FILENAME
    p.write_text(text, encoding="utf-8")
    return p


def test_filenames_derive_from_name():
    assert CONFIG_FILENAME == "lectern.toml"
    assert AGENT_GUIDE_FILENAME == "LECTERN.md"


def test_good_config_loads(tmp_path):
    cfg = load_config(write(tmp_path, GOOD))
    assert cfg.root == tmp_path.resolve()
    assert cfg.title == "Example"
    assert cfg.plugins == tmp_path.resolve() / ".lectern" / "plugins"
    assert list(cfg.people) == ["AB", "AI"]
    assert cfg.reviewer.key == "AB"
    assert cfg.speakers == ["AB", "AI"]
    assert cfg.people["AI"].to_json() == {"key": "AI", "name": "Assistant", "role": "agent"}
    assert list(cfg.roots) == ["project", "figures"]
    assert cfg.roots["figures"] == tmp_path.resolve() / "figures"
    rv = cfg.modules["reviewer"]
    assert rv.enabled is None
    assert rv.options["documents"] == "docs/*.md"
    assert rv.options["threads"] == {"live": "reviews/{item}.md"}
    assert cfg.modules["questions"].enabled is False
    assert "enabled" not in cfg.modules["questions"].options


def test_defaults(tmp_path):
    cfg = load_config(write(tmp_path, '[people.AB]\nname = "A"\nrole = "reviewer"\n'))
    assert cfg.title == tmp_path.name
    assert cfg.plugins is None
    assert cfg.roots == {"project": tmp_path.resolve()}
    assert cfg.modules == {}


def test_plugins_after_a_people_table_gets_a_hint(tmp_path):
    text = ('[people.AB]\nname = "A"\nrole = "reviewer"\n\n'
            '[people.AI]\nname = "B"\nrole = "agent"\nplugins = ".lectern/plugins"\n')
    with pytest.raises(ConfigError) as exc:
        load_config(write(tmp_path, text))
    assert "people.AI.plugins" in str(exc.value)
    assert "[project]" in str(exc.value)


@pytest.mark.parametrize("text, fragment", [
    ('[people.AB]\nname = "A"\nrole = "agent"\n', "exactly one"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[people.AC]\nname = "C"\nrole = "reviewer"\n',
     "exactly one"),
    ('[people.AB]\nname = "A"\nrole = "boss"\n', "people.AB.role"),
    ('[people.AB]\nrole = "reviewer"\n', "people.AB.name"),
    ('[people."A B"]\nname = "A"\nrole = "reviewer"\n', "speaker labels"),
    ('extra = 1\n[people.AB]\nname = "A"\nrole = "reviewer"\n', "unknown top-level"),
    ('[project]\ncolour = "red"\n[people.AB]\nname = "A"\nrole = "reviewer"\n', "project.colour"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[roots]\nabs = "C:/Windows"\n', "roots.abs"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[roots]\nslash = "/etc"\n', "roots.slash"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[modules.reviewer]\nenabled = "yes"\n',
     "modules.reviewer.enabled"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[modules.Bad]\n', "modules.Bad"),
    ('[people.AB\n', CONFIG_FILENAME),
])
def test_invalid_configs(tmp_path, text, fragment):
    with pytest.raises(ConfigError) as exc:
        load_config(write(tmp_path, text))
    assert fragment in str(exc.value)


def test_find_config_walks_up(tmp_path):
    p = write(tmp_path, GOOD)
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    assert find_config(deep) == p.resolve()


def test_find_config_fails_without_a_config(tmp_path):
    lonely = tmp_path / "lonely"
    lonely.mkdir()
    # Only meaningful if no ancestor of tmp_path carries a lectern.toml (true on a clean machine).
    with pytest.raises(ConfigError):
        find_config(lonely)
