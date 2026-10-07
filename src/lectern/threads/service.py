"""The thread service: list threads, compute who owes the next move, create and reply.

Everything is read from disk on every call (files are the database). Writes go through
safewrite.update, so a stale sha is refused with 409 and nothing is written.
"""
from __future__ import annotations

from pathlib import Path

from .. import NAME, safewrite
from ..address import parse_address, parse_thread_id
from ..errors import BadRequest, NotFound, check_utf8_encodable
from ..files import relative_to_root
from . import mdstore
from .anchors import default_header

COUNTERPART = {"reviewer": "agent", "agent": "reviewer"}
STATES = ("open", "resolved", "all")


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


def clean_anchor(anchor):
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
    return out


class ThreadService:
    def __init__(self, ctx):
        self.ctx = ctx

    @property
    def speakers(self) -> list:
        return list(self.ctx.people)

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

    def _thread_json(self, thread, address: str, index: int, rel: str, sha: str,
                     source=None) -> dict:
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
            "source": source,
        }

    def load_item(self, module, item_id: str) -> tuple:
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
            parsed = mdstore.parse(text, self.speakers, archived=archived)
            locate = getattr(module, "source_location", None)
            threads.extend(self._thread_json(
                t, address, i, rel, sha,
                locate(item_id, t.anchor) if locate is not None else None)
                for i, t in enumerate(parsed.threads))
        return threads, target

    def target(self, address: str) -> dict:
        addr, module = self._item(address)
        return self.load_item(module, addr.item)[1]

    def list_threads(self, targets=None, waiting_on=None, state: str = "all") -> dict:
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
        threads, target_info = [], []
        for module, item_id in pairs:
            found, target = self.load_item(module, item_id)
            threads.extend(found)
            target_info.append(target)
        if state != "all":
            threads = [t for t in threads if t["state"] == state]
        if waiting_on is not None:
            threads = [t for t in threads if waiting_on in t["waiting_on"]]
        return {"threads": threads, "targets": target_info}

    def open_count(self, module, item_id: str) -> int:
        path = module.thread_store().live_path(item_id)
        if path is None:
            return 0
        text, _sha = safewrite.read_file(path)
        return sum(1 for t in mdstore.parse(text, self.speakers).threads
                   if t.entries and not t.resolved)

    def create(self, target: str, *, text, author, sha, anchor=None, header=None) -> dict:
        addr, module = self._item(target)
        self._check_author(author)
        if not isinstance(text, str) or not text.strip():
            raise BadRequest("text: required")
        if not isinstance(sha, str):
            raise BadRequest('sha: required (use "" when the thread file does not exist yet)')
        anchor = clean_anchor(anchor)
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
        if not verdict and not text.strip():
            raise BadRequest("text: required unless a verdict is given")
        if not isinstance(sha, str):
            raise BadRequest("sha: required")
        path = module.thread_store().live_path(tid.address.item)
        if path is None:
            raise NotFound(f"no thread file for {tid.address}")
        new_sha = safewrite.update(
            path, sha,
            lambda current: mdstore.append_entry(current, tid.index, body=text, author=author,
                                                 speakers=self.speakers, verdict=verdict))
        return {"thread_id": str(tid), "sha": new_sha, "file": self._rel(path)}
