#!/usr/bin/env python
"""One review round, played on a sandbox copy of a project (P5 spec §2.1).

    python tests/browser/revision_round.py DIR [--seed N] [--threads N]

As the reviewer it starts threads spread over the reviewer's items (a third of them on whole
paragraphs, the rest on quoted spans); as the agent it edits the sources (a paragraph inserted
near the start of every item with a thread, one word changed in about half of the quoted
spans, one paragraph without a thread deleted) and replies to every thread. Comments and
replies go through the CLI's own commands; the sources are edited the way an agent would, in
the files themselves.

It writes DIR/round.json: per thread, the block it was made on and the text of the block it
should point at after the round (P6 turns these into a browser check). The same seed gives the
same round. It edits documents, so it refuses a directory without a `.lectern-sandbox` marker:
never run it on a real project.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import random
import re
import sys
from pathlib import Path

from lectern.cli import main as cli_main
from lectern.context import load_context

MARKER = ".lectern-sandbox"
REPLACEMENT = "revised"
INSERTED = ("Added in a revision round: this paragraph moves every later paragraph down by "
            "one.")
MIN_LENGTH = 60
PLAIN = re.compile(r"[A-Za-z0-9 ,.;:()'-]{30}")
WORD = re.compile(r"\b[A-Za-z]{5,}\b")
NOT_PROSE = ("#", "|", "-", "*", ">", "<", "!", "`", "    ", "\t")


class SandboxError(Exception):
    pass


def _cli(project: Path, *args: str) -> str:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli_main(["--root", str(project), *args])
    if code != 0:
        raise RuntimeError(f"lectern {' '.join(args[:2])} failed: {err.getvalue().strip()}")
    return out.getvalue()


class SourceFile:
    """A source file as lines (terminators kept apart), written back with its own newline."""

    def __init__(self, path: Path):
        self.path = path
        text = path.read_bytes().decode("utf-8")
        self.newline = "\r\n" if "\r\n" in text else "\n"
        self.lines = text.replace("\r\n", "\n").split("\n")
        self.text = "\n".join(self.lines)

    def line_of(self, offset: int) -> int:
        return self.text.count("\n", 0, offset)

    def write(self) -> None:
        self.path.write_bytes(self.newline.join(self.lines).encode("utf-8"))


def _markdown_span(text: str, src: SourceFile):
    """(first, last) 0-based lines of the paragraph holding a 30-character plain run of
    `text` that occurs exactly once in the file, or None."""
    for m in PLAIN.finditer(text):
        if src.text.count(m.group(0)) != 1:
            continue
        first = last = src.line_of(src.text.index(m.group(0)))
        while first > 0 and src.lines[first - 1].strip():
            first -= 1
        while last + 1 < len(src.lines) and src.lines[last + 1].strip():
            last += 1
        if any(src.lines[i].startswith(NOT_PROSE) for i in range(first, last + 1)):
            return None
        return first, last
    return None


def _candidates(project: Path, module, item_ids) -> tuple:
    """({item id: [candidate]} in document order, {path: SourceFile}). A candidate is a plain paragraph long enough
    to quote, with the lines that hold it in its source file."""
    items = {i: module.item(i) for i in item_ids}
    shared = {}       # LaTeX: (path, line) -> how many blocks cover it
    for item in items.values():
        for b in item["blocks"]:
            s = b.get("source")
            if s and s.get("line_start"):
                for n in range(s["line_start"], s["line_end"] + 1):
                    shared[(s["path"], n)] = shared.get((s["path"], n), 0) + 1
    files, out = {}, {}
    for item_id, item in items.items():
        if item["stub"] or not item["source"]:
            continue
        found = []
        for b in item["blocks"]:
            if b["tag"] != "p" or b.get("in_figure") or len(b["text"]) < MIN_LENGTH:
                continue
            s = b.get("source")
            path = s["path"] if s and s.get("line_start") else item["source"]
            src = files.setdefault(path, SourceFile(project / path))
            if s and s.get("line_start"):
                lines = range(s["line_start"], s["line_end"] + 1)
                if any(shared[(path, n)] > 1 for n in lines):
                    continue
                span = (s["line_start"] - 1, s["line_end"] - 1)
            else:
                span = _markdown_span(b["text"], src)
                if span is None:
                    continue
            found.append({"address": item["address"], "pid": b["pid"], "text": b["text"],
                          "path": path, "span": span})
        if found:
            out[item_id] = found
    return out, files


def _changeable_word(cand: dict, src: SourceFile):
    """A word that occurs once in the block's text and once in its source lines, or None."""
    lines = "\n".join(src.lines[cand["span"][0]:cand["span"][1] + 1])
    for m in WORD.finditer(cand["text"]):
        word = m.group(0)
        if word == REPLACEMENT:
            continue
        pattern = re.compile(r"\b%s\b" % re.escape(word))
        if len(pattern.findall(cand["text"])) == 1 and len(pattern.findall(lines)) == 1:
            return m
    return None


def _quote_around(text: str, start: int, end: int):
    """A run of whole words holding [start, end) that occurs once in `text`, or None."""
    words = [m.span() for m in re.finditer(r"\S+", text)]
    at = [i for i, (a, b) in enumerate(words) if a < end and start < b]
    if not at:
        return None
    for extra in range(2, 6):
        lo = max(0, at[0] - extra)
        hi = min(len(words) - 1, at[-1] + extra)
        quote = text[words[lo][0]:words[hi][1]]
        if text.count(quote) == 1:
            return quote
    return None


def _plan(cands: dict, files: dict, n: int, rng: random.Random) -> tuple:
    pools = {item_id: rng.sample(found, len(found)) for item_id, found in cands.items()}
    order = list(cands)
    threads, k, q = [], 0, 0
    while len(threads) < n and any(pools.values()):
        item_id = order[k % len(order)]
        k += 1
        if not pools[item_id]:
            continue
        cand = pools[item_id].pop()
        src = files[cand["path"]]
        thread = dict(cand, quote="", word=None)
        if len(threads) % 3 != 2:
            word = _changeable_word(cand, src) if q % 2 == 0 else None
            if word is not None:
                quote = _quote_around(cand["text"], word.start(), word.end())
                thread.update(quote=quote, word=word.group(0) if quote else None)
            if not thread["quote"]:
                words = [m.span() for m in re.finditer(r"\S+", cand["text"])]
                a, b = words[rng.randrange(len(words) // 2)]
                thread["quote"] = _quote_around(cand["text"], a, b) or ""
            q += 1
        threads.append(thread)
    used = {t["pid"] for t in threads}
    inserted = []
    for item_id, found in cands.items():
        if any(t["address"] == found[0]["address"] for t in threads):
            inserted.append(found[0])
    spare = [c for found in cands.values() for c in found
             if c["pid"] not in used and c not in inserted]
    deleted = [rng.choice(spare)] if spare else []
    return threads, inserted, deleted


def _edit(files: dict, threads: list, inserted: list, deleted: list) -> None:
    for t in threads:                              # word changes keep every line count
        if t["word"]:
            src = files[t["path"]]
            a, b = t["span"]
            block = "\n".join(src.lines[a:b + 1])
            block = re.sub(r"\b%s\b" % re.escape(t["word"]), REPLACEMENT, block, count=1)
            src.lines[a:b + 1] = block.split("\n")
    moves = [(c["path"], c["span"][0], 1, c) for c in inserted]
    moves += [(c["path"], c["span"][0], 0, c) for c in deleted]
    for path, line, is_insert, c in sorted(moves, key=lambda m: (m[0], m[1], m[2]),
                                           reverse=True):
        src = files[path]
        if is_insert:
            src.lines[line:line] = [INSERTED, ""]
        else:
            a, b = c["span"]
            gap = 1 if b + 1 < len(src.lines) and not src.lines[b + 1].strip() else 0
            del src.lines[a:b + 1 + gap]
    for src in files.values():
        src.write()


def run_round(project: Path, seed: int = 1, threads: int = 12) -> dict:
    project = Path(project)
    if not (project / MARKER).is_file():
        raise SandboxError(f"{project} has no {MARKER} marker; the revision round edits "
                           "documents and runs only on a sandbox copy")
    ctx = load_context(project)
    reviewer = ctx.config.reviewer.key
    agents = [p.key for p in ctx.people.values() if p.role == "agent"]
    if not agents:
        raise SandboxError("the project has no person with role 'agent'")
    module = ctx.module("reviewer")
    cands, files = _candidates(project, module, module.item_ids())
    rng = random.Random(seed)
    chosen, inserted, deleted = _plan(cands, files, threads, rng)

    for n, t in enumerate(chosen, 1):
        args = ["comment", t["address"], "--as", reviewer, "--pid", t["pid"], "--json",
                "--text", f"Revision round thread {n}: please look at this passage."]
        if t["quote"]:
            args += ["--quote", t["quote"]]
        t["thread_id"] = json.loads(_cli(project, *args))["thread_id"]
    _edit(files, chosen, inserted, deleted)
    for t in chosen:
        text = (f"Revision round: changed “{t['word']}” to “{REPLACEMENT}” here." if t["word"]
                else "Revision round: no change here; paragraphs above it moved.")
        _cli(project, "reply", t["thread_id"], "--as", agents[0], "--text", text)

    def after(t):
        if not t["word"]:
            return t["text"]
        return re.sub(r"\b%s\b" % re.escape(t["word"]), REPLACEMENT, t["text"], count=1)

    result = {
        "seed": seed,
        "threads": [{"thread_id": t["thread_id"], "address": t["address"], "pid": t["pid"],
                     "quote": t["quote"], "before": t["text"], "after": after(t),
                     "changed": bool(t["word"])} for t in chosen],
        "inserted": [{"address": c["address"], "before_pid": c["pid"]} for c in inserted],
        "deleted": [{"address": c["address"], "pid": c["pid"], "text": c["text"]}
                    for c in deleted],
    }
    (project / "round.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                        encoding="utf-8", newline="\n")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("dir", help="a sandbox copy of a project (holding .lectern-sandbox)")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--threads", type=int, default=12)
    args = parser.parse_args(argv)
    try:
        result = run_round(Path(args.dir), seed=args.seed, threads=args.threads)
    except SandboxError as exc:
        print(f"revision round: {exc}", file=sys.stderr)
        return 2
    changed = sum(t["changed"] for t in result["threads"])
    print(f"{len(result['threads'])} threads ({changed} with a changed word); a paragraph "
          f"inserted in {len(result['inserted'])} item(s), {len(result['deleted'])} deleted; "
          f"wrote {Path(args.dir) / 'round.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
