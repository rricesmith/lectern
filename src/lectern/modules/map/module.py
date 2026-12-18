"""The map: every module's items as nodes in lanes (documents, figures, runs, data, then the
checkpoints along the bottom), the links between them, and node sizes weighed from three
measures. The weights' defaults come from `[modules.map.weights]`; the page's sliders change
them for this browser only, and its "Copy as defaults" button gives the table to paste here.
The map has no items of its own and no threads: comments go on the items it shows."""
from __future__ import annotations

from pathlib import Path

from ...errors import ConfigError, NotFound
from ...graph import MEASURES, graph
from ...http.server import json_response
from ...plugins import module
from ..base import Module, Route

MAX_WEIGHT = 3.0


@module
class MapModule(Module):
    name = "map"
    title = "Map"
    default_enabled = True
    static_dir = Path(__file__).resolve().parent / "static"

    def __init__(self, ctx, options: dict):
        super().__init__(ctx, options)
        where = "modules.map"
        unknown = [k for k in options if k != "weights"]
        if unknown:
            raise ConfigError(f"{where}.{unknown[0]}: unknown option; allowed: weights")
        weights = options.get("weights", {})
        if not isinstance(weights, dict):
            raise ConfigError(f"{where}.weights: must be a table")
        self.weights = {}
        for key in MEASURES:
            value = weights.get(key, 1.0)
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not 0 <= value <= MAX_WEIGHT:
                raise ConfigError(f"{where}.weights.{key}: must be a number from 0 to "
                                  f"{MAX_WEIGHT:g}")
            self.weights[key] = float(value)
        extra = [k for k in weights if k not in MEASURES]
        if extra:
            raise ConfigError(f"{where}.weights.{extra[0]}: unknown weight; allowed: "
                              f"{', '.join(MEASURES)}")

    def items(self) -> list:
        return []

    def item(self, item_id: str) -> dict:
        raise NotFound(f"no item map/{item_id}")

    def graph(self) -> dict:
        return dict(graph(self.ctx), weights=dict(self.weights))

    def routes(self) -> list:
        return [Route("GET", r"/api/map/graph", lambda _req, _m: json_response(self.graph()))]
