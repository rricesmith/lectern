import subprocess
import sys

import pytest

from lectern.check import check_project
from lectern.cli import main
from lectern.context import load_context
from lectern.guide import render_agent_guide


def make_link(link, target):
    if sys.platform == "win32":
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              capture_output=True)
        return done.returncode == 0
    link.symlink_to(target, target_is_directory=True)
    return True


def test_init_in_an_empty_directory(tmp_path, capsys):
    project = tmp_path / "fresh project"
    project.mkdir()
    assert main(["--root", str(project), "init"]) == 0
    out = capsys.readouterr().out
    assert "wrote lectern.toml" in out and "wrote LECTERN.md" in out
    assert "wrote figures/manifest.md" in out
    config = (project / "lectern.toml").read_bytes()
    assert b"\r\n" not in config
    assert b'title = "fresh project"' in config
    ctx = load_context(project)
    assert list(ctx.modules) == ["checkpoints", "reviewer", "figures", "map"]
    assert ctx.module("reviewer").editing is True and list(ctx.people) == ["HM", "AI"]
    assert ctx.module("figures").item_ids() == []   # the starter manifest has no entries
    assert check_project(ctx) == []
    guide = (project / "LECTERN.md").read_text(encoding="utf-8")
    assert "python -m lectern threads --waiting-on AI" in guide
    assert "reviews/reviewer/{item}.md" in guide
    assert "python -m lectern checkpoint show latest" in guide and "### Checkpoint\n" in guide


def test_init_never_overwrites(tmp_path, capsys):
    (tmp_path / "lectern.toml").write_text("keep me", encoding="utf-8")
    (tmp_path / "LECTERN.md").write_text("keep me too", encoding="utf-8")
    assert main(["--root", str(tmp_path), "init"]) == 0
    out = capsys.readouterr().out
    assert "left unchanged" in out
    assert (tmp_path / "lectern.toml").read_text(encoding="utf-8") == "keep me"
    assert (tmp_path / "LECTERN.md").read_text(encoding="utf-8") == "keep me too"


def test_guide_is_generated_from_an_existing_config(example_project, capsys):
    assert main(["--root", str(example_project), "init"]) == 0
    guide = (example_project / "LECTERN.md").read_text(encoding="utf-8")
    for expected in ("Lake ice onset study", "| `AB` | A. Researcher | reviewer |",
                     "| `AI` | Assistant | agent |", "`docs/*.md`",
                     "`reviews/{item}-*-review.md`", "`reviews/{item}-*-review-archive.md`",
                     "`reviews/{stem}-review.md`", "`.lectern/plugins/*.py`",
                     "`/files/figures/`", "**AB:**", "--waiting-on AI",
                     "Prefer `lectern reply` / `lectern comment`", "archiving renumbers",
                     "lectern threads --json", "protects", "overwriting a hand edit",
                     "stale editor buffer", "gitignore",
                     "| Checkpoints: records | `checkpoints/` |",
                     "`checkpoints/{item}-review.md`",
                     "3. `python -m lectern status`: what you owe",
                     "4. `python -m lectern checkpoint show latest`",
                     "| `python -m lectern checkpoint new --as AI --input -` |",
                     "### Apply approved decisions", "### Checkpoint\n",
                     "checkpoint applied <id> <n> --as AI",
                     "| `python -m lectern checkpoint ack …, checkpoint decide …` | the reviewer's acts",
                     "is not evidence", "Do not stop to ask", "\"by\": \"AB\"",
                     "Checkpoint complete — review it on the home page",
                     "renders `$…$` as math", "never write a bare `$`"):
        assert expected in guide, expected
    assert "never hand-edit" not in guide.lower()
    ctx = load_context(example_project)
    assert render_agent_guide(ctx) == guide


def test_agent_guide_shows_a_junction_root_by_its_own_name_not_an_absolute_path(tmp_path):
    outside = tmp_path / "sibling-figs"
    outside.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    if not make_link(project / "linked", outside):
        pytest.fail("could not create a junction/symlink for this test")
    (project / "lectern.toml").write_text(
        '[project]\ntitle = "T"\n\n'
        '[people.AB]\nname = "A"\nrole = "reviewer"\n\n'
        '[people.AI]\nname = "B"\nrole = "agent"\n\n'
        '[roots]\nproject = "."\nlinked = "linked"\n', encoding="utf-8")
    ctx = load_context(project)
    guide = render_agent_guide(ctx)
    assert "`linked`" in guide
    assert str(outside.resolve()) not in guide


def test_agent_guide_has_no_checkpoint_parts_without_the_module(notes_project):
    guide = render_agent_guide(load_context(notes_project))
    for absent in ("checkpoint", "Checkpoint", "lectern status", "records |",
                   "renders `$…$` as math"):
        assert absent not in guide, absent
    assert "to see what you owe.\n\n### Reply to waiting threads" in guide
    assert "| start a thread |\n\n**Pass `--sha`**" in guide
    assert guide.endswith("under one of the file roots.\n")


def test_guide_figures_actions(example_project):
    from lectern.context import load_context
    from lectern.guide import render_agent_guide
    text = render_agent_guide(load_context(example_project))
    assert "| Figures: manifest | `figures/manifest.md` |" in text
    assert "### Act on a figure thread" in text
    assert "- **Figure <id>** — caption" in text
    assert "figures/<id>" in text


def test_guide_without_figures(notes_project):
    from lectern.context import load_context
    from lectern.guide import render_agent_guide
    text = render_agent_guide(load_context(notes_project))
    assert "### Add a figure" in text and "Act on a figure thread" not in text
