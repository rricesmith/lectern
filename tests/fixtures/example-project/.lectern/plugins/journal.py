"""Example history reader: session notes in journal.md, shown as read-only past checkpoints.

Each `## YYYY-MM-DD — title` heading starts an entry; its plain lines are the summary and its
`- ` bullets are what was done (history items need no evidence). Ids are `journal-<date>`,
which can never collide with a record id (YYYY-MM-DD-a)."""
import re

from lectern import safewrite
from lectern.errors import NotFound
from lectern.modules.checkpoints.records import Record
from lectern.plugins import read_options, reader

ENTRY = re.compile(r"^## (\d{4}-\d{2}-\d{2}) — (.+)$")


@reader("journal-log", shape="checkpoint")
class JournalLog:
    writable = False
    OPTIONS = {"source": (str, "journal.md")}

    def __init__(self, ctx, options, where):
        self.where = where
        self.source = ctx.root / read_options(options, self.OPTIONS, where)["source"]

    def entries(self):
        if not self.source.is_file():
            return []
        text, sha = safewrite.read_file(self.source)
        out = []
        for line in text.replace("\r\n", "\n").split("\n"):
            m = ENTRY.match(line)
            if m:
                out.append(Record(id=f"journal-{m.group(1)}", date=m.group(1),
                                  title=m.group(2).strip(), author="", history=True,
                                  source=self.source, sha=sha))
            elif out and line.startswith("- "):
                out[-1].done.append({"text": line[2:].strip(), "evidence": []})
            elif out and line.strip():
                out[-1].summary = (out[-1].summary + "\n" + line.strip()).strip()
        return out

    def get(self, item_id):
        for rec in self.entries():
            if rec.id == item_id:
                return rec
        raise NotFound(f"no journal entry {item_id!r}")

    def check(self):
        if self.source.is_file():
            return []
        return [f"{self.where}.source: {self.source} does not exist"]
