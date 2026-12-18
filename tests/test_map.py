"""The project graph (graph.py), the map module, `lectern graph`, and the map's own layout and
weighting under Node."""
import pytest

from helpers import get_json, running_server
from jsharness import run_node
from lectern.cli import main
from lectern.context import load_context
from lectern.errors import ConfigError
from lectern.graph import dot, graph


@pytest.fixture
def data(example_project):
    return graph(load_context(example_project))


def node(data, nid):
    return next(n for n in data["nodes"] if n["id"] == nid)


def test_lanes_and_nodes(data):
    assert [ln["name"] for ln in data["lanes"]] == ["reviewer", "figures", "runs", "data",
                                                    "checkpoints"]
    assert data["errors"] == []
    folded = node(data, "runs/~cover-sweep")
    assert (folded["count"], folded["address"]) == (3, "runs")
    assert folded["title"] == "cover-sweep: 3 runs (1 scratch, 1 failed, 1 superseded)"
    assert node(data, "runs/2026-01-14-a")["stale"] is True
    assert node(data, "figures/onset-map")["stale"] is True
    assert node(data, "project:data/stations.csv")["lane"] == "data"


def test_edges(data):
    edges = {(e["from"], e["to"], e["kind"]) for e in data["edges"]}
    assert {("reviewer/01", "reviewer/03", "cites"),
            ("reviewer/03", "figures/onset-map", "shows"),
            ("figures/onset-map", "runs/2026-01-14-a", "made-by"),
            ("runs/2026-01-14-a", "project:data/stations.csv", "reads"),
            ("runs/2026-01-12-b", "runs/~cover-sweep", "supersedes"),
            ("checkpoints/2026-01-12-a", "reviewer/03", "touched")} <= edges


def test_measures(data):
    results = node(data, "reviewer/03")
    # onset-map (final, 1) -> its key run (2); cover-sweep's kept run (1)
    assert results["measures"]["evidence"] == 4
    assert results["measures"]["connections"] == 5
    assert results["waiting"] == 3
    assert node(data, "figures/onset-map")["measures"]["evidence"] == 3
    assert node(data, "project:data/stations.csv")["measures"]["evidence"] == 3
    assert node(data, "reviewer/05")["measures"] == {"connections": 0, "attention": 0,
                                                     "evidence": 0}


def test_a_failing_module_is_reported_not_fatal(example_project, monkeypatch):
    ctx = load_context(example_project)

    def boom():
        raise RuntimeError("no")
    monkeypatch.setattr(ctx.modules["figures"], "links", boom)
    out = graph(ctx)
    assert out["errors"] == [{"module": "figures", "error": "RuntimeError('no')"}]
    assert any(n["lane"] == "reviewer" for n in out["nodes"])


def test_dot(data):
    text = dot(data)
    assert text.startswith("digraph project {")
    assert '"figures/onset-map" -> "runs/2026-01-14-a" [label="made-by"];' in text
    assert 'subgraph "cluster_checkpoints"' in text


def test_weights_and_the_route(example_project):
    config = example_project / "lectern.toml"
    config.write_text(config.read_text(encoding="utf-8") +
                      "\n[modules.map.weights]\nconnections = 0.5\nevidence = 2\n",
                      encoding="utf-8")
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        status, body = get_json(port, "/api/map/graph")
    assert status == 200
    assert body["weights"] == {"connections": 0.5, "attention": 1.0, "evidence": 2.0}
    assert ctx.module("map").items() == []


@pytest.mark.parametrize("table, fragment", [
    ("weights = 3", "weights: must be a table"),
    ("weights = { connections = 4 }", "weights.connections"),
    ("weights = { churn = 1 }", "weights.churn"),
    ("size = 2", "map.size"),
])
def test_bad_map_options(example_project, table, fragment):
    config = example_project / "lectern.toml"
    text = config.read_text(encoding="utf-8").replace("[modules.map]\nenabled = true",
                                                      f"[modules.map]\nenabled = true\n{table}")
    config.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=fragment.replace(".", r"\.")):
        load_context(example_project)


def test_the_graph_command(example_project, capsys):
    assert main(["--root", str(example_project), "graph"]) == 0
    out = capsys.readouterr().out
    assert "reviewer/03  connections 5, attention" in out
    assert "figures/onset-map  connections 2" in out and "[stale]" in out
    assert main(["--root", str(example_project), "graph", "--dot"]) == 0
    assert capsys.readouterr().out.startswith("digraph project {")


MAP_DRIVER = """
import fs from "node:fs";
const view = await import("./modules/map/view.js");
const data = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const norm = view.normalized(data.nodes);
const lay = view.layout(data);
const out = {
  norm,
  sizeEven: view.size({ connections: 1, attention: 0, evidence: 0.5 },
                      { connections: 1, attention: 1, evidence: 1 }),
  sizeZero: view.size({ connections: 1, attention: 1, evidence: 1 },
                      { connections: 0, attention: 0, evidence: 0 }),
  sizeOnly: view.size({ connections: 0.2, attention: 1, evidence: 1 },
                      { connections: 3, attention: 0, evidence: 0 }),
  radius: [view.radius(0), view.radius(1), view.radius(2)],
  pos: lay.pos, width: lay.width, cpY: lay.cpY,
  again: view.layout(data).pos,
  noEvidence: [...view.filtered(data.nodes, norm, "no-evidence")].sort(),
  all: view.filtered(data.nodes, norm, "all"),
  toml: view.defaultsToml({ connections: 1, attention: 0.25, evidence: 2.5 }),
  across: view.edgePath({ x: 0, y: 0 }, { x: 100, y: 50 }, null),
};
console.log(JSON.stringify(out));
"""


def test_the_maps_layout_and_weighting(tmp_path):
    nodes = [
        {"id": "reviewer/a", "lane": "reviewer", "measures": {"connections": 4, "attention": 2,
                                                              "evidence": 0}},
        {"id": "reviewer/b", "lane": "reviewer", "measures": {"connections": 2, "attention": 0,
                                                              "evidence": 1}},
        {"id": "figures/x", "lane": "figures", "measures": {"connections": 1, "attention": 0,
                                                            "evidence": 0}},
        {"id": "figures/y", "lane": "figures", "measures": {"connections": 1, "attention": 0,
                                                            "evidence": 2}},
        {"id": "checkpoints/c", "lane": "checkpoints", "date": "2026-01-01",
         "measures": {"connections": 1, "attention": 0, "evidence": 0}},
    ]
    data = {"nodes": nodes, "lanes": [{"name": "reviewer"}, {"name": "figures"},
                                      {"name": "checkpoints"}],
            "edges": [{"from": "reviewer/a", "to": "figures/y", "kind": "shows"},
                      {"from": "reviewer/b", "to": "figures/x", "kind": "shows"},
                      {"from": "checkpoints/c", "to": "reviewer/a", "kind": "touched"}]}
    out = run_node(tmp_path, MAP_DRIVER, data)
    assert out["norm"]["reviewer/b"] == {"connections": 0.5, "attention": 0, "evidence": 1}
    assert out["norm"]["figures/y"]["evidence"] == 1
    assert out["sizeEven"] == pytest.approx(0.5)
    assert out["sizeZero"] == 0
    assert out["sizeOnly"] == pytest.approx(0.2)
    assert out["radius"] == [5, 22, 22]
    pos = out["pos"]
    # Lanes are columns; the figures follow their documents (y next to a, x next to b).
    assert pos["reviewer/a"]["x"] < pos["figures/x"]["x"]
    assert pos["figures/y"]["y"] < pos["figures/x"]["y"]
    assert pos["checkpoints/c"]["y"] == out["cpY"] > pos["figures/x"]["y"]
    assert out["again"] == pos                      # the same every time
    assert out["noEvidence"] == ["figures/x", "reviewer/a"]
    assert out["all"] is None
    assert out["toml"] == ("[modules.map.weights]\nconnections = 1.0\nattention = 0.25\n"
                           "evidence = 2.5\n")
    assert out["across"] == "M0 0 C50 0 50 50 100 50"
