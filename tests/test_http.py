import json
import sys
import urllib.parse

import pytest

from helpers import get_json, post_json, raw_request, running_server
from lectern.context import load_context
from lectern.http.server import MAX_BODY_BYTES, make_server, serve


@pytest.fixture
def served(notes_project):
    ctx = load_context(notes_project)
    with running_server(ctx) as port:
        yield ctx, port, notes_project


def test_project_and_items(served):
    ctx, port, notes_project = served
    status, body = get_json(port, "/api/project")
    assert status == 200
    assert body["title"] == "Notes test" and body["name"] == "lectern"
    assert body["root"] == str(notes_project.resolve())
    assert body["reviewer"] == "AB"
    assert body["people"][1] == {"key": "AI", "name": "Assistant", "role": "agent"}
    assert body["modules"] == [{"name": "notes", "title": "Notes"}]
    assert get_json(port, "/api/notes/items")[1][0]["id"] == "alpha"
    assert get_json(port, "/api/notes/items/beta")[1]["body"] == "The beta note."
    assert get_json(port, "/api/notes/items/gamma")[0] == 404
    assert get_json(port, "/api/notes/items/..")[0] == 400
    assert get_json(port, "/api/nothere/items")[0] == 404
    assert get_json(port, "/api/nowhere")[0] == 404


def test_headers_on_every_response(served):
    _ctx, port, _ = served
    for path in ("/", "/api/project", "/api/notes/items", "/nope"):
        _status, headers, _body = raw_request(port, "GET", path)
        assert headers.get("Cache-Control") == "no-store", path
        assert headers.get("X-Content-Type-Options") == "nosniff", path


def test_static_and_module_assets(served):
    _ctx, port, _ = served
    status, headers, body = raw_request(port, "GET", "/")
    assert status == 200 and headers["Content-Type"].startswith("text/html")
    status, headers, _ = raw_request(port, "GET", "/modules/notes/view.js")
    assert status == 200 and headers["Content-Type"].startswith("text/javascript")
    assert raw_request(port, "GET", "/web/../../pyproject.toml")[0] == 404
    assert raw_request(port, "GET", "/web/%2e%2e/%2e%2e/pyproject.toml")[0] == 404
    assert raw_request(port, "GET", "/modules/notes/../notes.py")[0] == 404
    assert raw_request(port, "GET", "/modules/nothere/view.js")[0] == 404


def test_files_route_is_contained_per_root(served):
    _ctx, port, root = served
    status, headers, body = raw_request(port, "GET", "/files/data/table.csv")
    assert status == 200 and body == b"a,b\n1,2\n"
    assert raw_request(port, "GET", "/files/project/data/table.csv")[0] == 200
    assert raw_request(port, "GET", "/files/data/../lectern.toml")[0] == 404
    assert raw_request(port, "GET", "/files/data/%2e%2e/lectern.toml")[0] == 404
    assert raw_request(port, "GET", "/files/project/../../outside.txt")[0] == 404
    assert raw_request(port, "GET", "/files/nope/table.csv")[0] == 404
    assert raw_request(port, "GET", "/files/data/")[0] == 404


@pytest.mark.parametrize("shape", [r"\\host\share\x", "//host/share/x", "C:/x", "x:y"])
def test_files_and_web_routes_reject_absolute_and_drive_paths(served, shape):
    _ctx, port, _ = served
    encoded = urllib.parse.quote(shape, safe="")
    assert raw_request(port, "GET", f"/files/data/{encoded}")[0] == 404
    assert raw_request(port, "GET", f"/web/{encoded}")[0] == 404


def test_files_are_sandboxed_by_default_except_pdf(served):
    _ctx, port, root = served
    (root / "data" / "page.html").write_text("<script>1</script>", encoding="utf-8")
    (root / "data" / "page.xhtml").write_text(
        "<html xmlns='http://www.w3.org/1999/xhtml'><script>1</script></html>",
        encoding="utf-8")
    (root / "data" / "doc.xml").write_text("<root/>", encoding="utf-8")
    (root / "data" / "pic.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>",
                                           encoding="utf-8")
    (root / "data" / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (root / "data" / "doc.pdf").write_bytes(b"%PDF-1.4\n")
    # Every type below is sandboxed -- .xhtml/.xht (application/xhtml+xml) and .xml/.xsl
    # (text/xml) execute script just like .html does, and a plain data/image type (.png, .csv)
    # is sandboxed too even though it makes no functional difference to how it renders.
    for name in ("page.html", "page.xhtml", "doc.xml", "pic.svg", "pic.png", "table.csv"):
        _status, headers, _ = raw_request(port, "GET", f"/files/data/{name}")
        assert headers.get("Content-Security-Policy") == "sandbox", name
    # application/pdf is the one exception.
    _status, headers, _ = raw_request(port, "GET", "/files/data/doc.pdf")
    assert "Content-Security-Policy" not in headers


def test_shell_and_module_static_carry_csp(served):
    _ctx, port, _ = served
    expected = "script-src 'self'; object-src 'none'; frame-ancestors 'none'"
    for path in ("/", "/index.html", "/web/shell.js", "/modules/notes/view.js"):
        _status, headers, _ = raw_request(port, "GET", path)
        assert headers.get("Content-Security-Policy") == expected, path


def test_host_header_is_checked(served):
    _ctx, port, _ = served
    assert raw_request(port, "GET", "/api/project", {"Host": f"evil.example:{port}"})[0] == 403
    assert raw_request(port, "GET", "/api/project", {"Host": f"localhost:{port}"})[0] == 200


def test_write_guards(served):
    ctx, port, root = served
    body = json.dumps({"target": "notes/alpha", "text": "should not be written",
                       "sha": ""}).encode("utf-8")
    for ctype in ("text/plain", "application/x-www-form-urlencoded", None):
        assert raw_request(port, "POST", "/api/threads", {"Content-Type": ctype}, body)[0] == 400
    assert raw_request(port, "POST", "/api/threads",
                       {"Content-Type": "application/json", "Origin": "http://evil.example"},
                       body)[0] == 403
    assert raw_request(port, "POST", "/api/threads",
                       {"Content-Type": "application/json",
                        "Content-Length": "not-a-number"})[0] == 400
    assert raw_request(port, "POST", "/api/threads",
                       {"Content-Type": "application/json",
                        "Content-Length": str(MAX_BODY_BYTES + 1)})[0] == 400
    assert raw_request(port, "POST", "/api/threads", {"Content-Type": "application/json"},
                       bytes((0x80, 0x80, 0x80, 0x80)))[0] == 400
    assert raw_request(port, "POST", "/api/threads", {"Content-Type": "application/json"},
                       b"[1, 2]")[0] == 400
    assert post_json(port, "/api/threads", {"target": "notes/alpha", "text": "x"})[0] == 400
    assert post_json(port, "/api/threads", {"target": "notes/alpha", "text": "x",
                                            "sha": None})[0] == 400
    assert post_json(port, "/api/threads", {"target": "notes/*", "text": "x",
                                            "sha": ""})[0] == 400
    assert post_json(port, "/api/threads", {"target": "notes/alpha", "text": "x", "sha": "",
                                            "author": "ZZ"})[0] == 400
    assert post_json(port, "/api/nowhere", {})[0] == 404
    assert not (root / "reviews").exists()


def test_lone_surrogate_in_text_is_400_not_500(served):
    """A lone UTF-16 surrogate cannot be UTF-8 encoded; it can only arrive as a JSON \\uD800
    escape (pure ASCII on the wire), decoded by json.loads into a real surrogate character.
    Unguarded, that blows up later as an unnamed 500 (the encode happens deep in safewrite);
    caught at input validation it is a 400 naming the field instead."""
    _ctx, port, root = served
    body = b'{"target": "notes/alpha", "text": "bad \\ud800 surrogate", "sha": ""}'
    status, _headers, resp = raw_request(port, "POST", "/api/threads",
                                         {"Content-Type": "application/json"}, body)
    assert status == 400
    assert "text" in json.loads(resp)["error"]
    assert not (root / "reviews").exists()


def test_lone_surrogate_in_anchor_is_400_not_500(served):
    _ctx, port, root = served
    body = (b'{"target": "notes/alpha", "text": "ok", "sha": "", '
           b'"anchor": {"pid": "alpha-p1", "quote": "bad \\ud800"}}')
    status, _headers, resp = raw_request(port, "POST", "/api/threads",
                                         {"Content-Type": "application/json"}, body)
    assert status == 400
    assert "anchor" in json.loads(resp)["error"]
    assert not (root / "reviews").exists()


def test_same_origin_write_reaches_the_sha_check(served):
    _ctx, port, root = served
    (root / "reviews" / "notes").mkdir(parents=True)
    (root / "reviews" / "notes" / "alpha.md").write_text("## t\n\n**AB:** q\n",
                                                         encoding="utf-8")
    status, body = post_json(port, "/api/threads",
                             {"target": "notes/alpha", "text": "x", "sha": "deadbeef"},
                             {"Origin": f"http://127.0.0.1:{port}"})
    assert status == 409 and "changed on disk" in body["error"]


def test_invalid_utf8_thread_file_names_itself_instead_of_an_unnamed_500(served):
    _ctx, port, root = served
    (root / "reviews" / "notes").mkdir(parents=True)
    (root / "reviews" / "notes" / "alpha.md").write_bytes(
        b"## t\n\n**AB:** bad byte \xff here\n")
    status, _headers, body = raw_request(port, "GET", "/api/threads?target=notes/alpha")
    assert 400 <= status < 600
    err = json.loads(body)["error"]
    assert "alpha.md" in err
    assert "internal error" not in err.lower()


def test_create_reply_and_list_over_http(served):
    ctx, port, root = served
    status, created = post_json(port, "/api/threads",
                                {"target": "notes/alpha", "text": "reaches disk", "sha": "",
                                 "anchor": {"pid": "alpha-p2", "quote": "note"}})
    assert status == 200 and created["thread_id"] == "notes/alpha#0"
    text = (root / "reviews" / "notes" / "alpha.md").read_text(encoding="utf-8")
    assert "**AB:** reaches disk" in text
    status, listed = get_json(port, "/api/threads?target=notes/alpha&target=notes/beta")
    assert status == 200
    assert [t["address"] for t in listed["targets"]] == ["notes/alpha", "notes/beta"]
    assert listed["targets"][0]["sha"] == created["sha"]
    assert listed["threads"][0]["waiting_on"] == ["AI"]
    status, replied = post_json(port, "/api/threads/entries",
                                {"thread_id": "notes/alpha#0", "text": "agent reply",
                                 "sha": created["sha"], "author": "AI"})
    assert status == 200
    assert post_json(port, "/api/threads/entries",
                     {"thread_id": "notes/alpha#0", "verdict": "approved",
                      "sha": replied["sha"], "author": "AI"})[0] == 400
    status, verdict = post_json(port, "/api/threads/entries",
                                {"thread_id": "notes/alpha#0", "verdict": "approved",
                                 "sha": replied["sha"]})
    assert status == 200
    status, listed = get_json(port, "/api/threads?state=resolved")
    assert [t["thread_id"] for t in listed["threads"]] == ["notes/alpha#0"]
    assert get_json(port, "/api/threads?waiting_on=ZZ")[0] == 400
    assert post_json(port, "/api/threads/entries",
                     {"thread_id": "notes/alpha#a0", "text": "x",
                      "sha": verdict["sha"]})[0] == 400
    assert post_json(port, "/api/threads/entries",
                     {"thread_id": "notes/alpha#0", "text": "x", "sha": "stale"})[0] == 409


@pytest.mark.skipif(sys.platform != "win32", reason="SO_EXCLUSIVEADDRUSE is a Windows guard")
def test_second_bind_on_same_port_is_exclusive_on_windows(notes_project):
    ctx = load_context(notes_project)
    first = make_server(ctx, port=0)
    port = first.server_address[1]
    try:
        with pytest.raises(OSError):
            make_server(ctx, port=port)
    finally:
        first.server_close()


def test_serve_reports_a_taken_port_instead_of_crashing(notes_project, capsys):
    ctx = load_context(notes_project)
    first = make_server(ctx, port=0)
    port = first.server_address[1]
    try:
        rc = serve(load_context(notes_project), port=port)
        assert rc == 1
        err = capsys.readouterr().err
        assert "cannot listen" in err and "--port N" in err
    finally:
        first.server_close()


def test_internal_errors_do_not_leak(served, monkeypatch):
    ctx, port, _ = served

    def boom(*args, **kwargs):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(ctx.threads, "list_threads", boom)
    status, _headers, body = raw_request(port, "GET", "/api/threads")
    assert status == 500
    assert b"secret detail" not in body and b"Traceback" not in body
