/* The checkpoints views: the list (#/checkpoints) and one record (#/checkpoints/<id>, where
   <id> may be `latest`), both drawn by RecordView (record.js); and oweActions, the Approve and
   Reject buttons on a decision in the home page's "Your turn" list. */
import { NO_POSITION } from "../../web/anchors.js";
import { CONFLICT_TOAST, CSS_HREF, RecordView, ensureStylesheet, listRow } from "./record.js";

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
    this.record = new RecordView(ctx, item);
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

function button(cls, label) {
  const b = h("button", cls, label);
  b.type = "button";
  return b;
}

/* Decides one decision from the home page. The owed entry was read when the page was drawn,
   so the record is read again first: unless decision n is still proposed with the text the
   reviewer saw, nothing is written and the page shows the current state. The write carries the
   record's sha, as on the record page. */
async function decide(ctx, owe, body, buttons) {
  if (buttons.some((b) => b.disabled)) return;
  buttons.forEach((b) => { b.disabled = true; });
  const id = owe.address.slice(owe.address.indexOf("/") + 1);
  const base = "/api/checkpoints/" + encodeURIComponent(id);
  try {
    const item = await ctx.api.get("/api/checkpoints/items/" + encodeURIComponent(id));
    const d = (item.decisions || []).find((x) => x.n === owe.n);
    if (!d || d.state !== "proposed" || "Decide: " + d.text !== owe.what) {
      ctx.toast(CONFLICT_TOAST);
      await ctx.refresh();
      return;
    }
    await ctx.api.post(base + "/decisions/" + owe.n, Object.assign({ sha: item.sha }, body));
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

/* The home page's hook for an owed entry of this module: a decision to make gets Approve and
   Reject (Reject asks for an optional reason first, as on the record page). */
export async function oweActions(li, owe, ctx) {
  if (owe.kind !== "decide") return;
  await ensureStylesheet(CSS_HREF);
  const box = h("span", "owe-actions");
  const approve = button("cp-approve", "Approve");
  const reject = button("cp-reject", "Reject");
  approve.addEventListener("click", () => decide(ctx, owe, { verdict: "approved" },
                                                 [approve, reject]));
  reject.addEventListener("click", () => {
    if (li.querySelector(".cp-reason-box")) return;
    const reason = h("div", "cp-reason-box");
    const input = h("input", "cp-reason");
    input.type = "text";
    input.placeholder = "reason (optional)";
    const confirm = button("cp-reject-confirm", "Reject");
    const cancel = button("cp-cancel", "Cancel");
    confirm.addEventListener("click", () => decide(
      ctx, owe, { verdict: "rejected", reason: input.value.trim() || null },
      [approve, reject, confirm]));
    cancel.addEventListener("click", () => reason.remove());
    input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") confirm.click(); });
    reason.append(input, confirm, cancel);
    li.appendChild(reason);
    input.focus({ preventScroll: true });
  });
  box.append(approve, reject);
  li.appendChild(box);
}
