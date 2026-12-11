"""Core routes. Module routes are tried after these."""
from __future__ import annotations

import re
import urllib.parse
from pathlib import Path

from .. import NAME
from ..address import valid_item_id, valid_module_name
from ..errors import BadRequest, NotFound, check_utf8_encodable
from ..files import resolve_in_root
from .server import WEB_DIR, file_response, json_response

MODULE_STATIC_RE = re.compile(r"/modules/([^/]+)/(.+)")
FILES_RE = re.compile(r"/files/([^/]+)/(.+)")
ITEMS_RE = re.compile(r"/api/([^/]+)/items")
ITEM_RE = re.compile(r"/api/([^/]+)/items/([^/]+)")

# Shell and module static (our own JS/CSS/HTML): a real script-src policy.
SHELL_CSP = "script-src 'self'; object-src 'none'; frame-ancestors 'none'"
# Every file served from a configured file root (arbitrary project content) is fully sandboxed
# by default -- no allow-same-origin, so a script in a project file (not just .html/.svg but
# also .xhtml/.xht, which browsers execute as application/xhtml+xml, and .xml/.xsl, which can
# carry an embedded stylesheet or script) can never reach the API. The one exception is
# application/pdf: browsers do not execute script from a bare PDF response the way they do from
# an HTML-family document, and some PDF viewers behave oddly under a sandboxed response. Plain
# data/image types (csv, png, ...) get the header too, harmlessly -- it does not affect how an
# <img> or a table renders.
SANDBOX_CSP = "sandbox"
_UNSANDBOXED_TYPES = ("application/pdf",)


def _shell_response(path: Path):
    response = file_response(path)
    response.headers["Content-Security-Policy"] = SHELL_CSP
    return response


def _static(base: Path, rel: str, *, shell: bool):
    target = resolve_in_root(base, urllib.parse.unquote(rel))
    if target is None or not target.is_file():
        raise NotFound("not found")
    if shell:
        return _shell_response(target)
    response = file_response(target)
    if response.content_type.split(";")[0].strip() not in _UNSANDBOXED_TYPES:
        response.headers["Content-Security-Policy"] = SANDBOX_CSP
    return response


def _module(ctx, name: str):
    if not valid_module_name(name):
        raise NotFound(f"no module named {name!r} is enabled")
    return ctx.module(name)


def _project(ctx):
    return json_response({
        "name": NAME,
        "title": ctx.config.title,
        "root": str(ctx.root),
        "reviewer": ctx.config.reviewer.key,
        "people": [p.to_json() for p in ctx.people.values()],
        "modules": [{"name": m.name, "title": m.title} for m in ctx.modules.values()],
    })


def _one(query: dict, key: str):
    values = query.get(key)
    return values[-1] if values else None


def _author(ctx, body: dict) -> str:
    author = body.get("author")
    if author is None:
        return ctx.config.reviewer.key
    if author not in ctx.people:
        raise BadRequest(f"author: {author!r} is not in [people]")
    return author


def _require_sha(body: dict) -> str:
    sha = body.get("sha")
    if not isinstance(sha, str):
        raise BadRequest('sha: required (use "" when the thread file does not exist yet)')
    return sha


def _string(body: dict, key: str, required: bool) -> str | None:
    value = body.get(key)
    if value is None:
        if required:
            raise BadRequest(f"{key}: required")
        return None
    if not isinstance(value, str):
        raise BadRequest(f"{key}: must be a string")
    return check_utf8_encodable(value, key)


def _get(req):
    ctx, p = req.ctx, req.path
    if p in ("/", "/index.html"):
        return _shell_response(WEB_DIR / "index.html")
    if p.startswith("/web/"):
        return _static(WEB_DIR, p[len("/web/"):], shell=True)
    m = MODULE_STATIC_RE.fullmatch(p)
    if m:
        module = _module(ctx, m.group(1))
        if module.static_dir is None:
            raise NotFound("not found")
        return _static(Path(module.static_dir), m.group(2), shell=True)
    m = FILES_RE.fullmatch(p)
    if m:
        root = ctx.roots.get(urllib.parse.unquote(m.group(1)))
        if root is None:
            raise NotFound("no such file root")
        return _static(root, m.group(2), shell=False)
    if p == "/api/project":
        return _project(ctx)
    if p == "/api/status":
        from ..status import status
        return json_response(status(ctx))
    if p == "/api/home":
        from ..status import home
        return json_response(home(ctx))
    if p == "/api/threads":
        q = req.query
        return json_response(ctx.threads.list_threads(
            targets=q.get("target") or None, waiting_on=_one(q, "waiting_on"),
            state=_one(q, "state") or "all"))
    m = ITEMS_RE.fullmatch(p)
    if m:
        return json_response(_module(ctx, m.group(1)).items())
    m = ITEM_RE.fullmatch(p)
    if m:
        module = _module(ctx, m.group(1))
        item_id = urllib.parse.unquote(m.group(2))
        if not valid_item_id(item_id):
            raise BadRequest(f"invalid item id {item_id!r}")
        return json_response(module.item(item_id))
    return None


def _post(req):
    ctx, p, body = req.ctx, req.path, req.body
    if p == "/api/threads":
        return json_response(ctx.threads.create(
            _string(body, "target", True), text=_string(body, "text", True),
            author=_author(ctx, body), sha=_require_sha(body), anchor=body.get("anchor"),
            header=_string(body, "header", False)))
    if p == "/api/threads/entries":
        return json_response(ctx.threads.reply(
            _string(body, "thread_id", True), author=_author(ctx, body),
            sha=_require_sha(body), text=_string(body, "text", False) or "",
            verdict=_string(body, "verdict", False)))
    return None


def dispatch(req):
    response = _get(req) if req.method == "GET" else _post(req)
    if response is not None:
        return response
    for module in req.ctx.modules.values():
        for route in module.routes():
            if route.method != req.method:
                continue
            m = re.fullmatch(route.pattern, req.path)
            if m:
                return route.handler(req, m)
    raise NotFound(f"no route for {req.method} {req.path}")
