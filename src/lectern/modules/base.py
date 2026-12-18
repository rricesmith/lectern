"""The Python half of the module contract."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..threads.store import ThreadStore


@dataclass(frozen=True)
class Route:
    method: str
    pattern: str        # regex, matched with re.fullmatch against the URL path
    handler: Callable   # handler(request, match) -> Response


class Module:
    name = ""
    title = ""
    default_enabled = True
    static_dir: Path | None = None  # holds view.js (+ view.css)

    def __init__(self, ctx, options: dict):
        self.ctx = ctx
        self.options = dict(options)
        self._store = None

    def items(self) -> list:
        raise NotImplementedError

    def item(self, item_id: str) -> dict:
        raise NotImplementedError

    def item_ids(self) -> list:
        """Cheap list of item ids. Override when items() is expensive."""
        return [summary["id"] for summary in self.items()]

    def has_item(self, item_id: str) -> bool:
        return item_id in self.item_ids()

    def item_source(self, item_id: str):
        """The file an item is read from, if any (used for the {stem} placeholder)."""
        return None

    def routes(self) -> list:
        return []

    def thread_store(self) -> ThreadStore:
        if self._store is None:
            self._store = ThreadStore.from_options(
                self.ctx.root, self.name, self.options.get("threads"),
                f"modules.{self.name}.threads", stem=self.item_source)
        return self._store

    def home_card(self):
        """A card for the home page ({module, title, ...}), or None for no card. A card may
        carry a "tile" ({label, value, detail}): a number for the row of tiles across the top
        of the home page, linking to the module."""
        return None

    def activity(self) -> list:
        """Dated things that happened on this module's items, for the home page's Activity
        list: [{"date", "kind", "title", "address", ...}], any order. `date` is ISO
        (YYYY-MM-DD, optionally with a time); optional keys: "by" (a person key), "summary"
        (a line or two of text) and "badge" (a short word such as "new")."""
        return []

    def owes(self) -> list:
        """What people owe on this module's items, beyond open threads:
        [{"who", "what", "address", "kind", ...}]. Every key but "who" reaches the status as
        it is (kinds "decide" and "apply" carry "n", the reviewer's "edits" a "count")."""
        return []

    def check(self) -> list:
        return []

    # -- the map (graph.py) ---------------------------------------------------------------
    def links(self) -> list:
        """Links from this module's items to other items, for the map:
        [{"from": address, "to": address or node id, "kind": str}]. Kinds the map knows:
        "cites", "shows", "made-by", "reads", "supersedes", "touched", "evidence"."""
        return []

    def graph_nodes(self):
        """This module's nodes on the map, or None for one node per item of items(). A node:
        {"id", "title", "address" (where a click goes), "status"?, "lane"? (default: the
        module's name), "support"? (what it lends a claim as evidence: a final figure, a kept
        run), "stale"?, "key"?, "count"? (items folded into it), "date"?}."""
        return None

    def attention(self) -> dict:
        """{address: n}: work on an item beyond its threads (the reviewer's edits), for the
        map's attention measure."""
        return {}
