"""Snapshots and last-seen texts: a new anchor records its block's text, and every reply brings
the anchor up to date with the text it finds now, in the same write."""
import json

import pytest

from helpers import post_json, running_server
from lectern.cli import main
from lectern.context import load_context
from lectern.errors import BadRequest
from lectern.threads import mdstore
from lectern.threads.service import SNAPSHOT_MAX, clean_anchor, refreshed


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


def _block(ctx, item_id, n):
    return ctx.module("reviewer").item(item_id)["blocks"][n]


def _anchor(ctx, thread_id):
    address, index = thread_id.split("#")
    threads = ctx.threads.list_threads([address])["threads"]
    return next(t for t in threads if t["thread_id"] == thread_id)["anchor"]


def _create(ctx, anchor, author="AB"):
    return ctx.threads.create("reviewer/02", text="A comment.", author=author,
                              sha=ctx.threads.target("reviewer/02")["sha"], anchor=anchor)


def _doc(example_project):
    return example_project / "docs" / "02-methods.md"


# -- writing the snapshot ----------------------------------------------------------------------

def test_a_given_snapshot_is_kept(ctx):
    block = _block(ctx, "02", 2)
    out = _create(ctx, {"pid": block["pid"], "quote": "", "snapshot": "the text the page saw"})
    assert _anchor(ctx, out["thread_id"])["snapshot"] == "the text the page saw"


def test_without_one_the_service_takes_the_blocks_text(ctx):
    block = _block(ctx, "02", 2)
    quote = block["text"].split()[3]
    out = _create(ctx, {"pid": block["pid"], "quote": quote})
    assert _anchor(ctx, out["thread_id"])["snapshot"] == block["text"]
    whole = _create(ctx, {"pid": block["pid"], "quote": ""})
    assert _anchor(ctx, whole["thread_id"])["snapshot"] == block["text"]


def test_no_snapshot_when_the_block_no_longer_holds_the_quote(ctx):
    block = _block(ctx, "02", 2)
    out = _create(ctx, {"pid": block["pid"], "quote": "words that are not in it"})
    assert "snapshot" not in _anchor(ctx, out["thread_id"])
    gone = _create(ctx, {"pid": "02-p999", "quote": ""})
    assert "snapshot" not in _anchor(ctx, gone["thread_id"])


def test_snapshot_validation_and_cap(ctx):
    with pytest.raises(BadRequest, match="anchor.snapshot"):
        clean_anchor({"pid": "02-p1", "quote": "", "snapshot": 5})
    long = "x" * (SNAPSHOT_MAX + 1)
    assert "snapshot" not in clean_anchor({"pid": "02-p1", "quote": "", "snapshot": long})
    # A caller never writes `seen`; a stored anchor keeps it.
    assert "seen" not in clean_anchor({"pid": "02-p1", "quote": "", "seen": "s"})
    assert clean_anchor({"pid": "02-p1", "quote": "", "seen": "s"}, stored=True)["seen"] == "s"
    block = _block(ctx, "02", 2)
    out = _create(ctx, {"pid": block["pid"], "quote": "", "seen": "made up"})
    assert "seen" not in _anchor(ctx, out["thread_id"])


# -- the refresh on reply ----------------------------------------------------------------------

def _edit(example_project, old, new):
    doc = _doc(example_project)
    text = doc.read_text(encoding="utf-8")
    assert text.count(old) == 1
    doc.write_text(text.replace(old, new), encoding="utf-8")


def test_a_reply_refreshes_seen_and_pid(ctx, example_project):
    block = _block(ctx, "02", 2)
    out = _create(ctx, {"pid": block["pid"], "quote": ""})
    # A paragraph inserted above, and a word changed in the commented block.
    first = _block(ctx, "02", 0)["text"]
    word = block["text"].split()[2]
    _edit(example_project, first, "A new opening paragraph.\n\n" + first)
    _edit(example_project, block["text"], block["text"].replace(word, "altered", 1))
    ctx.threads.reply(out["thread_id"], author="AI", text="Changed it.",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    anchor = _anchor(ctx, out["thread_id"])
    now = _block(ctx, "02", 3)
    assert anchor["pid"] == now["pid"] == "02-p4"
    assert anchor["seen"] == now["text"] != anchor["snapshot"]


def test_a_second_reply_without_changes_writes_the_same_anchor(ctx, example_project):
    block = _block(ctx, "02", 2)
    out = _create(ctx, {"pid": block["pid"], "quote": ""})
    _edit(example_project, block["text"], block["text"] + " One more sentence.")
    ctx.threads.reply(out["thread_id"], author="AI", text="Added a sentence.",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    first = _anchor(ctx, out["thread_id"])
    ctx.threads.reply(out["thread_id"], author="AB", text="Thanks.",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    assert _anchor(ctx, out["thread_id"]) == first


def test_seen_is_dropped_when_the_text_returns_to_the_snapshot(ctx, example_project):
    block = _block(ctx, "02", 2)
    out = _create(ctx, {"pid": block["pid"], "quote": ""})
    _edit(example_project, block["text"], block["text"] + " Extra.")
    ctx.threads.reply(out["thread_id"], author="AI", text="Extra sentence.",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    assert "seen" in _anchor(ctx, out["thread_id"])
    _edit(example_project, block["text"] + " Extra.", block["text"])
    ctx.threads.reply(out["thread_id"], author="AI", text="Taken out again.",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    assert "seen" not in _anchor(ctx, out["thread_id"])


def test_an_unconfident_result_leaves_the_file_byte_identical(ctx, example_project):
    block = _block(ctx, "02", 2)
    out = _create(ctx, {"pid": block["pid"], "quote": ""})
    path = example_project / out["file"]
    before = path.read_bytes()
    _edit(example_project, block["text"], "Entirely different words now stand here instead.")
    ctx.threads.reply(out["thread_id"], author="AI", text="Rewrote it.",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    after = path.read_bytes()
    assert after.startswith(before.rstrip(b"\n"))      # only the reply was appended


def test_threads_without_anchors_and_verdicts(ctx, example_project):
    out = ctx.threads.create("reviewer/02", text="General.", author="AB",
                             sha=ctx.threads.target("reviewer/02")["sha"])
    ctx.threads.reply(out["thread_id"], author="AI", text="Noted.",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    assert _anchor(ctx, out["thread_id"]) is None
    block = _block(ctx, "02", 2)
    anchored = _create(ctx, {"pid": block["pid"], "quote": ""})
    _edit(example_project, block["text"], block["text"] + " Added.")
    ctx.threads.reply(anchored["thread_id"], author="AB", verdict="approved",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    assert _anchor(ctx, anchored["thread_id"])["seen"].endswith(" Added.")


def test_the_reply_and_its_refresh_are_one_write(ctx, example_project, monkeypatch):
    from lectern import safewrite
    block = _block(ctx, "02", 2)
    out = _create(ctx, {"pid": block["pid"], "quote": ""})
    _edit(example_project, block["text"], block["text"] + " Added.")
    writes = []
    real = safewrite.update
    monkeypatch.setattr(safewrite, "update",
                        lambda *a, **kw: writes.append(a[0]) or real(*a, **kw))
    ctx.threads.reply(out["thread_id"], author="AI", text="Added.",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    assert len(writes) == 1


def test_refreshed_keeps_every_other_field():
    anchor = {"pid": "03-p1", "quote": "", "prefix": "", "suffix": "", "snapshot": "a b c d",
              "extra": 1}
    new = refreshed(anchor, [("03-p1", "zz"), ("03-p2", "a b c d e")])
    assert new == dict(anchor, pid="03-p2", seen="a b c d e")
    assert refreshed(anchor, [("03-p1", "a b c d")]) is None       # nothing to change
    assert refreshed({"pid": ["bad"]}, [("03-p1", "x")]) is None    # a malformed anchor


# -- the CLI and HTTP ---------------------------------------------------------------------------

def test_cli_comment_writes_a_snapshot_and_reply_refreshes(example_project, capsys):
    ctx = load_context(example_project)
    block = _block(ctx, "02", 2)
    quote = " ".join(block["text"].split()[1:4])
    root = str(example_project)
    assert main(["--root", root, "comment", "reviewer/02", "--as", "AB", "--text", "Hm.",
                 "--pid", block["pid"], "--quote", quote, "--json"]) == 0
    thread_id = json.loads(capsys.readouterr().out)["thread_id"]
    assert _anchor(ctx, thread_id)["snapshot"] == block["text"]
    _edit(example_project, block["text"], block["text"] + " Added.")
    assert main(["--root", root, "reply", thread_id, "--as", "AI", "--text", "Added."]) == 0
    assert _anchor(ctx, thread_id)["seen"] == block["text"] + " Added."


def test_http_snapshot(example_project):
    ctx = load_context(example_project)
    block = _block(ctx, "02", 2)
    with running_server(ctx) as port:
        sha = ctx.threads.target("reviewer/02")["sha"]
        status, out = post_json(port, "/api/threads", {
            "target": "reviewer/02", "text": "Hm.", "sha": sha,
            "anchor": {"pid": block["pid"], "quote": "", "snapshot": "as the page saw it"}})
        assert status == 200
        assert _anchor(ctx, out["thread_id"])["snapshot"] == "as the page saw it"
        status, err = post_json(port, "/api/threads", {
            "target": "reviewer/02", "text": "Hm.", "sha": out["sha"],
            "anchor": {"pid": block["pid"], "quote": "", "snapshot": ["no"]}})
        assert status == 400 and "anchor.snapshot" in err["error"]


# -- set_anchor -------------------------------------------------------------------------------

THREADS = ("<!-- threads -->\r\n\r\n## ¶1\r\n"
           '<!-- anchor: {"pid": "x-p1", "quote": "", "prefix": "", "suffix": ""} -->\r\n\r\n'
           "**AB:** One.\r\n\r\n---\r\n\r\n## General\r\n\r\n**AB:** Two.\r\n")


def test_set_anchor_replaces_only_the_anchor_line():
    new = {"pid": "x-p2", "quote": "", "prefix": "", "suffix": "", "seen": "a --> b\nc"}
    out = mdstore.set_anchor(THREADS, 0, new)
    assert out.replace(mdstore.anchor_comment(new), "@") == THREADS.replace(
        '<!-- anchor: {"pid": "x-p1", "quote": "", "prefix": "", "suffix": ""} -->', "@")
    assert "\r\n" in out and "\n\n" not in out.replace("\r\n", "")
    assert mdstore.parse(out, ["AB"]).threads[0].anchor == new   # "-->" survives escaped
    with pytest.raises(BadRequest):
        mdstore.set_anchor(THREADS, 1, new)                    # a thread without an anchor
