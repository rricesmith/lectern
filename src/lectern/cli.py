"""Command-line interface. Every command calls the service layer directly; no server needed."""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path

from . import NAME, __version__, cli_edits, cli_runs
from .address import parse_address, parse_thread_id
from .context import load_context
from .errors import BadRequest, LecternError, NotFound
from .guide import FORMATS
from .threads.anchors import make_anchor
from .threads.mdstore import VERDICT_RE


def _utf8_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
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


# What a thread's location says when the text it was made on could not be found for certain.
LOCATION_NOTES = {"approximate": "  (best guess)", "orphan": "  (text not found)"}


def _print_threads(data: dict) -> None:
    if not data["threads"]:
        print("no threads")
        return
    for t in data["threads"]:
        status = ("waiting on " + ", ".join(t["waiting_on"])) if t["waiting_on"] else t["state"]
        print(f"{t['thread_id']}  {status}  {t['header']}  ({t['file']})")
        source = t.get("source")
        if source:
            lines = ""
            if source.get("line_start"):
                lines = f":{source['line_start']}"
                if source.get("line_end") and source["line_end"] != source["line_start"]:
                    lines += f"-{source['line_end']}"
            note = LOCATION_NOTES.get(source.get("status"), "")
            print(f"    at {source['path']}{lines}{note}")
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
        # An APPROVED/REJECTED opener is refused here for everyone: a reviewer gives a verdict
        # with --verdict. A RESOLVED note is the service's to judge: a reviewer may write one,
        # anyone else is refused.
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


# -- status and checkpoints ---------------------------------------------------------------

DRAFT_TEMPLATE = {
    "title": "One line, at most 120 characters",
    "summary": "One to three lines of plain text.",
    "done": [{"text": "What was done.",
              "evidence": ["path/relative/to/the/project", "repo@0123abc", "module/item",
                           "https://example.org/page"]}],
    "decisions": [{"text": "A choice for the reviewer to approve or reject."}],
    "owes": [{"who": "<person key>", "what": "What they owe next."}],
    "touched": ["module/item"],
    "next": ["What the next session should start with."],
    "commits": [{"repo": "<repo name>", "sha": "0123abc", "subject": "The commit subject"}],
}
BADGE_WORDS = {"open-threads": ("open thread", "open threads"),
               "pending-decisions": ("pending decision", "pending decisions")}


def _dump(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_status(args) -> int:
    from .status import status
    data = status(_ctx(args))
    if args.json:
        _dump(data)
        return 0
    for err in data.get("errors", []):
        print(f"WARNING: module {err['module']!r} failed: {err['error']}")
    for person in data["people"]:
        print(f"{person['key']}  {person['name']} ({person['role']})")
        if not person["owes"]:
            print("    nothing")
        for owe in person["owes"]:
            noun = "check" if owe.get("kind") == "approve-check" else "decision"
            where = owe["address"] + (f", {noun} {owe['n']}" if "n" in owe else "")
            print(f"    {owe['what']}  ({where})")
    return 0


def cmd_graph(args) -> int:
    from .graph import dot, graph
    data = graph(_ctx(args))
    if args.dot:
        sys.stdout.write(dot(data))
        return 0
    if args.json:
        _dump(data)
        return 0
    for lane in data["lanes"]:
        print(lane["title"])
        for n in data["nodes"]:
            if n["lane"] == lane["name"]:
                m = n["measures"]
                print(f"  {n['id']}  connections {m['connections']}, attention "
                      f"{m['attention']}, evidence {m['evidence']}"
                      + ("  [stale]" if n.get("stale") else ""))
    print(f"{len(data['edges'])} links")
    for err in data["errors"]:
        print(f"WARNING: module {err['module']!r} failed: {err['error']}")
    return 0


def _checkpoints(args):
    ctx = _ctx(args)
    return ctx.module("checkpoints")


def _read_draft(source: str):
    try:
        raw = (sys.stdin.read() if source == "-"
               else Path(source).read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise BadRequest(f"--input: cannot read {source} ({exc.strerror or exc})") from None
    if raw.startswith("\ufeff"):
        raw = raw[1:]
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise BadRequest(f"--input: not valid JSON ({exc})") from None


def _written(args, item: dict, message: str) -> int:
    if args.json:
        _dump({"item": item})
    else:
        print(message)
    return 0


def _sha_for(module, args) -> str:
    return args.sha if args.sha is not None else module.item(args.id)["sha"]


def format_checkpoint(item: dict) -> str:
    from .modules.checkpoints.records import Decision, marker
    if item["history"]:
        state = "history"
    elif item["acknowledged"]:
        state = (f"acknowledged by {item['acknowledged']['by']} on "
                 f"{item['acknowledged']['date']}")
    else:
        state = "not acknowledged"
    out = [f"{item['id']}  {item['title']}",
           f"date {item['date']}" + (f" · author {item['author']}" if item["author"] else "")
           + f" · {state}",
           f"source {item['source']} · sha {item['sha'][:12]}"]

    def section(name: str, lines: list) -> None:
        out.extend(["", name])
        out.extend(f"  {line}" for line in lines or ["none"])

    section("Summary", item["summary"].split("\n") if item["summary"] else [])
    section("Done", [d["text"] + (f"  [evidence: {', '.join(e['ref'] for e in d['evidence'])}]"
                                  if d["evidence"] else "") for d in item["done"]])
    section("Decisions", [f"{d['n']}. [{marker(Decision(**d))}] {d['text']}"
                          for d in item["decisions"]])
    section("Owes", [f"{o['who']}: {o['what']}" for o in item["owes"]])
    section("Touched", [t["address"] + (f" ({t['title']})" if t["title"] else "")
                        for t in item["touched"]])
    section("Next", item["next"])
    section("Commits", [f"{c['repo']} {c['sha']} {c['subject']}" for c in item["commits"]])
    return "\n".join(out)


def cmd_checkpoint_template(args) -> int:
    _dump(DRAFT_TEMPLATE)
    return 0


def cmd_checkpoint_new(args) -> int:
    module = _checkpoints(args)
    item = module.create(_read_draft(args.input), args.author)
    return _written(args, item, f"created {item['address']} ({item['source']})")


def cmd_checkpoint_show(args) -> int:
    item = _checkpoints(args).item(args.id)
    if args.json:
        _dump(item)
    else:
        print(format_checkpoint(item))
    return 0


def cmd_checkpoint_list(args) -> int:
    items = _checkpoints(args).items()
    if args.json:
        _dump(items)
        return 0
    if not items:
        print("no checkpoints")
    for s in items:
        badges = ", ".join(f"{b['count']} {BADGE_WORDS[b['kind']][b['count'] != 1]}"
                           for b in s["badges"] if b["kind"] in BADGE_WORDS)
        print(f"{s['id']}  {s['status']:<12}  {s['title']}" + (f"  [{badges}]" if badges else ""))
    return 0


def cmd_checkpoint_ack(args) -> int:
    module = _checkpoints(args)
    item = module.acknowledge(args.id, args.author, _sha_for(module, args))
    return _written(args, item, f"acknowledged {item['address']}")


def cmd_checkpoint_decide(args) -> int:
    module = _checkpoints(args)
    item = module.decide(args.id, args.n, args.verdict, args.author, _sha_for(module, args),
                         args.reason)
    return _written(args, item, f"{args.verdict} decision {args.n} of {item['address']}")


def cmd_checkpoint_applied(args) -> int:
    module = _checkpoints(args)
    item = module.mark_applied(args.id, args.n, args.author, _sha_for(module, args), args.note)
    return _written(args, item, f"marked decision {args.n} of {item['address']} applied")


def _add_checkpoint_parser(sub) -> None:
    sha_help = ("the sha from `checkpoint show --json` (recommended for agents): used instead of "
                "a fresh read, so a record that changed since is refused with 409")
    cp = sub.add_parser("checkpoint", help="write, read and review checkpoint records")
    csub = cp.add_subparsers(dest="checkpoint_command")

    def help_and_fail(_args) -> int:
        cp.print_help()
        return 2
    cp.set_defaults(func=help_and_fail)

    p = csub.add_parser("template", help="print a draft JSON skeleton")
    p.set_defaults(func=cmd_checkpoint_template)

    p = csub.add_parser("new", help="write a new checkpoint record from a draft")
    p.add_argument("--as", dest="author", required=True, help="speaker key from [people]")
    p.add_argument("--input", default="-", help="the draft JSON file, or - for stdin (default)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_new)

    p = csub.add_parser("show", help="one checkpoint (default: the latest)")
    p.add_argument("id", nargs="?", default="latest", help="a checkpoint id, or latest")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_show)

    p = csub.add_parser("list", help="every checkpoint, newest first")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_list)

    p = csub.add_parser("ack", help="acknowledge a checkpoint (the reviewer's act)")
    p.add_argument("id")
    p.add_argument("--as", dest="author", required=True)
    p.add_argument("--sha", help=sha_help)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_ack)

    p = csub.add_parser("decide", help="approve or reject a proposed decision (the reviewer's act)")
    p.add_argument("id")
    p.add_argument("n", type=int, help="the decision's number (1 = first)")
    p.add_argument("--as", dest="author", required=True)
    p.add_argument("--verdict", choices=("approved", "rejected"), required=True)
    p.add_argument("--reason")
    p.add_argument("--sha", help=sha_help)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_decide)

    p = csub.add_parser("applied", help="mark an approved decision as carried out (an agent's act)")
    p.add_argument("id")
    p.add_argument("n", type=int, help="the decision's number (1 = first)")
    p.add_argument("--as", dest="author", required=True)
    p.add_argument("--note", help="what you did")
    p.add_argument("--sha", help=sha_help)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_applied)


def find_main(root: Path):
    """The only *.tex file directly in `root` that has an uncommented \\documentclass, or None."""
    found = []
    for path in sorted(root.glob("*.tex")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if re.search(r"^[^%\n]*\\documentclass", text, re.MULTILINE):
            found.append(path.name)
    return found[0] if len(found) == 1 else None


def cmd_init(args) -> int:
    from .config import AGENT_GUIDE_FILENAME, CONFIG_FILENAME
    from .guide import (FIGURE_MANIFEST, render_agent_guide, render_config,
                        render_figure_manifest)
    root = Path(args.root) if args.root else Path.cwd()
    if not root.is_dir():
        raise BadRequest(f"{root} is not a directory")
    config = root / CONFIG_FILENAME
    if config.exists():
        print(f"{CONFIG_FILENAME} exists; left unchanged")
    else:
        main = args.main
        if args.format == "latex" and main is None:
            main = find_main(root)
            if main is None:
                print("no single *.tex file with \\documentclass here; set main in "
                      f"{CONFIG_FILENAME}")
        config.write_text(render_config(root.resolve().name, args.format, main),
                          encoding="utf-8", newline="\n")
        print(f"wrote {CONFIG_FILENAME}")
        # The starter config enables the figures module; give it an empty manifest to start
        # from, so `check` has nothing to report (never overwrites one that exists).
        manifest = root / FIGURE_MANIFEST
        if not manifest.exists():
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text(render_figure_manifest(), encoding="utf-8", newline="\n")
            print(f"wrote {FIGURE_MANIFEST}")
    guide = root / AGENT_GUIDE_FILENAME
    if guide.exists():
        print(f"{AGENT_GUIDE_FILENAME} exists; left unchanged")
    else:
        guide.write_text(render_agent_guide(load_context(config)), encoding="utf-8",
                         newline="\n")
        print(f"wrote {AGENT_GUIDE_FILENAME} (generated from {CONFIG_FILENAME})")
    if args.register:
        # The project is made either way; a registry that cannot be written only warns.
        try:
            _register(root)
        except (LecternError, OSError) as exc:
            print(f"warning: not registered with the hub ({exc}); run `{NAME} register` "
                  "later", file=sys.stderr)
    return 0


# -- the registry, the hub and the launcher ------------------------------------------------

def _register(directory) -> None:
    from . import registry
    entry, added = registry.register(directory)
    verb = "registered" if added else "already registered"
    print(f"{verb}: {entry['path']} (port {entry['port']})")


def _project_dir(args) -> Path:
    """The folder a registry command names: DIR, else --root, else the project found upward
    from the current directory."""
    from .config import find_config
    if args.dir:
        return Path(args.dir)
    if args.root:
        return Path(args.root)
    return find_config(Path.cwd()).parent


def cmd_register(args) -> int:
    _register(_project_dir(args))
    return 0


def cmd_unregister(args) -> int:
    from . import registry
    directory = _project_dir(args)
    removed = registry.unregister(directory)
    if removed is None:
        print(f"not registered: {Path(directory).resolve()}")
        return 1
    print(f"unregistered: {removed['path']} (port {removed['port']} is free again)")
    return 0


def cmd_projects(args) -> int:
    from . import registry
    from .hub import probe
    rows = []
    for n, entry in enumerate(registry.load()):
        exists = Path(entry["path"]).is_dir()
        state, detail = probe(entry["port"], entry["path"]) if exists else ("missing", "")
        rows.append({"index": n, "path": entry["path"], "port": entry["port"],
                     "state": state, "detail": detail})
    if args.json:
        _dump({"projects": rows, "registry": str(registry.registry_path())})
        return 0
    if not rows:
        print(f"no projects registered ({registry.registry_path()}); run `{NAME} register` in "
              "a project")
    for row in rows:
        print(f"{row['index']}  {row['port']}  {row['state']:<8}  {row['path']}"
              + (f"  ({row['detail']})" if row["detail"] else ""))
    return 0


def cmd_hub(args) -> int:
    from .hub import run_hub, stop_hub
    if args.stop:
        if stop_hub(args.port):
            print(f"the hub on port {args.port} is shutting down (and the servers it started)")
            return 0
        print(f"no hub answers on port {args.port}")
        return 1
    return run_hub(args.port)


def cmd_launch(args) -> int:
    from .hub import launch
    return launch(args.port, open_browser=not args.no_browser)


def cmd_shortcut(args) -> int:
    from .hub import make_shortcut, shortcut_plan
    if sys.platform != "win32":
        raise BadRequest("shortcuts are made on Windows only; elsewhere, run "
                         f"`python -m {NAME} launch` (or point a launcher of your own at it)")
    where = [key for key in ("desktop", "start_menu", "startup") if getattr(args, key)]
    for plan in shortcut_plan(where or ["desktop"]):
        line = f"{plan['path']} -> {plan['target']} {plan['arguments']}"
        if args.dry_run:
            print(f"would create {line}")
        else:
            make_shortcut(plan)
            print(f"created {line}")
    return 0


def cmd_guide(args) -> int:
    from .config import AGENT_GUIDE_FILENAME
    from .guide import render_agent_guide
    ctx = _ctx(args)
    text = render_agent_guide(ctx)
    if not args.write:
        sys.stdout.write(text)
        return 0
    path = ctx.root / AGENT_GUIDE_FILENAME
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {AGENT_GUIDE_FILENAME} (generated from {NAME}.toml)")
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
    p.add_argument("--format", choices=FORMATS, default="markdown",
                   help="what the documents are written in (default: markdown)")
    p.add_argument("--main", help="LaTeX: the main file, relative to the project (default: the "
                                  "only *.tex file here with \\documentclass)")
    p.add_argument("--no-register", dest="register", action="store_false",
                   help="do not add the project to this computer's project hub")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("guide", help="print the agent guide this config generates")
    p.add_argument("--write", action="store_true",
                   help="replace the project's agent guide with it (the only command that "
                        "overwrites the guide)")
    p.set_defaults(func=cmd_guide)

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

    p = sub.add_parser("status", help="who owes what: threads, decisions, declared owes")
    p.add_argument("--json", action="store_true", help="print the API's JSON")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("graph", help="the project as a graph: items, links and the map's "
                                     "three measures")
    p.add_argument("--json", action="store_true", help="the /api/map/graph object (without "
                                                       "weights)")
    p.add_argument("--dot", action="store_true", help="Graphviz dot")
    p.set_defaults(func=cmd_graph)

    cli_edits.add_parser(sub)
    _add_checkpoint_parser(sub)
    cli_runs.add_parser(sub)
    _add_hub_parsers(sub)
    return parser


def _add_hub_parsers(sub) -> None:
    from .hub import HUB_PORT
    p = sub.add_parser("register", help="add a project to this computer's project hub")
    p.add_argument("dir", nargs="?", help="the project folder (default: --root, else the "
                                          "project found from the current directory)")
    p.set_defaults(func=cmd_register)

    p = sub.add_parser("unregister", help="remove a project from the hub (its files are "
                                          "untouched)")
    p.add_argument("dir", nargs="?", help="the project folder (it need not exist any more)")
    p.set_defaults(func=cmd_unregister)

    p = sub.add_parser("projects", help="list the registered projects, their ports and "
                                        "whether each is running")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_projects)

    p = sub.add_parser("hub", help="run the project hub (in this terminal)")
    p.add_argument("--port", type=int, default=HUB_PORT)
    p.add_argument("--stop", action="store_true",
                   help="shut down the running hub and the servers it started")
    p.set_defaults(func=cmd_hub)

    p = sub.add_parser("launch", help="open the project hub in a browser, starting it "
                                      "(windowless, in the background) when it is not running")
    p.add_argument("--port", type=int, default=HUB_PORT)
    p.add_argument("--no-browser", dest="no_browser", action="store_true",
                   help="only make sure the hub is running")
    p.set_defaults(func=cmd_launch)

    p = sub.add_parser("shortcut", help="Windows: make shortcuts that run `launch` (default: "
                                        "--desktop)")
    p.add_argument("--desktop", action="store_true", help="on the desktop")
    p.add_argument("--start-menu", dest="start_menu", action="store_true",
                   help="in the Start menu")
    p.add_argument("--startup", action="store_true",
                   help="in the Startup folder: start the hub at login, without a browser")
    p.add_argument("--dry-run", dest="dry_run", action="store_true",
                   help="print what would be made, make nothing")
    p.set_defaults(func=cmd_shortcut)


def main(argv=None) -> int:
    _utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except (LecternError, OSError) as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"{NAME}: {exc}", file=sys.stderr)
        return 1
