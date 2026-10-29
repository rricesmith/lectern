#!/usr/bin/env python
"""Test-support helper for tests/browser/check.js (not a pytest test, not collected by pytest).

Performs an out-of-band edit to a running check's throwaway project *between* two browser
actions -- using the real parser/store/service, never a hand-rolled regex over the markdown --
so the edit is exactly what a real concurrent writer (a hand edit moving threads to an archive
file, or another process/CLI call) would produce.

    python thread_helper.py archive-first <project-dir> <address>
        Move the first thread in `address`'s live file to an archive file, so every later
        thread's id shifts down by one -- simulates hand-archiving between a reply being typed
        and the page reloading.

    python thread_helper.py create <project-dir> <address> <text>
        Create a new general comment on `address` directly (bypassing the browser entirely),
        changing the target's sha on disk -- simulates a second writer racing an open draft.

    python thread_helper.py replace-text <project-dir> <path> <old> <new>
        Replace the one occurrence of `old` in the document at `path` (project-relative) --
        simulates an agent editing the lines an open block editor holds. Only in a sandbox copy
        (a directory holding the revision round's marker).
"""
from __future__ import annotations

import sys
from pathlib import Path

from lectern.context import load_context
from lectern.threads import mdstore


def archive_first(project_dir: str, address: str) -> int:
    root = Path(project_dir)
    ctx = load_context(root)
    info = ctx.threads.target(address)
    path = root / info["file"]   # target()'s "file" is project-root-relative
    text = path.read_text(encoding="utf-8")
    speakers = set(ctx.people.keys())
    tf = mdstore.parse(text, speakers)
    if len(tf.threads) < 2:
        print(f"need at least 2 threads in {path} to test id renumbering; "
             f"found {len(tf.threads)}", file=sys.stderr)
        return 1
    first = tf.threads.pop(0)
    path.write_bytes(tf.serialize().encode("utf-8"))
    archive_path = path.with_name(path.stem + "-archive.md")
    is_new = not archive_path.exists()
    with open(archive_path, "ab") as f:
        if is_new:
            f.write(f"# Archived threads for {address}\n\n".encode("utf-8"))
        f.write(first.raw.encode("utf-8"))
    print(len(tf.threads))
    return 0


def create(project_dir: str, address: str, text: str) -> int:
    ctx = load_context(Path(project_dir))
    sha = ctx.threads.target(address)["sha"]
    out = ctx.threads.create(address, text=text, author=ctx.config.reviewer.key, sha=sha)
    print(out["thread_id"])
    return 0


def replace_text(project_dir: str, rel: str, old: str, new: str) -> int:
    from revision_round import MARKER
    root = Path(project_dir)
    if not (root / MARKER).is_file():
        print(f"{root} has no {MARKER} marker; documents are edited only in a sandbox copy",
              file=sys.stderr)
        return 1
    path = root / rel
    data = path.read_bytes()
    if data.count(old.encode("utf-8")) != 1:
        print(f"{old!r} does not occur exactly once in {rel}", file=sys.stderr)
        return 1
    path.write_bytes(data.replace(old.encode("utf-8"), new.encode("utf-8")))
    print(rel)
    return 0


def main(argv: list) -> int:
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    cmd = argv[1]
    if cmd == "archive-first" and len(argv) == 4:
        return archive_first(argv[2], argv[3])
    if cmd == "create" and len(argv) == 5:
        return create(argv[2], argv[3], argv[4])
    if cmd == "replace-text" and len(argv) == 6:
        return replace_text(argv[2], argv[3], argv[4], argv[5])
    print(f"bad arguments for {cmd!r}: {argv[2:]}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
