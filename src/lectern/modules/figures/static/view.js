/* The figures views: the list (#/figures) and one figure (#/figures/<id>). Both
   draw with the shared builders in web/figure.js; the thread panel shows a figure's threads on
   its own page. */
import { NO_POSITION } from "../../web/anchors.js";
import { FIGURE_CSS, columnsHtml, esc, figureCardHtml, runsHtml, statusChip, unclaimedHtml }
  from "../../web/figure.js";

const STATUSES = ["all", "to-make", "candidate", "final"];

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

/* Split summaries into placed and unplaced after the status and key filters. */
export function applyFilter(items, filter) {
  const keep = items.filter((s) => (filter.status === "all" || s.status === filter.status) &&
                                   (!filter.keyOnly || s.key));
  return { placed: keep.filter((s) => s.used_in.length),
           unplaced: keep.filter((s) => !s.used_in.length) };
}

const view = {
  ctx: null,
  el: null,
  current: null,   // the full item on an item page, else null

  async render(el, route, ctx) {
    this.ctx = ctx;
    this.el = el;
    this.current = null;
    await ensureStylesheet(FIGURE_CSS);
    await ensureStylesheet("/modules/figures/view.css");
    const page = h("div", "fig-page");
    page.dataset.scrollKey = "figures";
    page.dataset.primaryPane = "";
    page.tabIndex = -1;
    el.appendChild(page);
    if (route.item) return this.renderItem(page, route.item);
    return this.renderList(page);
  },

  filterKey() { return this.ctx.storageKey("figures:filter"); },

  loadFilter() {
    try {
      const f = JSON.parse(localStorage.getItem(this.filterKey()) || "{}");
      return { status: STATUSES.includes(f.status) ? f.status : "all", keyOnly: !!f.keyOnly };
    } catch (e) {
      return { status: "all", keyOnly: false };
    }
  },

  saveFilter(f) {
    try { localStorage.setItem(this.filterKey(), JSON.stringify(f)); } catch (e) { /* n/a */ }
  },

  async renderList(page) {
    page.dataset.view = "list";
    // The lists render off /api/figures/items alone; /api/figures/unclaimed walks the scan
    // directories on request and can be slow on a large tree, so it is fetched
    // afterwards and fills in the unclaimed <details> when it lands, instead of holding up
    // everything else on the page.
    const items = await this.ctx.api.get("/api/figures/items");
    page.appendChild(h("h1", "fig-page-title", "Figures"));
    const bar = h("div", "fig-filters");
    const filter = this.loadFilter();
    for (const s of STATUSES) {
      const b = h("button", "fig-filter", s);
      b.type = "button";
      b.dataset.status = s;
      b.classList.toggle("on", filter.status === s);
      bar.appendChild(b);
    }
    const label = h("label", "fig-key-label");
    const box = h("input");
    box.type = "checkbox";
    box.id = "fig-key-only";
    box.checked = filter.keyOnly;
    label.append(box, " key plots only");
    bar.appendChild(label);
    page.appendChild(bar);
    const lists = h("div", "fig-lists");
    page.appendChild(lists);
    const draw = () => {
      const f = this.loadFilter();
      bar.querySelectorAll(".fig-filter").forEach((b) => {
        b.classList.toggle("on", b.dataset.status === f.status);
      });
      const { placed, unplaced } = applyFilter(items, f);
      const link = (a) => this.ctx.link(a);
      let html = '<ol class="fig-list placed">' + placed.map((s) => figureCardHtml(s, link))
        .join("") + "</ol>";
      if (unplaced.length) {
        html += '<h2 class="fig-unplaced-title">Unplaced</h2><ol class="fig-list unplaced">' +
          unplaced.map((s) => figureCardHtml(s, link)).join("") + "</ol>";
      }
      if (!placed.length && !unplaced.length) {
        html = '<p class="fig-none">No figures match.</p>';
      }
      lists.innerHTML = html;
      this.ctx.renderMath(lists);
    };
    bar.addEventListener("click", (ev) => {
      const b = ev.target.closest(".fig-filter");
      if (!b) return;
      this.saveFilter(Object.assign(this.loadFilter(), { status: b.dataset.status }));
      draw();
    });
    box.addEventListener("change", () => {
      this.saveFilter(Object.assign(this.loadFilter(), { keyOnly: box.checked }));
      draw();
    });
    draw();
    const tail = h("div", "fig-unclaimed-wrap");
    tail.innerHTML = '<details class="fig-unclaimed"><summary>Unclaimed images (…)' +
      "</summary></details>";
    page.appendChild(tail);
    // Detached from the page's render, so a failure is caught here and said, never left as an
    // unhandled rejection with the count stuck at "(…)".
    this.ctx.api.get("/api/figures/unclaimed").then((unclaimed) => {
      tail.innerHTML = unclaimedHtml(unclaimed);
    }).catch((e) => {
      tail.innerHTML = '<details class="fig-unclaimed"><summary>Unclaimed images (could not ' +
        "load: " + esc(e && e.message ? e.message : e) + ")</summary></details>";
    });
  },

  async renderItem(page, id) {
    page.dataset.view = "item";
    const item = await this.ctx.api.get("/api/figures/items/" + encodeURIComponent(id));
    this.current = item;
    const back = h("p", "fig-back");
    const a = h("a", null, "All figures");
    a.href = "#/figures";
    back.appendChild(a);
    page.appendChild(back);
    const uses = item.used_in.map((u) => '<a href="' + esc(this.ctx.link(u.address)) + '">' +
      esc(u.title) + " · Fig. " + u.number + "</a>").join(", ") ||
      '<span class="fig-unplaced">unplaced</span>';
    const fields = [["Made by", item.made_by], ["Runs", runsHtml(item.runs)],
                    ["To make", item.to_make], ["Notes", item.notes]]
      .filter(([, v]) => v)
      .map(([k, v]) => "<dt>" + k + "</dt><dd>" + v + "</dd>").join("");
    const problems = item.problems.length
      ? '<ul class="fig-problems">' + item.problems.map((p) => "<li>" + esc(p) + "</li>")
        .join("") + "</ul>" : "";
    const fig = h("figure", "fig-item");
    fig.dataset.address = item.address;
    fig.innerHTML = '<header class="fig-head"><h1 class="fig-item-title">' + esc(item.title) +
      "</h1>" + statusChip(item.status) +
      (item.key ? '<span class="fig-key" title="key plot">★ key</span>' : "") +
      '<code class="fig-id">' + esc(item.id) + "</code>" +
      '<button type="button" class="fig-comment" data-address="' + esc(item.address) +
      '">Comment</button></header>' + '<div class="fig-uses">Used in: ' + uses + "</div>" +
      columnsHtml(item) + (fields ? '<dl class="fig-fields">' + fields + "</dl>" : "") +
      problems + (item.source ? '<p class="fig-source">' + esc(item.source) + ":" + item.line +
      "</p>" : "");
    page.appendChild(fig);
    this.ctx.renderMath(fig);
    fig.querySelector(".fig-comment").addEventListener("click", (ev) => {
      ev.preventDefault();
      this.ctx.panel.openDraft({ address: item.address, anchor: {}, key: NO_POSITION.slice() });
    });
    await this.ctx.imagesSettled(fig);
  },

  threadTargets(route) {
    return this.current ? [{ address: this.current.address, title: this.current.title }] : [];
  },

  locate(anchor, address) {
    const el = this.el && this.el.querySelector(".fig-item");
    return el ? { status: null, res: null, range: null, target: el } : null;
  },

  orderKey(thread, loc) {
    return NO_POSITION.slice();
  },

  selectionAnchor() {
    return null;
  },

  reveal(address) {},
};

export default view;
