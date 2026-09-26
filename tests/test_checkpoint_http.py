import json

import pytest

from helpers import get_json, post_json, raw_request, running_server
from lectern.context import load_context
from lectern.modules.checkpoints import records

LATEST = "2026-01-12-a"
DRAFT = {
    "title": "Discussion started",
    "summary": "Started the discussion section.",
    "done": [{"text": "Outlined the discussion.", "evidence": ["reviewer/04"]}],
    "next": ["Write the first paragraph."],
}


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(records, "today", lambda: "2026-01-13")


@pytest.fixture
def served(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        yield ctx, port, example_project


def url(*parts):
    return "/api/checkpoints/" + "/".join(str(p) for p in parts)


def test_new_over_http(served):
    _ctx, port, root = served
    status, body = post_json(port, "/api/checkpoints", {"draft": DRAFT, "author": "AI"})
    assert status == 200
    item = body["item"]
    assert item["id"] == "2026-01-13-a" and item["author"] == "AI"
    assert item["done"][0]["evidence"][0]["kind"] == "address"
    assert (root / "checkpoints" / "2026-01-13-a.md").is_file()
    status, body = post_json(port, "/api/checkpoints", {"draft": DRAFT})
    assert status == 200 and body["item"]["id"] == "2026-01-13-b"
    assert body["item"]["author"] == "AB"
    status, body = post_json(port, "/api/checkpoints", {"draft": {"title": ""}})
    assert status == 400
    assert "title: required" in body["error"] and "summary: required" in body["error"]
    assert post_json(port, "/api/checkpoints", {"draft": DRAFT, "author": "ZZ"})[0] == 400
    assert post_json(port, "/api/checkpoints", {})[0] == 400


def test_ack_decide_and_applied_over_http(served, example_project):
    _ctx, port, root = served
    sha = get_json(port, url("items", LATEST))[1]["sha"]
    assert post_json(port, url(LATEST, "ack"), {"sha": sha, "author": "AI"})[0] == 400
    status, body = post_json(port, url(LATEST, "ack"), {"sha": sha})
    assert status == 200
    assert body["item"]["acknowledged"] == {"by": "AB", "date": "2026-01-13"}
    assert post_json(port, url(LATEST, "decisions", 1), {"verdict": "approved",
                                                         "sha": sha})[0] == 409
    sha = body["item"]["sha"]
    status, body = post_json(port, url(LATEST, "decisions", 1),
                             {"verdict": "approved", "sha": sha})
    assert status == 200 and body["item"]["decisions"][0]["state"] == "approved"
    sha = body["item"]["sha"]
    status, body = post_json(port, url(LATEST, "decisions", 1),
                             {"verdict": "rejected", "sha": sha})
    assert status == 400 and "not proposed" in body["error"]
    assert post_json(port, url(LATEST, "decisions", 9),
                     {"verdict": "approved", "sha": sha})[0] == 404
    status, body = post_json(port, url(LATEST, "decisions", 2),
                             {"verdict": "rejected", "reason": "keep it", "sha": sha})
    assert status == 200 and body["item"]["decisions"][1]["reason"] == "keep it"
    sha = body["item"]["sha"]
    assert post_json(port, url(LATEST, "decisions", 1, "applied"), {"sha": sha})[0] == 400
    assert post_json(port, url(LATEST, "decisions", 1, "applied"),
                     {"sha": sha, "author": "AB"})[0] == 400
    status, body = post_json(port, url(LATEST, "decisions", 1, "applied"),
                             {"sha": sha, "author": "AI", "note": "used in figure 2"})
    assert status == 200 and body["item"]["decisions"][0]["state"] == "applied"
    text = (root / "checkpoints" / f"{LATEST}.md").read_text(encoding="utf-8")
    assert ("- [approved AB 2026-01-13; applied AI 2026-01-13 — used in figure 2] Use the "
            "1991–2020 mean as the reference period.") in text
    assert "- [rejected AB 2026-01-13 — keep it] Drop the 1978 station record." in text
    owes = {p["key"]: p["owes"] for p in get_json(port, "/api/status")[1]["people"]}
    assert not [o for o in owes["AB"] if o["kind"] == "decide"]
    assert [o["n"] for o in owes["AI"] if o["kind"] == "apply"] == [3]


def test_latest_unknown_and_history_ids(served):
    _ctx, port, _root = served
    sha = get_json(port, url("items", LATEST))[1]["sha"]
    status, body = post_json(port, url("latest", "ack"), {"sha": sha})
    assert status == 200 and body["item"]["id"] == LATEST
    assert post_json(port, url("2026-01-01-z", "ack"), {"sha": ""})[0] == 404
    status, body = post_json(port, url("journal-2025-12-15", "ack"), {"sha": ""})
    assert status == 400 and "read-only" in body["error"]


def test_checkpoint_writes_keep_the_cross_site_guards(served):
    _ctx, port, root = served
    before = (root / "checkpoints" / f"{LATEST}.md").read_bytes()
    body = json.dumps({"sha": ""}).encode("utf-8")
    assert raw_request(port, "POST", url(LATEST, "ack"), {"Content-Type": "text/plain"},
                       body)[0] == 400
    assert raw_request(port, "POST", url(LATEST, "ack"),
                       {"Content-Type": "application/json", "Origin": "http://evil.example"},
                       body)[0] == 403
    assert (root / "checkpoints" / f"{LATEST}.md").read_bytes() == before
