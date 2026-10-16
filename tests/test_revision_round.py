"""The revision round (P5 spec §2.1): one scripted review round on a sandbox copy."""
import json
import shutil
import sys
from pathlib import Path

import pytest

from lectern.context import load_context

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "browser"))
import revision_round  # noqa: E402

EXAMPLES = {"markdown": HERE / "fixtures" / "example-project",
            "latex": HERE / "fixtures" / "example-latex-project"}


def sandbox(tmp_path: Path, name: str, marker: bool = True) -> Path:
    dest = tmp_path / name
    shutil.copytree(EXAMPLES[name], dest)
    if marker:
        (dest / revision_round.MARKER).write_text("", encoding="utf-8")
    return dest


def sources(project: Path) -> dict:
    return {p.relative_to(project).as_posix(): p.read_bytes()
            for p in project.rglob("*") if p.suffix in (".md", ".tex")
            and "reviews" not in p.relative_to(project).parts}


def test_refuses_a_directory_without_the_marker(tmp_path, capsys):
    project = sandbox(tmp_path, "markdown", marker=False)
    before = sources(project)
    assert revision_round.main([str(project)]) == 2
    assert revision_round.MARKER in capsys.readouterr().err
    assert sources(project) == before
    assert not (project / "round.json").exists()


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_a_round_comments_edits_and_replies(tmp_path, name):
    project = sandbox(tmp_path, name)
    ctx = load_context(project)
    before_threads = {t["thread_id"] for t in ctx.threads.list_threads()["threads"]}
    before_sources = sources(project)

    result = revision_round.run_round(project, seed=1, threads=6)

    assert json.loads((project / "round.json").read_text(encoding="utf-8")) == result
    assert set(result) == {"seed", "threads", "inserted", "deleted"}
    assert len(result["threads"]) == 6
    listing = {t["thread_id"]: t for t in load_context(project).threads.list_threads()["threads"]}
    for t in result["threads"]:
        assert set(t) == {"thread_id", "address", "pid", "quote", "before", "after", "changed"}
        assert t["thread_id"] not in before_threads
        entries = listing[t["thread_id"]]["entries"]
        assert [e["speaker"] for e in entries] == ["AB", "AI"]
        assert listing[t["thread_id"]]["state"] == "open"
        if t["changed"]:
            assert t["after"] != t["before"]
            assert t["after"].replace(revision_round.REPLACEMENT, "") != t["after"]
            assert t["quote"] and revision_round.REPLACEMENT not in t["quote"]
        else:
            assert t["after"] == t["before"]
    assert any(t["changed"] for t in result["threads"])
    assert any(not t["quote"] for t in result["threads"])
    assert result["inserted"] and len(result["deleted"]) == 1
    after_sources = sources(project)
    assert after_sources != before_sources
    module = load_context(project).module("reviewer")
    texts = {t: [b["text"] for b in module.item(t.split("/")[1])["blocks"]]
             for t in {x["address"] for x in result["inserted"] + result["deleted"]}}
    for ins in result["inserted"]:
        assert revision_round.INSERTED in texts[ins["address"]]
    gone = result["deleted"][0]
    assert gone["text"] not in texts[gone["address"]]
    for t in result["threads"]:
        if t["address"] in texts:
            assert t["after"] in texts[t["address"]]


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_the_same_seed_gives_the_same_round(tmp_path, name):
    a = revision_round.run_round(sandbox(tmp_path / "a", name), seed=7, threads=5)
    b = revision_round.run_round(sandbox(tmp_path / "b", name), seed=7, threads=5)
    assert a == b
