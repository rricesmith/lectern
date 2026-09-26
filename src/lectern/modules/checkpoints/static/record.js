/* One checkpoint record, drawn for the record page and, compact, for the home card.

   The text layer is the item's `blocks`: each block's html goes into an element carrying its
   pid, so anchored comments work exactly as in the reviewer (../../web/text.js). A decision's
   chip and buttons, a done item's evidence links and a touched item's link sit outside the
   blocks, so a comment anchors to the text alone. Writes post to the checkpoint routes, then
   re-render through ctx.refresh(); a 409 shows CONFLICT_TOAST and refreshes. */
import { NO_POSITION, pidOrdinal, resolveAnchor, threadSortKey } from "../../web/anchors.js";
import { anchorFromSelection, rangeFor, sectionBlocks } from "../../web/text.js";

export const CONFLICT_TOAST = "This checkpoint changed on disk — showing the current version.";
export const CSS_HREF = "/modules/checkpoints/view.css";

const SECTIONS = [["summary", "Summary"], ["done", "Done"], ["decisions", "Decisions"],
  ["owes", "Owes"], ["touched", "Touched"], ["next", "Next"], ["commits", "Commits"]];
const COMPACT_FOLDED = new Set(["done", "next", "commits"]);
const BADGE_TITLES = { "open-threads": "open threads", "pending-decisions": "decisions to make" };

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

function chip(state, label) {
  const c = h("span", "cp-chip", label);
  c.dataset.state = state;
  return c;
}

function button(cls, label) {
  const b = h("button", cls, label);
  b.type = "button";
  return b;
}

export function ensureStylesheet(href) {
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

/* One row of a checkpoint list (the list page, the home card's "Earlier"). */
export function listRow(ctx, s) {
  const li = h("li", "cp-row");
  li.dataset.id = s.id;
  li.dataset.status = s.status;
  const a = h("a");
  a.href = ctx.link(s.address);
  a.append(h("span", "cp-date", s.date), h("span", "cp-row-title", s.title),
           chip(s.status, s.status));
  for (const b of s.badges || []) {
    if (!b.count) continue;
    const c = h("span", "count", String(b.count));
    c.dataset.kind = b.kind;
    c.title = BADGE_TITLES[b.kind] || b.kind;
    a.appendChild(c);
  }
  li.appendChild(a);
  return li;
}

export class RecordView {
  constructor(ctx, item, opts) {
    this.ctx = ctx;
    this.item = item;
    this.compact = !!(opts && opts.compact);
    this.el = null;
    this.blockCache = null;
  }

  render() {
    const item = this.item;
    const art = h("article", "cp-record" + (this.compact ? " compact" : "") +
                             (item.history ? " history" : ""));
    art.dataset.address = item.address;
    art.dataset.id = item.id;
    this.el = art;
    art.appendChild(this.header());
    const bySection = new Map();
    for (const b of item.blocks) {
      if (!bySection.has(b.section)) bySection.set(b.section, []);
      bySection.get(b.section)[b.index] = b;
    }
    for (const [name, label] of SECTIONS) {
      art.appendChild(this.section(name, label, bySection.get(name) || []));
    }
    this.wireDblclick();
    return art;
  }

  /* After the element is in the page: typeset math (block text excludes it either way). */
  finish() {
    this.ctx.renderMath(this.el);
    this.blockCache = null;
  }

  header() {
    const item = this.item;
    const head = h("header", "cp-head");
    const title = h("h2", "cp-title");
    title.append(h("span", "cp-date", item.date), " ");
    if (this.compact) {
      const a = h("a", "cp-title-text", item.title);
      a.href = this.ctx.link(item.address);
      title.appendChild(a);
    } else {
      title.appendChild(h("span", "cp-title-text", item.title));
    }
    head.appendChild(title);
    if (item.author) head.appendChild(h("span", "cp-author", "by " + item.author));
    if (item.history) {
      head.appendChild(chip("history", "history"));
      return head;   // history items are read-only: no buttons at all
    }
    if (item.acknowledged) {
      head.appendChild(chip("acknowledged", "acknowledged · " + item.acknowledged.by + " " +
                                            item.acknowledged.date));
    } else {
      head.appendChild(chip("new", "new"));
      if (item.writable) {
        const ack = button("cp-ack", "Acknowledge");
        ack.addEventListener("click", () => this.write("/ack", {}, [ack]));
        head.appendChild(ack);
      }
    }
    const comment = button("cp-comment", "Comment on this checkpoint");
    comment.addEventListener("click", () => this.ctx.panel.openDraft(
      { address: item.address, anchor: null, key: NO_POSITION.slice() }));
    head.appendChild(comment);
    return head;
  }

  section(name, label, blocks) {
    const entries = name === "summary" ? blocks : (this.item[name] || []);
    const folded = this.compact && COMPACT_FOLDED.has(name);
    const sec = h(folded ? "details" : "section", "cp-section");
    sec.dataset.section = name;
    sec.appendChild(h(folded ? "summary" : "h3", "cp-section-title",
                      folded ? label + " (" + entries.length + ")" : label));
    if (!entries.length) {
      sec.appendChild(h("p", "cp-none", "none"));
      return sec;
    }
    if (name === "summary") {
      const body = h("div", "cp-summary");
      blocks.forEach((b) => body.appendChild(this.block(b)));
      sec.appendChild(body);
      return sec;
    }
    const list = h(name === "decisions" ? "ol" : "ul", "cp-items");
    entries.forEach((entry, i) => list.appendChild(this.entry(name, entry, blocks[i])));
    sec.appendChild(list);
    return sec;
  }

  block(b) {
    const el = document.createElement(b && b.tag === "p" ? "p" : "span");
    el.className = "cp-block";
    if (b) {
      el.dataset.pid = b.pid;
      el.innerHTML = b.html;   // server-rendered: escaped text, math and cite spans only
    }
    return el;
  }

  entry(name, entry, b) {
    const li = h("li", "cp-item");
    const text = this.block(b);
    if (name === "done") {
      li.appendChild(text);
      if (entry.evidence.length) {
        const ev = h("span", "cp-evidence");
        entry.evidence.forEach((e) => ev.appendChild(this.evidence(e)));
        li.append(" ", ev);
      }
    } else if (name === "decisions") {
      li.classList.add("cp-decision");
      li.value = entry.n;
      li.dataset.n = String(entry.n);
      li.dataset.state = entry.state;
      li.append(text, " ", this.marker(entry, li));
    } else if (name === "owes") {
      li.append(h("span", "cp-who", entry.who), " ", text);
    } else if (name === "touched") {
      const a = h("a", "cp-link", entry.title || "open");
      a.href = this.ctx.link(entry.address);
      li.append(text, " ", a);
    } else if (name === "commits") {
      li.append(h("code", "cp-commit", entry.repo + " " + entry.sha), " ", text);
    } else {
      li.appendChild(text);
    }
    return li;
  }

  evidence(e) {
    let el;
    if (e.kind === "address") {
      el = h("a", "cp-ref", e.ref);
      el.href = this.ctx.link(e.ref);
    } else if ((e.kind === "url" && /^https?:\/\//i.test(e.href || "")) ||
               (e.kind === "path" && /^\/files\//.test(e.href || ""))) {
      el = h("a", "cp-ref", e.ref);
      el.href = e.href;
      el.target = "_blank";
      el.rel = "noopener";
    } else {
      el = h("code", "cp-ref", e.ref);
    }
    el.dataset.kind = e.kind;
    return el;
  }

  marker(d, li) {
    const box = h("span", "cp-marker");
    if (d.state === "proposed") {
      box.appendChild(chip("proposed", "proposed"));
      if (this.item.writable) {
        const approve = button("cp-approve", "Approve");
        const reject = button("cp-reject", "Reject");
        approve.addEventListener("click", () => this.write(
          "/decisions/" + d.n, { verdict: "approved" }, [approve, reject]));
        reject.addEventListener("click", () => this.openReason(d, li, [approve, reject]));
        box.append(approve, reject);
      }
      return box;
    }
    const verdict = d.state === "rejected" ? "rejected" : "approved";
    box.appendChild(chip(verdict, verdict + " · " + d.by + " " + d.date +
                                  (d.reason ? " — " + d.reason : "")));
    if (d.state === "applied") {
      box.appendChild(chip("applied", "applied · " + d.applied_by + " " + d.applied_date +
                                      (d.note ? " — " + d.note : "")));
    }
    return box;
  }

  /* Reject asks for an optional reason first; Enter or the second Reject sends it. */
  openReason(d, li, buttons) {
    if (li.querySelector(".cp-reason-box")) return;
    const box = h("div", "cp-reason-box");
    const input = h("input", "cp-reason");
    input.type = "text";
    input.placeholder = "reason (optional)";
    const confirm = button("cp-reject-confirm", "Reject");
    const cancel = button("cp-cancel", "Cancel");
    confirm.addEventListener("click", () => this.write(
      "/decisions/" + d.n, { verdict: "rejected", reason: input.value.trim() || null },
      buttons.concat([confirm])));
    cancel.addEventListener("click", () => box.remove());
    input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") confirm.click(); });
    box.append(input, confirm, cancel);
    li.appendChild(box);
    input.focus({ preventScroll: true });
  }

  /* One write, then a re-render from disk. The buttons are disabled while it is in flight,
     so a double click posts once. */
  async write(suffix, body, buttons) {
    const ctx = this.ctx;
    if (buttons.some((b) => b.disabled)) return;
    buttons.forEach((b) => { b.disabled = true; });
    const path = "/api/checkpoints/" + encodeURIComponent(this.item.id) + suffix;
    try {
      await ctx.api.post(path, Object.assign({ sha: this.item.sha }, body));
    } catch (e) {
      buttons.forEach((b) => { b.disabled = false; });
      if (e.status === 409) {
        ctx.toast(CONFLICT_TOAST);
        await ctx.refresh();
      } else {
        ctx.toast(e.message);
      }
      return;
    }
    await ctx.refresh();
  }

  /* A double-click on a block (nothing else) comments on the whole block, as in the reviewer.
     An open draft with typed text wins: touch nothing. */
  wireDblclick() {
    this.el.addEventListener("dblclick", (ev) => {
      if (ev.target.closest("button, a, input, textarea, summary")) return;
      const panel = this.ctx.panel;
      if (panel.hasTypedDraft()) return;
      const sel = window.getSelection();
      if (sel && sel.removeAllRanges) sel.removeAllRanges();
      panel.hideButton();
      if (ev.target.closest(".hl")) return;
      const block = ev.target.closest("[data-pid]");
      if (!block || !this.el.contains(block)) return;
      const pid = block.dataset.pid;
      panel.openDraft({ address: this.item.address,
                        anchor: { pid: pid, quote: "", prefix: "", suffix: "" },
                        key: [pidOrdinal(pid), -1] });
    });
  }

  /* ------------------------------------------------------------ view contract (hooks) */

  threadTargets() {
    return [{ address: this.item.address, title: this.item.date + " " + this.item.title }];
  }

  blocks() {
    if (!this.blockCache) this.blockCache = this.el ? sectionBlocks(this.el) : [];
    return this.blockCache;
  }

  locate(anchor, address) {
    if (!this.el || address !== this.item.address) return null;
    const head = this.el.querySelector(".cp-head");
    const blocks = this.blocks();
    const blockOf = (pid) => (pid && blocks.find((b) => b.pid === pid)) || null;
    anchor = anchor || {};
    if (!anchor.quote) {
      const b = blockOf(anchor.pid);
      return { status: anchor.pid ? (b ? "block" : "orphan") : null, res: null, range: null,
               target: b ? b.el : head };
    }
    const res = resolveAnchor(anchor, blocks);
    if (res.status === "orphan" || !res.pid) {
      const b = blockOf(anchor.pid);
      return { status: "orphan", res: res, range: null, target: b ? b.el : head };
    }
    const block = blockOf(res.pid);
    const range = rangeFor(block.el, res.start, res.end);
    if (!range) {
      const b = blockOf(anchor.pid);
      return { status: "orphan", res: null, range: null, target: b ? b.el : head };
    }
    return { status: res.status, res: res, range: range, target: block.el };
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

  reveal() {
    if (this.el) this.el.querySelectorAll("details").forEach((d) => { d.open = true; });
  }
}
