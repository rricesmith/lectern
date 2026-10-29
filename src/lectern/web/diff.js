/* Word diffs: what changed between two texts. A thread card's "Show changes" draws one from the
   block's text when the comment was made to its text now; tracked changes in a document use
   the same diff and the same range mapping. Everything here is pure except render(), which
   builds DOM nodes from layout().

   An op is {op: "=" | "-" | "+", text}: joining the "=" and "-" texts gives the old text, the
   "=" and "+" texts the new one. Within a run of changes, deletions come before insertions. */

/* Words (letters, digits, marks, underscores), runs of whitespace, and single other
   characters: a changed word is replaced whole, and punctuation changes on its own. */
const TOKEN = /[\p{L}\p{N}\p{M}_]+|\s+|[^]/gu;

/* Past this many token edits a diff is not worth working out: the texts are shown as all
   replaced. */
export const MAX_COST = 400;

export function tokens(text) {
  return text.match(TOKEN) || [];
}

/* Myers' O(ND) shortest edit script over token arrays a and b: ops, or null when it needs
   more than maxCost edits. Each round's diagonal frontier is kept, trimmed to the diagonals
   that round can reach, for walking back. */
function myers(a, b, maxCost) {
  const n = a.length, m = b.length;
  const max = Math.min(n + m, maxCost);
  const off = max + 1;
  const v = new Int32Array(2 * max + 3);
  const trace = [];
  for (let d = 0; d <= max; d++) {
    trace.push(v.slice(off - d - 1, off + d + 2));
    for (let k = -d; k <= d; k += 2) {
      let x = (k === -d || (k !== d && v[off + k - 1] < v[off + k + 1]))
        ? v[off + k + 1] : v[off + k - 1] + 1;
      let y = x - k;
      while (x < n && y < m && a[x] === b[y]) { x++; y++; }
      v[off + k] = x;
      if (x >= n && y >= m) return walkBack(trace, a, b, n, m);
    }
  }
  return null;
}

function walkBack(trace, a, b, x, y) {
  const out = [];
  for (let d = trace.length - 1; d > 0; d--) {
    const v = trace[d];
    const at = (k) => v[k + d + 1];
    const k = x - y;
    const prevK = (k === -d || (k !== d && at(k - 1) < at(k + 1))) ? k + 1 : k - 1;
    const prevX = at(prevK), prevY = prevX - prevK;
    const startX = prevK === k + 1 ? prevX : prevX + 1;
    while (x > startX) { out.push({ op: "=", text: a[x - 1] }); x--; y--; }
    if (prevK === k + 1) out.push({ op: "+", text: b[prevY] });
    else out.push({ op: "-", text: a[prevX] });
    x = prevX; y = prevY;
  }
  while (x > 0) { out.push({ op: "=", text: a[x - 1] }); x--; }
  return out.reverse();
}

/* Adjacent ops of one kind merged; in each run of changes, deletions first. */
function tidy(ops) {
  const out = [];
  let i = 0;
  while (i < ops.length) {
    if (ops[i].op === "=") {
      let text = "";
      while (i < ops.length && ops[i].op === "=") text += ops[i++].text;
      out.push({ op: "=", text: text });
      continue;
    }
    let del = "", ins = "";
    while (i < ops.length && ops[i].op !== "=") {
      if (ops[i].op === "-") del += ops[i].text; else ins += ops[i].text;
      i++;
    }
    if (del) out.push({ op: "-", text: del });
    if (ins) out.push({ op: "+", text: ins });
  }
  return out;
}

/* The word diff from text a to text b. */
export function diff(a, b, opts) {
  const maxCost = (opts && opts.maxCost) || MAX_COST;
  const ta = tokens(a), tb = tokens(b);
  let lo = 0;
  while (lo < ta.length && lo < tb.length && ta[lo] === tb[lo]) lo++;
  let ea = ta.length, eb = tb.length;
  while (ea > lo && eb > lo && ta[ea - 1] === tb[eb - 1]) { ea--; eb--; }
  const head = ta.slice(0, lo).join(""), tail = ta.slice(ea).join("");
  const midA = ta.slice(lo, ea), midB = tb.slice(lo, eb);
  let mid = myers(midA, midB, maxCost);
  if (mid === null) {
    mid = [{ op: "-", text: midA.join("") }, { op: "+", text: midB.join("") }];
  }
  return tidy([{ op: "=", text: head }].concat(mid, [{ op: "=", text: tail }])
    .filter((o) => o.text));
}

/* The [start, end) of the new text that [start, end) of the old text became, or null when
   all of it was deleted. A start inside deleted text maps to where its replacement begins; an
   end inside deleted text, to where the replacement ends. */
export function mapRange(ops, start, end) {
  let o = 0, n = 0, ns = null, ne = null;
  for (let i = 0; i < ops.length; i++) {
    const op = ops[i], len = op.text.length;
    if (op.op === "+") { n += len; continue; }
    if (op.op === "=") {
      if (ns === null && start >= o && start < o + len) ns = n + (start - o);
      if (ne === null && end > o && end <= o + len) ne = n + (end - o);
      n += len;
    } else {
      const next = ops[i + 1];
      const replaced = next && next.op === "+" ? next.text.length : 0;
      if (ns === null && start >= o && start < o + len) ns = n;
      if (ne === null && end > o && end <= o + len) ne = n + replaced;
    }
    o += len;
  }
  if (ns === null) ns = n;
  if (ne === null) ne = n;
  return ne > ns ? { start: ns, end: ne } : null;
}

/* What render() draws, as data: [{kind: "eq" | "del" | "ins" | "gap", text, mark}]. Unchanged
   runs longer than `context` words on a side are cut to that many words next to each change,
   with a gap between; `mark`, a [start, end) of the old text, flags the parts it covers (the
   commented passage) and is never cut. */
export function layout(ops, opts) {
  const context = (opts && opts.context) || 8;
  const mark = opts && opts.mark;
  const pieces = [];
  let o = 0;
  ops.forEach((op) => {
    if (op.op === "+") { pieces.push({ kind: "ins", text: op.text, mark: false }); return; }
    const kind = op.op === "=" ? "eq" : "del";
    const cuts = [o, o + op.text.length];
    if (mark) [mark[0], mark[1]].forEach((p) => { if (p > cuts[0] && p < cuts[1]) cuts.splice(-1, 0, p); });
    cuts.sort((p, q) => p - q);
    for (let i = 0; i + 1 < cuts.length; i++) {
      const text = op.text.slice(cuts[i] - o, cuts[i + 1] - o);
      const marked = !!mark && cuts[i] >= mark[0] && cuts[i + 1] <= mark[1] && mark[1] > mark[0];
      pieces.push({ kind: kind, text: text, mark: marked });
    }
    o += op.text.length;
  });
  const out = [];
  pieces.forEach((p, i) => {
    if (p.kind !== "eq" || p.mark) { out.push(p); return; }
    const words = tokens(p.text);
    const keep = 2 * context;
    const wordCount = words.filter((t) => /\S/.test(t)).length;
    const first = i === 0, last = i === pieces.length - 1;
    if (wordCount <= (first || last ? context : keep)) { out.push(p); return; }
    const take = (list, count) => {
      const picked = [];
      let seen = 0;
      for (const t of list) {
        if (seen >= count && /\S/.test(t)) break;
        picked.push(t);
        if (/\S/.test(t)) seen++;
      }
      return picked;
    };
    if (!first) out.push({ kind: "eq", text: take(words, context).join(""), mark: false });
    out.push({ kind: "gap", text: "…", mark: false });
    if (!last) {
      out.push({ kind: "eq", text: take(words.slice().reverse(), context).reverse().join(""),
                 mark: false });
    }
  });
  return out;
}

const TAGS = { eq: "span", del: "del", ins: "ins", gap: "span" };
const CLASSES = { eq: "", del: "diff-del", ins: "diff-ins", gap: "diff-gap" };

/* The diff as DOM: text for unchanged runs, <del class="diff-del"> and <ins class="diff-ins">
   for changes, <span class="diff-gap"> for a cut, <span class="diff-mark"> around the marked
   parts. */
export function render(ops, opts) {
  const frag = document.createDocumentFragment();
  layout(ops, opts).forEach((p) => {
    let node;
    if (p.kind === "eq" && !p.mark) {
      node = document.createTextNode(p.text);
    } else {
      node = document.createElement(p.kind === "eq" ? "span" : TAGS[p.kind]);
      const cls = [CLASSES[p.kind], p.mark ? "diff-mark" : ""].filter(Boolean).join(" ");
      if (cls) node.className = cls;
      node.textContent = p.text;
    }
    frag.appendChild(node);
  });
  return frag;
}
