/* The home page (core), from GET /api/home:

   - a row of tiles: one per person (what waits on them, by kind; the reviewer's reads
     "Waiting on you"), then one per module card that carries a `tile`, linking to the module;
   - on the left, "Your turn": what waits on the reviewer, with every other person folded
     below it; then Activity, every module's dated entries, newest first;
   - on the right, the module cards in nav order.

   An owed entry is a link to its item. When its module's view.js exports
   oweActions(li, owe, ctx), that adds controls to the entry (the checkpoints' Approve and
   Reject on a decision). A module whose view.js exports homeCard(el, card, ctx) draws its own
   card and may return thread-panel hooks {threadTargets, locate, orderKey, selectionAnchor,
   reveal}; this view merges them, so such a card keeps anchored comments and click-sync here
   too. Any other card is drawn from its generic `rows`.

   A module's owes()/home_card()/activity() can fail server-side; such a card arrives as
   {module, title, error} and is drawn as an error card with no import attempted, and failed
   activity as one entry of kind "error". A module's own homeCard() or oweActions() can also
   throw client-side; that is caught and shown in place. Either way the rest of the page
   renders. */
import { NO_POSITION } from "./anchors.js";

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

const BADGE_TITLES = { "open-threads": "open threads", "pending-decisions": "decisions to make",
                       notes: "notes", "unreviewed-edits": "unreviewed edits",
                       stale: "stale", "stale-run": "made by a stale run" };

/* What each kind of owed entry is called on a person's tile: [one, many]. */
const OWE_NOUNS = { threads: ["thread", "threads"], decide: ["decision", "decisions"],
                    apply: ["to apply", "to apply"], declared: ["task", "tasks"],
                    edits: ["edit to review", "edits to review"],
                    "check-run": ["run to check", "runs to check"],
                    "approve-check": ["check to approve", "checks to approve"] };

/* A glyph per kind of owed entry; a kind not listed gets a dot. */
const OWE_ICONS = { threads: "\u{1F4AC}", decide: "?", apply: "\u2713", declared: "\u2022",
                    edits: "\u270E", "check-run": "!", "approve-check": "?" };

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                "Dec"];

function badgeEls(badges) {
  return (badges || []).filter((b) => b.count).map((b) => {
    const span = h("span", "count", String(b.count));
    span.dataset.kind = b.kind;
    span.title = BADGE_TITLES[b.kind] || b.kind;
    return span;
  });
}

/* "2026-01-12" (or with a time after it) -> "12 Jan 2026"; anything else as it is. */
export function formatDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  if (!m || +m[2] < 1 || +m[2] > 12) return iso || "";
  return String(+m[3]) + " " + MONTHS[+m[2] - 1] + " " + m[1];
}

/* How many things an owed entry stands for: a threads entry counts its threads. */
function oweCount(owe) {
  return typeof owe.count === "number" && owe.count > 0 ? owe.count : 1;
}

/* A person's tile: the number of things waiting on them and a breakdown by kind. */
export function personTile(person, you) {
  const counts = new Map();
  let total = 0;
  for (const owe of person.owes) {
    const n = oweCount(owe);
    total += n;
    counts.set(owe.kind, (counts.get(owe.kind) || 0) + n);
  }
  const parts = [...counts].map(([kind, n]) => {
    const noun = OWE_NOUNS[kind] || [kind, kind];
    return n + " " + noun[n === 1 ? 0 : 1];
  });
  return { label: person.key === you ? "Waiting on you" : "Waiting on " + person.name,
           value: String(total), detail: parts.join(" \u00B7 ") || "nothing" };
}

function tileEl(tile, href) {
  const el = h(href ? "a" : "div", "card tile");
  if (href) el.href = href;
  el.append(h("span", "tile-label", tile.label), h("span", "tile-value", tile.value),
            h("span", "tile-detail", tile.detail || ""));
  return el;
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
    a.title = row.label;
    li.appendChild(a);
    if (row.detail) li.appendChild(h("span", "row-detail", row.detail));
    li.append(...badgeEls(row.badges));
    list.appendChild(li);
  }
  el.appendChild(list);
}

/* The Activity list: one entry per dated thing, newest first, as the server ordered them. */
export function renderActivity(el, entries, ctx) {
  el.appendChild(h("h2", "card-title", "Activity"));
  if (!entries.length) {
    el.appendChild(h("p", "card-empty", "Nothing yet."));
    return;
  }
  const list = h("ol", "activity");
  for (const entry of entries) {
    const li = h("li");
    li.dataset.kind = entry.kind;
    li.dataset.module = entry.module || "";
    if (entry.kind === "error") {
      li.appendChild(h("p", "card-error", entry.title));
      list.appendChild(li);
      continue;
    }
    const meta = [formatDate(entry.date), entry.kind, entry.by].filter(Boolean);
    li.appendChild(h("div", "act-meta", meta.join(" \u00B7 ")));
    const line = h("div", "act-line");
    const a = h("a", "act-title", entry.title);
    a.href = ctx.link(entry.address);
    line.appendChild(a);
    if (entry.detail) line.appendChild(h("span", "act-detail", entry.detail));
    if (entry.badge) {
      const badge = h("span", "act-badge", entry.badge);
      badge.dataset.badge = entry.badge;
      line.appendChild(badge);
    }
    li.appendChild(line);
    if (entry.summary) li.appendChild(h("p", "act-summary", entry.summary));
    list.appendChild(li);
  }
  el.appendChild(list);
}

const home = {
  ctx: null,
  hooks: [],
  owner: new Map(),
  views: new Map(),

  async render(el, route, ctx) {
    this.ctx = ctx;
    this.hooks = [];
    this.owner = new Map();
    this.views = new Map();
    const data = await ctx.api.get("/api/home");
    const people = data.status.people;
    const you = data.you;
    const cards = data.cards || [];
    const page = h("div", "home");
    page.dataset.scrollKey = "home";
    page.dataset.primaryPane = "";
    page.tabIndex = -1;
    el.appendChild(page);

    const tiles = h("div", "home-tiles");
    const ordered = people.filter((p) => p.key === you).concat(people.filter((p) => p.key !== you));
    for (const person of ordered) {
      const tile = tileEl(personTile(person, you), null);
      tile.dataset.person = person.key;
      tiles.appendChild(tile);
    }
    for (const card of cards) {
      if (!card.tile || card.error) continue;
      const tile = tileEl(card.tile, ctx.link(card.module));
      tile.dataset.module = card.module;
      tiles.appendChild(tile);
    }
    page.appendChild(tiles);

    const cols = h("div", "home-cols");
    const left = h("div", "home-col");
    const right = h("div", "home-col");
    cols.append(left, right);
    page.appendChild(cols);

    const turn = h("section", "card status-card");
    left.appendChild(turn);
    await this.renderTurn(turn, ordered, you, ctx);
    const activity = h("section", "card activity-card");
    renderActivity(activity, data.activity || [], ctx);
    left.appendChild(activity);

    for (const card of cards) {
      const section = h("section", "card");
      right.appendChild(section);
      await this.renderCard(section, card, ctx);
    }
  },

  /* "Your turn": the reviewer's list open, then one folded list per other person. Each
     person's list is an .owes-col carrying their key. */
  async renderTurn(el, people, you, ctx) {
    el.appendChild(h("h2", "card-title", "Your turn"));
    for (const person of people) {
      const mine = person.key === you;
      const col = h(mine ? "div" : "details", "owes-col");
      col.dataset.person = person.key;
      if (!mine) {
        const n = person.owes.reduce((sum, o) => sum + oweCount(o), 0);
        col.appendChild(h("summary", "owes-who",
                          "Waiting on " + person.name + " (" + n + ")"));
      }
      if (!person.owes.length) {
        col.appendChild(h("p", "owes-none", mine ? "Nothing waits on you." : "Nothing owed."));
      } else {
        const list = h("ul", "owes-list");
        for (const owe of person.owes) list.appendChild(await this.oweRow(owe, ctx));
        col.appendChild(list);
      }
      el.appendChild(col);
    }
  },

  async oweRow(owe, ctx) {
    const li = h("li");
    li.dataset.kind = owe.kind;
    if (owe.n !== undefined) li.dataset.n = String(owe.n);
    const icon = h("span", "owe-icon", OWE_ICONS[owe.kind] || "\u00B7");
    icon.setAttribute("aria-hidden", "true");
    const a = h("a", "owe-what", owe.what);
    a.href = ctx.link(owe.address);
    a.title = owe.what;
    li.append(icon, a);
    const mod = await this.view(owe.address.split("/")[0]);
    if (mod && typeof mod.oweActions === "function") {
      try {
        await mod.oweActions(li, owe, ctx);
      } catch (e) {
        console.error(e);
        li.appendChild(h("span", "card-error", String((e && e.message) || e)));
      }
    }
    return li;
  },

  /* A module's view.js, imported once per render; null for a module without one. */
  async view(name) {
    if (!this.views.has(name)) {
      let mod = null;
      try {
        mod = await import("/modules/" + encodeURIComponent(name) + "/view.js");
      } catch (e) {
        mod = null;
      }
      this.views.set(name, mod);
    }
    return this.views.get(name);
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
