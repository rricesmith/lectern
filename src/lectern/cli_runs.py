"""The `run` command (start a program and record the run) and the `runs` commands (list, show,
check, decide, status, refresh)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import NAME
from .context import load_context
from .errors import ConfigError

STATUSES = ("scratch", "kept", "key", "failed", "superseded")


def _ctx(args):
    return load_context(Path(args.root) if args.root else None)


def _module(ctx):
    module = ctx.modules.get("runs")
    if module is None:
        raise ConfigError("the runs module is not enabled ([modules.runs] enabled = true)")
    return module


def _dump(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _written(args, item, message) -> int:
    if args.json:
        _dump({"item": item})
    else:
        print(message)
    return 0


def cmd_run(args) -> int:
    from .modules.runs.runner import record_run
    if args.command and args.command[0] == "--":
        args.command = args.command[1:]
    echo = getattr(sys.stdout, "buffer", None)
    return record_run(_ctx(args), args, echo=echo)


def format_run(item: dict) -> str:
    fresh = item["freshness"]
    out = [f"{item['id']}  {item['status']}  {item['title']}",
           f"started {item['started']}" + (f", finished {item['finished']}"
                                           if item["finished"] else "")
           + (f", exit {item['exit']}" if item["exit"] is not None else ""),
           f"freshness: {fresh['state']}"]
    out.extend(f"  {r['state']}: {r['ref']} {r['detail']}" for r in fresh["reasons"])
    out.extend(f"  output {o['state']}: {o['ref']}" for o in fresh["outputs"]
               if o["state"] not in ("same", "unrecorded"))
    if fresh["pending"]:
        p = fresh["pending"]
        out.append(f"  check {p['n']} by {p['by']} waits for the reviewer: {p['text']}")
    for c in item["checks"]:
        verdict = (f" [{c['verdict']} {c['decided_by']} {c['decided_date']}]"
                   if c["verdict"] else " [proposed]")
        out.append(f"check {c['n']}: [{c['by']} {c['date']}] {c['text']}{verdict}")
    if item["source"]:
        out.append(f"record: {item['source']}")
    return "\n".join(out)


def cmd_runs_list(args) -> int:
    items = _module(_ctx(args)).items()
    if args.stale:
        items = [s for s in items if s["fresh"] and s["fresh"]["state"] in ("stale", "missing")]
    if args.json:
        _dump(items)
        return 0
    if not items:
        print("no stale runs" if args.stale else "no runs")
    for s in items:
        fresh = f"  [{s['fresh']['state']}]" if s["fresh"] else ""
        print(f"{s['id']}  {s['status']:<10}  {s['series'] or '-':<14}  {s['title']}{fresh}")
    return 0


def cmd_runs_show(args) -> int:
    item = _module(_ctx(args)).item(args.id)
    if args.json:
        _dump(item)
    else:
        print(format_run(item))
    return 0


def cmd_runs_check(args) -> int:
    item = _module(_ctx(args)).propose_check(args.id, args.author, args.note, args.sha)
    n = item["checks"][-1]["n"] if item["checks"] else "?"
    return _written(args, item, f"proposed check {n} on {item['address']}; it waits for the "
                                "reviewer")


def cmd_runs_decide(args) -> int:
    item = _module(_ctx(args)).decide_check(args.id, args.n, args.verdict, args.author,
                                            args.sha, args.reason)
    return _written(args, item, f"{args.verdict} check {args.n} on {item['address']}")


def cmd_runs_status(args) -> int:
    item = _module(_ctx(args)).set_status(args.id, args.status, args.author, args.sha,
                                          args.superseded_by)
    return _written(args, item, f"{item['address']} is now {item['status']}")


def cmd_runs_refresh(args) -> int:
    module = _module(_ctx(args))
    values = module.refresh_probes()
    for command, value in values.items():
        print(f"probe `{command}`: {value}")
    stale = [s for s in module.items()
             if s["fresh"] and s["fresh"]["state"] not in ("current", "unchecked")]
    for s in stale:
        print(f"{s['id']}  {s['fresh']['state']}  {s['title']}")
    if not stale:
        print("every kept run is current")
    return 0


def add_parser(sub) -> None:
    p = sub.add_parser(
        "run", help="run a program and record the run (its code, inputs, config and outputs)",
        description="Runs PROGRAM and writes its record under the runs directory. Code roots, "
                    "inputs and outputs are only read; put the program after `--`.")
    p.add_argument("--series", help="the sweep or campaign this run belongs to; its "
                                    "[modules.runs.series.<name>] table gives defaults")
    p.add_argument("--title", help="default: the series and the command")
    p.add_argument("--purpose", help="one line: why this run")
    p.add_argument("--as", dest="author", help="who ran it (a key from [people])")
    p.add_argument("--status", choices=STATUSES,
                   help="default: scratch, or failed when the program exits non-zero")
    p.add_argument("--code", action="append", metavar="ROOT",
                   help="a root whose git state to record (repeatable)")
    p.add_argument("--track", action="append", metavar="ROOT:PATH",
                   help="code whose change makes the run stale (repeatable; default: the "
                        "whole root)")
    p.add_argument("--input", action="append", metavar="ROOT:PATH",
                   help="a file or directory the run reads (repeatable)")
    p.add_argument("--config-file", dest="config_file", action="append", metavar="ROOT:PATH",
                   help="a config file: fingerprinted and copied beside the record")
    p.add_argument("--param", action="append", metavar="NAME=VALUE",
                   help="a parameter or seed, shown in the series table (repeatable)")
    p.add_argument("--output", action="append", metavar="ROOT:PATH",
                   help="a file, or a directory whose written files are recorded (repeatable)")
    p.add_argument("--cwd", metavar="ROOT:PATH", help="where to start the program "
                                                     "(default: the current directory)")
    p.add_argument("--no-log", dest="no_log", action="store_true",
                   help="do not keep the program's console output")
    p.add_argument("command", nargs=argparse.REMAINDER, metavar="-- PROGRAM ...")
    p.set_defaults(func=cmd_run)

    sha_help = ("the sha from `runs show --json`: used instead of a fresh read, so a record "
                "that changed since is refused with 409")
    rp = sub.add_parser("runs", help="list, show and check recorded runs")
    rsub = rp.add_subparsers(dest="runs_command")

    def help_and_fail(_args):
        rp.print_help()
        return 2
    rp.set_defaults(func=help_and_fail)

    p = rsub.add_parser("list", help="every run, newest first")
    p.add_argument("--stale", action="store_true", help="only kept runs that are stale")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_runs_list)

    p = rsub.add_parser("show", help="one run: its freshness and checks")
    p.add_argument("id")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_runs_show)

    p = rsub.add_parser("check", help="propose a check: why a stale run's result still "
                                      "stands (the reviewer approves it)")
    p.add_argument("id")
    p.add_argument("--as", dest="author", required=True)
    p.add_argument("--note", required=True, help="one line: what moved and why it does "
                                                 "not change the result")
    p.add_argument("--sha", help=sha_help)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_runs_check)

    p = rsub.add_parser("decide", help="approve or reject a proposed check (the reviewer's "
                                       "act)")
    p.add_argument("id")
    p.add_argument("n", type=int)
    p.add_argument("--verdict", choices=("approved", "rejected"), required=True)
    p.add_argument("--as", dest="author", required=True)
    p.add_argument("--reason")
    p.add_argument("--sha", help=sha_help)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_runs_decide)

    p = rsub.add_parser("status", help="mark a run scratch, kept, key, failed or superseded")
    p.add_argument("id")
    p.add_argument("status", choices=STATUSES)
    p.add_argument("--as", dest="author", required=True)
    p.add_argument("--superseded-by", dest="superseded_by", help="with superseded: the run "
                                                                 "that replaced it")
    p.add_argument("--sha", help=sha_help)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_runs_status)

    p = rsub.add_parser("refresh", help=f"run the probes now and list the kept runs that are "
                                        f"not current ({NAME} serve does this on a timer when "
                                        "probe_interval is set)")
    p.set_defaults(func=cmd_runs_refresh)
