"""Addresses (`module/item`) and thread ids (`module/item#3`, archived `module/item#a3`)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import BadRequest

MODULE_RE = re.compile(r"^[a-z][a-z0-9-]*$")
ITEM_RE = re.compile(r"^[A-Za-z0-9._-]+$")
INDEX_RE = re.compile(r"^(a?)(\d+)$")


@dataclass(frozen=True)
class Address:
    module: str
    item: str

    def __str__(self) -> str:
        return f"{self.module}/{self.item}"


@dataclass(frozen=True)
class ThreadId:
    address: Address
    index: int
    archived: bool

    def __str__(self) -> str:
        return f"{self.address}#{'a' if self.archived else ''}{self.index}"


def valid_module_name(name) -> bool:
    return isinstance(name, str) and bool(MODULE_RE.fullmatch(name))


def valid_item_id(item) -> bool:
    """URL-safe and never '.', '..' or any other dots-only name (those would walk a path)."""
    return isinstance(item, str) and bool(ITEM_RE.fullmatch(item)) and set(item) != {"."}


def parse_address(text) -> Address:
    if not isinstance(text, str) or text.count("/") != 1:
        raise BadRequest(f"invalid address {text!r}: expected module/item")
    module, item = text.split("/")
    if not valid_module_name(module):
        raise BadRequest(f"invalid address {text!r}: module must match {MODULE_RE.pattern}")
    if not valid_item_id(item):
        raise BadRequest(f"invalid address {text!r}: item must match {ITEM_RE.pattern} "
                         "and not be dots only")
    return Address(module, item)


def format_address(module: str, item: str) -> str:
    return str(parse_address(f"{module}/{item}"))


def parse_thread_id(text) -> ThreadId:
    if not isinstance(text, str) or text.count("#") != 1:
        raise BadRequest(f"invalid thread id {text!r}: expected module/item#N")
    addr, index = text.split("#")
    m = INDEX_RE.fullmatch(index)
    if not m:
        raise BadRequest(f"invalid thread id {text!r}: index must be N or aN")
    return ThreadId(parse_address(addr), int(m.group(2)), m.group(1) == "a")
