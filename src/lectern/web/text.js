/* DOM <-> plain text for commentable text blocks (the reviewer's documents, checkpoint
   records). Offsets are computed over exactly the text the server's block `text` holds: the
   block's text nodes, excluding math. span.math is skipped whole (rendered or not), and so
   are .katex-mathml and any aria-hidden subtree, as defence in depth should the KaTeX output
   option ever change. So is a tracked change's deleted text (del.tc-del, painted by the
   reviewer's edit marks), which is on the page but no longer in the block. */
import { SPAN_STATUSES, makeAnchor, pidOrdinal, quoteIn, resolveAnchor } from "./anchors.js";
import { diff, mapRange } from "./diff.js";

function skipped(el) {
  return el.classList.contains("math") || el.classList.contains("tc-del") ||
    el.classList.contains("katex-mathml") || el.hasAttribute("aria-hidden");
}

export function blockText(el) {
  const walker = document.createTreeWalker(
    el, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
    { acceptNode(node) {
        if (node.nodeType === 1) {
          return skipped(node) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_SKIP;
        }
        return NodeFilter.FILTER_ACCEPT;
      } });
  const parts = [], nodes = [];
  let offset = 0, node;
  while ((node = walker.nextNode())) {
    nodes.push({ node: node, start: offset });
    parts.push(node.nodeValue);
    offset += node.nodeValue.length;
  }
  return { text: parts.join(""), nodes: nodes };
}

/* The Range of [start, end) of a block's text. It starts in the text node that holds its first
   character, never at the end of the one before: that may be another bullet's. */
export function rangeFor(el, start, end) {
  const info = blockText(el);
  const range = document.createRange();
  let set = false;
  for (const n of info.nodes) {
    const len = n.node.nodeValue.length;
    if (!set && start >= n.start && (start < n.start + len || start === end)) {
      range.setStart(n.node, start - n.start);
      set = true;
    }
    if (set && end >= n.start && end <= n.start + len) {
      range.setEnd(n.node, end - n.start);
      return range;
    }
  }
  return null;
}

/* ---- painting: a block may be a list or a table, so text in it crosses elements ---- */

const BLOCK_TAGS = new Set(("ADDRESS BLOCKQUOTE CAPTION COL COLGROUP DD DIV DL DT FIGCAPTION " +
  "FIGURE H1 H2 H3 H4 H5 H6 HR LI OL P PRE SECTION TABLE TBODY TD TFOOT TH THEAD TR UL")
  .split(" "));

function holdsBlock(node) {
  return node.nodeType === 1 &&
    (BLOCK_TAGS.has(node.tagName) || [...node.children].some(holdsBlock));
}

/* The whitespace between two bullets, rows or paragraphs: part of the block's text, but
   nothing may be put around or beside it, which would open a line of its own there. */
export function betweenBlocks(node) {
  if (node.nodeType !== 3 || node.nodeValue.trim()) return false;
  const sides = [node.previousSibling, node.nextSibling].filter(Boolean);
  return sides.length > 0 && sides.every(holdsBlock);
}

function before(a, b) {
  return a !== b && !!(a.compareDocumentPosition(b) & 4);   // 4: b follows a
}

/* Wrap a rangeFor() Range in elements make() makes, and return them: one element when the
   range lies in one run of inline content, else one per run. No element of the block is ever
   split, moved out of its parent or put inside a wrapper with a bullet or a cell. */
export function wrapRange(range, make) {
  let first = range.startContainer, last = range.endContainer;
  const from = range.startOffset, to = range.endOffset;
  if (range.collapsed || first.nodeType !== 3 || last.nodeType !== 3) return [];
  if (to < last.nodeValue.length) last.splitText(to);
  if (from > 0) {
    const rest = first.splitText(from);
    if (last === first) last = rest;
    first = rest;
  }
  const wraps = [];
  const wrap = (run) => {
    if (!run.length || run.every(betweenBlocks)) return;
    const el = make();
    run[0].before(el);
    el.append(...run);
    wraps.push(el);
  };
  const walk = (parent) => {
    let run = [];
    for (const node of [...parent.childNodes]) {
      const whole = !before(node, first) && !before(last, node) &&
        (node === first || !node.contains(first)) && (node === last || !node.contains(last));
      if (whole && !holdsBlock(node)) { run.push(node); continue; }
      wrap(run);
      run = [];
      if (whole || node.contains(first) || node.contains(last)) walk(node);
    }
    wrap(run);
  };
  let root = first.parentNode;
  while (!root.contains(last)) root = root.parentNode;
  walk(root);
  return wraps;
}

/* ---- selections ---- */

/* A boundary point of a selection in blockText() coordinates. A point in one of the walked text
   nodes is placed there; one on an element (a triple-click ends at the start of the next
   bullet or paragraph) or outside the block at the first text after it, which cuts a selection
   that leaves the block off at the block's edge. null inside math or a tracked deletion. */
function pointOffset(info, block, node, offset) {
  for (const n of info.nodes) if (n.node === node) return n.start + offset;
  const path = [];
  let up = node;
  for (; up && up !== block; up = up.parentNode) path.push(up);
  if (up && path.some((el) => el.nodeType === 1 && skipped(el))) return null;
  const point = document.createRange();
  point.setStart(node, offset);
  for (const n of info.nodes) if (point.comparePoint(n.node, 0) >= 0) return n.start;
  const end = info.nodes[info.nodes.length - 1];
  return end ? end.start + end.node.nodeValue.length : 0;
}

/* [start, end) without the whitespace at its ends, or null when nothing is left. */
function trimmed(text, start, end) {
  while (start < end && !text[start].trim()) start++;
  while (start < end && !text[end - 1].trim()) end--;
  return start < end ? { start: start, end: end } : null;
}

/* [start, end) of a Range in a block's blockText() coordinates, found from the range's own
   start and end points -- never by searching for the selected string, which would bind to the
   first occurrence of a repeated phrase and could never match across math. null when either end
   sits inside math or no text is selected. */
export function offsetsFromRange(info, block, range) {
  const start = pointOffset(info, block, range.startContainer, range.startOffset);
  const end = pointOffset(info, block, range.endContainer, range.endOffset);
  return start === null || end === null ? null : trimmed(info.text, start, end);
}

/* The bullet of `block` that `node` is in, or null: a list is one block. (A bullet around the
   block, as in a record, is not one.) */
function bulletOf(block, node) {
  for (let n = node; n && n !== block; n = n.parentNode) {
    if (n.nodeType === 1 && ["LI", "DT", "DD"].includes(n.tagName)) return n;
  }
  return null;
}

/* A bullet's own text in its block, up to a list nested in it: {start, end}, or null. */
function bulletSpan(info, block, bullet) {
  let start = -1, end = -1;
  for (const n of info.nodes) {
    if (bulletOf(block, n.node) === bullet) {
      if (start === -1) start = n.start;
      end = n.start + n.node.nodeValue.length;
    } else if (start !== -1) break;
  }
  return start === -1 ? null : trimmed(info.text, start, end);
}

function spanAnchor(block, info, span) {
  const anchor = makeAnchor(block.dataset.pid, info.text, span.start, span.end);
  anchor.snapshot = info.text;
  return anchor;
}

export function sectionBlocks(sectionEl) {
  return [...sectionEl.querySelectorAll("[data-pid]")].map((el) => ({
    pid: el.dataset.pid, text: blockText(el).text, el: el,
  }));
}

/* Where a commented quote stands now in a block whose words were edited: its place in the
   anchor's last-seen text when that still holds it, else in the snapshot, mapped through the
   word diff to `current`. {start, end}, or null when its words were all deleted. */
export function changedSpan(anchor, current) {
  for (const ref of [anchor.seen, anchor.snapshot]) {
    const at = quoteIn(ref, anchor);
    if (at) return mapRange(diff(ref, current), at.start, at.end);
  }
  return null;
}

/* Where a thread's anchor points among one item's blocks (sectionBlocks()), for a view's
   locate(): {status, res, range, target, text}.
   - A span status (exact, context, normalized) gives the Range to paint.
   - "changed" gives the Range where the edited quote now stands, painted dashed, when any of
     it is left.
   - "block" and "approximate" (a best guess) target the block itself.
   - An orphan, and a thread without an anchor, target `head` (the item's head).
   `text` is the located block's text now, for "Show changes". */
export function locateAnchor(anchor, blocks, head) {
  anchor = anchor || {};
  const none = { status: null, res: null, range: null, target: head, text: null };
  if (!anchor.pid && !anchor.quote) return none;
  const res = resolveAnchor(anchor, blocks);
  const block = (res.pid && blocks.find((b) => b.pid === res.pid)) || null;
  if (!block) return Object.assign(none, { status: "orphan", res: res });
  const out = { status: res.status, res: res, range: null, target: block.el, text: block.text };
  if (SPAN_STATUSES.includes(res.status)) {
    out.range = rangeFor(block.el, res.start, res.end);
  } else if (res.status === "changed") {
    const at = changedSpan(anchor, block.text);
    out.range = at ? rangeFor(block.el, at.start, at.end) : null;
  }
  return out;
}

/* A whole-block anchor on a [data-pid] element, with the block's text as its snapshot. */
export function blockAnchor(el) {
  return { pid: el.dataset.pid, quote: "", prefix: "", suffix: "",
           snapshot: blockText(el).text };
}

/* What a comment on the place `node` of a block is about: its bullet when the block is a list,
   else the whole block. {anchor, start}, `start` ordering it in the block (-1: the block). */
export function anchorAt(block, node) {
  const bullet = bulletOf(block, node);
  if (bullet) {
    const info = blockText(block);
    const span = bulletSpan(info, block, bullet);
    if (span) return { anchor: spanAnchor(block, info, span), start: span.start };
  }
  return { anchor: blockAnchor(block), start: -1 };
}

/* The comment target for a selection: {block, range, anchor, key}, or null when the
   selection is collapsed or outside any [data-pid] block. The block is the one the selection
   began in. A selection that cannot be placed as a span (it starts or ends inside math)
   becomes a comment on its bullet, when it lies in one, or on the whole paragraph: the user
   always gets a comment. Either way the anchor carries the block's text as its snapshot. */
export function anchorFromSelection(sel) {
  if (!sel || sel.isCollapsed) return null;
  let el = sel.anchorNode;
  while (el && el.nodeType !== 1) el = el.parentNode;
  const block = el && el.closest("[data-pid]");
  if (!block) return null;
  const range = sel.getRangeAt(0);
  const info = blockText(block);
  const span = offsetsFromRange(info, block, range);
  let at;
  if (span) at = { anchor: spanAnchor(block, info, span), start: span.start };
  else {
    const same = bulletOf(block, range.startContainer) === bulletOf(block, range.endContainer);
    at = anchorAt(block, same ? range.startContainer : block);
  }
  return { block: block, range: range, anchor: at.anchor,
           key: [pidOrdinal(block.dataset.pid), at.start] };
}
