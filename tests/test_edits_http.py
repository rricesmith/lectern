"""The editing routes on a running server: a block's source, saving, reverting, the reviewer's
OK on an agent's note, the edit listing, and the edits a reviewer item carries."""
import json

import pytest

from helpers import get_json, post_json, raw_request, running_server
from lectern.context import load_context
from lectern.modules.checkpoints import records
from lectern.modules.reviewer import documents
from test_edits import BOM, PHOTOS_LINE, TODAY, configure, log_of

SOURCE = "/api/reviewer/source"
EDITS = "/api/reviewer/edits"


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(records, "today", lambda: TODAY)


@pytest.fixture
def md(example_project):
    return configure(example_project)


def served(root):
    return running_server(load_context(root))


def source(port, item_id, pid):
    return get_json(port, f"{SOURCE}?item={item_id}&pid={pid}")


def edit(port, item_id, pid, after, **over):
    status, src = source(port, item_id, pid)
    assert status == 200, src
    body = {"item": item_id, "pid": pid, "path": src["path"], "line_start": src["line_start"],
            "line_end": src["line_end"], "before": src["text"], "after": after}
    body.update(over)
    return post_json(port, EDITS, body)


def set_state(root, item_id, n, **fields):
    log = root / "reviews" / "edits" / f"{item_id}.json"
    data = json.loads(log.read_text("utf-8"))
    for entry in data["edits"]:
        if entry["n"] == n:
            entry.update(fields)
    log.write_text(json.dumps(data), encoding="utf-8")


# -- a block's source ------------------------------------------------------------------------

def test_source_gives_a_blocks_lines_and_text(md):
    with served(md) as port:
        assert source(port, "02", "02-p2") == (200, {
            "path": "docs/02-methods.md", "line_start": 5, "line_end": 5, "text": PHOTOS_LINE,
            "shared_with": []})


def test_source_text_has_lf_line_ends_whatever_the_file_uses(md):
    (md / "docs" / "05-notes.md").write_bytes(BOM + b"# Notes\r\n\r\nOne line,\r\ntwo lines.\r\n")
    with served(md) as port:
        status, got = source(port, "05", "05-p1")
    assert status == 200
    assert (got["line_start"], got["line_end"], got["text"]) == (3, 4, "One line,\ntwo lines.")


def test_a_file_with_a_carriage_return_ending_no_line_does_not_open(md):
    (md / "docs" / "05-notes.md").write_bytes(b"# Notes\n\nOne line,\rtwo lines.\n")
    with served(md) as port:
        status, got = source(port, "05", "05-p1")
    assert status == 400 and "carriage return" in got["error"]


def test_a_shared_span_opens_whole_and_names_the_other_blocks(example_latex_project):
    root = configure(example_latex_project)
    intro = root / "chapters" / "intro.tex"
    intro.write_bytes(intro.read_bytes() + b"\n\\section{Tail} Under the tail heading,\n"
                                           b"which runs on.\n")
    blocks = load_context(root).module("reviewer").item("intro")["blocks"]
    heading, para = blocks[-2], blocks[-1]
    assert heading["source"]["line_end"] < para["source"]["line_end"]
    with served(root) as port:
        status, got = source(port, "intro", heading["pid"])
        assert status == 200
        assert got["text"] == "\\section{Tail} Under the tail heading,\nwhich runs on."
        assert (got["line_start"], got["line_end"]) == (para["source"]["line_start"],
                                                         para["source"]["line_end"])
        assert got["shared_with"] == [para["pid"]]
        assert source(port, "intro", para["pid"])[1]["shared_with"] == [heading["pid"]]


def test_source_refusals(example_project, monkeypatch):
    with served(example_project) as port:
        status, got = source(port, "02", "02-p2")
        assert status == 400 and "editing" in got["error"]
    configure(example_project)
    with served(example_project) as port:
        assert source(port, "99", "99-p1")[0] == 404
        assert source(port, "02", "02-p99")[0] == 404
        assert source(port, "..", "02-p1")[0] == 400
        assert get_json(port, f"{SOURCE}?item=02")[0] == 400
    monkeypatch.setattr(documents, "align", lambda *a: [])
    with served(example_project) as port:
        status, got = source(port, "02", "02-p2")
        assert status == 400 and "lines" in got["error"]


# -- saving and reverting --------------------------------------------------------------------

def test_a_save_through_the_route(md):
    path = md / "docs" / "02-methods.md"
    with served(md) as port:
        status, out = edit(port, "02", "02-p2", PHOTOS_LINE.replace("hour", "half hour"))
    assert status == 200
    assert out == {"edit_id": "reviewer/02~e1", "path": "docs/02-methods.md",
                   "line_start": 5, "line_end": 5}
    assert b"on the half hour" in path.read_bytes()
    assert log_of(md, "02")["edits"][0]["author"] == "AB"      # the default author


def test_save_refusals_through_the_route(md):
    path = md / "docs" / "02-methods.md"
    old = path.read_bytes()
    with served(md) as port:
        status, got = edit(port, "02", "02-p2", "X.", author="AI")
        assert status == 400 and "reviewer" in got["error"]
        assert edit(port, "02", "02-p2", "X.", before="Not the text.")[0] == 409
        assert edit(port, "02", "02-p2", "X.", path="lectern.toml")[0] == 400
        assert edit(port, "02", "02-p2", "X.", line_start="5")[0] == 400
        assert edit(port, "02", "02-p2", "X.", item="99")[0] == 404
        status, _h, _b = raw_request(port, "POST", EDITS, {"Content-Type": "application/json",
                                                           "Origin": "http://evil.example"},
                                     b"{}")
        assert status == 403
        status, _h, _b = raw_request(port, "POST", EDITS, {"Content-Type": "text/plain"}, b"{}")
        assert status == 400
    assert path.read_bytes() == old


def test_every_edit_route_refuses_while_editing_is_off(example_project):
    with served(example_project) as port:
        body = {"item": "02", "pid": "02-p2", "path": "docs/02-methods.md", "line_start": 5,
                "line_end": 5, "before": PHOTOS_LINE, "after": "X."}
        for path, payload in ((EDITS, body), (EDITS + "/revert", {"edit_id": "reviewer/02~e1"}),
                              (EDITS + "/noted", {"edit_id": "reviewer/02~e1"})):
            status, got = post_json(port, path, payload)
            assert status == 400 and "editing" in got["error"], path
        status, got = get_json(port, EDITS)
        assert status == 400 and "editing" in got["error"]


def test_revert_through_the_route(md):
    path = md / "docs" / "02-methods.md"
    old = path.read_bytes()
    with served(md) as port:
        edit_id = edit(port, "02", "02-p2", "Replaced.")[1]["edit_id"]
        status, got = post_json(port, EDITS + "/revert", {"edit_id": edit_id, "author": "AI"})
        assert status == 400 and "reviewer" in got["error"]
        status, got = post_json(port, EDITS + "/revert", {"edit_id": edit_id})
        assert status == 200 and got["edit_id"] == edit_id
        assert path.read_bytes() == old
        assert post_json(port, EDITS + "/revert", {"edit_id": edit_id})[0] == 400
        assert post_json(port, EDITS + "/revert", {"edit_id": "reviewer/02~e9"})[0] == 404
        assert post_json(port, EDITS + "/revert", {"edit_id": 3})[0] == 400
        second = edit(port, "02", "02-p2", "Replaced.")[1]["edit_id"]
        path.write_bytes(path.read_bytes().replace(b"Replaced.", b"Replaced twice."))
        assert post_json(port, EDITS + "/revert", {"edit_id": second})[0] == 409


def test_the_reviewer_marks_an_agents_note_as_seen(md):
    with served(md) as port:
        edit_id = edit(port, "02", "02-p2", "Replaced.")[1]["edit_id"]
        status, got = post_json(port, EDITS + "/noted", {"edit_id": edit_id})
        assert status == 400                              # not accepted with a note yet
        set_state(md, "02", 1, state="accepted", note="Fixed a typo in it.")
        status, got = post_json(port, EDITS + "/noted", {"edit_id": edit_id, "author": "AI"})
        assert status == 400 and "reviewer" in got["error"]
        status, got = post_json(port, EDITS + "/noted", {"edit_id": edit_id})
        assert status == 200 and got == {"edit_id": edit_id, "noted": True}
        assert log_of(md, "02")["edits"][0]["noted"] is True
        set_state(md, "02", 1, note=None, noted=False)
        assert post_json(port, EDITS + "/noted", {"edit_id": edit_id})[0] == 400


# -- the item and the listing ----------------------------------------------------------------

def test_a_reviewer_item_carries_every_edit_with_where_it_is_now(md):
    with served(md) as port:
        first = edit(port, "02", "02-p2", PHOTOS_LINE.replace("hour", "half hour"))[1]
        second = edit(port, "02", "02-p4", "The onset date is a new sentence.")[1]
        post_json(port, EDITS + "/revert", {"edit_id": second["edit_id"]})
        status, item = get_json(port, "/api/reviewer/items/02")
    assert status == 200 and item["editable"] is True
    edits = {e["edit_id"]: e for e in item["edits"]}
    assert list(edits) == ["reviewer/02~e1", "reviewer/02~e2"]
    one = edits["reviewer/02~e1"]
    assert one["effective"] == "unreviewed" and one["state"] == "unreviewed"
    assert one["now"] == {"pid": "02-p2", "status": "block", "path": "docs/02-methods.md",
                          "line_start": 5, "line_end": 5}
    assert one["after_text"] == next(b["text"] for b in item["blocks"] if b["pid"] == "02-p2")
    assert one["thread_now"] is None
    assert edits["reviewer/02~e2"]["effective"] == "reverted"
    assert first["edit_id"] == "reviewer/02~e1"


def test_an_item_without_editing_carries_no_edits(md):
    with served(md) as port:
        edit(port, "02", "02-p2", "Replaced.")
    config = md / "lectern.toml"
    config.write_text(config.read_text("utf-8").replace("editing = true", "editing = false"),
                      encoding="utf-8", newline="\n")
    with served(md) as port:
        status, item = get_json(port, "/api/reviewer/items/02")
    assert status == 200 and item["editable"] is False and item["edits"] == []


def test_a_removed_blocks_edit_is_nowhere_now(md):
    with served(md) as port:
        edit(port, "02", "02-p2", "")
        item = get_json(port, "/api/reviewer/items/02")[1]
    assert item["edits"][0]["now"] is None


def test_the_listing_filters_by_target_and_state(md):
    with served(md) as port:
        edit(port, "02", "02-p2", "Replaced.")
        edit(port, "01", "01-p2", "Replaced too.")
        edit(port, "01", "01-p3", "Replaced three.")
        post_json(port, EDITS + "/revert", {"edit_id": "reviewer/01~e2"})
        status, got = get_json(port, EDITS)
        assert status == 200
        assert [e["edit_id"] for e in got["edits"]] == ["reviewer/01~e1", "reviewer/01~e2",
                                                        "reviewer/02~e1"]
        got = get_json(port, EDITS + "?target=reviewer/01&state=unreviewed")[1]
        assert [e["edit_id"] for e in got["edits"]] == ["reviewer/01~e1"]
        got = get_json(port, EDITS + "?target=reviewer/01&target=reviewer/02&state=all")[1]
        assert len(got["edits"]) == 3
        assert get_json(port, EDITS + "?state=flagged")[1] == {"edits": []}
        assert get_json(port, EDITS + "?state=open")[0] == 400
        assert get_json(port, EDITS + "?target=figures/onset-map")[0] == 400
        assert get_json(port, EDITS + "?target=reviewer/99")[0] == 404
