"""The thread service: list threads, compute who owes the next move, create and reply.

Everything is read from disk on every call (files are the database). Writes go through
safewrite.update, so a stale sha is refused with 409 and nothing is written.
"""
from __future__ import annotations

import functools
from pathlib import Path

from .. import NAME, safewrite
from ..address import parse_address, parse_thread_id
from ..errors import BadRequest, NotFound, check_utf8_encodable
from ..files import relative_to_root
from . import mdstore
from .anchors import SPAN_STATUSES, default_header, resolve

COUNTERPART = {"reviewer": "agent", "agent": "reviewer"}
STATES = ("open", "resolved", "all")
# The longest block text an anchor stores as its snapshot or last-seen text.
SNAPSHOT_MAX = 20_000
# The statuses that place an anchor confidently: a reply then refreshes its last-seen text.
CONFIDENT = SPAN_STATUSES + ("block", "changed")


def compute_waiting_on(thread, people: dict) -> list:
    """People who owe the next entry. Open threads only. A '[pending' placeholder waits on
    whoever wrote it; otherwise the thread waits on the counterpart role (reviewer <-> agent)
    of the last speaker."""
    if thread.archived or thread.resolved or not thread.entries:
        return []
    last = thread.entries[-1]
    if last.placeholder:
        return [last.speaker] if last.speaker in people else []
    speaker = people.get(last.speaker)
    if speaker is None:
        return []
    wanted = COUNTERPART.get(speaker.role)
    return [p.key for p in people.values() if p.key != last.speaker and p.role == wanted]


def clean_anchor(anchor, stored: bool = False):
    """The anchor in its stored shape, {pid, quote, prefix, suffix, snapshot?, seen?}, or None.
    A snapshot longer than SNAPSHOT_MAX is dropped: the anchor then resolves as one made
    without it. `seen` is kept only from a `stored` anchor (one read from a thread file): only
    the service writes it, when a reply finds the block."""
    if anchor is None:
        return None
    if not isinstance(anchor, dict):
        raise BadRequest("anchor: must be an object or null")
    pid = anchor.get("pid")
    if pid is not None and not isinstance(pid, str):
        raise BadRequest("anchor.pid: must be a string")
    if pid is not None:
        pid = check_utf8_encodable(pid, "anchor.pid")
    out = {"pid": pid}
    for key in ("quote", "prefix", "suffix"):
        value = anchor.get(key) or ""
        if not isinstance(value, str):
            raise BadRequest(f"anchor.{key}: must be a string")
        out[key] = check_utf8_encodable(value, f"anchor.{key}")
    if not pid and not out["quote"]:
        return None
    for key in ("snapshot", "seen") if stored else ("snapshot",):
        value = anchor.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            raise BadRequest(f"anchor.{key}: must be a string")
        if len(value) <= SNAPSHOT_MAX:
            out[key] = check_utf8_encodable(value, f"anchor.{key}")
    return out


def followed(anchor, pid, text):
    """`anchor` (as stored) pointed at block `pid`, whose text is now `text`: `seen` becomes that
    text, or is dropped when it equals the snapshot again or is too long to store. Every other
    field is kept as written."""
    new = dict(anchor, pid=pid)
    if text == anchor.get("snapshot") or len(text) > SNAPSHOT_MAX:
        new.pop("seen", None)
    else:
        new["seen"] = text
    return new


def _placed(anchor, blocks):
    """The Resolution of a stored anchor among `blocks`, or None for no anchor or a hand-edited
    one of the wrong shape."""
    try:
        clean = clean_anchor(anchor, stored=True)
    except BadRequest:
        return None
    return resolve(clean, blocks) if clean is not None and blocks else None


def refreshed(anchor, blocks):
    """`anchor` (as stored) with `pid` and `seen` brought up to date, when it resolves
    confidently among `blocks` ([(pid, text)]) and either changed; else None, to leave it as it
    is (followed())."""
    res = _placed(anchor, blocks)
    if res is None or res.status not in CONFIDENT:
        return None
    new = followed(anchor, res.pid, dict(blocks)[res.pid])
    return new if new != anchor else None


def _source(locate, anchor):
    """locate(anchor), with the anchor as clean_anchor normalises it. Null without a locator,
    or when a hand-edited anchor has the wrong shape (a number for a quote, a list for a pid):
    one bad thread never breaks a listing."""
    if locate is None:
        return None
    try:
        anchor = clean_anchor(anchor, stored=True)
    except BadRequest:
        return None
    return locate(anchor)


class ThreadService:
    def __init__(self, ctx):
        self.ctx = ctx

    @property
    def speakers(self) -> list:
        return list(self.ctx.people)

    @property
    def closers(self) -> set:
        """The people whose closing entries close a thread: the reviewers."""
        return {p.key for p in self.ctx.people.values() if p.role == "reviewer"}

    def _check_closing(self, author, text) -> None:
        """Only a reviewer closes a thread: refuse closing words from anyone
        else, which would read as a verdict in the file without being one."""
        if author not in self.closers and mdstore.closes(text):
            raise BadRequest("text: only a reviewer closes a thread; say what changed instead "
                             "(do not begin with APPROVED, REJECTED or RESOLVED)")

    def _rel(self, path: Path) -> str:
        return relative_to_root(path, self.ctx.root)

    def _check_author(self, author) -> None:
        if author not in self.ctx.people:
            raise BadRequest(f"author: {author!r} is not in [people]")

    def _item(self, address: str):
        addr = parse_address(address)
        module = self.ctx.module(addr.module)
        if not module.has_item(addr.item):
            raise NotFound(f"no item {address!r}")
        return addr, module

    @staticmethod
    def _blocks(module, item_id: str) -> list:
        """[(pid, text)] of an item's text blocks; [] for an item without them."""
        blocks = module.item(item_id).get("blocks") or []
        return [(b["pid"], b["text"]) for b in blocks
                if isinstance(b.get("pid"), str) and isinstance(b.get("text"), str)]

    def _thread_json(self, thread, address: str, index: int, rel: str, sha: str) -> dict:
        prefix = "a" if thread.archived else ""
        return {
            "thread_id": f"{address}#{prefix}{index}",
            "address": address,
            "index": index,
            "header": thread.header,
            "anchor": thread.anchor,
            "entries": [e.to_json() for e in thread.entries],
            "state": "resolved" if (thread.resolved or thread.archived) else "open",
            "archived": thread.archived,
            "pending": thread.pending,
            "waiting_on": compute_waiting_on(thread, self.ctx.people),
            "file": rel,
            "sha": sha,
            "source": None,              # located later (_add_sources), for kept threads
        }

    def _read_item(self, module, item_id: str) -> tuple:
        """(threads, target) for one item: its live and archive threads, each `source` still
        None, and {address, file, sha} of its live thread file."""
        address = f"{module.name}/{item_id}"
        store = module.thread_store()
        threads = []
        target = {"address": address, "file": None, "sha": ""}
        for path, archived in ((store.live_path(item_id), False),
                               (store.archive_path(item_id), True)):
            if path is None:
                continue
            text, sha = safewrite.read_file(path)
            rel = self._rel(path)
            if not archived:
                target = {"address": address, "file": rel, "sha": sha}
            parsed = mdstore.parse(text, self.speakers, archived=archived,
                                   closers=self.closers)
            threads.extend(self._thread_json(t, address, i, rel, sha)
                           for i, t in enumerate(parsed.threads))
        return threads, target

    @staticmethod
    def _add_sources(module, item_threads: dict) -> None:
        """Set `source` on the threads of `item_threads` ({item id: [thread
        json]}, all on `module`), locating each item once rather than once per thread: through
        the module's batch hook source_locators(item_ids) when it has one, else its per-anchor
        source_location(item_id, anchor). A module with neither leaves `source` null."""
        many = getattr(module, "source_locators", None)
        one = getattr(module, "source_location", None)
        if many is not None:
            locators = many(list(item_threads))
        elif one is not None:
            locators = {item_id: functools.partial(one, item_id) for item_id in item_threads}
        else:
            return
        for item_id, threads in item_threads.items():
            locate = locators.get(item_id)
            for thread in threads:
                thread["source"] = _source(locate, thread["anchor"])

    def target(self, address: str) -> dict:
        """{address, file, sha} of the item's live thread file (no file and sha "" before its
        first thread): what a write needs, read without parsing a thread or locating a
        source."""
        addr, module = self._item(address)
        target = {"address": f"{module.name}/{addr.item}", "file": None, "sha": ""}
        path = module.thread_store().live_path(addr.item)
        if path is not None:
            _text, sha = safewrite.read_file(path)
            target.update(file=self._rel(path), sha=sha)
        return target

    def list_threads(self, targets=None, waiting_on=None, state: str = "all",
                     with_sources: bool = True) -> dict:
        """{threads, targets} of the items `targets` names (default: every item), filtered by
        `state` and `waiting_on`. Each thread's `source` is located unless
        `with_sources` is False, which leaves it null for a caller that does not show it."""
        if state not in STATES:
            raise BadRequest("state: must be open, resolved or all")
        if waiting_on is not None and waiting_on not in self.ctx.people:
            raise BadRequest(f"waiting_on: {waiting_on!r} is not in [people]")
        pairs = []
        if targets:
            for address in targets:
                addr, module = self._item(address)
                pairs.append((module, addr.item))
        else:
            for module in self.ctx.modules.values():
                pairs.extend((module, item_id) for item_id in module.item_ids())
        found, target_info = [], []
        for module, item_id in pairs:
            threads, target = self._read_item(module, item_id)
            found.extend((module, item_id, t) for t in threads)
            target_info.append(target)
        if state != "all":
            found = [f for f in found if f[2]["state"] == state]
        if waiting_on is not None:
            found = [f for f in found if waiting_on in f[2]["waiting_on"]]
        # Sources last, for the threads kept only, each item located once.
        by_module = {}
        for module, item_id, thread in found if with_sources else ():
            by_item = by_module.setdefault(module.name, (module, {}))[1]
            by_item.setdefault(item_id, []).append(thread)
        for module, item_threads in by_module.values():
            self._add_sources(module, item_threads)
        return {"threads": [t for _m, _i, t in found], "targets": target_info}

    def open_count(self, module, item_id: str) -> int:
        path = module.thread_store().live_path(item_id)
        if path is None:
            return 0
        text, _sha = safewrite.read_file(path)
        return sum(1 for t in mdstore.parse(text, self.speakers, closers=self.closers).threads
                   if t.entries and not t.resolved)

    def create(self, target: str, *, text, author, sha, anchor=None, header=None) -> dict:
        addr, module = self._item(target)
        self._check_author(author)
        if not isinstance(text, str) or not text.strip():
            raise BadRequest("text: required")
        self._check_closing(author, text)
        if not isinstance(sha, str):
            raise BadRequest('sha: required (use "" when the thread file does not exist yet)')
        anchor = clean_anchor(anchor)
        if anchor is not None and "snapshot" not in anchor and anchor["pid"]:
            # A caller that sends no snapshot (the CLI, a script) gets the block's text now,
            # when that block still holds what the anchor quotes.
            block = dict(self._blocks(module, addr.item)).get(anchor["pid"])
            if block is not None and anchor["quote"] in block and len(block) <= SNAPSHOT_MAX:
                anchor["snapshot"] = block
        if not header:
            header = default_header(anchor)
        mdstore.check_header(header)
        store = module.thread_store()
        path = store.live_path(addr.item)
        creating = path is None
        if creating:
            path = store.create_path(addr.item)
        result = {}

        def transform(current: str) -> str:
            base = current
            if creating and current == "":
                base = f"<!-- {NAME} threads for {addr} -->\n"
            out = mdstore.append_thread(base, header=header, anchor=anchor, body=text,
                                        author=author, speakers=self.speakers)
            result["index"] = len(mdstore.parse(out, self.speakers).threads) - 1
            return out

        new_sha = safewrite.update(path, sha, transform)
        return {"thread_id": f"{addr}#{result['index']}", "sha": new_sha,
                "file": self._rel(path)}

    def reply(self, thread_id: str, *, author, sha, text="", verdict=None) -> dict:
        tid = parse_thread_id(thread_id)
        if tid.archived:
            raise BadRequest("archived threads are read-only")
        _addr, module = self._item(str(tid.address))
        self._check_author(author)
        text = "" if text is None else text
        if not isinstance(text, str):
            raise BadRequest("text: must be a string")
        if verdict is not None:
            if not isinstance(verdict, str) or verdict.lower() not in ("approved", "rejected"):
                raise BadRequest("verdict: must be 'approved' or 'rejected'")
            verdict = verdict.lower()
            if author not in self.closers:
                raise BadRequest("verdict: only a reviewer approves or rejects a thread")
        self._check_closing(author, text)
        if not verdict and not text.strip():
            raise BadRequest("text: required unless a verdict is given")
        if not isinstance(sha, str):
            raise BadRequest("sha: required")
        path = module.thread_store().live_path(tid.address.item)
        if path is None:
            raise NotFound(f"no thread file for {tid.address}")
        blocks = self._blocks(module, tid.address.item)

        def transform(current: str) -> str:
            # The reply also brings the thread's anchor up to date with the text it finds now,
            # in the same write, so the next round of edits starts from there.
            threads = mdstore.parse(current, self.speakers).threads
            if blocks and 0 <= tid.index < len(threads) and threads[tid.index].anchor:
                new = refreshed(threads[tid.index].anchor, blocks)
                if new is not None:
                    current = mdstore.set_anchor(current, tid.index, new)
            return mdstore.append_entry(current, tid.index, body=text, author=author,
                                        speakers=self.speakers, verdict=verdict)

        new_sha = safewrite.update(path, sha, transform)
        return {"thread_id": str(tid), "sha": new_sha, "file": self._rel(path)}

    def follow(self, address: str, blocks, pid: str, to_pid: str, to_text: str) -> int:
        """After a write to an item's document: point the open threads that `blocks` ([(pid,
        text)], the item's blocks before the write) place confidently on block `pid` at block
        `to_pid`, whose text is now `to_text` (followed()). One write of the item's live thread
        file, none when no anchor changes; every other thread keeps every byte. Returns how many
        threads moved. A thread file that changed since it was read raises StaleError."""
        addr, module = self._item(address)
        path = module.thread_store().live_path(addr.item)
        if path is None or not blocks:
            return 0
        text, sha = safewrite.read_file(path)
        out, moved = text, 0
        for index, thread in enumerate(mdstore.parse(text, self.speakers,
                                                     closers=self.closers).threads):
            if thread.resolved or not thread.anchor:
                continue
            res = _placed(thread.anchor, blocks)
            if res is None or res.pid != pid or res.status not in CONFIDENT:
                continue
            new = followed(thread.anchor, to_pid, to_text)
            if new != thread.anchor:
                out = mdstore.set_anchor(out, index, new)
                moved += 1
        if moved:
            safewrite.update(path, sha, lambda _current: out)
        return moved
