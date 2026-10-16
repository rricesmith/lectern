import pytest

from lectern.context import load_context
from lectern.errors import BadRequest, Conflict, NotFound
from lectern.threads import mdstore
from lectern.threads.service import clean_anchor, compute_waiting_on

ARCHIVE_TABLE = """
[modules.notes.threads]
live = "reviews/notes/{item}.md"
archive = "reviews/notes/{item}-archive.md"
"""


@pytest.fixture
def ctx(notes_project):
    return load_context(notes_project)


def one(text, ctx, archived=False):
    return mdstore.parse(text, list(ctx.people), archived=archived).threads[0]


def test_waiting_on_rules(ctx):
    people = ctx.people
    assert compute_waiting_on(one("## t\n\n**AB:** a question\n", ctx), people) == ["AI"]
    assert compute_waiting_on(one("## t\n\n**AB:** q\n\n**AI:** answer\n", ctx), people) == ["AB"]
    assert compute_waiting_on(one("## t\n\n**AI:** q\n\n**AB:** [pending]\n", ctx), people) == ["AB"]
    assert compute_waiting_on(one("## t\n\n**AB:** q\n\n**AB:** APPROVED\n", ctx), people) == []
    assert compute_waiting_on(one("## t\n\nno entries\n", ctx), people) == []
    assert compute_waiting_on(one("## t\n\n**AB:** q\n", ctx, archived=True), people) == []


def test_clean_anchor():
    assert clean_anchor(None) is None
    assert clean_anchor({"pid": None, "quote": ""}) is None
    assert clean_anchor({"pid": "x-p1", "extra": 1}) == \
        {"pid": "x-p1", "quote": "", "prefix": "", "suffix": ""}
    with pytest.raises(BadRequest):
        clean_anchor("x")
    with pytest.raises(BadRequest):
        clean_anchor({"pid": 3})


def test_create_new_file_then_append(ctx, notes_project):
    out = ctx.threads.create("notes/alpha", text="Is this right?", author="AB", sha="")
    assert out["thread_id"] == "notes/alpha#0"
    assert out["file"] == "reviews/notes/alpha.md"
    path = notes_project / "reviews" / "notes" / "alpha.md"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("<!-- lectern threads for notes/alpha -->\n")
    assert "## General comment" in text
    with pytest.raises(Conflict):
        ctx.threads.create("notes/alpha", text="again", author="AB", sha="")
    second = ctx.threads.create("notes/alpha", text="Second", author="AB", sha=out["sha"],
                                anchor={"pid": "alpha-p3", "quote": "the rate\nrises"})
    assert second["thread_id"] == "notes/alpha#1"
    threads = ctx.threads.list_threads(targets=["notes/alpha"])["threads"]
    assert threads[1]["header"] == "¶3 · “the rate rises”"
    assert threads[1]["anchor"]["quote"] == "the rate\nrises"


def test_create_validation(ctx):
    with pytest.raises(NotFound):
        ctx.threads.create("notes/gamma", text="x", author="AB", sha="")
    with pytest.raises(NotFound):
        ctx.threads.create("nothere/alpha", text="x", author="AB", sha="")
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="x", author="ZZ", sha="")
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="  ", author="AB", sha="")
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="x", author="AB", sha=None)
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="**AI:** forged", author="AB", sha="")
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="x", author="AB", sha="", header="a\nb")


def test_reply_verdict_and_waiting_on(ctx):
    first = ctx.threads.create("notes/alpha", text="Question?", author="AB", sha="")
    listed = ctx.threads.list_threads(waiting_on="AI")["threads"]
    assert [t["thread_id"] for t in listed] == ["notes/alpha#0"]
    rep = ctx.threads.reply("notes/alpha#0", author="AI", sha=first["sha"], text="Answer.")
    assert rep["thread_id"] == "notes/alpha#0"
    assert ctx.threads.list_threads(waiting_on="AI")["threads"] == []
    assert [t["thread_id"] for t in ctx.threads.list_threads(waiting_on="AB")["threads"]] == \
        ["notes/alpha#0"]
    done = ctx.threads.reply("notes/alpha#0", author="AB", sha=rep["sha"], verdict="APPROVED")
    t = ctx.threads.list_threads(targets=["notes/alpha"])["threads"][0]
    assert t["state"] == "resolved" and t["entries"][-1] == \
        {"speaker": "AB", "text": "APPROVED", "verdict": "approved"}
    assert ctx.threads.list_threads(state="open")["threads"] == []
    with pytest.raises(Conflict):
        ctx.threads.reply("notes/alpha#0", author="AB", sha=first["sha"], text="stale")
    with pytest.raises(BadRequest):
        ctx.threads.reply("notes/alpha#0", author="AB", sha=done["sha"])
    with pytest.raises(BadRequest):
        ctx.threads.reply("notes/alpha#0", author="AB", sha=done["sha"], verdict="maybe")
    with pytest.raises(NotFound):
        ctx.threads.reply("notes/alpha#7", author="AB", sha=done["sha"], text="x")
    with pytest.raises(NotFound):
        ctx.threads.reply("notes/beta#0", author="AB", sha="", text="x")
    with pytest.raises(BadRequest):
        ctx.threads.list_threads(state="closed")
    with pytest.raises(BadRequest):
        ctx.threads.list_threads(waiting_on="ZZ")


def test_an_agent_cannot_close_a_thread(ctx, notes_project):
    """P5 spec §3: only a reviewer closes a thread. A closing note an agent wrote by hand
    leaves the thread open and waiting on the reviewer; the service refuses to write one."""
    first = ctx.threads.create("notes/alpha", text="Question?", author="AB", sha="")
    path = notes_project / "reviews" / "notes" / "alpha.md"
    path.write_text(path.read_text(encoding="utf-8") + "\n**AI:** RESOLVED 2026-01-01 — done\n",
                    encoding="utf-8")
    t = ctx.threads.list_threads(targets=["notes/alpha"])["threads"][0]
    assert t["state"] == "open" and t["waiting_on"] == ["AB"]
    assert "verdict" not in t["entries"][-1]
    assert ctx.threads.open_count(ctx.module("notes"), "alpha") == 1
    sha = ctx.threads.target("notes/alpha")["sha"]
    with pytest.raises(BadRequest, match="only a reviewer approves or rejects"):
        ctx.threads.reply("notes/alpha#0", author="AI", sha=sha, verdict="approved")
    for text in ("APPROVED", "**REJECTED** no", "RESOLVED 2026-01-02"):
        with pytest.raises(BadRequest, match="only a reviewer closes a thread"):
            ctx.threads.reply("notes/alpha#0", author="AI", sha=sha, text=text)
        with pytest.raises(BadRequest, match="only a reviewer closes a thread"):
            ctx.threads.create("notes/beta", text=text, author="AI", sha="")
    ctx.threads.reply("notes/alpha#0", author="AI", sha=sha, text="Resolved in the draft.")
    sha = ctx.threads.target("notes/alpha")["sha"]
    ctx.threads.reply("notes/alpha#0", author="AB", sha=sha, text="RESOLVED 2026-01-03")
    assert ctx.threads.list_threads(targets=["notes/alpha"])["threads"][0]["state"] == "resolved"
    assert first["thread_id"] == "notes/alpha#0"


def test_targets_and_open_count(ctx):
    ctx.threads.create("notes/alpha", text="Q1", author="AB", sha="")
    data = ctx.threads.list_threads()
    by_address = {t["address"]: t for t in data["targets"]}
    assert by_address["notes/alpha"]["file"] == "reviews/notes/alpha.md"
    assert by_address["notes/alpha"]["sha"]
    assert by_address["notes/beta"] == {"address": "notes/beta", "file": None, "sha": ""}
    assert ctx.threads.target("notes/beta")["sha"] == ""
    assert ctx.threads.open_count(ctx.module("notes"), "alpha") == 1
    assert ctx.threads.open_count(ctx.module("notes"), "beta") == 0


def test_open_count_ignores_a_header_with_no_entries(ctx, notes_project):
    ctx.threads.create("notes/alpha", text="Q1", author="AB", sha="")
    path = notes_project / "reviews" / "notes" / "alpha.md"
    # A "## " header with nothing under it -- e.g. a leftover section title -- parses as a
    # thread with entries == [] and resolved == False; it must not inflate the open badge.
    path.write_text(path.read_text(encoding="utf-8") + "\n---\n\n## Another\n\n",
                    encoding="utf-8")
    assert len(mdstore.parse(path.read_text(encoding="utf-8"),
                             list(ctx.people)).threads) == 2   # sanity: really two threads
    assert ctx.threads.open_count(ctx.module("notes"), "alpha") == 1


def test_archived_threads_are_namespaced_and_read_only(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + ARCHIVE_TABLE, encoding="utf-8")
    reviews = notes_project / "reviews" / "notes"
    reviews.mkdir(parents=True)
    (reviews / "alpha.md").write_text("## live\n\n**AB:** open question\n", encoding="utf-8")
    (reviews / "alpha-archive.md").write_text(
        "## old one\n\n**AB:** q\n\n**AI:** a\n\n## old two\n\n**AB:** trailed off\n",
        encoding="utf-8")
    ctx = load_context(notes_project)
    threads = ctx.threads.list_threads(targets=["notes/alpha"])["threads"]
    assert [t["thread_id"] for t in threads] == ["notes/alpha#0", "notes/alpha#a0",
                                                 "notes/alpha#a1"]
    arch = threads[2]
    assert arch["archived"] and arch["state"] == "resolved" and arch["waiting_on"] == []
    assert arch["file"] == "reviews/notes/alpha-archive.md"
    with pytest.raises(BadRequest, match="read-only"):
        ctx.threads.reply("notes/alpha#a0", author="AB", sha=arch["sha"], text="x")


def test_crlf_file_stays_crlf(ctx, notes_project):
    reviews = notes_project / "reviews" / "notes"
    reviews.mkdir(parents=True)
    path = reviews / "alpha.md"
    path.write_bytes(b"# Threads\r\n\r\n## one\r\n\r\n**AB:** q\r\n\r\n**AI:** [pending]\r\n")
    sha = ctx.threads.target("notes/alpha")["sha"]
    out = ctx.threads.reply("notes/alpha#0", author="AI", sha=sha, text="line one\nline two")
    ctx.threads.create("notes/alpha", text="new", author="AB", sha=out["sha"])
    data = path.read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n")
    assert b"[pending]" not in data
