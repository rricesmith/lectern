#!/usr/bin/env python
"""End-to-end browser check of the reviewer view, the shared thread panel, the home page and
(when the project enables them) the checkpoint views and the figures views.

    python tests/browser/run_check.py [--example markdown|latex] [--out DIR] [--keep]
    python tests/browser/run_check.py --project DIR --copy PATH [PATH ...] \\
        --primary ID --secondary ID [--config FILE]

Copies a project into a temp directory -- by default the example project, whole; with
--project, its config plus the --copy paths, with every [roots] entry still pointing at the
original project so figures resolve; with --config, that file instead of the project's own
config (for a project that has none) -- adds synthetic anchored threads to two reviewer items,
serves the copy on 127.0.0.1 and drives headless Edge/Chrome through check.js. For an example
project it also serves a second copy after two revision rounds (revision_round.py), for the
checks that threads follow their text. Never writes to the original project. Needs node 22+ and
Edge or Chrome (CHECK_BROWSER overrides the path).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from lectern.config import CONFIG_FILENAME, load_config
from lectern.context import load_context
from lectern.http.server import make_server
from lectern.threads.anchors import make_anchor
from revision_round import EDITED, MARKER, REPLACEMENT, run_round

HERE = Path(__file__).resolve().parent
EXAMPLE = HERE.parent / "fixtures" / "example-project"
EXAMPLES = {"markdown": (EXAMPLE, "03", "02"),
            "latex": (HERE.parent / "fixtures" / "example-latex-project", "results", "method")}
# The revision-round seed per example: one whose rounds leave a best guess as well as orphans,
# changed and followed threads, so that every round check has something to check.
ROUND_SEEDS = {"markdown": 2, "latex": 1}

# Plain prose only: rendered math contributes no text in the browser.
SAFE_QUOTE = re.compile(r"[A-Za-z0-9 ,.;:()'-]{40}")
# Words no document holds, so the anchor shares no word pair with any block and is an orphan.
ORPHAN_QUOTE = "xyzzy plugh qwzx vlorp skrinth plavo dreeb xyzzy"


def quotable(text):
    """(start, end) of a 40-char plain window occurring exactly once in text, or None."""
    m = SAFE_QUOTE.search(text)
    if not m or text.count(m.group(0)) != 1:
        return None
    return m.start(), m.end()


def add_thread(ctx, address, anchor, n, author):
    sha = ctx.threads.target(address)["sha"]
    return ctx.threads.create(address, author=author, sha=sha, anchor=anchor,
                              text=f"Fixture thread {n} (browser check; not a real comment).")


# Lists for the markdown example's copy (the LaTeX example has its own): tight with a nested
# list, bold text and math, and loose, whose bullets hold paragraphs.
LISTS = """
- The first bullet names the shore cameras.
- The second bullet has **bold words** and more text after them.
- The third bullet holds $x + 1$ between its words.
    - A nested bullet about batteries.
    - Another nested bullet about lenses.
- The fourth bullet closes the list.

A paragraph between the two lists.

1. The first loose item stands alone.

2. The second loose item stands alone too.

3. The third loose item ends the document.
"""


def build_threads(ctx, primary, secondary):
    author = ctx.config.reviewer.key
    module = ctx.module("reviewer")
    n = 0
    for item_id in (primary, secondary):
        address = f"reviewer/{item_id}"
        blocks = module.item(item_id)["blocks"]
        cands = [(b, q) for b in blocks if b["tag"] == "p"
                 for q in [quotable(b["text"])] if q]
        if len(cands) < 3:
            raise SystemExit(f"fixture: {address} has fewer than 3 plain paragraphs")
        if item_id == primary:
            chosen = [cands[1], cands[len(cands) // 2], cands[-1]]
        else:
            chosen = [cands[0], cands[-1], cands[len(cands) // 2]]
        last = None
        for block, (start, end) in chosen:
            n += 1
            last = add_thread(ctx, address,
                              make_anchor(block["pid"], block["text"], start, end), n, author)
        if item_id == primary:
            n += 1
            add_thread(ctx, address, {"pid": f"{primary}-p5", "quote": ORPHAN_QUOTE,
                                      "prefix": "", "suffix": ""}, n, author)
            n += 1
            mid = cands[len(cands) // 3][0]
            add_thread(ctx, address, {"pid": mid["pid"], "quote": "", "prefix": "",
                                      "suffix": ""}, n, author)
        else:
            # Close the last one so the check also sees a resolved highlight (check l).
            ctx.threads.reply(last["thread_id"], author=author, sha=last["sha"],
                              verdict="approved")


def round_copy(source: Path, dest: Path, out: Path, seed: int) -> Path:
    """A copy of the example project, with editing on, after two revision rounds that begin
    with two reviewer edits; and `out`, its round.json with each thread's expected block added
    (expected_pid, expected_source: the block whose text is the thread's `after`, or null),
    the copy's path (`project`, for the checks that edit it) and the reviewer's word
    (`edited`)."""
    shutil.copytree(source, dest)
    (dest / MARKER).write_text("", encoding="utf-8")
    config = dest / CONFIG_FILENAME
    text = config.read_text(encoding="utf-8")
    if "[modules.reviewer]\n" not in text:
        raise SystemExit(f"{config}: no [modules.reviewer] table to turn editing on in")
    text = text.replace("editing = false\n", "", 1)
    config.write_text(text.replace("[modules.reviewer]\n", "[modules.reviewer]\nediting = true\n",
                                   1), encoding="utf-8", newline="\n")
    result = run_round(dest, seed=seed, threads=10, rounds=2, edits=2)
    module = load_context(dest).module("reviewer")
    blocks = {}
    for t in result["threads"]:
        item = t["address"].split("/")[1]
        blocks.setdefault(item, module.item(item)["blocks"])
        found = [b for b in blocks[item] if t["after"] is not None and b["text"] == t["after"]]
        t["expected_pid"] = found[0]["pid"] if len(found) == 1 else None
        t["expected_source"] = found[0]["source"] if len(found) == 1 else None
    result["replacement"] = REPLACEMENT
    result["edited"] = EDITED
    result["project"] = str(dest)
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return out


def copy_project(source: Path, dest: Path, paths, config=None):
    """Copy the project (or only `paths` of it) to `dest`. `config` replaces the project's own
    config file in the copy; the original is never written."""
    config = Path(config) if config else source / CONFIG_FILENAME
    if paths is None:
        shutil.copytree(source, dest)
        shutil.copy2(config, dest / CONFIG_FILENAME)
        return None
    dest.mkdir(parents=True)
    shutil.copy2(config, dest / CONFIG_FILENAME)
    for rel in paths:
        src = source / rel
        if src.is_dir():
            shutil.copytree(src, dest / rel)
        else:
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)
    # Roots resolve against the original project, wherever the config came from. The config
    # resolves its own path (links, Windows 8.3 short names), so `dest` is compared resolved.
    roots = load_config(dest / CONFIG_FILENAME).roots
    return {name: source / path.relative_to(dest.resolve()) for name, path in roots.items()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", type=Path, help="project to check (default: an example project)")
    ap.add_argument("--example", choices=sorted(EXAMPLES), default="markdown",
                    help="which example project, without --project (default: markdown)")
    ap.add_argument("--copy", nargs="+", default=None,
                    help="paths under --project to copy (default: the whole project)")
    ap.add_argument("--config", type=Path, default=None,
                    help="use this config instead of the project's own (it is not written "
                         "into the project)")
    ap.add_argument("--primary", default=None)
    ap.add_argument("--secondary", default=None)
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "lectern-browser-check"),
                    help="screenshot directory (default: %(default)s)")
    ap.add_argument("--keep", action="store_true", help="keep the throwaway project")
    args = ap.parse_args(argv)
    if shutil.which("node") is None:
        print("node is not on PATH")
        return 2
    example, primary, secondary = EXAMPLES[args.example]
    source = (args.project or example).resolve()
    args.primary = args.primary or primary
    args.secondary = args.secondary or secondary
    tmp = Path(tempfile.mkdtemp(prefix="lectern-check-"))
    servers = []

    def serve(ctx):
        srv = make_server(ctx, port=0)
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{srv.server_address[1]}/#/reviewer"

    try:
        project = tmp / "project"
        roots_override = copy_project(source, project, args.copy, args.config)
        if args.project is None and args.example == "markdown":
            doc = project / "docs" / "01-overview.md"
            text = doc.read_text(encoding="utf-8")
            at = text.index("## Notes to self")
            doc.write_text(text[:at] + LISTS.lstrip("\n") + "\n" + text[at:], encoding="utf-8",
                           newline="\n")
        ctx = load_context(project, roots_override=roots_override)
        build_threads(ctx, args.primary, args.secondary)
        url = serve(ctx)
        print(f"fixture server {url}  project {project}", flush=True)
        # Revision rounds edit documents, so they run on a second copy, and only of an example
        # project: never on a copy whose roots point back at a real project.
        round_args = []
        if args.project is None:
            rounds = tmp / "rounds"
            expected = round_copy(source, rounds, tmp / "round-expected.json",
                                  ROUND_SEEDS[args.example])
            round_args = [serve(load_context(rounds)), str(expected)]
            print(f"round server {round_args[0]}  project {rounds}", flush=True)
        print(f"screenshots -> {args.out}", flush=True)
        # `project` is passed through so check.js can make an out-of-band edit to the SAME
        # throwaway copy the server is reading from (via thread_helper.py) -- never the
        # original project.
        return subprocess.run(["node", str(HERE / "check.js"), url, args.out,
                               args.primary, args.secondary, str(project), *round_args],
                              timeout=900).returncode
    finally:
        for srv in servers:
            srv.shutdown()
            srv.server_close()
        if args.keep:
            print(f"throwaway project kept at {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
