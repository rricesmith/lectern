/* The checkpoints views: the list (#/checkpoints), one record (#/checkpoints/<id>, where
   <id> may be `latest`), and the home page's main card (homeCard). All records are drawn by
   RecordView (record.js). */
import { NO_POSITION } from "../../web/anchors.js";
import { CSS_HREF, RecordView, ensureStylesheet, listRow } from "./record.js";

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

function allLink(cls) {
  const a = h("a", cls, "All checkpoints");
  a.href = "#/checkpoints";
  return a;
}

const view = {
  record: null,

  async render(el, route, ctx) {
    this.record = null;
    await ensureStylesheet(CSS_HREF);
    const page = h("div", "cp-page");
    page.dataset.scrollKey = "checkpoints";
    page.dataset.primaryPane = "";
    page.tabIndex = -1;
    el.appendChild(page);
    if (!route.item) {
      const items = await ctx.api.get("/api/checkpoints/items");
      page.appendChild(h("h1", "cp-page-title", "Checkpoints"));
      if (!items.length) {
        page.appendChild(h("p", "cp-none", "No checkpoints yet."));
        return;
      }
      const list = h("ol", "cp-list");
      items.forEach((s) => list.appendChild(listRow(ctx, s)));
      page.appendChild(list);
      return;
    }
    const item = await ctx.api.get("/api/checkpoints/items/" + encodeURIComponent(route.item));
    const back = h("p", "cp-back");
    back.appendChild(allLink(null));
    page.appendChild(back);
    this.record = new RecordView(ctx, item, { compact: false });
    page.appendChild(this.record.render());
    this.record.finish();
  },

  threadTargets(route) {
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

  reveal(address) {
    if (this.record) this.record.reveal(address);
  },
};

export default view;

/* The home page's card: the latest checkpoint, compact (Done, Next and Commits folded), then
   the recent ones. Returns the record's hooks so comments work on the home page too. */
export async function homeCard(el, card, ctx) {
  await ensureStylesheet(CSS_HREF);
  const head = h("header", "cp-card-head");
  head.append(h("h2", "card-title", card.title), allLink("cp-all"));
  el.appendChild(head);
  if (!card.checkpoint) {
    el.appendChild(h("p", "cp-none", "No checkpoints yet."));
    return null;
  }
  const record = new RecordView(ctx, card.checkpoint, { compact: true });
  el.appendChild(record.render());
  if (card.recent && card.recent.length) {
    const recent = h("div", "cp-recent");
    recent.appendChild(h("h3", "cp-section-title", "Earlier"));
    const list = h("ol", "cp-list");
    card.recent.forEach((s) => list.appendChild(listRow(ctx, s)));
    recent.appendChild(list);
    el.appendChild(recent);
  }
  record.finish();
  return record;
}
