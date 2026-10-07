"""`lectern check`: validate what the server relies on, without starting it."""
from __future__ import annotations

from . import safewrite
from .errors import LecternError
from .files import relative_to_root, resolve_file_url
from .threads import mdstore


def _check_thread_file(path, speakers, label: str, problems: list) -> None:
    try:
        text, _sha = safewrite.read_file(path)
    except LecternError as exc:
        problems.append(f"{label}: {exc}")
        return
    if mdstore.parse(text, speakers).serialize() != text:
        problems.append(f"{label}: {path.name} does not round-trip losslessly")


def orphan_thread_files(ctx, module, store, item_ids) -> list:
    """Files the module's `live` pattern matches that belong to no current item (P4 spec §9):
    threads left behind when an item's id changed. A `{stem}` pattern cannot be reversed, so
    it is skipped."""
    if "{item}" not in store.live or "{stem}" in store.live:
        return []
    owned = set()
    for item_id in item_ids:
        try:
            path = store.live_path(item_id)
        except LecternError:
            continue
        if path is not None:
            owned.add(path.resolve())
    problems = []
    for path in sorted(ctx.root.glob(store.live.replace("{item}", "*"))):
        if path.is_file() and path.resolve() not in owned:
            problems.append(f"{relative_to_root(path, ctx.root)} matches {store.where}.live but "
                            f"belongs to no {module.name} item; its threads are not shown "
                            "(rename it, or restore the item's id)")
    return problems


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
        problems.extend(f"{where}: {p}" for p in orphan_thread_files(ctx, module, store,
                                                                      item_ids))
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
