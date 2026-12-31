/* Editing a block's source on the page (a reviewer item with `editable`).

   One floating Edit button follows the pointer, or the selection, over a block that has source
   lines. It opens an editor in the block's place holding those lines, as the server reads them
   (/api/reviewer/source). A block that shares its lines with other blocks opens the whole span,
   and they are hidden too. Ctrl/Cmd+Enter saves, Esc cancels (asking first when the text
   changed), and saving unchanged text is a cancel. The typed text is kept in sessionStorage
   until it is saved or cancelled, so a reload or a 409 never loses it: after a reload it opens
   again. A save reloads the page, which then shows what is on disk.

   The editor and the button are never inside a [data-pid] block: the text layer never reads
   them.

   Edits nobody has reviewed yet show as tracked changes: in a block with open edits, a word
   diff from the text before the oldest of them to the text now, its insertions underlined
   (ins.tc-ins around the text) and its deletions struck through (del.tc-del, inserted text the
   text layer skips, so anchors and offsets are as without marks), a changed equation outlined,
   and a change bar in the margin that opens the edit's card. Each edit has a card in the thread
   panel (panelCards). */
import { NO_POSITION, blockLabel } from "../../web/anchors.js";
import { diff, render as renderDiff } from "../../web/diff.js";
import { betweenBlocks, blockText } from "../../web/text.js";

const CAPTION_PID = /-(fig|tab)\d+$/;
const HIDE_DELAY = 400;     // ms: time to move the pointer from a block onto the button
const OPEN = ["unreviewed", "flagged"];
const BAR_REACH = 4;        // px into a block from its left edge that still counts as its bar
let active = null;          // the editor of the reviewer page on screen

/* The marks for a block with open edits: the word diff from `before` (the text before the
   oldest of them) to `now`, as {ranges: [[start, end]] inserted, deletions: [[at, text]]} in
   offsets of `now`. */
export function marksPlan(before, now) {
  const ranges = [], deletions = [];
  let at = 0;
  for (const op of diff(before, now)) {
    if (op.op === "=") {
      at += op.text.length;
    } else if (op.op === "+") {
      ranges.push([at, at + op.text.length]);
      at += op.text.length;
    } else {
      deletions.push([at, op.text]);
    }
  }
  return { ranges: ranges, deletions: deletions };
}

/* An item's open edits (unreviewed, or flagged with the thread still open) by the block they
   are on now, found confidently: Map pid -> [edit], oldest first. */
export function openByBlock(edits) {
  const out = new Map();
  for (const e of edits || []) {
    if (!OPEN.includes(e.effective) || !e.now || e.now.status !== "block") continue;
    if (!out.has(e.now.pid)) out.set(e.now.pid, []);
    out.get(e.now.pid).push(e);
  }
  out.forEach((list) => list.sort((a, b) => a.n - b.n));
  return out;
}

/* A math element has changed when its TeX is not among the edited block's math before. */
export function mathChanged(tex, beforeMath) {
  return !(beforeMath || []).includes(tex);
}

/* How an edit's card looks: `closed` (behind "show reviewed") for a reviewed edit, except one
   accepted with a note the reviewer has not marked as read, which stays, with an OK button. */
export function cardLook(edit) {
  const unread = edit.effective === "accepted" && !!edit.note && !edit.noted;
  return { chip: edit.effective, unread: unread, revert: edit.effective === "unreviewed",
           closed: ["accepted", "reverted", "reviewed"].includes(edit.effective) && !unread };
}

export function lined(block) {
  const s = block && block.source;
  return !!s && Number.isInteger(s.line_start) && Number.isInteger(s.line_end);
}

/* The pids of an item's blocks that can be edited: none unless the item is editable. */
export function editablePids(item) {
  return new Set(item && item.editable ? (item.blocks || []).filter(lined).map((b) => b.pid)
                                       : []);
}

/* "These lines also hold ¶13 and the caption of Figure 2.", or null for no other block. */
export function heldNote(pids) {
  if (!pids || !pids.length) return null;
  const names = pids.map((p) => (CAPTION_PID.test(p) ? "the caption of " : "") + blockLabel(p));
  const last = names.pop();
  return "These lines also hold " + (names.length ? names.join(", ") + " and " : "") + last + ".";
}

export function linesLabel(src) {
  return src.path + ", " + (src.line_start === src.line_end
    ? "line " + src.line_start : "lines " + src.line_start + "–" + src.line_end);
}

export function draftKey(storageKey, address, pid) {
  return storageKey("edit:" + address + ":" + pid);
}

export function normalized(text) {
  return String(text).replace(/\r\n?/g, "\n");
}

/* Saving text that equals what the editor opened with is a cancel. */
export function unchanged(before, text) {
  return normalized(text) === before;
}

export function saveBody(itemId, pid, src, text) {
  return { item: itemId, pid: pid, path: src.path, line_start: src.line_start,
           line_end: src.line_end, before: src.text, after: normalized(text) };
}

/* Where the Edit button goes, in viewport coordinates: right of the text column when the pane
   has room for it there, else inside the block's top right corner. Rects are {left, right,
   top}; `width` is the button's. */
export function buttonPlace(block, column, pane, width) {
  const left = column.right + 8 + width <= pane.right - 4 ? column.right + 8
    : Math.max(pane.left + 4, block.right - width - 4);
  return { left: left, top: Math.max(block.top, pane.top) };
}

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

/* Wrap the text between offsets start and end of a block's text layer in elements make()
   makes, one per text node it crosses, so that no element of the block is split. The space
   between two bullets is left alone. */
function wrapText(el, start, end, make) {
  for (const n of blockText(el).nodes) {
    const len = n.node.nodeValue.length;
    const a = Math.max(start, n.start), b = Math.min(end, n.start + len);
    if (a >= b || betweenBlocks(n.node)) continue;
    let node = n.node;
    if (b - n.start < len) node.splitText(b - n.start);
    if (a > n.start) node = node.splitText(a - n.start);
    const wrap = make();
    node.before(wrap);
    wrap.appendChild(node);
  }
}

/* Put `node` at offset `at` of a block's text layer, right after the text before it; never
   between two bullets, but at the start of the second. */
function insertAt(el, at, node) {
  let last = null;
  for (const n of blockText(el).nodes) {
    if (betweenBlocks(n.node)) continue;
    last = n.node;
    const len = n.node.nodeValue.length;
    if (at > n.start + len) continue;
    if (at === n.start + len) n.node.after(node);
    else if (at <= n.start) n.node.before(node);
    else n.node.splitText(at - n.start).before(node);
    return;
  }
  if (last) last.after(node); else el.appendChild(node);
}

/* Paint one block's marks (marksPlan), deletions first so that each lands before the text
   that replaced it. */
export function paintMarks(el, plan) {
  for (const [at, text] of plan.deletions) {
    const del = h("del", "tc-del", text);
    insertAt(el, at, del);
  }
  for (const [start, end] of plan.ranges) wrapText(el, start, end, () => h("ins", "tc-ins"));
}

export class BlockEditor {
  constructor(view, ctx) {
    this.view = view;
    this.ctx = ctx;
    this.editable = new Map();   // address -> Set of pids
    this.button = null;
    this.target = null;          // the block the button would open
    this.open = null;            // the open editor: {address, itemId, pid, src, box, area, hidden}
    this.hideTimer = null;
    this.abort = null;
  }

  /* After the view has rendered. Nothing at all when no item is editable. */
  install(doc) {
    if (active) active.uninstall();
    active = this;
    this.doc = doc;
    this.editable = new Map(this.view.items.map((item) => [item.address, editablePids(item)]));
    if (![...this.editable.values()].some((pids) => pids.size)) return;
    this.abort = new AbortController();
    const on = (target, type, fn, opts) =>
      target.addEventListener(type, fn, Object.assign({ signal: this.abort.signal }, opts));
    const root = this.view.el.querySelector(".reviewer");
    if (root) root.classList.add("editing");        // a gutter for the change bars
    this.paint();
    this.installSwitch();
    on(doc, "click", (ev) => this.barClick(ev));
    const button = h("button", "edit-button", "✎ Edit");
    button.type = "button";
    button.hidden = true;
    this.view.el.appendChild(button);
    this.button = button;
    on(button, "mousedown", (ev) => ev.preventDefault());   // keeps a text selection alive
    on(button, "click", () => { if (this.target) this.start(this.target); });
    on(button, "mouseenter", () => clearTimeout(this.hideTimer));
    on(button, "blur", () => this.scheduleHide());
    on(document, "mouseover", (ev) => {
      if (button.contains(ev.target)) return;
      const block = this.blockAt(ev.target);
      if (block) this.show(block); else this.scheduleHide();
    });
    on(document, "selectionchange", () => {
      const sel = window.getSelection();
      const block = sel && !sel.isCollapsed ? this.blockAt(sel.anchorNode) : null;
      if (block) this.show(block);
    });
    on(document, "scroll", () => this.place(), { capture: true, passive: true });
    on(window, "resize", () => this.place());
    on(window, "beforeunload", (ev) => {
      if (this.ctx.panel.navigatingAfterWrite || !this.changed()) return;
      ev.preventDefault();
      ev.returnValue = "";
    });
    this.restore();
  }

  uninstall() {
    if (this.abort) this.abort.abort();
    if (this.button) this.button.remove();
    clearTimeout(this.hideTimer);
    if (active === this) active = null;
  }

  /* ------------------------------------------------------------ tracked changes */

  /* Every open edit's marks and change bar, before the thread panel reads the text. */
  paint() {
    for (const item of this.view.items) {
      const sec = item.editable ? this.view.section(item.address) : null;
      if (!sec) continue;
      openByBlock(item.edits).forEach((edits, pid) => {
        const el = sec.querySelector('.prose [data-pid="' + CSS.escape(pid) + '"]');
        if (!el) return;
        const oldest = edits[0], newest = edits[edits.length - 1];
        paintMarks(el, marksPlan(oldest.before_text, blockText(el).text));
        el.querySelectorAll("span.math").forEach((m) => {
          const tex = m.dataset.tex !== undefined ? m.dataset.tex : m.textContent;
          if (mathChanged(tex, oldest.before_math)) m.classList.add("tc-math");
        });
        el.dataset.editState = newest.effective;
        el.dataset.editId = newest.edit_id;
      });
    }
  }

  /* "show edits" under the contents' buttons: a browser preference, per project. Off hides
     the marks and the change bars, never a card. */
  installSwitch() {
    const actions = this.view.el.querySelector(".toc-actions");
    const root = this.view.el.querySelector(".reviewer");
    if (!actions || !root) return;
    const key = this.ctx.storageKey("reviewer:show-edits");
    let shown = true;
    try { shown = localStorage.getItem(key) !== "0"; } catch (e) { /* storage unavailable */ }
    const box = h("input");
    box.type = "checkbox";
    box.id = "show-edits";
    box.checked = shown;
    const label = h("label", "show-edits");
    label.append(box, " show edits");
    actions.after(label);
    root.classList.toggle("edits-hidden", !shown);
    box.addEventListener("change", () => {
      root.classList.toggle("edits-hidden", !box.checked);
      try { localStorage.setItem(key, box.checked ? "1" : "0"); } catch (e) { /* n/a */ }
    });
  }

  /* A click on a block's change bar, in its left margin, opens its edit's card. */
  barClick(ev) {
    const block = ev.target.closest && ev.target.closest(".prose [data-edit-id]");
    if (!block || block.closest(".edits-hidden")) return;
    if (ev.clientX >= block.getBoundingClientRect().left + BAR_REACH) return;
    const card = this.ctx.panel.root.querySelector(
      '.edit-card[data-edit-id="' + CSS.escape(block.dataset.editId) + '"]');
    if (card) this.ctx.panel.focusCard(card);
  }

  /* ------------------------------------------------------------ edit cards */

  /* One item's edit cards for the thread panel: [{el, key, closed}], placed by the block each
     edit is on now. */
  cards(address) {
    const item = this.view.items.find((i) => i.address === address);
    if (!item || !item.editable) return [];
    return (item.edits || []).map((e) => {
      const look = cardLook(e);
      return { el: this.card(item, e, look), closed: look.closed ? "reviewed" : null,
               key: e.now ? [this.view.ordinal(address, e.now.pid), -1] : NO_POSITION.slice() };
    });
  }

  card(item, e, look) {
    const card = h("article", "thread edit-card");
    card.dataset.editId = e.edit_id;
    card.dataset.address = item.address;
    card.dataset.state = look.chip;
    // A click on the card goes to its block, as a thread card's goes to its text.
    card.dataset.anchor = JSON.stringify(
      e.now ? { pid: e.now.pid, quote: "", prefix: "", suffix: "", snapshot: e.after_text } : {});
    const head = h("header", "thread-head",
                   "✎ Edit " + e.n + " · " + blockLabel(e.now ? e.now.pid : e.pid) + " ");
    const chip = h("span", "edit-state", look.chip);
    chip.dataset.state = look.chip;
    head.appendChild(chip);
    card.append(head, h("div", "edit-by", e.author + " · " + e.date));
    const source = h("div", "edit-diff");
    source.appendChild(renderDiff(diff(e.before, e.after)));
    card.appendChild(source);
    const actions = h("div", "thread-actions");
    if (e.note) {
      const note = h("div", "edit-note");
      note.append(h("b", null, "Accepted with a note: "), e.note);
      card.appendChild(note);
      if (look.unread) {
        const ok = h("button", "noted", "OK");
        ok.type = "button";
        ok.title = "Mark the note as read";
        ok.addEventListener("click", () => this.write(card, "/api/reviewer/edits/noted",
                                                      { edit_id: e.edit_id }));
        actions.appendChild(ok);
      }
    }
    if (e.thread_now) {
      const link = h("button", "edit-thread",
                     "Thread " + e.thread_now.thread_id + " (" + e.thread_now.state + ")");
      link.type = "button";
      link.addEventListener("click", () => {
        const thread = this.ctx.panel.root.querySelector(
          '.thread[data-thread-id="' + CSS.escape(e.thread_now.thread_id) + '"]');
        if (thread) this.ctx.panel.focusCard(thread);
      });
      card.appendChild(h("div", "edit-thread-row")).appendChild(link);
    }
    if (look.revert) {
      const revert = h("button", "revert", "Revert");
      revert.type = "button";
      revert.title = "Put the old text back in the file";
      revert.addEventListener("click", () => this.write(card, "/api/reviewer/edits/revert",
                                                        { edit_id: e.edit_id }));
      actions.appendChild(revert);
    }
    if (actions.childNodes.length) card.appendChild(actions);
    return card;
  }

  /* A write from a card; the page reloads after it, as after any write. */
  async write(card, path, body) {
    const buttons = [...card.querySelectorAll("button")];
    if (buttons.some((b) => b.disabled)) return;
    buttons.forEach((b) => { b.disabled = true; });
    try {
      await this.ctx.api.post(path, body);
    } catch (e) {
      buttons.forEach((b) => { b.disabled = false; });
      this.ctx.toast(e.detail || e.message);
      return;
    }
    this.ctx.panel.navigatingAfterWrite = true;
    window.location.reload();
  }

  /* The editable block at a node, or null. */
  blockAt(node) {
    let el = node;
    while (el && el.nodeType !== 1) el = el.parentNode;
    const block = el && el.closest && el.closest(".prose [data-pid]");
    const sec = block && block.closest("section.doc-item");
    if (!sec || !this.doc.contains(sec)) return null;
    const pids = this.editable.get(sec.dataset.address);
    return pids && pids.has(block.dataset.pid) ? block : null;
  }

  show(block) {
    clearTimeout(this.hideTimer);
    this.target = block;
    this.button.hidden = false;
    this.button.setAttribute("aria-label", "Edit " + blockLabel(block.dataset.pid));
    this.place();
  }

  scheduleHide() {
    clearTimeout(this.hideTimer);
    this.hideTimer = setTimeout(() => {
      if (document.activeElement === this.button) return;
      const sel = window.getSelection();
      if (sel && !sel.isCollapsed && this.blockAt(sel.anchorNode) === this.target) return;
      this.button.hidden = true;
    }, HIDE_DELAY);
  }

  place() {
    if (!this.button || this.button.hidden || !this.target) return;
    if (!this.target.isConnected || this.target.hidden) { this.button.hidden = true; return; }
    const column = this.target.closest(".prose") || this.target;
    const pane = this.target.closest(".doc") || document.documentElement;
    const at = buttonPlace(this.target.getBoundingClientRect(), column.getBoundingClientRect(),
                           pane.getBoundingClientRect(), this.button.offsetWidth);
    this.button.style.left = at.left + "px";
    this.button.style.top = at.top + "px";
  }

  changed() {
    return !!this.open && !unchanged(this.open.src.text, this.open.area.value);
  }

  /* ------------------------------------------------------------ opening and closing */

  async start(block) {
    const sec = block.closest("section.doc-item");
    const address = sec.dataset.address;
    const pid = block.dataset.pid;
    if (this.open) {
      if (this.open.address === address && this.open.pid === pid) {
        this.open.area.focus();
        return;
      }
      if (!this.close(true)) return;
    }
    let src;
    try {
      src = await this.ctx.api.get("/api/reviewer/source?item=" +
                                   encodeURIComponent(sec.dataset.item) + "&pid=" +
                                   encodeURIComponent(pid));
    } catch (e) {
      this.ctx.toast(e.message);
      return;
    }
    if (this.open) return;    // a second click got there first
    this.openEditor({ address: address, itemId: sec.dataset.item, pid: pid, src: src });
  }

  /* The editor in place of the block and of every block sharing its lines; at the top of the
     item when the block is no longer on the page (a draft restored after its text moved). */
  openEditor({ address, itemId, pid, src, text, restored }) {
    const sec = this.view.section(address);
    if (!sec) return;
    const els = [pid].concat(src.shared_with || [])
      .map((p) => sec.querySelector('.prose [data-pid="' + CSS.escape(p) + '"]'))
      .filter(Boolean);
    els.sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
    const box = h("div", "block-editor");
    box.dataset.editPid = pid;
    box.appendChild(h("div", "editor-where", linesLabel(src)));
    const note = heldNote(src.shared_with);
    if (note) box.appendChild(h("div", "editor-note", note));
    if (restored) {
      box.appendChild(h("div", "editor-note restored",
                        "Your unsaved text, kept when the page reloaded."));
    }
    const area = h("textarea", "editor-text");
    area.spellcheck = true;
    area.value = text === undefined ? src.text : text;
    area.setAttribute("aria-label", "Source of " + blockLabel(pid));
    box.appendChild(area);
    const actions = h("div", "editor-actions");
    const save = h("button", "save", "Save");
    save.type = "button";
    const cancel = h("button", "cancel", "Cancel");
    cancel.type = "button";
    actions.append(save, cancel, h("span", "editor-keys", "Ctrl+Enter saves · Esc cancels"));
    box.appendChild(actions);
    if (els.length) {
      els[0].before(box);
    } else {
      const prose = sec.querySelector(".prose");
      if (!prose) return;
      prose.prepend(box);
    }
    els.forEach((el) => { el.hidden = true; });
    this.open = { address: address, itemId: itemId, pid: pid, src: src, box: box, area: area,
                  hidden: els, saving: false };
    if (this.button) this.button.hidden = true;
    const size = () => {
      area.style.height = "auto";
      area.style.height = (area.scrollHeight + 2) + "px";
    };
    area.addEventListener("input", () => { size(); this.keep(); });
    area.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
        ev.preventDefault();
        this.save();
      } else if (ev.key === "Escape") {
        ev.preventDefault();
        this.close(true);
      }
    });
    save.addEventListener("click", () => this.save());
    cancel.addEventListener("click", () => this.close(true));
    size();
    if (restored) this.keep();
    area.focus({ preventScroll: true });
  }

  /* Close the editor and show its blocks again; with `ask`, a changed text is discarded only
     when the reviewer says so. False when the editor stays open. */
  close(ask) {
    const o = this.open;
    if (!o) return true;
    if (ask && this.changed() &&
        !window.confirm("Discard your changes to " + blockLabel(o.pid) + "?")) {
      return false;
    }
    this.forget(o);
    o.box.remove();
    o.hidden.forEach((el) => { el.hidden = false; });
    this.open = null;
    return true;
  }

  /* ------------------------------------------------------------ saving and drafts */

  async save() {
    const o = this.open;
    if (!o || o.saving) return;
    if (unchanged(o.src.text, o.area.value)) { this.close(false); return; }
    o.saving = true;
    const buttons = [...o.box.querySelectorAll("button")];
    buttons.forEach((b) => { b.disabled = true; });
    try {
      await this.ctx.api.post("/api/reviewer/edits", saveBody(o.itemId, o.pid, o.src,
                                                              o.area.value));
    } catch (e) {
      o.saving = false;
      buttons.forEach((b) => { b.disabled = false; });
      this.ctx.toast(e.status === 409 && e.detail ? e.detail : e.message);
      return;
    }
    this.forget(o);
    o.area.value = "";
    // As the thread panel's save: no "leave page?" prompt for a reload this code caused.
    this.ctx.panel.navigatingAfterWrite = true;
    window.location.reload();
  }

  keep() {
    const o = this.open;
    const key = draftKey(this.ctx.storageKey, o.address, o.pid);
    try {
      if (unchanged(o.src.text, o.area.value)) {
        sessionStorage.removeItem(key);
      } else {
        sessionStorage.setItem(key, JSON.stringify({ address: o.address, itemId: o.itemId,
                                                     pid: o.pid, src: o.src,
                                                     text: o.area.value }));
      }
    } catch (e) { /* storage unavailable: the text just will not survive a reload */ }
  }

  forget(o) {
    try { sessionStorage.removeItem(draftKey(this.ctx.storageKey, o.address, o.pid)); }
    catch (e) { /* storage unavailable */ }
  }

  /* Reopen a kept draft (at most one: one editor at a time) for an item on this page. It saves
     against the source it was typed on, so a source changed since is a 409, never an
     overwrite. */
  restore() {
    const prefix = this.ctx.storageKey("edit:");
    let keys = [];
    try {
      for (let i = 0; i < sessionStorage.length; i++) {
        const k = sessionStorage.key(i);
        if (k && k.startsWith(prefix)) keys.push(k);
      }
    } catch (e) { keys = []; }
    for (const key of keys) {
      let saved = null;
      try { saved = JSON.parse(sessionStorage.getItem(key)); } catch (e) { continue; }
      if (!saved || !saved.src || typeof saved.text !== "string") continue;
      if (!this.view.section(saved.address)) continue;
      this.openEditor({ address: saved.address, itemId: saved.itemId, pid: saved.pid,
                        src: saved.src, text: saved.text, restored: true });
      if (this.open) return;
    }
  }
}
