"""`lectern check`: validate what the server relies on, without starting it."""
from __future__ import annotations

from . import safewrite
from .errors import LecternError
from .files import resolve_file_url
from .threads import mdstore


def _check_thread_file(path, speakers, label: str, problems: list) -> None:
    try:
        text, _sha = safewrite.read_file(path)
    except LecternError as exc:
        problems.append(f"{label}: {exc}")
        return
    if mdstore.parse(text, speakers).serialize() != text:
        problems.append(f"{label}: {path.name} does not round-trip losslessly")


def check_project(ctx) -> list:
    problems = []
    for name, path in ctx.roots.items():
        if not path.exists():
            problems.append(f"roots.{name}: {path} does not exist")
    speakers = list(ctx.people)
    for module in ctx.modules.values():
        where = f"modules.{module.name}"
        try:
            problems.extend(f"{where}: {p}" for p in module.check())
            item_ids = module.item_ids()
        except LecternError as exc:
            problems.append(f"{where}: {exc}")
            continue
        store = module.thread_store()
        for item_id in item_ids:
            label = f"{module.name}/{item_id}"
            if not store.create_matches_live(item_id):
                problems.append(
                    f"{label}: {store.where}.create ({store.create!r}) would create a file "
                    f"that {store.where}.live ({store.live!r}) could never find again")
            for lookup in (store.live_path, store.archive_path):
                try:
                    path = lookup(item_id)
                except LecternError as exc:
                    problems.append(f"{label}: {exc}")
                    continue
                if path is not None:
                    _check_thread_file(path, speakers, label, problems)
            try:
                item = module.item(item_id)
            except LecternError as exc:
                problems.append(f"{label}: {exc}")
                continue
            for link in (item.get("meta") or {}).get("links", []):
                href = link.get("href", "")
                if href.startswith("/files/") and resolve_file_url(ctx, href) is None:
                    problems.append(f"{label}: link {link.get('label', href)!r} points at a "
                                    f"missing file ({href})")
    return problems
