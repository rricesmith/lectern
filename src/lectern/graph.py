"""The project as a graph, for the map: every module's items as nodes, the links between them as
edges, and three measures per node that the map weighs into its size.

- connections: how many distinct nodes it links to or from (how central it is);
- attention: thread comments on it, the module's own count of work on it (the reviewer's
  edits), and how many checkpoints touched or cited it (where the work went);
- evidence: what supports it: its own support (a final figure, a kept or key run) plus that of
  everything it shows or was made by, followed downstream (document -> figure -> run); a data
  node counts the kept runs that read it.

The measures are raw counts; the map scales each to 0-1 within a lane before weighing them, so a
busy lane does not dwarf the others.
"""
from __future__ import annotations

import traceback

LANE_ORDER = ("reviewer", "figures", "runs", "data")
EVIDENCE_EDGES = ("shows", "made-by")
CHECKPOINT_EDGES = ("touched", "evidence")
MEASURES = ("connections", "attention", "evidence")


def _module_nodes(module) -> list:
    custom = module.graph_nodes()
    if custom is not None:
        return custom
    out = []
    for s in module.items():
        badges = s.get("badges") or []
        out.append({"id": s["address"], "address": s["address"], "title": s.get("title") or
                    s.get("id"), "status": s.get("status"), "date": s.get("date"),
                    "key": bool(s.get("key")),
                    "stale": any(b.get("kind") in ("stale", "stale-run") for b in badges)})
    return out


def graph(ctx) -> dict:
    """{nodes, edges, lanes, errors}."""
    nodes, edges, errors, attention = {}, [], [], {}
    modules = [m for m in ctx.modules.values() if m.name != "map"]
    for module in modules:
        try:
            for node in _module_nodes(module):
                node = dict(node)
                node.setdefault("lane", module.name)
                node.setdefault("module", module.name)
                node.setdefault("address", node["id"])
                node.setdefault("support", 0)
                nodes.setdefault(node["id"], node)
            for link in module.links():
                edges.append({"from": link["from"], "to": link["to"], "kind": link["kind"]})
            for address, n in module.attention().items():
                attention[address] = attention.get(address, 0) + n
        except Exception as exc:          # noqa: BLE001 - one module never hides the map
            traceback.print_exc()
            errors.append({"module": module.name, "error": repr(exc)})
    # Edges to things no module lists as an item (an input file, say) bring their own node.
    for e in edges:
        for end in ("from", "to"):
            if e[end] not in nodes:
                lane = "data" if ":" in e[end] and "/" not in e[end].split(":", 1)[0] \
                    else e[end].split("/", 1)[0]
                nodes[e[end]] = {"id": e[end], "address": e[end] if lane != "data" else None,
                                 "title": e[end], "lane": lane, "module": lane, "support": 0,
                                 "external": True}
    seen = set()
    unique = []
    for e in edges:
        key = (e["from"], e["to"], e["kind"])
        if e["from"] != e["to"] and key not in seen:
            seen.add(key)
            unique.append(e)
    edges = unique

    threads = ctx.threads.list_threads(with_sources=False)["threads"]
    comments, waiting = {}, {}
    reviewer = ctx.config.reviewer.key
    for t in threads:
        comments[t["address"]] = comments.get(t["address"], 0) + len(t.get("entries") or [])
        if t.get("state") == "open" and reviewer in (t.get("waiting_on") or []):
            waiting[t["address"]] = waiting.get(t["address"], 0) + 1

    neighbours = {nid: set() for nid in nodes}
    mentions = {}
    for e in edges:
        neighbours[e["from"]].add(e["to"])
        neighbours[e["to"]].add(e["from"])
        if e["kind"] in CHECKPOINT_EDGES:
            mentions[e["to"]] = mentions.get(e["to"], 0) + 1
    downstream = {}
    readers = {}
    for e in edges:
        if e["kind"] in EVIDENCE_EDGES:
            downstream.setdefault(e["from"], []).append(e["to"])
        elif e["kind"] == "reads":
            readers.setdefault(e["to"], []).append(e["from"])

    def evidence(nid):
        total, stack, seen_here = 0, [nid], {nid}
        while stack:
            current = stack.pop()
            total += nodes[current].get("support", 0)
            for nxt in downstream.get(current, []):
                if nxt not in seen_here:
                    seen_here.add(nxt)
                    stack.append(nxt)
        return total

    for nid, node in nodes.items():
        address = node.get("address")
        node["measures"] = {
            "connections": len(neighbours[nid]),
            "attention": comments.get(address, 0) + attention.get(address, 0)
            + mentions.get(nid, 0),
            "evidence": (evidence(nid) if node["lane"] != "data" else
                         sum(nodes[r].get("support", 0) for r in readers.get(nid, []))),
        }
        node["waiting"] = waiting.get(address, 0)
    lanes = []
    present = {n["lane"] for n in nodes.values()}
    nav = [m.name for m in modules]
    for lane in [ln for ln in LANE_ORDER if ln in present] + \
            [ln for ln in nav if ln not in LANE_ORDER and ln != "checkpoints"] + \
            sorted(present - set(LANE_ORDER) - set(nav)):
        if lane in present and lane not in lanes:
            lanes.append(lane)
    if "checkpoints" in present:
        lanes.append("checkpoints")
    titles = {m.name: m.title for m in modules}
    titles["data"] = "Data"
    return {"nodes": list(nodes.values()), "edges": edges,
            "lanes": [{"name": ln, "title": titles.get(ln, ln)} for ln in lanes],
            "errors": errors}


def dot(data: dict) -> str:
    """The graph in Graphviz's dot language, one cluster per lane."""
    def q(text):
        return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'
    out = ["digraph project {", "  rankdir=LR;", "  node [shape=box, fontsize=10];"]
    for lane in data["lanes"]:
        out.append(f"  subgraph {q('cluster_' + lane['name'])} {{")
        out.append(f"    label={q(lane['title'])};")
        for n in data["nodes"]:
            if n["lane"] == lane["name"]:
                m = n["measures"]
                out.append(f"    {q(n['id'])} [label={q(n['title'])}, tooltip="
                           f"{q('connections %d, attention %d, evidence %d' % (m['connections'], m['attention'], m['evidence']))}];")
        out.append("  }")
    for e in data["edges"]:
        style = ", style=dashed" if e["kind"] in CHECKPOINT_EDGES else ""
        out.append(f"  {q(e['from'])} -> {q(e['to'])} [label={q(e['kind'])}{style}];")
    out.append("}")
    return "\n".join(out) + "\n"
