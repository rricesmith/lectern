/* DOM <-> plain text for commentable text blocks (the reviewer's documents, checkpoint
   records). Offsets are computed over exactly the text the server's block `text` holds: the
   block's text nodes, excluding math. span.math is skipped whole (rendered or not), and so
   are .katex-mathml and any aria-hidden subtree, as defence in depth should the KaTeX output
   option ever change. So is a tracked change's deleted text (del.tc-del, painted by the
   reviewer's edit marks), which is on the page but no longer in the block. */
import { SPAN_STATUSES, makeAnchor, pidOrdinal, quoteIn, resolveAnchor } from "./anchors.js";
import { diff, mapRange } from "./diff.js";

export function blockText(el) {
  const walker = document.createTreeWalker(
    el, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
    { acceptNode(node) {
        if (node.nodeType === 1) {
          if (node.classList.contains("math")) return NodeFilter.FILTER_REJECT;
          if (node.classList.contains("tc-del")) return NodeFilter.FILTER_REJECT;
          if (node.classList.contains("katex-mathml")) return NodeFilter.FILTER_REJECT;
          if (node.hasAttribute("aria-hidden")) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_SKIP;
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

export function rangeFor(el, start, end) {
  const info = blockText(el);
  const range = document.createRange();
  let set = false;
  for (const n of info.nodes) {
    const len = n.node.nodeValue.length;
    if (!set && start >= n.start && start <= n.start + len) {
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

/* [start, end) of a Range in blockText() coordinates, found by locating the range's own
   start and end containers among the walked nodes -- never by searching for the selected
   string, which would bind to the first occurrence of a repeated phrase and could never
   match across math. null when either end sits inside math (no walked node hosts it) or the
   span is empty. */
export function offsetsFromRange(info, range) {
  let start = -1, end = -1;
  for (const n of info.nodes) {
    if (start === -1 && n.node === range.startContainer) start = n.start + range.startOffset;
    if (n.node === range.endContainer) { end = n.start + range.endOffset; break; }
  }
  if (start === -1 || end === -1 || end <= start) return null;
  return { start: start, end: end };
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

/* The comment target for a selection: {block, range, anchor, key}, or null when the
   selection is collapsed or outside any [data-pid] block. A selection that cannot be placed
   as a span (it starts or ends inside math) becomes a whole-paragraph anchor: the user
   always gets a comment. Either way the anchor carries the block's text as its snapshot. */
export function anchorFromSelection(sel) {
  if (!sel || sel.isCollapsed) return null;
  let el = sel.anchorNode;
  while (el && el.nodeType !== 1) el = el.parentNode;
  const block = el && el.closest("[data-pid]");
  if (!block) return null;
  const range = sel.getRangeAt(0);
  const info = blockText(block);
  const offsets = offsetsFromRange(info, range);
  const pid = block.dataset.pid;
  if (!offsets) {
    return { block: block, range: range, anchor: blockAnchor(block),
             key: [pidOrdinal(pid), -1] };
  }
  const anchor = makeAnchor(pid, info.text, offsets.start, offsets.end);
  anchor.snapshot = info.text;
  return { block: block, range: range, anchor: anchor, key: [pidOrdinal(pid), offsets.start] };
}
