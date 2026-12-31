/* The runs views: the list (#/runs), grouped by series, and one run (#/runs/<id>).

   The list shows each series as a table: one row per run, with the series' parameters and
   metrics as columns, so a sweep reads as one result. Kept and key runs show; scratch, failed
   and superseded runs wait behind a "Show N more" toggle.

   A run's page draws its record: every paragraph and bullet is a block carrying its pid, so
   anchored comments work as in the reviewer (../../web/text.js). A bullet's references sit
   outside its block, so a comment anchors to the text alone; an output image shows below its
   list and opens in the figure viewer. Above the record, its freshness: whether what the run
   rests on (code, inputs, config files, probes) moved since, and a proposed check with Approve
   and Reject. The status menu marks a run kept, key or superseded.

   oweActions gives a proposed check the same Approve and Reject on the home page. */
import { NO_POSITION, pidOrdinal, threadSortKey } from "../../web/anchors.js";
import { anchorAt, anchorFromSelection, locateAnchor, sectionBlocks } from "../../web/text.js";

const CSS_HREF = "/modules/runs/view.css";
const SECTIONS = ["Purpose", "Command", "Code", "Inputs", "Config", "Environment", "Outputs",
  "Metrics", "Assumptions", "Conclusions", "Checks", "Notes"];
const TEXT = new Set(["Purpose", "Command", "Notes"]);
const SHOWN = new Set(["kept", "key"]);
const MAX_COLUMNS = 3;   // parameter columns, and metric columns, per series table
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                "Dec"];

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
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

/* "2026-01-12T14:03" -> "12 Jan 2026 14:03"; a bare date without the time. */
export function when(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}))?/.exec(iso || "");
  if (!m || +m[2] < 1 || +m[2] > 12) return iso || "";
  return String(+m[3]) + " " + MONTHS[+m[2] - 1] + " " + m[1] + (m[4] ? " " + m[4] : "");
}

export const CONFLICT_TOAST = "This run's record changed on disk \u2014 showing the current " +
  "version.";
const FRESH_WORDS = { current: "current", stale: "stale", missing: "input missing",
                      unknown: "partly checked", unchecked: "pins nothing down" };
const FRESH_TITLES = {
  current: "Nothing this run rests on has changed since it ran.",
  stale: "Something this run rests on changed since it ran: check whether the result stands.",
  missing: "An input this run read is gone.",
  unknown: "Some of what this run rests on could not be compared.",
  unchecked: "The record names no commit, fingerprinted input or probe, so it cannot go stale.",
};

function button(cls, label) {
  const b = h("button", cls, label);
  b.type = "button";
  return b;
}

/* The word for a summary's freshness: null when there is nothing to say. */
export function freshWord(fresh) {
  if (!fresh) return null;
  if (fresh.pending) return "check proposed";
  if (fresh.state === "current" || fresh.state === "unchecked") return null;
  return FRESH_WORDS[fresh.state] || fresh.state;
}

function freshChip(fresh) {
  const word = freshWord(fresh);
  if (!word) return null;
  const c = h("span", "run-fresh", word);
  c.dataset.state = fresh.pending ? "pending" : fresh.state;
  c.title = fresh.pending ? "A check waits for the reviewer." : FRESH_TITLES[fresh.state] || "";
  return c;
}

/* Approves or rejects check n of a run. The run is read again first: unless check n is still
   undecided with the text that was shown, nothing is written and the page is redrawn. */
async function decideCheck(ctx, id, n, text, body, buttons) {
  if (buttons.some((b) => b.disabled)) return;
  buttons.forEach((b) => { b.disabled = true; });
  try {
    const item = await ctx.api.get("/api/runs/items/" + encodeURIComponent(id));
    const c = (item.checks || []).find((x) => x.n === n);
    if (!c || c.verdict || c.text !== text) {
      ctx.toast(CONFLICT_TOAST);
      await ctx.refresh();
      return;
    }
    await ctx.api.post("/api/runs/" + encodeURIComponent(id) + "/checks/" + n,
                       Object.assign({ sha: item.sha }, body));
  } catch (e) {
    buttons.forEach((b) => { b.disabled = false; });
    ctx.toast(e.status === 409 ? CONFLICT_TOAST : e.message);
    if (e.status === 409) await ctx.refresh();
    return;
  }
  await ctx.refresh();
}

/* Approve and Reject for check n, appended to `host` (Reject asks for an optional reason). */
function verdictButtons(ctx, host, id, n, text) {
  const box = h("span", "run-verdict");
  const approve = button("run-approve", "Approve");
  const reject = button("run-reject", "Reject");
  approve.addEventListener("click", () => decideCheck(ctx, id, n, text,
                                                      { verdict: "approved" }, [approve, reject]));
  reject.addEventListener("click", () => {
    if (host.querySelector(".run-reason-box")) return;
    const row = h("div", "run-reason-box");
    const input = h("input", "run-reason");
    input.type = "text";
    input.placeholder = "reason (optional)";
    const confirm = button("run-reject-confirm", "Reject");
    const cancel = button("run-cancel", "Cancel");
    confirm.addEventListener("click", () => decideCheck(
      ctx, id, n, text, { verdict: "rejected", reason: input.value.trim() || null },
      [approve, reject, confirm]));
    cancel.addEventListener("click", () => row.remove());
    input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") confirm.click(); });
    row.append(input, confirm, cancel);
    host.appendChild(row);
    input.focus({ preventScroll: true });
  });
  box.append(approve, reject);
  host.appendChild(box);
}

/* The home page's hook: a proposed check on a run gets Approve and Reject. */
export async function oweActions(li, owe, ctx) {
  if (owe.kind !== "approve-check") return;
  await ensureStylesheet(CSS_HREF);
  const id = owe.address.slice(owe.address.indexOf("/") + 1);
  const item = await ctx.api.get("/api/runs/items/" + encodeURIComponent(id));
  const c = (item.checks || []).find((x) => x.n === owe.n && !x.verdict);
  if (c) verdictButtons(ctx, li, id, c.n, c.text);
}

function chip(status) {
  const c = h("span", "run-chip", status);
  c.dataset.status = status;
  return c;
}

/* The runs grouped by series, each group in the order of its newest run (the items come
   newest first); runs without a series last. */
export function groupBySeries(items) {
  const groups = new Map();
  for (const item of items) {
    if (!groups.has(item.series)) groups.set(item.series, []);
    groups.get(item.series).push(item);
  }
  const out = [...groups].map(([series, runs]) => ({ series, runs }));
  return out.filter((g) => g.series).concat(out.filter((g) => !g.series));
}

/* The first MAX_COLUMNS names a group's runs use for a pair list ("params" or "metrics"),
   in the order they first appear. */
export function columns(runs, key) {
  const names = [];
  for (const run of runs) {
    for (const [name] of run[key] || []) {
      if (!names.includes(name) && names.length < MAX_COLUMNS) names.push(name);
    }
  }
  return names;
}

function seriesTable(group, ctx) {
  const params = columns(group.runs, "params");
  const metrics = columns(group.runs, "metrics");
  const table = h("table", "run-table");
  const head = h("tr");
  head.append(h("th", null, "Run"), h("th", null, "Status"));
  params.forEach((name) => head.appendChild(h("th", "run-param", name)));
  metrics.forEach((name) => head.appendChild(h("th", "run-metric", name)));
  table.appendChild(h("thead")).appendChild(head);
  const body = h("tbody");
  for (const run of group.runs) {
    const tr = h("tr", SHOWN.has(run.status) ? "run-row" : "run-row run-folded");
    tr.dataset.id = run.id;
    tr.dataset.status = run.status;
    const cell = h("td", "run-name");
    const a = h("a", null, run.title);
    a.href = ctx.link(run.address);
    cell.append(h("span", "run-date", when(run.started)), a);
    for (const b of run.badges || []) {
      if (!b.count) continue;
      const c = h("span", "count", String(b.count));
      c.dataset.kind = b.kind;
      c.title = b.kind === "open-threads" ? "open threads" : b.kind;
      cell.appendChild(c);
    }
    tr.appendChild(cell);
    const statusCell = h("td");
    statusCell.appendChild(chip(run.status));
    const fresh = freshChip(run.fresh);
    if (fresh) statusCell.append(" ", fresh);
    tr.appendChild(statusCell);
    const pick = (pairs, name) => {
      const found = (pairs || []).find((p) => p[0] === name);
      return found ? found[1] : "";
    };
    params.forEach((name) => tr.appendChild(h("td", "run-param", pick(run.params, name))));
    metrics.forEach((name) => tr.appendChild(h("td", "run-metric", pick(run.metrics, name))));
    body.appendChild(tr);
  }
  table.appendChild(body);
  return table;
}

function seriesSection(group, ctx) {
  const sec = h("section", "run-series");
  sec.dataset.series = group.series;
  const kept = group.runs.filter((r) => SHOWN.has(r.status)).length;
  const head = h("header", "run-series-head");
  head.append(h("h2", null, group.series || "Other runs"),
              h("span", "run-series-count", group.runs.length + " " +
                (group.runs.length === 1 ? "run" : "runs") + (kept ? ", " + kept + " kept" : "")));
  sec.appendChild(head);
  sec.appendChild(seriesTable(group, ctx));
  const folded = group.runs.length - kept;
  if (folded) {
    const more = h("button", "run-more");
    more.type = "button";
    const label = (open) => (open ? "Hide" : "Show") + " " + folded + " more " +
      "(scratch, failed, superseded)";
    more.textContent = label(false);
    more.addEventListener("click", () => {
      const open = sec.classList.toggle("open");
      more.textContent = label(open);
    });
    sec.appendChild(more);
  }
  return sec;
}

/* ------------------------------------------------------------------ one run's record */

class RunView {
  constructor(ctx, item) {
    this.ctx = ctx;
    this.item = item;
    this.el = null;
    this.blockCache = null;
  }

  render() {
    const item = this.item;
    const art = h("article", "run-record");
    art.dataset.address = item.address;
    art.dataset.id = item.id;
    this.el = art;
    art.appendChild(this.header());
    const links = this.links();
    if (links) art.appendChild(links);
    const fresh = this.freshness();
    if (fresh) art.appendChild(fresh);
    const blocks = new Map(item.blocks.map((b) => [b.section + ":" + b.index, b]));
    for (const name of SECTIONS) {
      const sec = this.section(name, blocks);
      if (sec) art.appendChild(sec);
    }
    this.wireDblclick();
    return art;
  }

  header() {
    const item = this.item;
    const head = h("header", "run-head");
    head.appendChild(h("h2", "run-title", item.title));
    head.appendChild(chip(item.status));
    if (item.series) head.appendChild(h("span", "run-series-name", item.series));
    let span = when(item.started);
    if (item.finished) {
      const sameDay = item.finished.slice(0, 10) === item.started.slice(0, 10);
      span += " \u2013 " + (sameDay && item.finished.length > 10 ? item.finished.slice(11, 16)
                                                                   : when(item.finished));
    }
    head.appendChild(h("span", "run-when", span));
    if (item.exit !== null && item.exit !== undefined) {
      const exit = h("span", "run-exit", "exit " + item.exit);
      exit.dataset.ok = String(item.exit === 0);
      head.appendChild(exit);
    }
    if (item.author) head.appendChild(h("span", "run-author", "by " + item.author));
    if (item.log) {
      const log = h("a", "run-log", "log");
      log.href = "/api/runs/" + encodeURIComponent(item.id) + "/log";
      log.target = "_blank";
      log.rel = "noopener";
      log.title = "the program's console output";
      head.appendChild(log);
    }
    if (item.source) head.appendChild(this.statusMenu());
    const comment = h("button", "run-comment", "Comment on this run");
    comment.type = "button";
    comment.addEventListener("click", () => this.ctx.panel.openDraft(
      { address: item.address, anchor: null, key: NO_POSITION.slice() }));
    head.appendChild(comment);
    return head;
  }

  /* The status menu: choosing "superseded" asks which run replaced this one. */
  statusMenu() {
    const item = this.item;
    const box = h("span", "run-status-box");
    const select = h("select", "run-status-select");
    select.title = "mark this run";
    for (const s of ["scratch", "kept", "key", "failed", "superseded"]) {
      const o = h("option", null, s);
      o.value = s;
      if (s === item.status) o.selected = true;
      select.appendChild(o);
    }
    const save = async (body) => {
      select.disabled = true;
      try {
        await this.ctx.api.post("/api/runs/" + encodeURIComponent(item.id) + "/status",
                                Object.assign({ sha: item.sha }, body));
      } catch (e) {
        select.disabled = false;
        this.ctx.toast(e.status === 409 ? CONFLICT_TOAST : e.message);
        if (e.status !== 409) return;
      }
      await this.ctx.refresh();
    };
    select.addEventListener("change", async () => {
      const old = box.querySelector(".run-replaced-by");
      if (old) old.remove();
      if (select.value !== "superseded") {
        save({ status: select.value });
        return;
      }
      const runs = (await this.ctx.api.get("/api/runs/items")).filter((r) => r.id !== item.id);
      const pick = h("select", "run-replaced-by");
      pick.appendChild(h("option", null, "replaced by\u2026")).value = "";
      for (const r of runs) {
        const o = h("option", null, r.id + " \u00b7 " + r.title);
        o.value = r.id;
        pick.appendChild(o);
      }
      pick.addEventListener("change", () => {
        if (pick.value) save({ status: "superseded", superseded_by: pick.value });
      });
      box.appendChild(pick);
    });
    box.appendChild(select);
    return box;
  }

  /* Whether the run still stands, and why not: what moved, outputs that are no longer the
     run's, and a check waiting for the reviewer. */
  freshness() {
    const fresh = this.item.freshness;
    if (!fresh || (fresh.state === "unchecked" && !fresh.pending)) return null;
    const box = h("section", "run-freshness");
    box.dataset.state = fresh.pending ? "pending" : fresh.state;
    const head = h("p", "run-fresh-head");
    const word = h("strong", null, fresh.state === "current" ? "Current"
      : (FRESH_WORDS[fresh.state] || fresh.state).replace(/^./, (c) => c.toUpperCase()));
    head.append(word, " \u2014 " + (FRESH_TITLES[fresh.state] || ""));
    box.appendChild(head);
    if (fresh.reasons.length) {
      const ul = h("ul", "run-reasons");
      for (const r of fresh.reasons) {
        const li = h("li", "run-reason-row");
        li.dataset.state = r.state;
        li.dataset.kind = r.kind;
        li.append(h("code", null, r.ref), " " + r.detail);
        ul.appendChild(li);
      }
      box.appendChild(ul);
    }
    const moved = fresh.outputs.filter((o) => o.state === "changed" || o.state === "missing");
    if (moved.length) {
      const p = h("p", "run-outputs-moved");
      p.append("Outputs no longer this run's: ");
      moved.forEach((o, i) => {
        if (i) p.append(", ");
        p.append(h("code", null, o.ref), " (" + o.state + ")");
      });
      box.appendChild(p);
    }
    if (fresh.pending) {
      const p = fresh.pending;
      const row = h("div", "run-pending");
      row.append(h("span", "run-pending-label", "Check " + p.n + " by " + p.by + ": "),
                 h("span", "run-pending-text", p.text));
      verdictButtons(this.ctx, row, this.item.id, p.n, p.text);
      box.appendChild(row);
    } else if (fresh.state === "stale" || fresh.state === "missing") {
      box.appendChild(h("p", "run-fresh-hint", "Waiting for a rerun, or for a check from " +
                        "the agent saying why the result still stands."));
    }
    return box;
  }

  /* "Superseded by" and "Replaces": the runs this one is chained to. */
  links() {
    const item = this.item;
    const rows = [];
    const link = (run) => {
      const a = h("a", null, run.title || run.id);
      a.href = this.ctx.link("runs/" + run.id);
      return a;
    };
    if (item.superseded_by) {
      const p = h("p", "run-chain", "Superseded by ");
      p.dataset.kind = "superseded-by";
      p.appendChild(link(item.superseded_by));
      rows.push(p);
    }
    if (item.replaces && item.replaces.length) {
      const p = h("p", "run-chain", "Replaces ");
      p.dataset.kind = "replaces";
      item.replaces.forEach((run, i) => { if (i) p.append(", "); p.appendChild(link(run)); });
      rows.push(p);
    }
    if (!rows.length) return null;
    const box = h("div", "run-chains");
    box.append(...rows);
    return box;
  }

  block(b, tag) {
    const el = document.createElement(tag);
    el.className = "run-block";
    el.dataset.pid = b.pid;
    el.innerHTML = b.html;   // server-rendered: escaped text, code, math and cite spans only
    return el;
  }

  section(name, blocks) {
    // A text section shows when it has paragraphs; a list section whenever the record has it
    // (an empty one reads "none").
    const entries = TEXT.has(name) ? null : (this.item.lists || {})[name];
    if (!TEXT.has(name) && !entries) return null;
    const count = entries ? entries.length
                          : this.item.blocks.filter((b) => b.section === name).length;
    if (!count && !entries) return null;
    const sec = h("section", "run-section");
    sec.dataset.section = name;
    sec.appendChild(h("h3", "run-section-title", name));
    if (!count) {
      sec.appendChild(h("p", "run-none", "none"));
      return sec;
    }
    if (TEXT.has(name)) {
      for (let i = 0; i < count; i++) {
        const el = this.block(blocks.get(name + ":" + i), "p");
        if (name === "Command") el.classList.add("run-command");
        sec.appendChild(el);
      }
      return sec;
    }
    const list = h("ul", "run-items");
    const images = [];
    entries.forEach((entry, i) => {
      const li = h("li", "run-item");
      li.appendChild(this.block(blocks.get(name + ":" + i), "span"));
      for (const ref of entry.refs) {
        if (ref.image) images.push(ref);
        else if (ref.href) li.append(" ", this.refLink(ref));
        if (ref.root && !ref.exists) {
          const missing = h("span", "run-missing", "missing");
          missing.title = ref.ref + " is not there";
          li.append(" ", missing);
        }
      }
      list.appendChild(li);
    });
    sec.appendChild(list);
    if (images.length) {
      const fig = h("figure", "fig-item run-images");
      for (const ref of images) {
        const tile = h("div", "fig-tile run-image");
        const img = h("img");
        img.src = ref.href;
        img.alt = ref.ref;
        img.loading = "lazy";
        tile.append(img, h("figcaption", null, ref.ref));
        fig.appendChild(tile);
      }
      sec.appendChild(fig);
    }
    return sec;
  }

  refLink(ref) {
    const a = h("a", "run-ref", "open");
    a.href = ref.href;
    a.title = ref.ref;
    if (ref.kind === "address") {
      a.href = this.ctx.link(ref.ref);
    } else {
      a.target = "_blank";
      a.rel = "noopener";
    }
    a.dataset.kind = ref.kind;
    return a;
  }

  finish() {
    this.ctx.renderMath(this.el);
    this.blockCache = null;
  }

  /* A double-click on a block (nothing else) comments on the whole block, as in the reviewer.
     An open draft with typed text wins: touch nothing. */
  wireDblclick() {
    this.el.addEventListener("dblclick", (ev) => {
      if (ev.target.closest("button, a, input, textarea, img")) return;
      const panel = this.ctx.panel;
      if (panel.hasTypedDraft()) return;
      const sel = window.getSelection();
      if (sel && sel.removeAllRanges) sel.removeAllRanges();
      panel.hideButton();
      if (ev.target.closest(".hl")) return;
      const block = ev.target.closest("[data-pid]");
      if (!block || !this.el.contains(block)) return;
      const at = anchorAt(block, ev.target);
      panel.openDraft({ address: this.item.address, anchor: at.anchor,
                        key: [pidOrdinal(block.dataset.pid), at.start] });
    });
  }

  threadTargets() {
    return [{ address: this.item.address, title: this.item.title }];
  }

  blocks() {
    if (!this.blockCache) this.blockCache = this.el ? sectionBlocks(this.el) : [];
    return this.blockCache;
  }

  locate(anchor, address) {
    if (!this.el || address !== this.item.address) return null;
    return locateAnchor(anchor, this.blocks(), this.el.querySelector(".run-head"));
  }

  orderKey(thread, loc) {
    return threadSortKey(loc ? loc.res : null, thread.anchor || {});
  }

  selectionAnchor() {
    const s = anchorFromSelection(window.getSelection());
    if (!s || !this.el || !this.el.contains(s.block)) return null;
    // Clone: the selection's range is live and the next click can change it.
    return { target: { address: this.item.address, anchor: s.anchor, key: s.key },
             range: s.range.cloneRange ? s.range.cloneRange() : s.range };
  }
}

const view = {
  record: null,

  async render(el, route, ctx) {
    this.record = null;
    await ensureStylesheet(CSS_HREF);
    const page = h("div", "run-page");
    page.dataset.scrollKey = "runs";
    page.dataset.primaryPane = "";
    page.tabIndex = -1;
    el.appendChild(page);
    if (!route.item) {
      const items = await ctx.api.get("/api/runs/items");
      page.appendChild(h("h1", "run-page-title", "Runs"));
      if (!items.length) {
        page.appendChild(h("p", "run-none", "No runs recorded yet."));
        return;
      }
      groupBySeries(items).forEach((g) => page.appendChild(seriesSection(g, ctx)));
      return;
    }
    const item = await ctx.api.get("/api/runs/items/" + encodeURIComponent(route.item));
    const back = h("p", "run-back");
    const all = h("a", null, "All runs");
    all.href = "#/runs";
    back.appendChild(all);
    page.appendChild(back);
    this.record = new RunView(ctx, item);
    page.appendChild(this.record.render());
    this.record.finish();
  },

  threadTargets() {
    return this.record ? this.record.threadTargets() : [];
  },

  locate(anchor, address) {
    return this.record ? this.record.locate(anchor, address) : null;
  },

  orderKey(thread, loc) {
    return this.record ? this.record.orderKey(thread, loc) : NO_POSITION.slice();
  },

  selectionAnchor() {
    return this.record ? this.record.selectionAnchor() : null;
  },

  reveal() {},   // every section is open: nothing to unfold
};

export default view;
