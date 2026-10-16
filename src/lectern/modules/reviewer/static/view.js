/* The reviewer view: every reviewer item on one page -- contents on the left, the document in
   the middle (collapsible items, typeset math, figure slots), threads in the shared panel. */
import { NO_POSITION, pidOrdinal, resolveAnchor } from "../../web/anchors.js";
import { anchorFromSelection, rangeFor, sectionBlocks } from "../../web/text.js";
import { FIGURE_CSS, manifestSlotHtml, missingSlotHtml, panelsSlotHtml, slotLabel,
         tableSlotHtml } from "../../web/figure.js";
import { installTocSplitter } from "../../web/splitter.js";
import { flash, scrollToCenter } from "../../web/threads.js";

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

const HREF_SCHEME_RE = /^[a-zA-Z][a-zA-Z0-9+.-]*:/;

/* A meta link's href only ever becomes a real <a href> for a relative URL or an http(s):
   one; anything else (javascript:, data:, vbscript:, ...) renders as plain text instead.
   Tab/newline/CR are stripped and leading/trailing C0-control-or-space is trimmed first,
   mirroring the WHATWG URL parser, so "java\tscript:" cannot smuggle a scheme past this
   check the way it can smuggle one past a browser's own href parsing. */
export function isSafeLinkHref(href) {
  if (typeof href !== "string") return false;
  const normalized = href.replace(/[\t\n\r]/g, "")
    .replace(/^[\u0000- ]+|[\u0000- ]+$/g, "");
  const m = HREF_SCHEME_RE.exec(normalized);
  if (!m) return true;
  return /^https?:$/i.test(m[0]);
}

/* caption_html comes from the server already escaped, with math and cites as spans. A table
   entry that resolves its own path still numbers and captions as a table ("Table N"), never
   "Figure N" (F3): kind_of, not kind, says which noun applies here. */
export function figureHtml(f) {
  if (f.kind === "manifest") return manifestSlotHtml(f);
  if (f.kind === "table") return tableSlotHtml(f);
  if (f.kind === "missing") return missingSlotHtml(f);
  if (f.kind === "panels") return panelsSlotHtml(f);
  const noun = f.kind_of === "table" ? "Table" : "Figure";
  const label = f.number === null || f.number === undefined
    ? "" : "<b>" + slotLabel(noun, f.number) + "</b> ";
  const caption = label || f.caption_html
    ? "<figcaption>" + label + f.caption_html + "</figcaption>" : "";
  if (f.kind === "file") {
    return '<figure class="figure" data-fid="' + esc(f.fid) + '"><img src="' + esc(f.src) +
      '" alt="' + esc(f.fid) + '">' + caption + "</figure>";
  }
  if (f.kind === "gallery") {
    const items = f.images.map((im) => '<figure class="gallery-item"><img src="' + esc(im.src) +
      '" alt="' + esc(im.name) + '"><figcaption class="filename">' + esc(im.name) +
      "</figcaption></figure>").join("");
    return '<figure class="figure gallery" data-fid="' + esc(f.fid) + '">' +
      '<div class="figure-gallery"><p class="gallery-note">Candidate plots found in this ' +
      "directory — the document has not yet named which one belongs here.</p>" + items +
      "</div>" + caption + "</figure>";
  }
  return '<figure class="figure placeholder' + (f.parsed ? "" : " unparsed") + '" data-fid="' +
    esc(f.fid) + '"><div class="figure-placeholder">' + noun + ' not yet made<span class="want">' +
    esc(f.wanted) + "</span></div>" + caption + "</figure>";
}

/* Thread targets for a set of reviewer items: each document, then the figures shown in it
   (first occurrence of a figure only), so a figure's threads sit next to its section's. */
export function figureTargets(items) {
  const out = [];
  const seen = new Set();
  for (const item of items) {
    out.push({ address: item.address, title: item.id + " " + item.title });
    for (const f of item.figures || []) {
      if (f.kind !== "manifest" || seen.has(f.address)) continue;
      seen.add(f.address);
      out.push({ address: f.address,
                 title: slotLabel("Figure", f.number) + ": " + f.figure.title });
    }
  }
  return out;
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

function scrollsItself(el) {
  return el.scrollHeight > el.clientHeight && /(auto|scroll)/.test(getComputedStyle(el).overflowY);
}

const view = {
  ctx: null,
  el: null,
  items: [],
  blockCache: new Map(),

  async render(el, route, ctx) {
    this.ctx = ctx;
    this.el = el;
    this.blockCache = new Map();
    await ensureStylesheet("/modules/reviewer/view.css");
    await ensureStylesheet(FIGURE_CSS);
    const summaries = await ctx.api.get("/api/reviewer/items");
    this.items = await Promise.all(summaries.map(
      (s) => ctx.api.get("/api/reviewer/items/" + encodeURIComponent(s.id))));
    const badges = new Map(summaries.map((s) => [s.id, s.badges || []]));

    const wrap = h("div", "reviewer");
    const toc = h("nav", "toc");
    toc.dataset.scrollKey = "toc";
    const toggle = h("button", "toc-toggle", "«");
    toggle.type = "button";
    toc.appendChild(toggle);
    const list = h("ol");
    const doc = h("div", "doc");
    doc.dataset.scrollKey = "doc";
    doc.dataset.primaryPane = "";
    doc.tabIndex = -1;
    for (const item of this.items) {
      list.appendChild(this.tocEntry(item, badges.get(item.id) || []));
      doc.appendChild(this.renderItem(item));
    }
    toc.appendChild(list);
    const actions = h("div", "toc-actions");
    const expand = h("button", null, "expand all");
    expand.type = "button";
    expand.id = "expand-all";
    const collapse = h("button", null, "collapse all");
    collapse.type = "button";
    collapse.id = "collapse-all";
    actions.append(expand, collapse);
    toc.appendChild(actions);
    const handle = h("div", "splitter");
    wrap.append(toc, handle, doc);
    el.appendChild(wrap);
    // In the page, so its width is known; before anything paints (P5 spec §5).
    installTocSplitter(wrap, toc, handle, ctx.storageKey);

    // Math first: KaTeX rewrites the DOM, and anchoring must see the final text.
    ctx.renderMath(doc);
    this.wireCollapse();
    this.wireDblclick(doc);
    this.wireFigureComments(doc);
    this.wireRefs(doc);
    await ctx.imagesSettled(doc);
    if (route.item) this.scrollToItem(route.item, false);
  },

  tocEntry(item, badges) {
    const li = h("li");
    const a = h("a");
    a.href = this.ctx.link(item.address);
    a.dataset.item = item.id;
    a.append(h("span", "toc-id", item.id), " ", h("span", "toc-title", item.title));
    const open = badges.find((b) => b.kind === "open-threads");
    if (open && open.count) a.appendChild(h("span", "count", String(open.count)));
    const notes = badges.find((b) => b.kind === "notes");
    if (notes && notes.count) {
      const n = h("span", "count notes", String(notes.count));
      n.title = notes.count === 1 ? "1 note" : notes.count + " notes";
      a.appendChild(n);
    }
    // replaceState, not a hash change: the page stays rendered, the URL still bookmarks.
    a.addEventListener("click", (ev) => {
      ev.preventDefault();
      this.scrollToItem(item.id, true);
      history.replaceState(null, "", this.ctx.link(item.address));
    });
    li.appendChild(a);
    return li;
  },

  renderItem(item) {
    const sec = h("section", "doc-item" + (item.stub ? " stub" : ""));
    sec.id = "item-" + item.id;
    sec.dataset.address = item.address;
    sec.dataset.item = item.id;
    const head = h("header", "item-head");
    const title = h("h2");
    title.append(h("span", "item-id", item.id), " ", h("span", "item-title", item.title));
    head.appendChild(title);
    const meta = item.meta || {};
    if (meta.status) {
      const pill = h("span", "pill", meta.status);
      pill.dataset.status = meta.status;
      head.appendChild(pill);
    }
    head.appendChild(h("span", "touched", meta.touched || "—"));
    if (meta.owner) {
      const owner = h("span", "owner", meta.owner);
      owner.title = meta.owner;
      head.appendChild(owner);
    }
    for (const link of meta.links || []) {
      if (isSafeLinkHref(link.href)) {
        const a = h("a", "meta-link", link.label);
        a.href = link.href;
        a.target = "_blank";
        a.rel = "noopener";
        head.appendChild(a);
      } else {
        head.appendChild(h("span", "meta-link meta-link-unsafe", link.label));
      }
    }
    sec.appendChild(head);
    if (item.stub) {
      sec.appendChild(h("p", "stub-note", "Not drafted yet."));
      return sec;
    }
    // Figures go after the block that first refers to them (markdown) or that precedes them in
    // the source (LaTeX, which may also place one at the very start); the rest at the end, in
    // order. A LaTeX caption is a block of its own, drawn inside its figure, not on its own.
    const after = new Map();
    const start = [];
    const tail = [];
    for (const f of item.figures) {
      if (f.at_start) {
        start.push(f);
      } else if (f.after_pid) {
        if (!after.has(f.after_pid)) after.set(f.after_pid, []);
        after.get(f.after_pid).push(f);
      } else {
        tail.push(f);
      }
    }
    let html = start.map(figureHtml).join("");
    for (const b of item.blocks) {
      if (!b.in_figure) html += b.html;
      for (const f of after.get(b.pid) || []) html += figureHtml(f);
    }
    for (const f of tail) html += figureHtml(f);
    const prose = h("div", "prose");
    prose.innerHTML = html;
    sec.appendChild(prose);
    return sec;
  },

  /* ------------------------------------------------------------ collapse */

  collapsedKey() {
    return this.ctx.storageKey("reviewer:collapsed");
  },

  collapsedSet() {
    try { return new Set(JSON.parse(localStorage.getItem(this.collapsedKey()) || "[]")); }
    catch (e) { return new Set(); }
  },

  saveCollapsed(set) {
    try { localStorage.setItem(this.collapsedKey(), JSON.stringify([...set])); }
    catch (e) { /* storage unavailable */ }
  },

  setCollapsed(sec, on) {
    sec.classList.toggle("collapsed", on);
    const set = this.collapsedSet();
    if (on) set.add(sec.dataset.item); else set.delete(sec.dataset.item);
    this.saveCollapsed(set);
  },

  wireCollapse() {
    const collapsed = this.collapsedSet();
    this.el.querySelectorAll("section.doc-item").forEach((sec) => {
      if (collapsed.has(sec.dataset.item) || sec.classList.contains("stub")) {
        sec.classList.add("collapsed");
      }
      sec.querySelector(".item-head").addEventListener("click", (ev) => {
        if (ev.target.closest("a")) return;
        this.setCollapsed(sec, !sec.classList.contains("collapsed"));
      });
    });
    this.el.querySelector("#expand-all").addEventListener("click", () => {
      this.el.querySelectorAll("section.doc-item").forEach((s) => s.classList.remove("collapsed"));
      this.saveCollapsed(new Set());
    });
    this.el.querySelector("#collapse-all").addEventListener("click", () => {
      const set = new Set();
      this.el.querySelectorAll("section.doc-item").forEach((s) => {
        s.classList.add("collapsed");
        set.add(s.dataset.item);
      });
      this.saveCollapsed(set);
    });
  },

  /* A double-click on a paragraph (nothing else) comments on the whole paragraph. A browser
     selects the double-clicked word first, so drop that selection. An open draft with typed
     text wins: the double-click was most likely to copy a word, so touch nothing. */
  wireDblclick(doc) {
    doc.addEventListener("dblclick", (ev) => {
      const panel = this.ctx.panel;
      if (panel.hasTypedDraft()) return;
      const sel = window.getSelection();
      if (sel && sel.removeAllRanges) sel.removeAllRanges();
      panel.hideButton();
      if (ev.target.closest(".hl")) return;
      const block = ev.target.closest(".prose [data-pid]");
      const sec = block && block.closest("section.doc-item");
      if (!block || !sec) return;
      const pid = block.dataset.pid;
      panel.openDraft({ address: sec.dataset.address,
                        anchor: { pid: pid, quote: "", prefix: "", suffix: "" },
                        key: [this.ordinal(sec.dataset.address, pid), -1] });
    });
  },

  /* The Comment button on a manifest slot opens a draft on the figure itself (figures/<id>). */
  wireFigureComments(doc) {
    doc.addEventListener("click", (ev) => {
      const button = ev.target.closest(".fig-comment");
      if (!button) return;
      ev.preventDefault();
      this.ctx.panel.openDraft({ address: button.dataset.address, anchor: {},
                                 key: NO_POSITION.slice() });
    });
  },

  /* A click on a resolved LaTeX reference (P4 spec §8) expands the target's section, scrolls
     the document pane to the target block or figure and flashes it; the URL follows with
     replaceState. A modified click (new tab, ...) is left to the browser. */
  wireRefs(doc) {
    doc.addEventListener("click", (ev) => {
      const a = ev.target.closest("a.ref");
      if (!a || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
      const m = /^#\/reviewer\/(.+)$/.exec(a.getAttribute("href") || "");
      if (!m) return;
      ev.preventDefault();
      const address = "reviewer/" + decodeURIComponent(m[1]);
      this.reveal(address);
      const sec = this.section(address);
      if (!sec) return;
      let target = null;
      if (a.dataset.targetPid) {
        target = sec.querySelector('[data-pid="' + CSS.escape(a.dataset.targetPid) + '"]');
      } else if (a.dataset.targetFid) {
        target = sec.querySelector('figure[data-fid="' + CSS.escape(a.dataset.targetFid) + '"]');
      }
      target = target || sec.querySelector(".item-head");
      scrollToCenter(target);
      flash(target);
      history.replaceState(null, "", a.getAttribute("href"));
    });
  },

  section(address) {
    return this.el && this.el.querySelector(
      'section.doc-item[data-address="' + CSS.escape(address) + '"]');
  },

  scrollToItem(itemId, smooth) {
    const sec = this.el.querySelector("#item-" + CSS.escape(itemId));
    const pane = this.el.querySelector(".doc");
    if (!sec || !pane) return;
    const behavior = smooth ? "smooth" : "instant";
    if (scrollsItself(pane)) {
      const top = sec.getBoundingClientRect().top - pane.getBoundingClientRect().top +
        pane.scrollTop - 24;
      pane.scrollTo({ top: Math.max(0, top), behavior: behavior });
    } else {
      window.scrollTo({ top: Math.max(0, sec.getBoundingClientRect().top + window.scrollY - 24),
                        behavior: behavior });
    }
  },

  /* ------------------------------------------------------------ view contract */

  threadTargets(route) {
    return figureTargets(this.items);
  },

  blocks(address) {
    if (!this.blockCache.has(address)) {
      const sec = this.section(address);
      this.blockCache.set(address, sec ? sectionBlocks(sec) : []);
    }
    return this.blockCache.get(address);
  },

  /* Where a thread's anchor points: a Range to paint for span statuses, else the element to
     scroll to -- the pid's block for paragraph-level and orphaned anchors (the pid is a
     hint), the item head when even that is gone or there is no anchor. */
  locate(anchor, address) {
    if (address.startsWith("figures/")) {
      const el = this.el && this.el.querySelector(
        'figure.manifest[data-address="' + CSS.escape(address) + '"]');
      return el ? { status: null, res: null, range: null, target: el } : null;
    }
    const sec = this.section(address);
    if (!sec) return null;
    const head = sec.querySelector(".item-head");
    const blocks = this.blocks(address);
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
  },

  /* A block's place on the page: its position among the item's [data-pid] elements, so a
     caption block (drawn inside its figure, P5 spec §7) sorts where its figure is. For
     `-p<n>` pids this is the order of their numbers; a pid not on the page keeps its number. */
  ordinal(address, pid) {
    const i = address ? this.blocks(address).findIndex((b) => b.pid === pid) : -1;
    return i >= 0 ? i + 1 : pidOrdinal(pid);
  },

  /* threadSortKey() (web/anchors.js), keyed on the page position instead of the pid's number. */
  orderKey(thread, loc) {
    const res = loc ? loc.res : null;
    const anchor = thread.anchor || {};
    if (res && res.pid && res.status !== "orphan" && res.status !== "block") {
      return [this.ordinal(thread.address, res.pid), res.start];
    }
    if (anchor.pid) return [this.ordinal(thread.address, anchor.pid), -1];
    return NO_POSITION.slice();
  },

  selectionAnchor() {
    const s = anchorFromSelection(window.getSelection());
    if (!s) return null;
    const sec = s.block.closest("section.doc-item");
    if (!sec || !this.el || !this.el.contains(sec)) return null;
    const address = sec.dataset.address;
    const key = [this.ordinal(address, s.anchor.pid), s.key[1]];
    // Clone: the selection's range is live and the next click can change it.
    return { target: { address: address, anchor: s.anchor, key: key },
             range: s.range.cloneRange ? s.range.cloneRange() : s.range };
  },

  reveal(address) {
    let sec = this.section(address);
    if (!sec && address.startsWith("figures/") && this.el) {
      const el = this.el.querySelector('figure.manifest[data-address="' + CSS.escape(address) +
                                       '"]');
      sec = el && el.closest("section.doc-item");
    }
    if (sec && sec.classList.contains("collapsed")) this.setCollapsed(sec, false);
  },
};

export default view;
