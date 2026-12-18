"""Who owes what, across every module, and the data behind the home page.

Per person, in [people] order: open threads waiting on them (grouped by item, in the order
list_threads returns items), then whatever each enabled module's owes() says they owe (e.g.
checkpoint decisions to make or to apply). Read from disk on every call.

A module's owes(), home_card() or activity() may raise: the failure is logged to stderr and
isolated so the other modules still render. status() collects such failures into `errors` (used
by owes()); home() turns a failing home_card() into an error card in its place, at the same
position, and a failing activity() into one error entry in the Activity list.
"""
from __future__ import annotations

import traceback

from .address import parse_address
from .errors import LecternError


def _title(ctx, address: str, cache: dict) -> str:
    addr = parse_address(address)
    if addr.module not in cache:
        try:
            cache[addr.module] = {s["id"]: s.get("title") for s in
                                  ctx.module(addr.module).items()}
        except LecternError:
            cache[addr.module] = {}
    return cache[addr.module].get(addr.item) or address


def _call(name: str, hook):
    """(value, None) on success, (None, {module, error}) on a caught exception, logged to
    stderr."""
    try:
        return hook(), None
    except Exception as exc:
        traceback.print_exc()
        return None, {"module": name, "error": f"{type(exc).__name__}: {exc}"}


def status(ctx) -> dict:
    module_owes = []
    errors = []
    for name, module in ctx.modules.items():
        owes, err = _call(name, module.owes)
        if err is not None:
            errors.append(err)
        else:
            module_owes.extend(owes)
    titles, people = {}, []
    for person in ctx.people.values():
        counts = {}
        for thread in ctx.threads.list_threads(waiting_on=person.key,
                                               with_sources=False)["threads"]:
            counts[thread["address"]] = counts.get(thread["address"], 0) + 1
        owes = []
        for address, count in counts.items():
            noun = "thread" if count == 1 else "threads"
            owes.append({"kind": "threads",
                         "what": f"{count} {noun} on {_title(ctx, address, titles)}",
                         "address": address, "count": count})
        for owe in module_owes:
            if owe.get("who") != person.key:
                continue
            entry = {"kind": owe["kind"], "what": owe["what"], "address": owe["address"]}
            entry.update((k, v) for k, v in owe.items() if k not in ("who", *entry))
            owes.append(entry)
        people.append({"key": person.key, "name": person.name, "role": person.role,
                       "owes": owes})
    return {"people": people, "errors": errors}


ACTIVITY_LIMIT = 12


def activity(ctx, limit: int = ACTIVITY_LIMIT) -> list:
    """Every module's activity(), newest first (by date; modules in nav order break ties),
    at most `limit` entries. A module whose activity() fails gives one entry of kind "error"
    instead, listed first."""
    errors, dated = [], []
    for name, module in ctx.modules.items():
        entries, err = _call(name, module.activity)
        if err is not None:
            errors.append({"date": "", "kind": "error", "module": name,
                           "title": f"{module.title}: {err['error']}", "address": name})
            continue
        for entry in entries:
            dated.append(dict(entry, module=name))
    dated.sort(key=lambda e: str(e.get("date") or ""), reverse=True)    # stable: nav order
    return errors + dated[:limit]


def home(ctx) -> dict:
    """The home page: whose turn it is (`you`, the reviewer's key, and the status), the
    module cards in nav order and the Activity list."""
    cards = []
    for name, module in ctx.modules.items():
        card, err = _call(name, module.home_card)
        if err is not None:
            cards.append({"module": name, "title": module.title, "error": err["error"]})
        elif card is not None:
            cards.append(card)
    return {"you": ctx.config.reviewer.key, "status": status(ctx), "cards": cards,
            "activity": activity(ctx)}
