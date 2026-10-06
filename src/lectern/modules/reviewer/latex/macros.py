"""User macros (P4 spec §4.3): definitions read from `\\newcommand` and its relatives, and the
substitution of arguments into a macro's body. The converter does the reading and the pushing;
this module holds the data and the pure parts."""
from __future__ import annotations

from dataclasses import dataclass, field

from .lexer import PARAM, TEXT, Token

MAX_DEPTH = 50          # nested expansions
MAX_TOKENS = 20000      # tokens produced by one top-level expansion


@dataclass
class Macro:
    nargs: int = 0
    default: list | None = None       # tokens of the optional first argument's default
    body: list = field(default_factory=list)
    unsupported: str = ""             # why it cannot be expanded (delimited parameters, ...)


@dataclass
class EnvMacro:
    nargs: int = 0
    default: list | None = None
    begin: list = field(default_factory=list)
    end: list = field(default_factory=list)


def substitute(body: list, args: list, at: Token, origin: int) -> list:
    """`body` with each #n replaced by args[n-1] and ## by #, every token re-stamped with the
    invocation's file and line, one level deeper (spec §6: an expansion counts at the line of its
    invocation)."""
    depth = at.depth + 1
    out = []
    i = 0
    while i < len(body):
        t = body[i]
        if t.kind == PARAM and t.value.isdigit():
            k = int(t.value) - 1
            for a in (args[k] if 0 <= k < len(args) else []):
                out.append(Token(a.kind, a.value, at.src, at.line, depth, origin, a.arg))
        elif t.kind == PARAM and t.value == "#":
            nxt = body[i + 1] if i + 1 < len(body) else None
            if nxt is not None and nxt.kind == TEXT and nxt.value[:1].isdigit():
                out.append(Token(PARAM, nxt.value[0], at.src, at.line, depth, origin))
                if len(nxt.value) > 1:
                    out.append(Token(TEXT, nxt.value[1:], at.src, at.line, depth, origin))
                i += 1
            else:
                out.append(Token(PARAM, "#", at.src, at.line, depth, origin))
        else:
            out.append(Token(t.kind, t.value, at.src, at.line, depth, origin, t.arg))
        i += 1
    return out
