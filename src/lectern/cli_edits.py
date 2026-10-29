"""The `edits` commands: the reviewer's edits listed for review, and the agent's accept and
flag."""
from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

from .context import load_context
from .modules.reviewer.edits import LISTED

HUNK_RE = re.compile(r"@@ -(\d+)(,\d+)? \+(\d+)(,\d+)? @@")


def _edits(args):
    return load_context(Path(args.root) if args.root else None).module("reviewer").edits


def source_diff(edit: dict) -> list:
    """A unified diff of an edit's source, one hunk numbered from the line it was made at."""
    before = edit["before"].split("\n")
    after = edit["after"].split("\n") if edit["after"] else []
    offset = edit["line_start"] - 1
    out = []
    for line in list(difflib.unified_diff(before, after, lineterm="",
                                          n=max(len(before), len(after))))[2:]:
        m = HUNK_RE.fullmatch(line)
        if m:
            line = (f"@@ -{int(m.group(1)) + offset}{m.group(2) or ''} "
                    f"+{int(m.group(3)) + offset}{m.group(4) or ''} @@")
        out.append(line)
    return out


def format_edit(edit: dict) -> str:
    """An edit as `edits` prints it: its id, state, author and date; where its block is now;
    the agent's note and the flag thread, when there are any; and the diff of its source."""
    out = [f"{edit['edit_id']}  {edit['effective']}  {edit['author']}  {edit['date']}"]
    now = edit["now"]
    if edit["after"] == "":
        out.append(f"    removed from {edit['path']} at line {edit['line_start']}")
    elif now is None:
        out.append(f"    at {edit['path']}  (text not found)")
    else:
        lines = ""
        if now.get("line_start"):
            lines = f":{now['line_start']}"
            if now.get("line_end") and now["line_end"] != now["line_start"]:
                lines += f"-{now['line_end']}"
        guess = "  (best guess)" if now["status"] == "approximate" else ""
        out.append(f"    at {now.get('path') or edit['path']}{lines}{guess}")
    if edit["note"]:
        out.append(f"    note: {edit['note']}")
    if edit["thread_now"]:
        out.append(f"    thread: {edit['thread_now']['thread_id']} "
                   f"({edit['thread_now']['state']})")
    out.extend("    " + line for line in source_diff(edit))
    return "\n".join(out)


def cmd_edits(args) -> int:
    edits = _edits(args).edits(args.target or None, args.state)
    if args.json:
        print(json.dumps({"edits": edits}, ensure_ascii=False, indent=2))
    elif not edits:
        print("no edits")
    else:
        print("\n\n".join(format_edit(e) for e in edits))
    return 0


def cmd_edits_accept(args) -> int:
    edits, done = _edits(args), []
    for edit in args.ids:
        done.append(edits.accept(edit, args.author, args.note))
        if not args.json:
            print(f"accepted {edit}")
    if args.json:
        print(json.dumps({"accepted": done}, ensure_ascii=False))
    return 0


def cmd_edits_flag(args) -> int:
    out = _edits(args).flag(args.id, args.author, args.text, args.quote)
    print(json.dumps(out, ensure_ascii=False) if args.json
          else f"flagged {args.id}: thread {out['thread_id']} ({out['file']})")
    return 0


def add_parser(sub) -> None:
    p = sub.add_parser("edits", help="the reviewer's edits from the page: list them, or (an "
                                     "agent) accept or flag them")
    p.add_argument("--state", choices=LISTED, default="all",
                   help="unreviewed, flagged (a thread is open on it) or all (default)")
    p.add_argument("--target", action="append", help="address reviewer/<id> (repeatable)")
    p.add_argument("--json", action="store_true", help="print the API's JSON")
    p.set_defaults(func=cmd_edits)
    esub = p.add_subparsers(dest="edits_command")

    a = esub.add_parser("accept", help="accept edits (an agent's act)")
    a.add_argument("ids", nargs="+", metavar="ID", help="an edit id, e.g. reviewer/02~e3")
    a.add_argument("--as", dest="author", required=True, help="speaker key from [people]")
    a.add_argument("--note", help="what you fixed in the edits, when you fixed a slip")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_edits_accept)

    f = esub.add_parser("flag", help="open a thread on an edit that needs the reviewer (an "
                                     "agent's act)")
    f.add_argument("id", metavar="ID", help="an edit id, e.g. reviewer/02~e3")
    f.add_argument("--as", dest="author", required=True, help="speaker key from [people]")
    f.add_argument("--text", required=True)
    f.add_argument("--quote", help="anchor the thread to this exact text in the edited block")
    f.add_argument("--json", action="store_true")
    f.set_defaults(func=cmd_edits_flag)
