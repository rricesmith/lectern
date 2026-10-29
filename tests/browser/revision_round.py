#!/usr/bin/env python
"""Review rounds, played on a sandbox copy of a project.

    python tests/browser/revision_round.py DIR [--seed N] [--threads N] [--rounds N] [--edits N]

Round 1, as the reviewer, starts threads spread over the reviewer's items (a third of them on
whole paragraphs, the rest on quoted spans). With --edits N (the project must have editing on),
the reviewer then edits N paragraphs as the page does, through the HTTP route of a server run in
this process: one word changed, in turn in a paragraph that has a thread (outside its quote) and
in one that has none. Then, as the agent, it edits the sources:
- a paragraph inserted near the start of every item with a thread;
- one word changed inside about half of the quoted spans;
- one quoted thread's paragraph mostly rewritten;
- one whole-paragraph thread's paragraph deleted, and one paragraph without a thread;
and it replies to every thread. Each later round inserts another paragraph per item, changes a
word outside the quote of every thread still in place, and replies again, so its edits start
from the text the earlier replies refreshed into each anchor's `seen`.

Comments and replies go through the CLI's own commands; the sources are edited the way an agent
would, in the files themselves.

It writes DIR/round.json: per reviewer edit, its id, its block and the block's text right after
it (`after_text`); per thread, the block it was made on, what should become of it (`expect`) and
the text of the block it should end on (`after`):
- `follows`: placed confidently on `after`;
- `changed`: a word of the quote changed, so the thread is "changed" on `after`;
- `rewritten`: its paragraph mostly rewritten; "changed" or a best guess on `after`, or found
  nowhere, but never on another block;
- `unplaced`: its paragraph deleted (`after` is null); never placed confidently.

The same seed gives the same rounds. It edits documents, so it refuses a directory without a
`.lectern-sandbox` marker: never run it on a real project.
"""
from __future__ import annotations

import argparse
import contextlib
import http.client
import io
import json
import random
import re
import sys
import threading
import urllib.parse
from pathlib import Path

from lectern.cli import main as cli_main
from lectern.context import load_context
from lectern.http.server import make_server

MARKER = ".lectern-sandbox"
REPLACEMENT = "revised"
EDITED = "amended"          # the word a reviewer's edit puts in
INSERTED = ("Added in a revision round: this paragraph moves every later paragraph down by "
            "one.")
# Invented words for a rewrite: no document holds them, so they share no word pair with any.
REWRITE_WORDS = ("zorbel", "quintak", "maverel", "plinbrook", "sarvette", "ombrelt", "trisken")
MIN_LENGTH = 60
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

    def write(self) -> None:
        self.path.write_bytes(self.newline.join(self.lines).encode("utf-8"))


def _candidates(project: Path, module, item_ids) -> tuple:
    """({item id: [candidate]} in document order, {path: SourceFile}). A candidate is a plain
    paragraph long enough to quote, with the source lines that hold it and no other block."""
    items = {i: module.item(i) for i in item_ids}
    files, out = {}, {}
    for item_id, item in items.items():
        if item["stub"] or not item["source"]:
            continue
        found = []
        for b in item["blocks"]:
            if b["tag"] != "p" or b.get("in_figure") or len(b["text"]) < MIN_LENGTH:
                continue
            s = b.get("source")
            if not s or not s.get("line_start") or b.get("shared"):
                continue
            src = files.setdefault(s["path"], SourceFile(project / s["path"]))
            if s["path"].endswith(".md") and any(
                    src.lines[i].startswith(NOT_PROSE)
                    for i in range(s["line_start"] - 1, s["line_end"])):
                continue      # markdown markup the word edits could break
            found.append({"address": item["address"], "pid": b["pid"], "text": b["text"],
                          "path": s["path"], "span": (s["line_start"] - 1, s["line_end"] - 1)})
        if found:
            out[item_id] = found
    return out, files


def _unique_words(cand: dict, src: SourceFile, outside=None) -> list:
    """The words (as matches in the block's text) that occur once in its text and once in its
    source lines, so that each can be replaced in both alike; `outside` excludes the words
    overlapping that [start, end) of the text."""
    lines = "\n".join(src.lines[cand["span"][0]:cand["span"][1] + 1])
    out = []
    for m in WORD.finditer(cand["text"]):
        word = m.group(0)
        if word in (REPLACEMENT, EDITED) or word in REWRITE_WORDS:
            continue
        if outside and m.start() < outside[1] and outside[0] < m.end():
            continue
        pattern = _word(word)
        if len(pattern.findall(cand["text"])) == 1 and len(pattern.findall(lines)) == 1:
            out.append(m)
    return out


def _word(word: str) -> re.Pattern:
    """`word` as a whole word, never the name of a control sequence (`\\word`), which would
    render something else once changed."""
    return re.compile(r"(?<![\\\w])%s\b" % re.escape(word))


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


def _replace(text: str, swaps) -> str:
    """`text` with each (word, new) of `swaps` replaced once, as whole words."""
    for word, new in swaps:
        text = _word(word).sub(new, text, count=1)
    return text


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
        thread = dict(cand, quote="", swaps=[], expect="follows")
        if len(threads) % 3 != 2:
            words = _unique_words(cand, src) if q % 2 == 0 else []
            if words:
                quote = _quote_around(cand["text"], words[0].start(), words[0].end())
                if quote:
                    thread.update(quote=quote, swaps=[(words[0].group(0), REPLACEMENT)],
                                  expect="changed")
            if not thread["quote"]:
                spans = [m.span() for m in re.finditer(r"\S+", cand["text"])]
                a, b = spans[rng.randrange(len(spans) // 2)]
                thread["quote"] = _quote_around(cand["text"], a, b) or ""
            q += 1
        threads.append(thread)
    inserted = []
    for item_id, found in cands.items():
        if any(t["address"] == found[0]["address"] for t in threads):
            inserted.append(found[0])
    anchors = {c["pid"] for c in inserted}
    # One quoted thread left as it was gets its paragraph mostly rewritten: every other word
    # that can be replaced alike in text and source, and always one inside the quote.
    for t in threads:
        if not (t["quote"] and t["expect"] == "follows" and t["pid"] not in anchors):
            continue
        words = _unique_words(t, files[t["path"]])
        start = t["text"].index(t["quote"])
        inside = [m for m in words if m.start() < start + len(t["quote"]) and start < m.end()]
        chosen = sorted(set(words[::2]) | set(inside[:1]), key=lambda m: m.start())
        if inside and len(chosen) >= 4:
            t["swaps"] = [(m.group(0), REWRITE_WORDS[i % len(REWRITE_WORDS)])
                          for i, m in enumerate(chosen)]
            t["expect"] = "rewritten"
            break
    # One whole-paragraph thread loses its paragraph.
    for t in threads:
        if not t["quote"] and t["pid"] not in anchors:
            t["expect"] = "unplaced"
            break
    used = {t["pid"] for t in threads}
    spare = [c for found in cands.values() for c in found
             if c["pid"] not in used and c["pid"] not in anchors]
    deleted = [rng.choice(spare)] if spare else []
    deleted += [t for t in threads if t["expect"] == "unplaced"]
    return threads, inserted, deleted


def _edit(files: dict, edits: list, inserted: list, deleted: list) -> None:
    """Word swaps first (they keep every line count), then insertions and deletions from the
    bottom of each file up."""
    for e in edits:
        if e["swaps"]:
            src = files[e["path"]]
            a, b = e["span"]
            block = _replace("\n".join(src.lines[a:b + 1]), e["swaps"])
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


def _call(port: int, method: str, path: str, body=None) -> dict:
    """One JSON request to the server, as the page makes it; a failure raises."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Host": f"127.0.0.1:{port}"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        out = json.loads(resp.read().decode("utf-8") or "{}")
    finally:
        conn.close()
    if resp.status != 200:
        raise RuntimeError(f"{method} {path}: {resp.status} {out.get('error')}")
    return out


def _reviewer_edits(project: Path, chosen: list, cands: dict, files: dict, avoid: set,
                    n: int, rng: random.Random) -> list:
    """`n` edits by the reviewer through the HTTP route, in turn in a paragraph that has a
    thread (a `follows` one without swaps, changed outside its quote) and in one that has none
    (never in `avoid`, the paragraphs the agent's edits will move or delete). Each changes one
    word to EDITED. `files` is read again where an edit wrote; a thread's `edited` is its
    paragraph's text after the edit."""
    ctx = load_context(project)
    if not ctx.module("reviewer").editing:
        raise SandboxError("--edits needs editing = true under [modules.reviewer] in the "
                           "project's config")
    used = {t["pid"] for t in chosen}
    pools = [[t for t in chosen if t["expect"] == "follows" and not t["swaps"]
              and t["pid"] not in avoid],
             [c for found in cands.values() for c in found
              if c["pid"] not in used and c["pid"] not in avoid]]
    pools = [rng.sample(pool, len(pool)) for pool in pools]
    srv = make_server(ctx, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    out = []
    try:
        while len(out) < n and any(pools):
            pool = pools[len(out) % 2] or pools[(len(out) + 1) % 2]
            target = pool.pop()
            quote_at = None
            if target.get("quote"):
                start = target["text"].index(target["quote"])
                quote_at = (start, start + len(target["quote"]))
            words = _unique_words(target, files[target["path"]], outside=quote_at)
            if not words:
                continue
            word = words[0].group(0)
            item_id = target["address"].split("/")[1]
            src = _call(port, "GET", "/api/reviewer/source?" + urllib.parse.urlencode(
                {"item": item_id, "pid": target["pid"]}))
            made = _call(port, "POST", "/api/reviewer/edits", {
                "item": item_id, "pid": target["pid"], "path": src["path"],
                "line_start": src["line_start"], "line_end": src["line_end"],
                "before": src["text"], "after": _replace(src["text"], [(word, EDITED)])})
            files[target["path"]] = SourceFile(project / target["path"])
            after = _replace(target["text"], [(word, EDITED)])
            if "thread_id" in target:
                target["edited"] = after
            out.append({"edit_id": made["edit_id"], "address": target["address"],
                        "pid": target["pid"], "path": target["path"],
                        "thread_id": target.get("thread_id"), "word": word,
                        "after_text": after})
    finally:
        srv.shutdown()
        srv.server_close()
    return out


def _reply_text(n: int, swaps) -> str:
    if not swaps:
        return f"Revision round {n}: no change here; paragraphs above it moved."
    if len(swaps) == 1:
        return f"Revision round {n}: changed “{swaps[0][0]}” to “{swaps[0][1]}” here."
    return f"Revision round {n}: rewrote most of this paragraph."


def _later_round(project: Path, n: int, threads: list, agent: str) -> dict:
    """Round n > 1: a paragraph inserted per item, a word outside the quote changed in every
    thread still in place, and a reply to each."""
    module = load_context(project).module("reviewer")
    cands, files = _candidates(project, module, module.item_ids())
    by_text = {}
    for found in cands.values():
        for c in found:
            by_text.setdefault((c["address"], c["text"]), []).append(c)
    edits = []
    for t in threads:
        here = by_text.get((t["address"], t["after"]), [])
        if t["expect"] not in ("follows", "changed") or len(here) != 1:
            t["round_swaps"] = []
            continue
        cand = here[0]
        quote_at = None
        if t["quote"] and t["quote"] in cand["text"]:
            start = cand["text"].index(t["quote"])
            quote_at = (start, start + len(t["quote"]))
        elif t["expect"] == "changed":
            changed = _replace(t["quote"], t["swaps"])
            if changed in cand["text"]:
                start = cand["text"].index(changed)
                quote_at = (start, start + len(changed))
        words = _unique_words(cand, files[cand["path"]], outside=quote_at)
        t["round_swaps"] = [(words[0].group(0), REPLACEMENT)] if words else []
        edits.append(dict(cand, swaps=t["round_swaps"]))
    addresses = {t["address"] for t in threads}
    inserted = [found[0] for found in cands.values() if found[0]["address"] in addresses]
    _edit(files, edits, inserted, [])
    for t in threads:
        if t["round_swaps"]:
            t["after"] = _replace(t["after"], t["round_swaps"])
        _cli(project, "reply", t["thread_id"], "--as", agent, "--text",
             _reply_text(n, t["round_swaps"]))
    return {"round": n, "inserted": [c["address"] for c in inserted],
            "changed": [t["thread_id"] for t in threads if t["round_swaps"]]}


def run_round(project: Path, seed: int = 1, threads: int = 12, rounds: int = 1,
              edits: int = 0) -> dict:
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
    played = []
    if edits:
        avoid = {c["pid"] for c in inserted + deleted}
        played = _reviewer_edits(project, chosen, cands, files, avoid, edits, rng)
    _edit(files, chosen, inserted, deleted)
    for t in chosen:
        t["after"] = None if t["expect"] == "unplaced" else _replace(t.get("edited", t["text"]),
                                                                     t["swaps"])
        _cli(project, "reply", t["thread_id"], "--as", agents[0], "--text",
             _reply_text(1, t["swaps"]))
    record = [{"round": 1, "inserted": [c["address"] for c in inserted],
               "changed": [t["thread_id"] for t in chosen if t["swaps"]]}]
    for n in range(2, rounds + 1):
        record.append(_later_round(project, n, chosen, agents[0]))

    result = {
        "seed": seed,
        "rounds": record,
        "threads": [{"thread_id": t["thread_id"], "address": t["address"], "pid": t["pid"],
                     "quote": t["quote"], "before": t["text"], "after": t["after"],
                     "expect": t["expect"]} for t in chosen],
        "inserted": [{"address": c["address"], "before_pid": c["pid"]} for c in inserted],
        "deleted": [{"address": c["address"], "pid": c["pid"], "text": c["text"]}
                    for c in deleted],
        "edits": played,
    }
    (project / "round.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                        encoding="utf-8", newline="\n")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("dir", help="a sandbox copy of a project (holding .lectern-sandbox)")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--threads", type=int, default=12)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--edits", type=int, default=0,
                        help="reviewer edits to play after the comments (needs editing on)")
    args = parser.parse_args(argv)
    try:
        result = run_round(Path(args.dir), seed=args.seed, threads=args.threads,
                           rounds=args.rounds, edits=args.edits)
    except SandboxError as exc:
        print(f"revision round: {exc}", file=sys.stderr)
        return 2
    counts = {}
    for t in result["threads"]:
        counts[t["expect"]] = counts.get(t["expect"], 0) + 1
    print(f"{len(result['threads'])} threads ("
          + ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))
          + f") over {len(result['rounds'])} round(s); {len(result['edits'])} reviewer edit(s); "
          f"{len(result['deleted'])} paragraph(s) deleted; wrote {Path(args.dir) / 'round.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
