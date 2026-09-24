"""Thread data types."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Entry:
    speaker: str
    text: str
    verdict: str | None = None  # "approved" | "rejected" | None

    @property
    def placeholder(self) -> bool:
        """An entry that only says its speaker owes the next move: '[pending ...]'."""
        return self.text.lstrip().startswith("[pending")

    def to_json(self) -> dict:
        out = {"speaker": self.speaker, "text": self.text}
        if self.verdict:
            out["verdict"] = self.verdict
        return out


@dataclass
class Thread:
    header: str
    raw: str
    anchor: dict | None = None
    entries: list = field(default_factory=list)
    resolved: bool = False
    archived: bool = False

    @property
    def pending(self) -> bool:
        return bool(self.entries) and self.entries[-1].placeholder


@dataclass
class ThreadFile:
    preamble: str
    threads: list
    newline: str = "\n"

    def serialize(self) -> str:
        return self.preamble + "".join(t.raw for t in self.threads)
