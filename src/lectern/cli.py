"""Command-line interface. Every command calls the service layer directly; no server needed."""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

from . import NAME, __version__
from .address import parse_address, parse_thread_id
from .context import load_context
from .errors import BadRequest, LecternError, NotFound
from .threads.anchors import make_anchor
from .threads.mdstore import VERDICT_RE


def _utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, io.UnsupportedOperation):
            pass


def _ctx(args):
    return load_context(Path(args.root) if args.root else None)


def cmd_serve(args) -> int:
    from .http.server import serve
    return serve(_ctx(args), port=args.port, open_browser=args.open)


def cmd_check(args) -> int:
    from .check import check_project
    try:
        ctx = _ctx(args)
    except LecternError as exc:
        print(f"config: {exc}")
        return 1
    problems = check_project(ctx)
    for problem in problems:
        print(problem)
    if problems:
        print(f"{len(problems)} problem(s)")
        return 1
    print("OK")
    return 0


def _print_threads(data: dict) -> None:
    if not data["threads"]:
        print("no threads")
        return
    for t in data["threads"]:
        status = ("waiting on " + ", ".join(t["waiting_on"])) if t["waiting_on"] else t["state"]
        print(f"{t['thread_id']}  {status}  {t['header']}  ({t['file']})")
        if t["entries"]:
            last = t["entries"][-1]
            print(f"    {last['speaker']}: {' '.join(last['text'].split())[:100]}")


def cmd_threads(args) -> int:
    data = _ctx(args).threads.list_threads(targets=args.target or None,
                                           waiting_on=args.waiting_on, state=args.state)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        _print_threads(data)
    return 0


def cmd_reply(args) -> int:
    if args.text is None and args.verdict is None:
        raise BadRequest("give --text, --verdict, or both")
    if args.text and VERDICT_RE.match(args.text):
        # Only an APPROVED/REJECTED opener is refused here -- the documented "RESOLVED <date>"
        # closing note is an ordinary reply, not an approve/reject act, and is allowed through.
        raise BadRequest(f"--text {args.text!r} starts with an approve/reject word; approving "
                         "or rejecting is the reviewer's act -- use --verdict only when "
                         "acting as the reviewer")
    ctx = _ctx(args)
    tid = parse_thread_id(args.thread_id)
    sha = args.sha if args.sha is not None else ctx.threads.target(str(tid.address))["sha"]
    out = ctx.threads.reply(args.thread_id, author=args.author, sha=sha,
                            text=args.text or "", verdict=args.verdict)
    print(json.dumps(out) if args.json else f"replied to {out['thread_id']} ({out['file']})")
    return 0


def _anchor_for(ctx, address: str, pid, quote):
    if pid is None:
        if quote is not None:
            raise BadRequest("--quote needs --pid")
        return None
    addr = parse_address(address)
    item = ctx.module(addr.module).item(addr.item)
    blocks = {b["pid"]: b["text"] for b in item.get("blocks", [])}
    if pid not in blocks:
        raise NotFound(f"{address} has no text block {pid!r}")
    if not quote:
        return {"pid": pid, "quote": "", "prefix": "", "suffix": ""}
    text = blocks[pid]
    count = text.count(quote)
    if count == 0:
        raise BadRequest(f"--quote was not found in {pid}")
    if count > 1:
        raise BadRequest(f"--quote occurs {count} times in {pid}; quote a longer passage")
    start = text.index(quote)
    return make_anchor(pid, text, start, start + len(quote))


def cmd_comment(args) -> int:
    ctx = _ctx(args)
    anchor = _anchor_for(ctx, args.address, args.pid, args.quote)
    sha = args.sha if args.sha is not None else ctx.threads.target(args.address)["sha"]
    out = ctx.threads.create(args.address, text=args.text, author=args.author, sha=sha,
                             anchor=anchor, header=args.header)
    print(json.dumps(out) if args.json else f"created {out['thread_id']} ({out['file']})")
    return 0


def cmd_init(args) -> int:
    from .config import AGENT_GUIDE_FILENAME, CONFIG_FILENAME
    from .guide import render_agent_guide, render_config
    root = Path(args.root) if args.root else Path.cwd()
    if not root.is_dir():
        raise BadRequest(f"{root} is not a directory")
    config = root / CONFIG_FILENAME
    if config.exists():
        print(f"{CONFIG_FILENAME} exists; left unchanged")
    else:
        config.write_text(render_config(root.resolve().name), encoding="utf-8", newline="\n")
        print(f"wrote {CONFIG_FILENAME}")
    guide = root / AGENT_GUIDE_FILENAME
    if guide.exists():
        print(f"{AGENT_GUIDE_FILENAME} exists; left unchanged")
        return 0
    guide.write_text(render_agent_guide(load_context(config)), encoding="utf-8", newline="\n")
    print(f"wrote {AGENT_GUIDE_FILENAME} (generated from {CONFIG_FILENAME})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=NAME, description="A local web workspace for AI-assisted research projects.")
    parser.add_argument("--version", action="version", version=f"{NAME} {__version__}")
    parser.add_argument("--root", help=f"project directory (default: the nearest directory "
                                       f"upward holding {NAME}.toml)")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("init", help=f"write {NAME}.toml and the agent guide "
                                     "(never overwrites)")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("serve", help="run the local server on 127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--open", action="store_true", help="open the page in a browser")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("check", help="validate config, readers, paths and links")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("threads", help="list threads")
    p.add_argument("--target", action="append", help="address module/item (repeatable)")
    p.add_argument("--waiting-on", dest="waiting_on", help="only threads this person owes")
    p.add_argument("--state", choices=("open", "resolved", "all"), default="all")
    p.add_argument("--json", action="store_true", help="print the API's JSON")
    p.set_defaults(func=cmd_threads)

    p = sub.add_parser("reply", help="reply to a thread, or approve/reject it")
    p.add_argument("thread_id", help="e.g. reviewer/07#3")
    p.add_argument("--as", dest="author", required=True, help="speaker key from [people]")
    p.add_argument("--text")
    p.add_argument("--verdict", choices=("approved", "rejected"))
    p.add_argument("--sha", help="the sha from `threads --json` (recommended for agents): "
                                 "used instead of a fresh read, so a file that changed since "
                                 "(e.g. threads archived by hand, which renumbers ids) is "
                                 "refused with 409 instead of silently targeting the wrong "
                                 "thread")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_reply)

    p = sub.add_parser("comment", help="start a new thread on an item")
    p.add_argument("address", help="e.g. reviewer/07")
    p.add_argument("--as", dest="author", required=True, help="speaker key from [people]")
    p.add_argument("--text", required=True)
    p.add_argument("--pid", help="anchor to this text block (whole paragraph without --quote)")
    p.add_argument("--quote", help="anchor to this exact text inside --pid")
    p.add_argument("--header", help="thread header (default: derived from the anchor)")
    p.add_argument("--sha", help="the sha from `threads --json` (recommended for agents): "
                                 "used instead of a fresh read, so a file that changed since "
                                 "is refused with 409 instead of silently retrying")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_comment)
    return parser


def main(argv=None) -> int:
    _utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except LecternError as exc:
        print(f"{NAME}: {exc}", file=sys.stderr)
        return 1
