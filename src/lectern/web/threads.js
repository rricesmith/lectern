/* The shared thread panel, used by every module.

   An independently scrolling list of thread cards, grouped by item, in document order. Click
   a highlight and the panel scrolls its card to the centre and flashes it; click a card and
   the view's pane scrolls to its highlight (or to the paragraph or item it names) and
   flashes that. Scrolling is always an explicit scroll of the other pane, never the
   browser's scroll-element-into-view call (which scrolls every ancestor, the window
   included), and nothing scrolls on its own while reading. Cards whose highlight is visible get an in-view marker. */
import { toast } from "./api.js";
import { NO_POSITION, blockLabel, compareSortKeys, defaultHeader, quoteIn } from "./anchors.js";
import { diff, render as renderDiff } from "./diff.js";
import { appendInline } from "./inline.js";
import { wrapRange } from "./text.js";

/* The scrollTop that centres targetRect in a scroll container; both rects viewport-relative
   {top, height}. A target taller than the container is top-aligned. Clamped at 0; the browser
   clamps the maximum. */
export function centerScrollTop(containerRect, scrollTop, targetRect) {
  const slack = Math.max(0, (containerRect.height - targetRect.height) / 2);
  return Math.max(0, scrollTop + (targetRect.top - containerRect.top) - slack);
}

/* The nearest ancestor that actually scrolls vertically, or null (then the window does:
   the narrow one-column layout). */
export function scrollParent(el) {
  for (let p = el && el.parentElement; p; p = p.parentElement) {
    const overflow = getComputedStyle(p).overflowY;
    if (/(auto|scroll)/.test(overflow) && p.scrollHeight > p.clientHeight) return p;
  }
  return null;
}

export function scrollToCenter(el) {
  if (!el) return;
  const pane = scrollParent(el);
  const r = el.getBoundingClientRect();
  if (pane) {
    pane.scrollTo({ top: centerScrollTop(pane.getBoundingClientRect(), pane.scrollTop, r),
                    behavior: "smooth" });
  } else {
    window.scrollTo({ top: centerScrollTop({ top: 0, height: window.innerHeight },
                                           window.scrollY, r),
                      behavior: "smooth" });
  }
}

const flashTimers = new WeakMap();

/* Restart the flash animation (remove, force reflow, add). The class outlives the 1.2 s
   animation by a small margin. `extra`, a class flashed with it ("best-guess": the target is
   only the best guess at where a thread's text went), lasts as long. */
export function flash(el, extra) {
  if (!el) return;
  el.classList.remove("flash", "best-guess");
  void el.offsetWidth;
  el.classList.add("flash");
  if (extra) el.classList.add(extra);
  clearTimeout(flashTimers.get(el));
  flashTimers.set(el, setTimeout(() => el.classList.remove("flash", "best-guess"), 1300));
}

/* What a card says, after its header, about where its text went: null when it was found. */
export function cardNote(status, anchor) {
  if (status === "orphan") {
    return "text not found" + (anchor.pid ? " (was in " + blockLabel(anchor.pid) + ")" : "");
  }
  if (status === "approximate") {
    return typeof anchor.snapshot === "string" || typeof anchor.seen === "string"
      ? "text changed, best guess" : "placed by paragraph number";
  }
  if (status === "changed") return "commented text was edited";
  return null;
}

function byThreadId(id) {
  return '[data-thread-id="' + CSS.escape(id) + '"]';
}

export class ThreadPanel {
  constructor(root, button) {
    this.root = root;
    this.button = button;
    this.view = null;
    this.ctx = null;
    this.keys = new WeakMap();      // card -> [ordinal, offset]
    this.targets = new Map();       // address -> {address, file, sha}
    this.pending = null;            // comment target under the Comment button
    this.pendingRange = null;
    this.observer = null;
    // Set immediately before a successful save's location.reload(); shell.js's beforeunload
    // handler checks this first so the confirmation dialog a reload would otherwise trigger
    // (the draft/reply text is still in the DOM at that instant -- see save() below) never
    // opens for a navigation this code itself just caused.
    this.navigatingAfterWrite = false;
    this.wireGlobal();
  }

  /* ------------------------------------------------------------------ rendering */

  async show(view, route, ctx) {
    this.view = view;
    this.ctx = ctx;
    this.pending = null;
    this.hideButton();
    if (this.observer) { this.observer.disconnect(); this.observer = null; }
    this.root.replaceChildren();
    const targets = view.threadTargets ? view.threadTargets(route) : [];
    this.root.hidden = targets.length === 0;
    if (!targets.length) return;
    const query = targets.map((t) => "target=" + encodeURIComponent(t.address)).join("&");
    const data = await ctx.api.get("/api/threads?" + query);
    this.targets = new Map(data.targets.map((t) => [t.address, t]));
    const groups = new Map();
    for (const t of targets) {
      const group = document.createElement("section");
      group.className = "thread-group";
      group.dataset.address = t.address;
      const title = document.createElement("h3");
      title.className = "thread-group-title";
      title.textContent = t.title;
      group.appendChild(title);
      this.root.appendChild(group);
      groups.set(t.address, group);
    }
    for (const thread of data.threads) {
      const group = groups.get(thread.address);
      if (!group) continue;
      const card = this.renderCard(thread);
      group.appendChild(card);
      this.attach(card, thread);
    }
    // A view's own cards (the reviewer's edit cards): {el, key, closed}, sorted with the
    // threads; a closed card waits behind a "show <closed>" toggle, as a resolved thread does.
    groups.forEach((group, address) => {
      for (const c of (view.panelCards ? view.panelCards(address) : null) || []) {
        if (c.closed) c.el.dataset.closed = c.closed;
        group.appendChild(c.el);
        this.keys.set(c.el, c.key || NO_POSITION.slice());
      }
    });
    groups.forEach((group) => { this.sortGroup(group); this.wireResolvedToggle(group); });
    this.observeInView();
    this.restoreUnsaved(targets);
  }

  renderCard(thread) {
    const card = document.createElement("article");
    card.className = "thread";
    if (thread.state === "resolved") card.classList.add("resolved");
    if (thread.archived) card.classList.add("archived");
    card.dataset.threadId = thread.thread_id;
    card.dataset.address = thread.address;
    card.dataset.anchor = JSON.stringify(thread.anchor || {});
    const head = document.createElement("header");
    head.className = "thread-head";
    head.textContent = thread.header;
    card.appendChild(head);
    const people = (this.ctx.project && this.ctx.project.people) || [];
    for (const entry of thread.entries) {
      const div = document.createElement("div");
      const person = people.find((p) => p.key === entry.speaker);
      div.className = "entry";
      div.dataset.speaker = entry.speaker;
      div.dataset.role = person ? person.role : "";
      const who = document.createElement("b");
      who.textContent = entry.speaker;
      div.append(who, " ");
      appendInline(div, entry.text);
      card.appendChild(div);
    }
    if (thread.waiting_on && thread.waiting_on.length) {
      const waiting = document.createElement("div");
      waiting.className = "waiting";
      waiting.textContent = "waiting on " + thread.waiting_on.join(", ");
      card.appendChild(waiting);
    }
    // Archived threads are read-only: no actions at all (the server refuses them too).
    if (!thread.archived) card.appendChild(this.renderActions(card, thread));
    return card;
  }

  renderActions(card, thread) {
    const actions = document.createElement("div");
    actions.className = "thread-actions";
    const button = (cls, label) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = cls;
      b.textContent = label;
      actions.appendChild(b);
      return b;
    };
    const reply = button("reply", "Reply");
    const approve = button("approve", "Approve");
    const reject = button("reject", "Reject");
    const send = (verdict) => {
      const box = card.querySelector(".reply-box textarea");
      const text = box ? box.value.trim() : "";
      if (!verdict && !text) return;
      const target = this.targets.get(thread.address);
      this.save(card, "/api/threads/entries", {
        thread_id: thread.thread_id, text: text, verdict: verdict,
        sha: target ? target.sha : thread.sha,
      }, () => this.clearReplyStorage(thread.thread_id));
    };
    reply.addEventListener("click", () => {
      if (card.querySelector(".reply-box")) return send(null);
      const area = this.openReplyBox(card, thread);
      area.focus();
    });
    approve.addEventListener("click", () => send("approved"));
    reject.addEventListener("click", () => send("rejected"));
    return actions;
  }

  /* Build a reply box (shared by a fresh "Reply" click and restoreUnsaved()'s replay of a
     typed-but-unsaved reply after a reload). `thread` is either the real thread object (a fresh
     "Reply" click) or, when restoring, {thread_id, address, header} built from the card's
     current data -- both give saveReplyStorage the header the reply is CURRENTLY attached to,
     which restoreUnsaved compares against the header a stored reply was typed under (see there
     for why: ids get reused across a hand-archive, headers do not). Every keystroke is
     persisted; a successful send() clears it (see the `send` closure above); Cancel clears it
     and removes the box without sending anything. */
  openReplyBox(card, thread, initialText) {
    const box = document.createElement("div");
    box.className = "reply-box";
    const area = document.createElement("textarea");
    area.placeholder = "your reply";
    if (initialText) area.value = initialText;
    area.addEventListener("input", () =>
      this.saveReplyStorage(thread.thread_id, thread.address, thread.header, area.value));
    const actions = document.createElement("div");
    actions.className = "thread-actions";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "cancel";
    cancel.textContent = "Cancel";
    cancel.addEventListener("click", () => {
      this.clearReplyStorage(thread.thread_id);
      box.remove();
    });
    actions.appendChild(cancel);
    box.append(area, actions);
    card.insertBefore(box, card.querySelector(".thread-actions"));
    return area;
  }

  /* onSuccess (if given) runs right before the reload -- callers use it to clear this write's
     sessionStorage entry now that it is safely on disk.

     A 409 on a *create* (a new thread, POST /api/threads) is refreshed and retried once: the
     only thing that can have gone stale is the target's sha, and re-reading it costs nothing
     the user would notice. A reply (POST /api/threads/entries) is never auto-retried -- its
     thread_id/index can have shifted (e.g. threads archived by hand renumbers them), so a
     silent retry could post to the wrong thread; the typed text stays safe in sessionStorage
     (openReplyBox's input listener) for the person to retry by hand after a reload.

     `card` is the thread/draft card the write belongs to. Every button on it except Cancel is
     disabled for the duration of the request (re-enabled on failure; a successful write reloads
     the page anyway) -- a real double-click on Save, or a stray click on Reply/Approve/Reject
     while a write for the same card is already in flight, must produce exactly one POST. If the
     card's buttons are already disabled, a write for it is already underway and this call is a
     no-op. */
  async save(card, path, body, onSuccess) {
    const buttons = [...card.querySelectorAll("button:not(.cancel)")];
    if (buttons.some((b) => b.disabled)) return;
    buttons.forEach((b) => { b.disabled = true; });
    let retried = false;
    for (;;) {
      try {
        await this.ctx.api.post(path, body);
        break;
      } catch (e) {
        if (path === "/api/threads" && e.status === 409 && !retried) {
          retried = true;
          const sha = await this.refreshSha(body.target);
          if (sha !== null) { body = Object.assign({}, body, { sha: sha }); continue; }
        }
        buttons.forEach((b) => { b.disabled = false; });
        toast(e.message);
        return;
      }
    }
    if (onSuccess) onSuccess();
    // The card's typed text no longer matters -- it is safely on disk -- but it is still
    // sitting in the DOM at this exact instant, and shell.js's beforeunload handler runs
    // synchronously as part of the reload() call below, before this script actually unloads.
    // Without clearing it (and without the flag beneath it), that handler would see "unsaved"
    // text and throw up a confirmation dialog for a navigation this code itself just caused --
    // answering it either way is wrong (Stay leaves the draft primed to double-post on a second
    // Save; even Leave is a needless prompt for a write that already succeeded). Belt and
    // braces: clear the text AND set the flag.
    card.querySelectorAll("textarea").forEach((t) => { t.value = ""; });
    this.navigatingAfterWrite = true;
    // Reload so the page shows exactly what is on disk; pane positions are restored.
    window.location.reload();
  }

  /* Re-read one target's current sha (used only by the create-409 retry above). null on any
     failure -- the caller then falls back to reporting the original 409. */
  async refreshSha(address) {
    try {
      const data = await this.ctx.api.get("/api/threads?target=" + encodeURIComponent(address));
      const info = (data.targets || [])[0];
      if (info) this.targets.set(address, info);
      return info ? info.sha : null;
    } catch (e) {
      return null;
    }
  }

  /* Locate an anchored thread: paint its highlight (dashed when the commented words were
     edited), say on the card when its text could not be found for certain, offer "Show
     changes" when its block's text differs from the snapshot, and record its document-order
     key (the block it resolves to). Threads without an anchor sort last. */
  attach(card, thread) {
    const anchor = thread.anchor || {};
    let loc = null;
    if (anchor.quote || anchor.pid) {
      loc = this.view.locate ? this.view.locate(anchor, thread.address) : null;
      const status = loc ? loc.status : null;
      const note = cardNote(status, anchor);
      if (note) {
        // On the header too, which shows it after its text (theme.css): the header's own text
        // stays the thread's header, which restoring an unsent reply matches on.
        card.dataset.note = note;
        card.querySelector(".thread-head").dataset.note = note;
      }
      if (status === "orphan") card.classList.add("orphan");
      if (status === "approximate") card.classList.add("best-guess");
      if (loc && loc.range) this.paint(loc.range, card, status === "changed");
      if (loc && typeof anchor.snapshot === "string" && typeof loc.text === "string" &&
          loc.text !== anchor.snapshot) {
        this.offerChanges(card, anchor, loc.text, status === "approximate");
      }
    }
    this.keys.set(card, this.view.orderKey ? this.view.orderKey(thread, loc)
                                           : NO_POSITION.slice());
  }

  /* A "Show changes" toggle under the card's header, opening the block's text as a word diff
     from the snapshot to now, the commented passage underlined. */
  offerChanges(card, anchor, current, bestGuess) {
    const row = document.createElement("div");
    row.className = "thread-changes";
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "show-changes";
    toggle.textContent = "Show changes";
    toggle.setAttribute("aria-expanded", "false");
    row.appendChild(toggle);
    let panel = null;
    toggle.addEventListener("click", () => {
      if (panel) {
        panel.remove();
        panel = null;
      } else {
        panel = document.createElement("div");
        panel.className = "changes";
        const legend = document.createElement("div");
        legend.className = "changes-legend";
        const del = document.createElement("del");
        del.className = "diff-del";
        del.textContent = "removed";
        const ins = document.createElement("ins");
        ins.className = "diff-ins";
        ins.textContent = "added";
        legend.append(del, " ", ins, " since the comment" +
                      (bestGuess ? ", against the best guess" : ""));
        const body = document.createElement("div");
        body.className = "changes-text";
        const at = quoteIn(anchor.snapshot, anchor);
        body.appendChild(renderDiff(diff(anchor.snapshot, current),
                                    { mark: at ? [at.start, at.end] : null }));
        panel.append(legend, body);
        row.appendChild(panel);
      }
      toggle.textContent = panel ? "Hide changes" : "Show changes";
      toggle.setAttribute("aria-expanded", panel ? "true" : "false");
    });
    card.querySelector(".thread-head").after(row);
  }

  /* A highlight is one span, or several when the text runs over several bullets or cells. */
  paint(range, card, dashed) {
    const closed = card.classList.contains("resolved") || card.classList.contains("archived");
    return wrapRange(range, () => {
      const span = document.createElement("span");
      span.className = "hl" + (closed ? " resolved" : "") + (dashed ? " changed" : "");
      span.dataset.threadId = card.dataset.threadId;
      return span;
    });
  }

  keyOf(card) {
    return this.keys.get(card) || NO_POSITION;
  }

  /* Re-append cards in document order; the title and toggle stay first. The sort is stable,
     so equal keys keep file order. */
  sortGroup(group) {
    const cards = [...group.querySelectorAll(":scope > .thread")];
    cards.sort((a, b) => compareSortKeys(this.keyOf(a), this.keyOf(b)));
    cards.forEach((c) => group.appendChild(c));
  }

  /* Resolved and archived cards start hidden, with their highlights, behind one toggle per
     group, and a view's closed cards behind one toggle per kind ("show reviewed (2)"). Each
     toggle names its kind in data-for. */
  wireResolvedToggle(group) {
    const kinds = new Map([["resolved", [...group.querySelectorAll(
      ":scope > .thread.resolved, :scope > .thread.archived")]]]);
    for (const card of group.querySelectorAll(":scope > .thread[data-closed]")) {
      if (!kinds.has(card.dataset.closed)) kinds.set(card.dataset.closed, []);
      kinds.get(card.dataset.closed).push(card);
    }
    let after = group.querySelector(".thread-group-title");
    kinds.forEach((hidden, kind) => {
      if (!hidden.length) return;
      hidden.forEach((t) => this.setHidden(t, true));
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "show-resolved";
      toggle.dataset.for = kind;
      let shown = false;
      const label = () => (shown ? "hide " : "show ") + kind + " (" + hidden.length + ")";
      toggle.textContent = label();
      toggle.addEventListener("click", () => {
        shown = !shown;
        hidden.forEach((t) => this.setHidden(t, !shown));
        toggle.textContent = label();
      });
      group.insertBefore(toggle, after ? after.nextSibling : group.firstChild);
      after = toggle;
    });
  }

  /* Hide or show a card together with its highlights: text whose thread is hidden reads as
     plain text. The span stays, as `hl-off` instead of `hl`, so it neither looks nor clicks
     like a highlight, and a click or hover inside it reaches a shown highlight around it. */
  setHidden(card, hidden) {
    card.hidden = hidden;
    card.classList.toggle("collapsed", hidden);
    this.hlFor(card).forEach((h) => {
      h.classList.toggle("hl", !hidden);
      h.classList.toggle("hl-off", hidden);
      if (hidden) h.classList.remove("focus", "flash");
    });
  }

  /* The toggle a hidden card waits behind. */
  toggleFor(card) {
    const kind = card.dataset.closed || "resolved";
    return card.parentNode &&
      card.parentNode.querySelector('.show-resolved[data-for="' + CSS.escape(kind) + '"]');
  }

  /* A card whose highlight intersects the viewport gets .in-view. root null (the viewport)
     works in both layouts: IntersectionObserver clips by every scrolling ancestor. */
  observeInView() {
    if (typeof IntersectionObserver === "undefined") return;
    const visible = new Set();
    this.observer = new IntersectionObserver((entries) => {
      const touched = new Set();
      for (const e of entries) {
        if (e.isIntersecting) visible.add(e.target); else visible.delete(e.target);
        const card = this.cardFor(e.target);
        if (card) touched.add(card);
      }
      touched.forEach((card) => {
        card.classList.toggle("in-view", this.hlFor(card).some((h) => visible.has(h)));
      });
    });
    document.querySelectorAll(".hl, .hl-off").forEach((h) => this.observer.observe(h));
  }

  cardFor(hl) {
    return this.root.querySelector(".thread" + byThreadId(hl.dataset.threadId || ""));
  }

  /* A card's highlights, whether shown or hidden with it. */
  hlFor(card) {
    return [...document.querySelectorAll(
      ":is(.hl, .hl-off)" + byThreadId(card.dataset.threadId || ""))];
  }

  /* ------------------------------------------------------------------ click sync */

  /* Highlight -> card. A card still hidden behind its group's toggle is shown first. */
  focusCard(card) {
    if (!card) return;
    if (card.hidden) {
      const toggle = this.toggleFor(card);
      if (toggle) toggle.click();
    }
    scrollToCenter(card);
    flash(card);
  }

  /* Card -> view. Target, in order: the card's highlight; else what the view locates for its
     anchor (the pid's block for paragraph-level or orphaned threads, else the item head). A
     collapsed item is revealed first. Keyboard focus follows to the view's main pane. */
  focusInView(card) {
    const address = card.dataset.address;
    if (this.view && this.view.reveal) this.view.reveal(address);
    const primary = document.querySelector("[data-primary-pane]");
    const hls = this.hlFor(card);
    if (hls.length) {
      scrollToCenter(hls[0]);
      hls.forEach(flash);
      if (primary) primary.focus({ preventScroll: true });
      return;
    }
    let anchor = {};
    try { anchor = JSON.parse(card.dataset.anchor || "{}") || {}; } catch (e) { anchor = {}; }
    const loc = this.view && this.view.locate ? this.view.locate(anchor, address) : null;
    if (!loc || !loc.target) return;
    scrollToCenter(loc.target);
    flash(loc.target, loc.status === "approximate" ? "best-guess" : null);
    if (primary) primary.focus({ preventScroll: true });
  }

  /* ------------------------------------------------------------------ new comments */

  hideButton() {
    this.button.hidden = true;
  }

  /* position:fixed, so placed in viewport coordinates from the selection's rect and
     re-placed whenever anything scrolls or the window resizes. */
  placeButton() {
    if (this.button.hidden || !this.pendingRange) return;
    const r = this.pendingRange.getBoundingClientRect();
    this.button.style.top = (r.bottom + 6) + "px";
    this.button.style.left = r.left + "px";
  }

  hasTypedDraft() {
    const draft = this.root.querySelector(".thread.draft");
    return !!(draft && draft.querySelector("textarea").value.trim());
  }

  hasTypedReplies() {
    return [...this.root.querySelectorAll(".reply-box textarea")].some((t) => t.value.trim());
  }

  /* -------------------------------------------------------- unsaved-text persistence
     A draft or reply box's typed text must survive a 409, a reload, or navigating away and
     back (it is never silently discarded): every keystroke is written to sessionStorage
     (per tab, exactly like the pane-position save in shell.js) and restoreUnsaved() replays
     it after the next render. Cleared on a successful save or an explicit Cancel. */

  draftKey(address, anchor) {
    return this.ctx.storageKey("draft:" + address + ":" + JSON.stringify(anchor || {}));
  }

  replyKey(threadId) {
    return this.ctx.storageKey("reply:" + threadId);
  }

  saveDraftStorage(address, anchor, text) {
    try {
      if (text.trim()) {
        sessionStorage.setItem(this.draftKey(address, anchor),
                               JSON.stringify({ address: address, anchor: anchor, text: text }));
      } else {
        sessionStorage.removeItem(this.draftKey(address, anchor));
      }
    } catch (e) { /* storage unavailable: the draft just will not survive a reload */ }
  }

  clearDraftStorage(address, anchor) {
    try { sessionStorage.removeItem(this.draftKey(address, anchor)); } catch (e) { /* n/a */ }
  }

  /* Stores {address, header, text}, not just text: restoreUnsaved() needs the thread's header
     AT THE TIME OF TYPING to tell "the id this was saved under still names the same thread"
     apart from "a hand-archive shifted ids and this id now names something else" (ids are
     reused; headers are not). */
  saveReplyStorage(threadId, address, header, text) {
    try {
      if (text.trim()) {
        sessionStorage.setItem(this.replyKey(threadId),
                               JSON.stringify({ address: address, header: header, text: text }));
      } else {
        sessionStorage.removeItem(this.replyKey(threadId));
      }
    } catch (e) { /* storage unavailable: the reply just will not survive a reload */ }
  }

  clearReplyStorage(threadId) {
    try { sessionStorage.removeItem(this.replyKey(threadId)); } catch (e) { /* n/a */ }
  }

  /* Every sessionStorage key this tab owns that starts with `prefix`. Scanning is the only
     way to find a draft/reply entry when the address/thread_id it was saved under is not
     known in advance (e.g. right after a reload, before anything has rendered). */
  scanStorage(prefix) {
    const out = [];
    try {
      for (let i = 0; i < sessionStorage.length; i++) {
        const k = sessionStorage.key(i);
        if (k && k.startsWith(prefix)) out.push(k);
      }
    } catch (e) { /* storage unavailable */ }
    return out;
  }

  /* Reopen a still-unsaved draft (at most one) and any still-unsaved reply boxes, but only
     for addresses/threads actually present in this render -- one for a different item is
     left in storage untouched until that item is shown again (navigating away and back). */
  restoreUnsaved(targets) {
    const addresses = new Set(targets.map((t) => t.address));
    const draftPrefix = this.ctx.storageKey("draft:");
    for (const key of this.scanStorage(draftPrefix)) {
      let saved = null;
      try { saved = JSON.parse(sessionStorage.getItem(key)); } catch (e) { continue; }
      if (!saved || !saved.text || !addresses.has(saved.address)) continue;
      const loc = this.view.locate ? this.view.locate(saved.anchor || {}, saved.address) : null;
      const orderKey = this.view.orderKey
        ? this.view.orderKey({ address: saved.address, anchor: saved.anchor }, loc)
        : NO_POSITION.slice();
      this.openDraft({ address: saved.address, anchor: saved.anchor, key: orderKey });
      const draft = this.root.querySelector(".thread.draft");
      if (draft) draft.querySelector("textarea").value = saved.text;
      break;   // at most one draft can ever be open
    }
    const replyPrefix = this.ctx.storageKey("reply:");
    for (const key of this.scanStorage(replyPrefix)) {
      const threadId = key.slice(replyPrefix.length);
      let saved = null;
      try { saved = JSON.parse(sessionStorage.getItem(key)); } catch (e) { continue; }
      // Same scoping as the draft loop above: a reply for an address not even shown right now
      // is left untouched in storage (resolved next time that item is viewed), not flagged
      // unsent on an unrelated page.
      if (!saved || !saved.text || !saved.text.trim() || !addresses.has(saved.address)) continue;
      const card = this.root.querySelector(".thread" + byThreadId(threadId));
      const currentHeader = card ? card.querySelector(".thread-head").textContent : null;
      // Restore into the card at this id only if it is STILL the same thread (same header):
      // a hand-archive reuses ids for a different thread, and this text must never land on it.
      if (card && !card.querySelector(".reply-box") && currentHeader === saved.header) {
        if (card.hidden) {
          const toggle = this.toggleFor(card);
          if (toggle) toggle.click();
        }
        this.openReplyBox(card, { thread_id: threadId, address: card.dataset.address,
                                  header: currentHeader }, saved.text);
      } else {
        this.renderUnsentReply(threadId, saved);
      }
    }
  }

  /* A reply whose thread could not be found again (the id was reused by archiving, or the
     thread is gone from this render entirely) is never silently dropped or posted to the wrong
     card: it stays in storage and shows here, with the text visible, until Copied/Discarded. */
  renderUnsentReply(threadId, saved) {
    const div = document.createElement("div");
    div.className = "unsent-reply";
    div.dataset.threadId = threadId;
    const label = document.createElement("div");
    label.className = "unsent-reply-label";
    label.textContent = "Unsent reply — its thread could not be found after reloading:";
    const pre = document.createElement("pre");
    pre.className = "unsent-reply-text";
    pre.textContent = saved.text;
    const actions = document.createElement("div");
    actions.className = "thread-actions";
    const copy = document.createElement("button");
    copy.type = "button";
    copy.textContent = "Copy";
    copy.addEventListener("click", () => {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(saved.text).catch(() => {});
      }
    });
    const discard = document.createElement("button");
    discard.type = "button";
    discard.textContent = "Discard";
    discard.addEventListener("click", () => {
      this.clearReplyStorage(threadId);
      div.remove();
    });
    actions.append(copy, discard);
    div.append(label, pre, actions);
    this.root.insertBefore(div, this.root.firstChild);
  }

  /* Open a draft card for target {address, anchor, key}. The target is captured now: later
     selections must not retarget an open draft. At most one draft exists, and a draft with
     typed text is never discarded. */
  openDraft(target) {
    if (!target) return;
    const group = this.root.querySelector('.thread-group[data-address="' + CSS.escape(target.address) + '"]');
    if (!group) { toast("Comments are not available for this item."); return; }
    const existing = this.root.querySelector(".thread.draft");
    if (existing) {
      if (existing.querySelector("textarea").value.trim()) {
        toast("Finish or cancel the open comment first.");
        return;
      }
      existing.remove();
    }
    const header = defaultHeader(target.anchor);
    const card = document.createElement("article");
    card.className = "thread draft";
    card.dataset.address = target.address;
    card.dataset.targetPid = (target.anchor && target.anchor.pid) || "";
    card.innerHTML =
      '<header class="thread-head"></header>' +
      '<div class="reply-box"><textarea placeholder="your comment"></textarea>' +
      '<div class="thread-actions"><button type="button" class="save">Save</button>' +
      '<button type="button" class="cancel">Cancel</button></div></div>';
    card.querySelector(".thread-head").textContent = header;
    // Insert at the selection's document-order position among all cards, hidden ones too.
    const key = target.key || NO_POSITION;
    this.keys.set(card, key);
    let next = null;
    for (const c of group.querySelectorAll(":scope > .thread")) {
      if (compareSortKeys(this.keyOf(c), key) > 0) { next = c; break; }
    }
    group.insertBefore(card, next);
    scrollToCenter(card);
    card.querySelector("textarea").focus({ preventScroll: true });
    card.querySelector("textarea").addEventListener("input", (ev) => {
      this.saveDraftStorage(target.address, target.anchor, ev.target.value);
    });
    card.querySelector(".cancel").addEventListener("click", () => {
      this.clearDraftStorage(target.address, target.anchor);
      card.remove();
    });
    card.querySelector(".save").addEventListener("click", () => {
      const text = card.querySelector("textarea").value.trim();
      if (!text) return;
      const info = this.targets.get(target.address);
      this.save(card, "/api/threads", {
        target: target.address, anchor: target.anchor, header: header, text: text,
        sha: info ? info.sha : "",
      }, () => this.clearDraftStorage(target.address, target.anchor));
    });
  }

  /* ------------------------------------------------------------------ global events */

  wireGlobal() {
    document.addEventListener("mouseup", () => {
      const s = this.view && this.view.selectionAnchor ? this.view.selectionAnchor() : null;
      if (!s) { this.hideButton(); return; }
      this.pending = s.target;
      this.pendingRange = s.range;
      this.button.hidden = false;
      this.placeButton();
    });
    // preventDefault on the button's own mousedown keeps the text selection alive: without
    // it a real click collapses the selection before 'click' fires.
    this.button.addEventListener("mousedown", (ev) => ev.preventDefault());
    this.button.addEventListener("click", () => {
      this.hideButton();
      this.openDraft(this.pending);
    });
    document.addEventListener("scroll", () => this.placeButton(), { capture: true, passive: true });
    window.addEventListener("resize", () => this.placeButton());

    document.addEventListener("click", (ev) => {
      // Buttons, text fields and links keep their own meaning, and a click that ends a
      // drag-selection is reading, not navigating.
      if (ev.target.closest("button, textarea, input, a")) return;
      const sel = window.getSelection();
      if (sel && !sel.isCollapsed) return;
      const hl = ev.target.closest(".hl");
      if (hl) { this.focusCard(this.cardFor(hl)); return; }
      const card = ev.target.closest(".thread");
      if (!card || card.classList.contains("draft") || !this.root.contains(card)) return;
      this.focusInView(card);
    });

    document.addEventListener("mouseover", (ev) => {
      const hl = ev.target.closest(".hl");
      if (hl) { const card = this.cardFor(hl); if (card) card.classList.add("focus"); }
      const card = ev.target.closest(".thread");
      if (card) this.hlFor(card).forEach((h) => h.classList.add("focus"));
    });
    document.addEventListener("mouseout", (ev) => {
      const hl = ev.target.closest(".hl");
      if (hl) { const card = this.cardFor(hl); if (card) card.classList.remove("focus"); }
      const card = ev.target.closest(".thread");
      if (card) this.hlFor(card).forEach((h) => h.classList.remove("focus"));
    });
  }
}
