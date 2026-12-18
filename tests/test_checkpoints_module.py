import pytest

from helpers import get_json, running_server
from lectern.check import check_project
from lectern.context import load_context
from lectern.errors import ConfigError, NotFound
from lectern.modules.checkpoints.module import build_blocks
from lectern.modules.checkpoints.records import Decision, Record
from lectern.modules.reviewer.documents import html_text
from lectern.status import home, status

FAULTY_HISTORY_PLUGIN = '''\
"""A checkpoint history reader whose entries() always fails, for the F1 isolation test."""
from lectern.plugins import reader


@reader("faulty-history", shape="checkpoint")
class FaultyHistory:
    writable = False

    def __init__(self, ctx, options, where):
        pass

    def entries(self):
        raise ValueError("boom")

    def check(self):
        return []
'''

LATEST = "2026-01-12-a"
ITEM_KEYS = {"address", "module", "id", "title", "date", "author", "history", "source", "sha",
             "writable", "acknowledged", "summary", "done", "decisions", "owes", "touched",
             "next", "commits", "blocks"}


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


def test_module_order_and_items(ctx):
    assert list(ctx.modules) == ["checkpoints", "reviewer", "figures", "runs", "map"]
    items = ctx.module("checkpoints").items()
    assert [i["id"] for i in items] == [LATEST, "2026-01-10-a", "journal-2026-01-05",
                                        "journal-2025-12-20", "journal-2025-12-15"]
    latest = items[0]
    assert latest == {"address": f"checkpoints/{LATEST}", "module": "checkpoints", "id": LATEST,
                      "title": "Onset series extended", "date": "2026-01-12", "status": "new",
                      "history": False,
                      "badges": [{"kind": "open-threads", "count": 1},
                                 {"kind": "pending-decisions", "count": 2}]}
    assert items[1]["status"] == "acknowledged" and items[1]["badges"] == []
    assert items[2]["status"] == "history" and items[2]["history"] is True


def test_full_item(ctx):
    item = ctx.module("checkpoints").item(LATEST)
    assert set(item) == ITEM_KEYS
    assert item["source"] == f"checkpoints/{LATEST}.md" and item["writable"] is True
    assert item["acknowledged"] is None and item["author"] == "AI"
    assert item["done"][0]["evidence"] == [
        {"ref": "docs/03-results.md", "kind": "path",
         "href": "/files/project/docs/03-results.md"},
        {"ref": "analysis@3f2a9c1", "kind": "commit", "href": None}]
    assert item["done"][1]["evidence"][0]["kind"] == "address"
    assert item["decisions"][2] == {"n": 3, "text": "Show the trend line on the results figure.",
                                    "state": "approved", "by": "AB", "date": "2026-01-12",
                                    "reason": None, "applied_by": None, "applied_date": None,
                                    "note": None}
    assert item["touched"] == [{"address": "reviewer/03", "title": "Results"},
                               {"address": "reviewer/02", "title": "Methods"}]
    blocks = item["blocks"]
    assert [b["pid"] for b in blocks] == [f"{LATEST}-p{n}" for n in range(1, 14)]
    assert [b["section"] for b in blocks] == ["summary", "done", "done", "decisions",
                                              "decisions", "decisions", "owes", "owes",
                                              "touched", "touched", "next", "commits",
                                              "commits"]
    assert blocks[0]["tag"] == "p" and blocks[0]["text"] == (
        "Extended the onset series and rewrote the results paragraph on the trend. "
        "Two choices about the reference period need a decision.")
    assert blocks[3] == {"pid": f"{LATEST}-p4", "tag": "span", "section": "decisions",
                         "index": 0,
                         "html": "Use the 1991–2020 mean as the reference period.",
                         "text": "Use the 1991–2020 mean as the reference period."}
    assert blocks[8]["text"] == "reviewer/03"
    assert blocks[12]["text"] == "Results: trend paragraph"


def test_older_record_and_history_items(ctx):
    cp = ctx.module("checkpoints")
    old = cp.item("2026-01-10-a")
    assert old["acknowledged"] == {"by": "AB", "date": "2026-01-11"}
    assert [d["state"] for d in old["decisions"]] == ["applied", "rejected"]
    assert old["decisions"][0]["note"] == "noted in the methods"
    assert old["done"][0]["evidence"][0]["href"] == "/files/project/figures/maps/sites.png"
    assert old["done"][0]["evidence"][1]["kind"] == "url"
    journal = cp.item("journal-2025-12-15")
    assert journal["history"] is True and journal["writable"] is False
    assert journal["summary"] == "Installed the three shore cameras and set the capture interval."
    assert [d["text"] for d in journal["done"]] == ["Mounted the north and south cameras.",
                                                    "Set the capture interval to one hour."]
    assert journal["done"][0]["evidence"] == [] and journal["source"] == "journal.md"
    assert [b["section"] for b in journal["blocks"]] == ["summary", "done", "done"]


def test_latest_alias(ctx, example_project):
    cp = ctx.module("checkpoints")
    assert cp.item("latest")["id"] == LATEST
    assert "latest" not in cp.item_ids() and not cp.has_item("latest")
    for name in ("2026-01-10-a.md", "2026-01-12-a.md"):
        (example_project / "checkpoints" / name).unlink()
    assert cp.item("latest")["id"] == "journal-2026-01-05"
    (example_project / "journal.md").unlink()
    with pytest.raises(NotFound):
        cp.item("latest")
    assert cp.home_card() is None and cp.activity() == []


def test_owes(ctx):
    address = f"checkpoints/{LATEST}"
    assert ctx.module("checkpoints").owes() == [
        {"who": "AB", "what": "Decide: Use the 1991–2020 mean as the reference period.",
         "address": address, "kind": "decide", "n": 1},
        {"who": "AB", "what": "Decide: Drop the 1978 station record.", "address": address,
         "kind": "decide", "n": 2},
        {"who": "AI", "what": "Apply: Show the trend line on the results figure.",
         "address": address, "kind": "apply", "n": 3},
        {"who": "AB", "what": "send the station list to the co-author.", "address": address,
         "kind": "declared"},
        {"who": "AI", "what": "regenerate the cover figure with the new reference period.",
         "address": address, "kind": "declared"},
    ]
    assert ctx.module("reviewer").owes() == []


def test_no_home_card(ctx):
    """Checkpoints have no card of their own: each is an Activity entry, and the decisions
    are on the reviewer's "Your turn" list."""
    assert ctx.module("checkpoints").home_card() is None


def test_activity(ctx):
    entries = ctx.module("checkpoints").activity()
    assert [e["address"] for e in entries] == [
        f"checkpoints/{LATEST}", "checkpoints/2026-01-10-a", "checkpoints/journal-2026-01-05",
        "checkpoints/journal-2025-12-20", "checkpoints/journal-2025-12-15"]
    assert entries[0] == {
        "date": "2026-01-12", "kind": "checkpoint", "title": "Onset series extended",
        "address": f"checkpoints/{LATEST}", "by": "AI", "badge": "new",
        "summary": "Extended the onset series and rewrote the results paragraph on the trend. "
                   "Two choices about the reference period need a decision."}
    # history items and acknowledged records are never "new"
    assert [e.get("badge") for e in entries[2:]] == [None, None, None]


def test_activity_drops_the_badge_once_acknowledged(ctx):
    cp = ctx.module("checkpoints")
    cp.acknowledge(LATEST, "AB", cp.item(LATEST)["sha"])
    assert "badge" not in cp.activity()[0]


def test_the_anchored_checkpoint_thread(ctx):
    threads = ctx.threads.list_threads(targets=[f"checkpoints/{LATEST}"])["threads"]
    assert len(threads) == 1
    t = threads[0]
    assert t["waiting_on"] == ["AI"] and t["file"] == f"checkpoints/{LATEST}-review.md"
    blocks = {b["pid"]: b["text"] for b in ctx.module("checkpoints").item(LATEST)["blocks"]}
    assert t["anchor"]["quote"] in blocks[t["anchor"]["pid"]]
    out = ctx.threads.create("checkpoints/journal-2025-12-20", text="Which camera?",
                             author="AB", sha="")
    assert out["file"] == "checkpoints/journal-2025-12-20-review.md"


def test_check_is_clean_then_reports_collisions(ctx, example_project):
    assert check_project(ctx) == []
    cfg = example_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        '[modules.checkpoints.threads]',
        '[[modules.checkpoints.history]]\nreader = "journal-log"\nsource = "journal.md"\n\n'
        '[modules.checkpoints.threads]'), encoding="utf-8")
    problems = check_project(load_context(example_project))
    dupes = [p for p in problems if "duplicate checkpoint id" in p]
    assert len(dupes) == 3
    assert all("journal.md" in p for p in dupes)
    bad = example_project / "checkpoints" / "2026-01-11-a.md"
    bad.write_text("---\nid: 2026-01-11-a\n---\n\n## Owes\n\n- ZZ: x\n", encoding="utf-8")
    problems = check_project(load_context(example_project))
    assert any("2026-01-11-a.md" in p and "'ZZ'" in p for p in problems)


def test_module_config_errors(example_project):
    cfg = example_project / "lectern.toml"
    text = cfg.read_text(encoding="utf-8")
    for old, new, needle in (
            ('reader = "journal-log"', 'reader = "status-table"', "shape"),
            ('[[modules.checkpoints.history]]\nreader = "journal-log"\n',
             '[[modules.checkpoints.history]]\n', "history"),
            ('[[modules.checkpoints.history]]\nreader = "journal-log"\nsource = "journal.md"\n',
             'history = "journal.md"\n', "array of tables"),
            ('dir = "checkpoints"', 'dir = "../elsewhere"', "dir"),
            ('dir = "checkpoints"', 'dir = "checkpoints"\nreader = "markdown-documents"',
             "shape")):
        cfg.write_text(text.replace(old, new, 1), encoding="utf-8")
        with pytest.raises(ConfigError, match=needle):
            load_context(example_project)


def test_a_faulty_history_reader_is_isolated(example_project, capsys):
    (example_project / ".lectern" / "plugins" / "faulty.py").write_text(
        FAULTY_HISTORY_PLUGIN, encoding="utf-8")
    cfg = example_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        'reader = "journal-log"\nsource = "journal.md"', 'reader = "faulty-history"'),
        encoding="utf-8")
    ctx2 = load_context(example_project)
    cp = ctx2.module("checkpoints")
    assert [i["id"] for i in cp.items()] == [LATEST, "2026-01-10-a"]
    assert status(ctx2)["people"]
    assert home(ctx2)["cards"]
    problems = cp.check()
    assert any("entries() failed" in p and "ValueError" in p and "boom" in p for p in problems)
    assert "ValueError" in capsys.readouterr().err


def test_resolve_by_id_skips_the_full_collect(ctx, monkeypatch):
    cp = ctx.module("checkpoints")

    def boom():
        raise AssertionError("_collect should not be called")
    monkeypatch.setattr(cp, "_collect", boom)
    rec, rdr = cp.resolve(LATEST)
    assert rec.id == LATEST and rdr is cp.reader


def test_blocks_escape_and_protect_math():
    rec = Record(id="2026-02-02-a", date="2026-02-02", title="T", author="AI",
                 summary="Use <b>bold</b> & $x_0$ here.",
                 decisions=[Decision(1, "Cite \\cite{smith2020} for $a < b$.", "proposed")])
    blocks = build_blocks(rec)
    assert blocks[0]["html"] == ('Use &lt;b&gt;bold&lt;/b&gt; &amp; '
                                 '<span class="math" data-display="0">x_0</span> here.')
    assert blocks[0]["text"] == "Use <b>bold</b> &  here."
    assert blocks[1]["text"] == "Cite [smith2020] for ."
    assert html_text("") == "" and html_text("a &amp; b") == "a & b"


def test_checkpoints_over_http(ctx):
    with running_server(ctx) as port:
        status, items = get_json(port, "/api/checkpoints/items")
        assert status == 200 and items[0]["id"] == LATEST
        status, item = get_json(port, "/api/checkpoints/items/latest")
        assert status == 200 and item["id"] == LATEST and item["blocks"]
        assert get_json(port, "/api/checkpoints/items/2026-01-01-z")[0] == 404
        status, project = get_json(port, "/api/project")
        assert [m["name"] for m in project["modules"]] == ["checkpoints", "reviewer", "figures",
                                                            "runs", "map"]
