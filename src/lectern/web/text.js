/* DOM <-> plain text for commentable text blocks (the reviewer's documents, checkpoint
   records). Offsets are computed over exactly the text the server's block `text` holds: the
   block's text nodes, excluding math. span.math is skipped whole (rendered or not), and so
   are .katex-mathml and any aria-hidden subtree, as defence in depth should the KaTeX output
   option ever change. */
import { makeAnchor, pidOrdinal } from "./anchors.js";

export function blockText(el) {
  const walker = document.createTreeWalker(
    el, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
    { acceptNode(node) {
        if (node.nodeType === 1) {
          if (node.classList.contains("math")) return NodeFilter.FILTER_REJECT;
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

/* The comment target for a selection: {block, range, anchor, key}, or null when the
   selection is collapsed or outside any [data-pid] block. A selection that cannot be placed
   as a span (it starts or ends inside math) becomes a whole-paragraph anchor: the user
   always gets a comment. */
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
    return { block: block, range: range,
             anchor: { pid: pid, quote: "", prefix: "", suffix: "" },
             key: [pidOrdinal(pid), -1] };
  }
  return { block: block, range: range,
           anchor: makeAnchor(pid, info.text, offsets.start, offsets.end),
           key: [pidOrdinal(pid), offsets.start] };
}
