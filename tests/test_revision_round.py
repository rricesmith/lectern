"""The revision round: scripted review rounds on a sandbox copy."""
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


def texts(project: Path, addresses) -> dict:
    module = load_context(project).module("reviewer")
    return {a: [b["text"] for b in module.item(a.split("/")[1])["blocks"]] for a in addresses}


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

    result = revision_round.run_round(project, seed=1, threads=9)

    assert json.loads((project / "round.json").read_text(encoding="utf-8")) == result
    assert set(result) == {"seed", "rounds", "threads", "inserted", "deleted", "edits"}
    assert result["edits"] == []
    assert len(result["threads"]) == 9 and len(result["rounds"]) == 1
    listing = {t["thread_id"]: t for t in load_context(project).threads.list_threads()["threads"]}
    for t in result["threads"]:
        assert set(t) == {"thread_id", "address", "pid", "quote", "before", "after", "expect"}
        assert t["thread_id"] not in before_threads
        assert [e["speaker"] for e in listing[t["thread_id"]]["entries"]] == ["AB", "AI"]
        assert listing[t["thread_id"]]["state"] == "open"
        if t["expect"] == "follows":
            assert t["after"] == t["before"]
        elif t["expect"] == "changed":
            assert t["quote"] and revision_round.REPLACEMENT in t["after"]
            assert revision_round.REPLACEMENT not in t["quote"]
        elif t["expect"] == "rewritten":
            assert t["quote"] and t["after"] != t["before"]
            assert any(w in t["after"] for w in revision_round.REWRITE_WORDS)
        else:
            assert t["expect"] == "unplaced" and not t["quote"] and t["after"] is None
    expects = [t["expect"] for t in result["threads"]]
    assert {"follows", "changed", "rewritten", "unplaced"} <= set(expects)
    assert result["inserted"] and len(result["deleted"]) == 2
    assert sources(project) != before_sources
    now = texts(project, {t["address"] for t in result["threads"]}
                | {x["address"] for x in result["inserted"] + result["deleted"]})
    for ins in result["inserted"]:
        assert revision_round.INSERTED in now[ins["address"]]
    for gone in result["deleted"]:
        assert gone["text"] not in now[gone["address"]]
    for t in result["threads"]:
        if t["after"] is not None:
            assert now[t["address"]].count(t["after"]) == 1


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_later_rounds_edit_from_the_refreshed_text(tmp_path, name):
    project = sandbox(tmp_path, name)
    result = revision_round.run_round(project, seed=1, threads=9, rounds=2)
    assert [r["round"] for r in result["rounds"]] == [1, 2]
    assert result["rounds"][1]["changed"]
    listing = {t["thread_id"]: t for t in load_context(project).threads.list_threads()["threads"]}
    now = texts(project, {t["address"] for t in result["threads"]})
    for t in result["threads"]:
        entries = listing[t["thread_id"]]["entries"]
        assert [e["speaker"] for e in entries] == ["AB", "AI", "AI"]
        if t["after"] is not None:
            assert now[t["address"]].count(t["after"]) == 1
        # Each reply found the thread's text and refreshed `seen` to it; the snapshot is still
        # the text the comment was made on.
        anchor = listing[t["thread_id"]]["anchor"]
        assert anchor["snapshot"] == t["before"]
        if t["thread_id"] in result["rounds"][1]["changed"]:
            assert anchor["seen"] == t["after"]


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_the_same_seed_gives_the_same_rounds(tmp_path, name):
    a = revision_round.run_round(sandbox(tmp_path / "a", name), seed=7, threads=6, rounds=2)
    b = revision_round.run_round(sandbox(tmp_path / "b", name), seed=7, threads=6, rounds=2)
    assert a == b


def editing_on(project: Path) -> Path:
    config = project / "lectern.toml"
    config.write_text(config.read_text(encoding="utf-8").replace(
        "[modules.reviewer]\n", "[modules.reviewer]\nediting = true\n", 1),
        encoding="utf-8", newline="\n")
    return project


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_reviewer_edits_are_played_after_the_comments(tmp_path, name):
    project = editing_on(sandbox(tmp_path, name))
    result = revision_round.run_round(project, seed=1, threads=9, rounds=2, edits=2)
    edits = result["edits"]
    assert len(edits) == 2
    for e in edits:
        assert set(e) == {"edit_id", "address", "pid", "path", "thread_id", "word",
                          "after_text"}
    # One in a paragraph that has a thread, one in a paragraph that has none.
    assert edits[0]["thread_id"] and edits[1]["thread_id"] is None
    module = load_context(project).module("reviewer")
    for e in edits:
        logged = {x["edit_id"]: x for x in module.edits.listing(e["address"].split("/")[1])}
        entry = logged[e["edit_id"]]
        assert entry["author"] == "AB" and entry["state"] == "unreviewed"
        assert entry["after_text"] == e["after_text"]
        assert revision_round.EDITED in e["after_text"] and e["word"] not in e["after_text"]
    # The thread on the edited paragraph follows it, through both rounds.
    t = next(t for t in result["threads"] if t["thread_id"] == edits[0]["thread_id"])
    assert t["expect"] == "follows" and revision_round.EDITED in t["after"]
    assert t["before"] != t["after"]
    now = texts(project, {t["address"], edits[1]["address"]})
    assert now[t["address"]].count(t["after"]) == 1
    assert now[edits[1]["address"]].count(edits[1]["after_text"]) == 1


def test_edits_need_editing_on(tmp_path):
    project = sandbox(tmp_path, "markdown")
    with pytest.raises(revision_round.SandboxError, match="editing"):
        revision_round.run_round(project, seed=1, threads=9, edits=2)


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_the_same_seed_gives_the_same_edits(tmp_path, name):
    a = revision_round.run_round(editing_on(sandbox(tmp_path / "a", name)), seed=3, threads=6,
                                 edits=2)
    b = revision_round.run_round(editing_on(sandbox(tmp_path / "b", name)), seed=3, threads=6,
                                 edits=2)
    assert a == b and len(a["edits"]) == 2
