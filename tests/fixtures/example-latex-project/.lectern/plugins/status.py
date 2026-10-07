"""Example document-meta reader: one markdown table row per item in status.md."""
import re

from lectern.plugins import read_options, reader

ROW = re.compile(r"^\|\s*([A-Za-z0-9_-]+)\s*\|")
QREF = re.compile(r"\bQ-(\d+)\b")


@reader("status-table", shape="document-meta")
class StatusTable:
    OPTIONS = {"source": (str, "status.md")}

    def __init__(self, ctx, options, where):
        self.where = where
        self.source = ctx.root / read_options(options, self.OPTIONS, where)["source"]

    def entries(self):
        if not self.source.is_file():
            return []
        out = []
        for line in self.source.read_text(encoding="utf-8").splitlines():
            m = ROW.match(line)
            if not m or set(m.group(1)) == {"-"} or m.group(1) == "id":
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 5:
                continue
            item_id, title, status, touched, owner = cells[:5]
            numbers = sorted(set(QREF.findall(owner)), key=int)
            out.append({
                "id": item_id,
                "title": title,
                "status": status,
                "touched": "" if touched == "—" else touched,
                "owner": owner,
                "links": [{"label": f"Q-{n}", "href": f"/files/project/questions.md#q-{n}"}
                          for n in numbers],
            })
        return out

    def check(self):
        if self.source.is_file():
            return []
        return [f"{self.where}.source: {self.source} does not exist"]
