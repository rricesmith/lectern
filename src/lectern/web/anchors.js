/* Quote + context anchors: a mirror of lectern/threads/anchors.py. Change one, change the
   other; tests/test_anchor_parity.py runs both over the same fixtures.

   Resolution.status is one of six values:
     "block"      - empty-quote (paragraph-level) comment; the named pid's block, no span.
     "exact"      - the quote occurs exactly once in the named block.
     "context"    - it occurs more than once there; prefix/suffix picked the occurrence.
     "normalized" - not found verbatim, found after collapsing whitespace runs.
     "section"    - not (uniquely) found in the named block; found elsewhere in the document by
                    a context-scored search across every block, with one best-scoring block.
     "orphan"     - not found anywhere, or the best cross-block score is tied across more than
                    one distinct block (at any score, zero included): never guess. */

export const CONTEXT = 32;

/* One explicit whitespace class, shared verbatim (character-for-character) with the
   _WS_CHARS in threads/anchors.py's _normalize(). Python's str.isspace() and JS's \s
   disagree at the margins -- isspace() treats \x1c-\x1f (file/group/record/unit
   separator) and \x85 (NEL) as whitespace but not \ufeff (BOM); \s is the mirror
   image -- so neither builtin can be used directly if the two normalisers are to agree
   on every input (tests/test_anchor_parity.py). */
const WS_RE = /[\t\n\x0b\x0c\r\x1c-\x1f \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]/;

function isHighSurrogate(code) { return code >= 0xd800 && code <= 0xdbff; }
function isLowSurrogate(code) { return code >= 0xdc00 && code <= 0xdfff; }

/* A slice boundary `i` into `text` that falls strictly between a surrogate pair's high and low
   code units (i.e. text[i-1] is the pair's high half and text[i] is its low half) would leave a
   lone surrogate on one side of the slice -- not a valid selection boundary (a person cannot
   select "half" of an emoji or a math-alphanumeric character), and the server refuses a lone
   surrogate outright. Nudge such a boundary outward by one UTF-16 code unit so the pair stays
   whole; `dir` is -1 for a slice *start* (widen backward, used for the prefix) or +1 for a slice
   *end* (widen forward, used for the suffix). A boundary not inside a pair is returned as-is. */
function snapSurrogateBoundary(text, i, dir) {
  if (i <= 0 || i >= text.length) return i;
  if (isHighSurrogate(text.charCodeAt(i - 1)) && isLowSurrogate(text.charCodeAt(i))) {
    return i + dir;
  }
  return i;
}

export function makeAnchor(pid, text, start, end) {
  const prefixStart = snapSurrogateBoundary(text, Math.max(0, start - CONTEXT), -1);
  const suffixEnd = snapSurrogateBoundary(text, end + CONTEXT, 1);
  return {
    pid: pid,
    quote: text.slice(start, end),
    prefix: text.slice(prefixStart, start),
    suffix: text.slice(end, suffixEnd),
  };
}

function allOccurrences(hay, needle) {
  const out = [];
  let i = hay.indexOf(needle);
  while (i !== -1) { out.push(i); i = hay.indexOf(needle, i + 1); }
  return out;
}

function commonPrefix(a, b) {
  let n = 0;
  while (n < Math.min(a.length, b.length) && a[n] === b[n]) n++;
  return n;
}

function commonSuffix(a, b) {
  let n = 0;
  while (n < Math.min(a.length, b.length) && a[a.length - 1 - n] === b[b.length - 1 - n]) n++;
  return n;
}

/* How much of the anchor's prefix/suffix the text around [start, end) reproduces. Shared by
   in-block disambiguation and the cross-block search, as in anchors.py's _score_at. */
function scoreAt(text, start, end, prefix, suffix) {
  const before = text.slice(Math.max(0, start - CONTEXT), start);
  const after = text.slice(end, end + CONTEXT);
  return commonSuffix(before, prefix) + commonPrefix(after, suffix);
}

function bestByContext(text, hits, quote, prefix, suffix) {
  let best = hits[0], bestScore = -1;
  hits.forEach((i) => {
    const score = scoreAt(text, i, i + quote.length, prefix, suffix);
    if (score > bestScore) { best = i; bestScore = score; }
  });
  return best;
}

/* Collapse whitespace runs, keeping a map back to original offsets. */
function normalizeText(text) {
  const out = [], map = [];
  let prevSpace = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (WS_RE.test(ch)) {
      if (prevSpace) continue;
      out.push(" "); map.push(i); prevSpace = true;
    } else {
      out.push(ch); map.push(i); prevSpace = false;
    }
  }
  map.push(text.length);
  return { text: out.join(""), map: map };
}

function findNormalized(text, quote) {
  const n = normalizeText(text);
  const q = normalizeText(quote).text.trim();
  if (!q) return null;
  const i = n.text.indexOf(q);
  if (i === -1) return null;
  return { start: n.map[i], end: n.map[Math.min(i + q.length, n.map.length - 1)] };
}

export function resolveAnchor(anchor, blocks) {
  const quote = (anchor && anchor.quote) || "";
  const pid = anchor && anchor.pid;
  const prefix = (anchor && anchor.prefix) || "";
  const suffix = (anchor && anchor.suffix) || "";
  const byPid = Object.create(null);
  blocks.forEach((b) => { byPid[b.pid] = b.text; });

  if (!quote) {
    return (pid in byPid)
      ? { pid: pid, start: 0, end: 0, status: "block" }
      : { pid: null, start: 0, end: 0, status: "orphan" };
  }

  const text = byPid[pid];
  if (text !== undefined) {
    const hits = allOccurrences(text, quote);
    if (hits.length === 1) return { pid: pid, start: hits[0], end: hits[0] + quote.length, status: "exact" };
    if (hits.length > 1) {
      const i = bestByContext(text, hits, quote, prefix, suffix);
      return { pid: pid, start: i, end: i + quote.length, status: "context" };
    }
    const norm = findNormalized(text, quote);
    if (norm) return { pid: pid, start: norm.start, end: norm.end, status: "normalized" };
  }

  /* Score every candidate span in every block globally: a first-block-wins search would let an
     exact quote with the wrong context beat a perfect-context match later on. */
  const candidates = [];
  blocks.forEach((b) => {
    const hits = allOccurrences(b.text, quote);
    if (hits.length) {
      hits.forEach((i) => {
        const end = i + quote.length;
        candidates.push({ pid: b.pid, start: i, end: end, score: scoreAt(b.text, i, end, prefix, suffix) });
      });
    } else {
      const nn = findNormalized(b.text, quote);
      if (nn) candidates.push({ pid: b.pid, start: nn.start, end: nn.end,
                                score: scoreAt(b.text, nn.start, nn.end, prefix, suffix) });
    }
  });
  if (candidates.length) {
    const bestScore = candidates.reduce((m, c) => Math.max(m, c.score), -Infinity);
    const best = candidates.filter((c) => c.score === bestScore);
    const distinct = new Set(best.map((c) => c.pid));
    if (distinct.size > 1) return { pid: null, start: 0, end: 0, status: "orphan" };
    return { pid: best[0].pid, start: best[0].start, end: best[0].end, status: "section" };
  }
  return { pid: null, start: 0, end: 0, status: "orphan" };
}

/* ------------------------------------------------ document order for the thread panel */

export function paragraphNumber(pid) {
  const m = /-p(\d+)$/.exec(pid || "");
  return m ? m[1] : (pid || "");
}

/* "03-p12" -> 12. Pids are stamped in document order; any other shape sorts last. */
export function pidOrdinal(pid) {
  const m = /-p(\d+)$/.exec(pid || "");
  return m ? parseInt(m[1], 10) : Infinity;
}

export const NO_POSITION = Object.freeze([Infinity, 0]);

/* A card's place in document order: [paragraph ordinal, char offset]. `res` is
   resolveAnchor()'s result, or null when no resolution ran. A painted span keys on where it
   resolved; an orphan, block or unresolved anchor keys on its pid hint at -1 (ahead of span
   comments in the same paragraph); with nothing known it goes last. */
export function threadSortKey(res, anchor) {
  if (res && res.pid && res.status !== "orphan" && res.status !== "block") {
    return [pidOrdinal(res.pid), res.start];
  }
  if (anchor && anchor.pid) return [pidOrdinal(anchor.pid), -1];
  return NO_POSITION.slice();
}

/* Explicit comparisons (Infinity - Infinity is NaN). Ties return 0 and sort is stable, so
   equal keys keep file order. */
export function compareSortKeys(a, b) {
  if (a[0] !== b[0]) return a[0] < b[0] ? -1 : 1;
  if (a[1] !== b[1]) return a[1] < b[1] ? -1 : 1;
  return 0;
}

/* Mirrors anchors.py block_label(): "¶12"; a markdown caption block by its figure's label,
   "Figure 2" / "Table 1" (P5 spec §7); any other shape "¶<pid>". */
export function blockLabel(pid) {
  const m = /-(fig|tab)(\d+)$/.exec(pid || "");
  if (m) return (m[1] === "tab" ? "Table " : "Figure ") + m[2];
  return "¶" + paragraphNumber(pid);
}

/* Mirrors anchors.py default_header(). */
export function defaultHeader(anchor) {
  if (!anchor || !anchor.pid) return "General comment";
  const label = blockLabel(anchor.pid);
  const quote = (anchor.quote || "").split(/\s+/).filter(Boolean).join(" ");
  if (!quote) return label;
  const cut = quote.length > 60 ? quote.slice(0, 59) + "…" : quote;
  return label + " · “" + cut + "”";
}
