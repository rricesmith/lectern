/* The map (#/map): the project's items as nodes in lanes, left to right (documents, figures,
   runs, data, then any other module), with the checkpoints along the bottom in date order, and
   the links between them.

   A node's size weighs three measures (graph.py): connections, attention and evidence. Each is
   first scaled to 0-1 within its lane, so a busy lane does not dwarf the others; the three
   sliders set the weights (0-3). Their positions are kept in this browser; "Reset" goes back to
   the project's defaults ([modules.map.weights]), and "Copy as defaults" copies the current
   weights as that table, to paste into the project's config.

   The layout is deterministic: each lane in id order, then a few passes that move each node
   towards the mean row of its neighbours, so the map looks the same on every visit. A stale
   node is drawn in the warning colour, a node with threads waiting on the reviewer carries an
   accent ring, a key one a heavy outline. Hovering a node lights up its links and shows its
   three measures; clicking it opens the item. */

const CSS_HREF = "/modules/map/view.css";
const MEASURES = ["connections", "attention", "evidence"];
const LABELS = { connections: "Connections", attention: "Attention", evidence: "Evidence" };
const HINTS = {
  connections: "distinct items linked to or from it",
  attention: "thread comments, edits, and the checkpoints that touched it",
  evidence: "final figures and kept runs that support it",
};
const STORE_KEY = "map-weights";
const LANE_W = 250;
const ROW = 46;
const TOP = 56;
const LEFT = 28;
const R_MIN = 5;
const R_SPAN = 17;
const CP_GAP = 120;
const PASSES = 4;
const LABEL_CHARS = 30;
const SVG_NS = "http://www.w3.org/2000/svg";
const FILTERS = [
  ["all", "Show everything"],
  ["no-evidence", "No evidence (documents and figures)"],
  ["neglected", "Well connected, little attention"],
];

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

function s(tag, attrs) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, String(v));
  return el;
}

function ensureStylesheet(href) {
  if (document.querySelector('link[href="' + href + '"]')) return Promise.resolve();
  return new Promise((resolve) => {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = href;
    link.addEventListener("load", resolve, { once: true });
    link.addEventListener("error", resolve, { once: true });
    document.head.appendChild(link);
  });
}

/* {id: {connections, attention, evidence}}, each scaled to 0-1 by its lane's largest value. */
export function normalized(nodes) {
  const max = {};
  for (const n of nodes) {
    const m = (max[n.lane] = max[n.lane] || { connections: 0, attention: 0, evidence: 0 });
    for (const k of MEASURES) m[k] = Math.max(m[k], n.measures[k]);
  }
  const out = {};
  for (const n of nodes) {
    out[n.id] = {};
    for (const k of MEASURES) {
      const top = max[n.lane][k];
      out[n.id][k] = top > 0 ? n.measures[k] / top : 0;
    }
  }
  return out;
}

/* A node's size, 0-1: the weighted mean of its scaled measures (0 when every weight is 0). */
export function size(norm, weights) {
  const total = MEASURES.reduce((a, k) => a + (weights[k] || 0), 0);
  if (total <= 0) return 0;
  return MEASURES.reduce((a, k) => a + (weights[k] || 0) * norm[k], 0) / total;
}

export function radius(sz) {
  return R_MIN + R_SPAN * Math.max(0, Math.min(1, sz));
}

/* Positions: {id: {x, y}}, plus the drawing's width and height. Lanes are columns, the
   checkpoints lane a row along the bottom. */
export function layout(data) {
  const columns = data.lanes.filter((l) => l.name !== "checkpoints").map((l) => l.name);
  const byLane = {};
  for (const n of data.nodes) (byLane[n.lane] = byLane[n.lane] || []).push(n);
  for (const lane of Object.keys(byLane)) {
    byLane[lane].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  }
  const neighbours = {};
  for (const e of data.edges) {
    (neighbours[e.from] = neighbours[e.from] || []).push(e.to);
    (neighbours[e.to] = neighbours[e.to] || []).push(e.from);
  }
  const laneOf = Object.fromEntries(data.nodes.map((n) => [n.id, n.lane]));
  const row = {};
  const index = () => {
    for (const lane of columns) (byLane[lane] || []).forEach((n, i) => { row[n.id] = i; });
  };
  index();
  const sweep = (order) => {
    for (const lane of order) {
      const nodes = byLane[lane] || [];
      const key = new Map(nodes.map((n, i) => {
        const rows = (neighbours[n.id] || []).filter((m) => laneOf[m] !== lane &&
          laneOf[m] !== "checkpoints" && row[m] !== undefined).map((m) => row[m]);
        return [n.id, rows.length ? rows.reduce((a, b) => a + b, 0) / rows.length : i];
      }));
      nodes.sort((a, b) => key.get(a.id) - key.get(b.id) ||
        (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
      index();
    }
  };
  for (let p = 0; p < PASSES; p++) {
    sweep(columns.slice(1));
    sweep(columns.slice(0, -1).reverse());
  }
  const pos = {};
  let rows = 0;
  columns.forEach((lane, c) => {
    (byLane[lane] || []).forEach((n, i) => {
      pos[n.id] = { x: LEFT + c * LANE_W + 24, y: TOP + i * ROW };
    });
    rows = Math.max(rows, (byLane[lane] || []).length);
  });
  const cps = (byLane.checkpoints || []).slice().sort((a, b) =>
    String(a.date || a.id) < String(b.date || b.id) ? -1 : 1);
  const cpY = TOP + Math.max(rows, 1) * ROW + 50;
  cps.forEach((n, i) => { pos[n.id] = { x: LEFT + 24 + i * CP_GAP, y: cpY }; });
  const width = Math.max(LEFT + columns.length * LANE_W, LEFT + 48 + cps.length * CP_GAP);
  const height = cps.length ? cpY + 60 : TOP + Math.max(rows, 1) * ROW + 10;
  return { pos, width, height, columns, cpY: cps.length ? cpY : null };
}

/* The nodes a filter picks out; null for "all". */
export function filtered(nodes, norm, filter) {
  if (filter === "no-evidence") {
    return new Set(nodes.filter((n) => (n.lane === "reviewer" || n.lane === "figures") &&
      n.measures.evidence === 0).map((n) => n.id));
  }
  if (filter === "neglected") {
    return new Set(nodes.filter((n) => n.lane !== "checkpoints" &&
      norm[n.id].connections >= 0.5 && norm[n.id].attention <= 0.25).map((n) => n.id));
  }
  return null;
}

/* The [modules.map.weights] table for the current weights. */
export function defaultsToml(weights) {
  const num = (v) => (Number.isInteger(v) ? v.toFixed(1) : String(Math.round(v * 100) / 100));
  return "[modules.map.weights]\n" + MEASURES.map((k) => k + " = " + num(weights[k]))
    .join("\n") + "\n";
}

function loadWeights(defaults) {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
    if (saved && MEASURES.every((k) => typeof saved[k] === "number")) return saved;
  } catch (e) { /* storage unavailable or unreadable: the defaults */ }
  return Object.assign({}, defaults);
}

function saveWeights(weights) {
  try {
    if (weights === null) localStorage.removeItem(STORE_KEY);
    else localStorage.setItem(STORE_KEY, JSON.stringify(weights));
  } catch (e) { /* storage unavailable: the weights last until the next reload */ }
}

/* A link's curve: across lanes an S, within one lane a bow to the left, from or to the
   checkpoints' row a vertical S. */
export function edgePath(a, b, cpY) {
  const m = (x, y) => x + " " + y;
  if (cpY !== null && (a.y === cpY || b.y === cpY)) {
    const my = (a.y + b.y) / 2;
    return "M" + m(a.x, a.y) + " C" + m(a.x, my) + " " + m(b.x, my) + " " + m(b.x, b.y);
  }
  if (Math.abs(a.x - b.x) < 2) {
    const bend = Math.min(80, 20 + Math.abs(a.y - b.y) / 4);
    return "M" + m(a.x, a.y) + " C" + m(a.x - bend, a.y) + " " + m(b.x - bend, b.y) + " " +
      m(b.x, b.y);
  }
  const mx = (a.x + b.x) / 2;
  return "M" + m(a.x, a.y) + " C" + m(mx, a.y) + " " + m(mx, b.y) + " " + m(b.x, b.y);
}

function shorten(text) {
  text = String(text || "");
  return text.length > LABEL_CHARS ? text.slice(0, LABEL_CHARS - 1) + "\u2026" : text;
}

class MapView {
  constructor(ctx, data, page) {
    this.ctx = ctx;
    this.data = data;
    this.page = page;
    this.weights = loadWeights(data.weights);
    this.norm = normalized(data.nodes);
    this.filter = "all";
    this.nodeEls = new Map();
    this.edgeEls = [];
  }

  render() {
    const page = this.page;
    page.appendChild(h("h1", "map-title", "Map"));
    if (this.data.errors.length) {
      const err = h("p", "card-error", "Not shown: " + this.data.errors.map((e) =>
        e.module + " (" + e.error + ")").join(", "));
      page.appendChild(err);
    }
    page.appendChild(this.controls());
    if (!this.data.nodes.length) {
      page.appendChild(h("p", "map-none", "Nothing to show yet."));
      return;
    }
    const wrap = h("div", "map-wrap");
    wrap.appendChild(this.drawing());
    this.tip = h("div", "map-tip");
    this.tip.hidden = true;
    wrap.appendChild(this.tip);
    page.appendChild(wrap);
    page.appendChild(this.legend());
    this.resize();
  }

  controls() {
    const bar = h("div", "map-controls");
    for (const k of MEASURES) {
      const label = h("label", "map-weight");
      label.dataset.measure = k;
      label.title = HINTS[k];
      const input = h("input");
      input.type = "range";
      input.min = "0";
      input.max = "3";
      input.step = "0.1";
      input.value = String(this.weights[k]);
      const value = h("output", "map-weight-value", this.weights[k].toFixed(1));
      input.addEventListener("input", () => {
        this.weights[k] = parseFloat(input.value);
        value.textContent = this.weights[k].toFixed(1);
        saveWeights(this.weights);
        this.resize();
      });
      label.append(h("span", "map-weight-name", LABELS[k]), input, value);
      bar.appendChild(label);
    }
    const reset = h("button", "map-reset", "Reset");
    reset.type = "button";
    reset.title = "the project's defaults";
    reset.addEventListener("click", () => {
      saveWeights(null);
      this.weights = Object.assign({}, this.data.weights);
      bar.querySelectorAll(".map-weight").forEach((label) => {
        const k = label.dataset.measure;
        label.querySelector("input").value = String(this.weights[k]);
        label.querySelector("output").textContent = this.weights[k].toFixed(1);
      });
      this.resize();
    });
    const copy = h("button", "map-copy", "Copy as defaults");
    copy.type = "button";
    copy.title = "copy these weights as a table for the project's config";
    copy.addEventListener("click", () => this.copyDefaults(bar));
    const filter = h("select", "map-filter");
    for (const [value, text] of FILTERS) {
      const o = h("option", null, text);
      o.value = value;
      filter.appendChild(o);
    }
    filter.addEventListener("change", () => {
      this.filter = filter.value;
      this.applyFilter();
    });
    bar.append(reset, copy, filter);
    return bar;
  }

  copyDefaults(bar) {
    const text = defaultsToml(this.weights);
    let box = bar.parentNode.querySelector(".map-defaults");
    if (!box) {
      box = h("div", "map-defaults");
      box.appendChild(h("p", null, "Paste into the project's config (replacing any " +
                                   "[modules.map.weights] table there):"));
      box.appendChild(h("pre", "map-defaults-text"));
      bar.after(box);
    }
    box.querySelector("pre").textContent = text;
    const done = () => this.ctx.toast("Copied the weights as [modules.map.weights].");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, () => {});
    }
  }

  drawing() {
    const data = this.data;
    const lay = layout(data);
    this.lay = lay;
    const svg = s("svg", { class: "map-svg", width: lay.width, height: lay.height,
                           viewBox: "0 0 " + lay.width + " " + lay.height });
    this.svg = svg;
    const titles = Object.fromEntries(data.lanes.map((l) => [l.name, l.title]));
    lay.columns.forEach((lane, c) => {
      const t = s("text", { class: "map-lane", x: LEFT + c * LANE_W + 10, y: 24 });
      t.textContent = titles[lane] || lane;
      svg.appendChild(t);
    });
    if (lay.cpY !== null) {
      const t = s("text", { class: "map-lane", x: LEFT + 10, y: lay.cpY - 28 });
      t.textContent = titles.checkpoints || "Checkpoints";
      svg.appendChild(t);
      svg.appendChild(s("line", { class: "map-timeline", x1: LEFT, x2: lay.width - 10,
                                  y1: lay.cpY, y2: lay.cpY }));
    }
    const edges = s("g", { class: "map-edges" });
    for (const e of data.edges) {
      const a = lay.pos[e.from];
      const b = lay.pos[e.to];
      if (!a || !b) continue;
      const d = edgePath(a, b, lay.cpY);
      const path = s("path", { d, class: "map-edge" });
      path.dataset.kind = e.kind;
      path.dataset.from = e.from;
      path.dataset.to = e.to;
      edges.appendChild(path);
      this.edgeEls.push(path);
    }
    svg.appendChild(edges);
    const nodes = s("g", { class: "map-nodes" });
    for (const n of data.nodes) {
      const p = lay.pos[n.id];
      if (!p) continue;
      const g = s("g", { class: "map-node", transform: "translate(" + p.x + " " + p.y + ")" });
      g.dataset.id = n.id;
      g.dataset.lane = n.lane;
      if (n.stale) g.classList.add("stale");
      if (n.key) g.classList.add("key");
      if (n.waiting) g.classList.add("waiting");
      if (n.count) g.classList.add("folded");
      if (n.address) g.classList.add("link");
      const circle = s("circle", { r: R_MIN });
      g.appendChild(circle);
      const label = s("text", n.lane === "checkpoints"
        ? { class: "map-label", x: 0, y: 30, "text-anchor": "middle" }
        : { class: "map-label", x: R_MIN + R_SPAN + 10, y: 4 });
      label.textContent = n.lane === "checkpoints" ? shorten(n.date || n.title).slice(0, 14)
                                                   : shorten(n.title);
      g.appendChild(label);
      g.addEventListener("mouseenter", () => this.hover(n, true));
      g.addEventListener("mouseleave", () => this.hover(n, false));
      g.addEventListener("click", () => {
        if (n.address) location.hash = this.ctx.link(n.address);
      });
      nodes.appendChild(g);
      this.nodeEls.set(n.id, g);
    }
    svg.appendChild(nodes);
    return svg;
  }

  resize() {
    for (const n of this.data.nodes) {
      const g = this.nodeEls.get(n.id);
      if (!g) continue;
      const sz = size(this.norm[n.id], this.weights);
      g.dataset.size = sz.toFixed(3);
      g.querySelector("circle").setAttribute("r", radius(sz).toFixed(1));
    }
  }

  applyFilter() {
    const picked = filtered(this.data.nodes, this.norm, this.filter);
    this.svg.classList.toggle("filtering", picked !== null);
    for (const [id, g] of this.nodeEls) g.classList.toggle("match", !!picked && picked.has(id));
  }

  hover(n, on) {
    this.svg.classList.toggle("hovering", on);
    const near = new Set([n.id]);
    for (const path of this.edgeEls) {
      const lit = on && (path.dataset.from === n.id || path.dataset.to === n.id);
      path.classList.toggle("hot", lit);
      if (lit) near.add(path.dataset.from === n.id ? path.dataset.to : path.dataset.from);
    }
    for (const [id, g] of this.nodeEls) g.classList.toggle("hot", on && near.has(id));
    if (!on) {
      this.tip.hidden = true;
      return;
    }
    const p = this.lay.pos[n.id];
    this.tip.replaceChildren();
    this.tip.appendChild(h("div", "map-tip-title", n.title));
    if (n.status) this.tip.appendChild(h("div", "map-tip-status", n.status +
      (n.stale ? " \u00b7 stale" : "") + (n.waiting ? " \u00b7 " + n.waiting +
      " waiting on you" : "")));
    for (const k of MEASURES) {
      const row = h("div", "map-tip-row");
      const bar = h("span", "map-tip-bar");
      const fill = h("span", "map-tip-fill");
      fill.style.width = Math.round(this.norm[n.id][k] * 100) + "%";
      bar.appendChild(fill);
      row.append(h("span", "map-tip-name", LABELS[k]), bar,
                 h("span", "map-tip-value", String(n.measures[k])));
      row.dataset.measure = k;
      this.tip.appendChild(row);
    }
    this.tip.style.left = (p.x + 40) + "px";
    this.tip.style.top = (p.y + 26) + "px";
    this.tip.hidden = false;
  }

  legend() {
    const box = h("p", "map-legend");
    const item = (cls, text) => {
      const sw = h("span", "map-swatch " + cls);
      const span = h("span", "map-legend-item");
      span.append(sw, text);
      return span;
    };
    box.append(item("stale", "stale"), item("waiting", "threads waiting on you"),
               item("key", "key"), item("folded", "folded runs (scratch, failed, superseded)"));
    return box;
  }
}

const view = {
  wide: true,      // no thread panel: comments go on the items the map shows

  async render(el, route, ctx) {
    await ensureStylesheet(CSS_HREF);
    const page = h("div", "map-page");
    page.dataset.scrollKey = "map";
    page.dataset.primaryPane = "";
    page.tabIndex = -1;
    el.appendChild(page);
    const data = await ctx.api.get("/api/map/graph");
    this.map = new MapView(ctx, data, page);
    this.map.render();
  },

  threadTargets() {
    return [];
  },

  locate() {
    return null;
  },

  orderKey() {
    return [0];
  },

  selectionAnchor() {
    return null;
  },

  reveal() {},
};

export default view;
