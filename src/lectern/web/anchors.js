/* Quote + context anchors that follow their text through revisions: a mirror of
   lectern/threads/anchors.py, whose docstring has the rule. Change one, change the other;
   tests/test_anchor_parity.py runs both over the same fixtures.

   Resolution.status is one of seven values:
     "exact"       - the quote occurs once in the block found.
     "context"     - it occurs there more than once; prefix/suffix picked the occurrence.
     "normalized"  - found there after collapsing whitespace runs.
     "block"       - a whole-block anchor; its block found confidently. No span.
     "changed"     - the block found confidently, but the quoted words were edited. No span.
     "approximate" - a best guess. No span.
     "orphan"      - nothing similar enough anywhere.

   Scores are integer ratios [numerator, denominator], compared by cross-multiplication. */

export const CONTEXT = 32;
export const HIGH = [1, 2];
export const LOW = [1, 5];
export const MARGIN = [1, 10];
export const CONTEXT_AGREE = 16;
export const QUOTE_ALONE = 24;
export const SPAN_STATUSES = ["exact", "context", "normalized"];

/* One explicit whitespace class, shared verbatim (character-for-character) with the
   _WS_CHARS in threads/anchors.py's _normalize(). Python's str.isspace() and JS's \s
   disagree at the margins -- isspace() treats \x1c-\x1f (file/group/record/unit
   separator) and \x85 (NEL) as whitespace but not \ufeff (BOM); \s is the mirror
   image -- so neither builtin can be used directly if the two normalisers are to agree
   on every input (tests/test_anchor_parity.py). */
const WS_RE = /[\t\n\x0b\x0c\r\x1c-\x1f \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]/;
const WS_RUN = new RegExp(WS_RE.source + "+");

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

/* Word bigrams, "" standing for the start and the end (anchors.py features()). Cached by
   text: a page resolves every thread of an item against the same blocks. */
const featureCache = new Map();

export function features(text) {
  let f = featureCache.get(text);
  if (f) return f;
  const seq = [""].concat(text.split(WS_RUN).filter(Boolean), [""]);
  f = new Set();
  for (let i = 0; i + 1 < seq.length; i++) f.add(seq[i] + " " + seq[i + 1]);
  if (featureCache.size >= 4096) featureCache.clear();
  featureCache.set(text, f);
  return f;
}

function sharedSize(a, b) {
  const [small, large] = a.size <= b.size ? [a, b] : [b, a];
  let n = 0;
  small.forEach((x) => { if (large.has(x)) n++; });
  return n;
}

export function similarity(a, b) {
  const shared = sharedSize(a, b);
  return [shared, a.size + b.size - shared];
}

export function containment(fragment, block) {
  return [sharedSize(fragment, block), fragment.size];
}

function ge(p, q) { return p[0] * q[1] >= q[0] * p[1]; }

function ahead(p, q, margin) {
  return (p[0] * q[1] - q[0] * p[1]) * margin[1] >= margin[0] * p[1] * q[1];
}

/* anchors.py _choose(): {pid, best, confident} over [{pid, score}] in block order. */
function choose(scored, pid) {
  let best = scored[0];
  for (let i = 1; i < scored.length; i++) if (!ge(best.score, scored[i].score)) best = scored[i];
  const near = scored.filter((s) => !ahead(best.score, s.score, MARGIN));
  const byPid = near.find((s) => s.pid === pid) || null;
  const chosen = near.length === 1 || !byPid ? best : byPid;
  const confident = ge(best.score, HIGH) && (near.length === 1 || byPid !== null);
  return { pid: chosen.pid, best: best.score, confident: confident };
}

function inBlock(text, quote, prefix, suffix) {
  const hits = allOccurrences(text, quote);
  if (hits.length === 1) return { start: hits[0], end: hits[0] + quote.length, status: "exact" };
  if (hits.length > 1) {
    const i = bestByContext(text, hits, quote, prefix, suffix);
    return { start: i, end: i + quote.length, status: "context" };
  }
  const norm = findNormalized(text, quote);
  return norm ? { start: norm.start, end: norm.end, status: "normalized" } : null;
}

/* anchors.py _by_quote(): the quote placed by itself, or null. */
function byQuote(quote, prefix, suffix, pid, blocks) {
  const candidates = [];
  blocks.forEach((b) => {
    const hits = allOccurrences(b.text, quote);
    hits.forEach((i) => {
      const end = i + quote.length;
      candidates.push({ pid: b.pid, start: i, end: end,
                        score: scoreAt(b.text, i, end, prefix, suffix), normalized: false });
    });
    if (!hits.length) {
      const nn = findNormalized(b.text, quote);
      if (nn) candidates.push({ pid: b.pid, start: nn.start, end: nn.end,
                                score: scoreAt(b.text, nn.start, nn.end, prefix, suffix),
                                normalized: true });
    }
  });
  if (!candidates.length) return null;
  const bestScore = candidates.reduce((m, c) => Math.max(m, c.score), -Infinity);
  const agrees = 2 * bestScore >= Math.min(2 * CONTEXT_AGREE, prefix.length + suffix.length);
  if (!agrees && !(quote.length >= QUOTE_ALONE && candidates.length === 1)) return null;
  const best = candidates.filter((c) => c.score === bestScore);
  const tied = [...new Set(best.map((c) => c.pid))];
  if (tied.length > 1 && !tied.includes(pid)) return null;
  const bpid = tied.length === 1 ? tied[0] : pid;
  const c = best.find((x) => x.pid === bpid);
  const status = c.normalized ? "normalized"
    : candidates.filter((x) => x.pid === bpid).length === 1 ? "exact" : "context";
  return { pid: bpid, start: c.start, end: c.end, status: status };
}

export function resolveAnchor(anchor, blocks) {
  anchor = anchor || {};
  const quote = anchor.quote || "";
  const pid = anchor.pid;
  const prefix = anchor.prefix || "";
  const suffix = anchor.suffix || "";
  const texts = new Map(blocks.map((b) => [b.pid, b.text]));
  const refs = ["seen", "snapshot"].filter((k) => typeof anchor[k] === "string")
    .map((k) => features(anchor[k]));
  let scored = [];
  if (refs.length && blocks.length) {
    scored = blocks.map((b) => {
      const scores = refs.map((r) => similarity(r, features(b.text)));
      return { pid: b.pid,
               score: scores.length === 1 || ge(scores[0], scores[1]) ? scores[0] : scores[1] };
    });
    const c = choose(scored, pid);
    if (c.confident) {
      if (!quote) return { pid: c.pid, start: 0, end: 0, status: "block" };
      const found = inBlock(texts.get(c.pid), quote, prefix, suffix);
      if (found) return { pid: c.pid, start: found.start, end: found.end, status: found.status };
      return byQuote(quote, prefix, suffix, pid, blocks) ||
        { pid: c.pid, start: 0, end: 0, status: "changed" };
    }
  } else if (quote && blocks.length) {
    const fragment = features(prefix + quote + suffix);
    scored = blocks.map((b) => ({ pid: b.pid, score: containment(fragment, features(b.text)) }));
  }
  if (quote) {
    const placed = byQuote(quote, prefix, suffix, pid, blocks);
    if (placed) return placed;
  }
  if (scored.length) {
    const c = choose(scored, pid);
    if (ge(c.best, LOW)) return { pid: c.pid, start: 0, end: 0, status: "approximate" };
    return { pid: null, start: 0, end: 0, status: "orphan" };
  }
  if (!quote && texts.has(pid)) return { pid: pid, start: 0, end: 0, status: "approximate" };
  return { pid: null, start: 0, end: 0, status: "orphan" };
}

/* Where an anchor's quote stands in `text` (a snapshot or last-seen text): {start, end}, its
   prefix and suffix picking among several occurrences, or null. The page's own helper (no
   Python mirror): it places a changed quote before mapping it through the diff. */
export function quoteIn(text, anchor) {
  const quote = (anchor && anchor.quote) || "";
  if (!quote || typeof text !== "string") return null;
  const hits = allOccurrences(text, quote);
  if (hits.length) {
    const i = bestByContext(text, hits, quote, anchor.prefix || "", anchor.suffix || "");
    return { start: i, end: i + quote.length };
  }
  return findNormalized(text, quote);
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
   resolved; a block found without a span on that block at -1 (ahead of span comments in the
   same paragraph); an orphan or unresolved anchor on its pid hint at -1; with nothing known it
   goes last. */
export function threadSortKey(res, anchor) {
  if (res && res.pid && SPAN_STATUSES.includes(res.status)) {
    return [pidOrdinal(res.pid), res.start];
  }
  if (res && res.pid) return [pidOrdinal(res.pid), -1];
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
   "Figure 2" / "Table 1"; any other shape "¶<pid>". */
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
