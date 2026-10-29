/* The home page (core). The first card is drawn full width; below it, a grid of the status
   panel ("Who owes what", one column per person) and the remaining cards. Cards come from
   GET /api/home in nav order. A module whose view.js exports homeCard(el, card, ctx) draws
   its own card and may return thread-panel hooks {threadTargets, locate, orderKey,
   selectionAnchor, reveal}; this view merges them, so such a card keeps anchored comments and
   click-sync here too. Any other card is drawn from its generic `rows`.

   A module's owes()/home_card() can fail server-side; such a card arrives as
   {module, title, error} and is rendered as a generic error card, no import attempted (decision
   2 of checkpoint 2026-09-26-a). A module's own homeCard() can also throw client-side after a
   successful home_card(); that is caught in runHomeCard() and the error is shown inside the
   card the module had already started drawing. Either way the rest of the home page renders. */
import { NO_POSITION } from "./anchors.js";

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

const BADGE_TITLES = { "open-threads": "open threads", "pending-decisions": "decisions to make",
                       notes: "notes", "unreviewed-edits": "unreviewed edits" };

function badgeEls(badges) {
  return (badges || []).filter((b) => b.count).map((b) => {
    const span = h("span", "count", String(b.count));
    span.dataset.kind = b.kind;
    span.title = BADGE_TITLES[b.kind] || b.kind;
    return span;
  });
}

/* The generic card: a title and one linked row per item. */
export function renderRows(el, card, ctx) {
  el.appendChild(h("h2", "card-title", card.title));
  const rows = card.rows || [];
  if (!rows.length) {
    el.appendChild(h("p", "card-empty", "Nothing here yet."));
    return;
  }
  const list = h("ul", "card-rows");
  for (const row of rows) {
    const li = h("li");
    const a = h("a", "row-label", row.label);
    a.href = ctx.link(row.address);
    li.appendChild(a);
    if (row.detail) li.appendChild(h("span", "row-detail", row.detail));
    li.append(...badgeEls(row.badges));
    list.appendChild(li);
  }
  el.appendChild(list);
}

/* "Who owes what": one column per person, each owed thing linking to its item. */
export function renderStatus(el, status, ctx) {
  el.appendChild(h("h2", "card-title", "Who owes what"));
  const cols = h("div", "owes-cols");
  for (const person of status.people) {
    const col = h("div", "owes-col");
    col.dataset.person = person.key;
    const head = h("h3", null, person.key + " ");
    head.appendChild(h("span", "owes-name", person.name + " · " + person.role));
    col.appendChild(head);
    if (!person.owes.length) {
      col.appendChild(h("p", "owes-none", "Nothing owed."));
    } else {
      const list = h("ul", "owes-list");
      for (const owe of person.owes) {
        const li = h("li");
        li.dataset.kind = owe.kind;
        if (owe.n !== undefined) li.dataset.n = String(owe.n);
        const a = h("a", null, owe.what);
        a.href = ctx.link(owe.address);
        li.appendChild(a);
        list.appendChild(li);
      }
      col.appendChild(list);
    }
    cols.appendChild(col);
  }
  el.appendChild(cols);
}

const home = {
  ctx: null,
  hooks: [],
  owner: new Map(),

  async render(el, route, ctx) {
    this.ctx = ctx;
    this.hooks = [];
    this.owner = new Map();
    const data = await ctx.api.get("/api/home");
    const page = h("div", "home");
    page.dataset.scrollKey = "home";
    page.dataset.primaryPane = "";
    page.tabIndex = -1;
    el.appendChild(page);
    const cards = data.cards || [];
    if (cards.length) {
      const main = h("section", "card home-main");
      page.appendChild(main);
      await this.renderCard(main, cards[0], ctx);
    }
    const grid = h("div", "home-grid");
    page.appendChild(grid);
    const status = h("section", "card status-card");
    renderStatus(status, data.status, ctx);
    grid.appendChild(status);
    for (const card of cards.slice(1)) {
      const section = h("section", "card");
      grid.appendChild(section);
      await this.renderCard(section, card, ctx);
    }
  },

  async renderCard(el, card, ctx) {
    el.dataset.module = card.module;
    if (card.error) {
      el.appendChild(h("h2", "card-title", card.title || card.module));
      el.appendChild(h("p", "card-error", card.error));
      return;
    }
    let mod = null;
    try {
      mod = await import("/modules/" + encodeURIComponent(card.module) + "/view.js");
    } catch (e) {
      mod = null;   // a module without a view: the generic card
    }
    if (mod && typeof mod.homeCard === "function") {
      const hooks = await this.runHomeCard(mod, el, card, ctx);
      if (hooks) this.hooks.push(hooks);
    } else {
      renderRows(el, card, ctx);
    }
  },

  /* Calls a module's own client-side homeCard(); on an exception, logs it and leaves an error
     message inside the card el (which may already carry whatever homeCard drew before it
     threw), instead of taking down the rest of the home page. */
  async runHomeCard(mod, el, card, ctx) {
    try {
      return await mod.homeCard(el, card, ctx);
    } catch (e) {
      console.error(e);
      el.appendChild(h("p", "card-error", String((e && e.message) || e)));
      return null;
    }
  },

  /* ------------------------------------------------ the view contract, merged over cards */

  threadTargets(route) {
    this.owner = new Map();
    const out = [];
    for (const hook of this.hooks) {
      if (!hook.threadTargets) continue;
      for (const target of hook.threadTargets(route)) {
        out.push(target);
        this.owner.set(target.address, hook);
      }
    }
    return out;
  },

  hookFor(address) {
    return this.owner.get(address) || null;
  },

  locate(anchor, address) {
    const hook = this.hookFor(address);
    return hook && hook.locate ? hook.locate(anchor, address) : null;
  },

  /* A draft restored after a reload is keyed with no address: the first card that orders
     threads orders it. */
  orderKey(thread, loc) {
    const hook = thread.address ? this.hookFor(thread.address)
                                : this.hooks.find((x) => x.orderKey) || null;
    return hook && hook.orderKey ? hook.orderKey(thread, loc) : NO_POSITION.slice();
  },

  selectionAnchor() {
    for (const hook of this.hooks) {
      const s = hook.selectionAnchor ? hook.selectionAnchor() : null;
      if (s) return s;
    }
    return null;
  },

  reveal(address) {
    const hook = this.hookFor(address);
    if (hook && hook.reveal) hook.reveal(address);
  },
};

export default home;
