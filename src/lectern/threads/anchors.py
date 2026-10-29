"""Quote + context anchors that follow their text through revisions.

An anchor is {pid, quote, prefix, suffix, snapshot?, seen?}: the block it was made on, the quoted
span ("" for the whole block) with up to CONTEXT characters on either side, the block's text when
the comment was made (`snapshot`), and its text when a reply last found it (`seen`). Blocks are
renumbered whenever edits insert or delete prose, so the pid is only a hint: resolution finds the
block by its content and uses the pid to break ties. The failure mode is a thread marked as a best
guess or as not found, never a comment silently attached to the wrong paragraph.

Resolution, in three steps:

1. **By similarity.** An anchor with a `seen` or `snapshot` scores every block by its similarity
   to the better of the two (shared word bigrams over all word bigrams). The best block is chosen
   confidently when it reaches HIGH and is MARGIN ahead of every other block, or when the pid's
   block is among those within MARGIN of the best. The quote is then looked for in that block
   only; when it is gone, it may still be placed elsewhere by step 2 (a sentence moved to another
   paragraph), and otherwise the status is "changed".
2. **By the quote.** The quote is looked for in every block, each occurrence scored by how much of
   the prefix and suffix it reproduces. The best is placed confidently when its context agrees
   (at least half of it, up to CONTEXT_AGREE characters) or when a quote of QUOTE_ALONE characters
   or more occurs once in the whole item; a tie across blocks goes to the pid's block.
3. **A best guess.** The best block of step 1, or, for an anchor with neither text, the block
   that contains most of its prefix + quote + suffix, scoring at least LOW. An old whole-block
   anchor has nothing to compare: its best guess is the pid's block.

Resolution.status is one of seven values, and web/anchors.js mirrors these spellings exactly:
    "exact"       - the quote occurs once in the block found.
    "context"     - it occurs there more than once; prefix/suffix picked the occurrence.
    "normalized"  - found there after collapsing whitespace runs.
    "block"       - a whole-block anchor; its block found confidently. No span.
    "changed"     - the block found confidently, but the quoted words were edited. No span.
    "approximate" - a best guess (step 3). No span.
    "orphan"      - nothing similar enough anywhere.

Scores are integer ratios (numerator, denominator), compared by cross-multiplication, never as
floats, so that the two mirrors agree exactly.

This module is pure. web/anchors.js mirrors it; tests/test_anchor_parity.py runs both over
the same fixtures and requires identical results.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass

import re

CONTEXT = 32
HIGH = (1, 2)
LOW = (1, 5)
MARGIN = (1, 10)
CONTEXT_AGREE = 16
QUOTE_ALONE = 24
SPAN_STATUSES = ("exact", "context", "normalized")

# One explicit whitespace class, shared verbatim (character-for-character) with the
# `WS_RE` in web/anchors.js's normalizeText(). Python's str.isspace() and JS's \s
# disagree at the margins -- isspace() treats \x1c-\x1f (file/group/record/unit
# separator) and \x85 (NEL) as whitespace but not \ufeff (BOM); \s is the mirror
# image -- so neither builtin can be used directly if the two normalisers are to agree
# on every input (tests/test_anchor_parity.py).
_WS_CHARS = (
    "\t\n\x0b\x0c\r\x1c\x1d\x1e\x1f \x85\xa0\u1680"
    "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)
_WS_RE = re.compile(f"[{_WS_CHARS}]")


@dataclass
class Resolution:
    pid: str | None
    start: int
    end: int
    status: str  # exact | context | normalized | block | changed | approximate | orphan


def make_anchor(pid, block_text, start, end):
    return {
        "pid": pid,
        "quote": block_text[start:end],
        "prefix": block_text[max(0, start - CONTEXT):start],
        "suffix": block_text[end:end + CONTEXT],
    }


def _all_occurrences(hay, needle):
    out, i = [], hay.find(needle)
    while i != -1:
        out.append(i)
        i = hay.find(needle, i + 1)
    return out


def _score_at(text, start, end, prefix, suffix):
    """Context-agreement score for a candidate span [start, end) in `text`:
    how much of the anchor's prefix/suffix the surrounding text reproduces.
    Shared by in-block disambiguation (_best_by_context) and the
    cross-block search in `resolve` step 4, so both use the same measure."""
    before = text[max(0, start - CONTEXT):start]
    after = text[end:end + CONTEXT]
    return _common_suffix(before, prefix) + _common_prefix(after, suffix)


def _best_by_context(text, hits, quote, prefix, suffix):
    """Score each occurrence (within one block) by how much of prefix/suffix
    it reproduces."""
    best, best_score = hits[0], -1
    for i in hits:
        score = _score_at(text, i, i + len(quote), prefix, suffix)
        if score > best_score:
            best, best_score = i, score
    return best


def _common_prefix(a, b):
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def _common_suffix(a, b):
    n = 0
    while n < min(len(a), len(b)) and a[-1 - n] == b[-1 - n]:
        n += 1
    return n


def _normalize(text):
    """Collapse whitespace runs, returning (normalized, index_map) where
    index_map[i] is the offset of normalized[i] in the original text."""
    out, index_map = [], []
    prev_space = False
    for i, ch in enumerate(text):
        if _WS_RE.match(ch):
            if prev_space:
                continue
            out.append(" ")
            index_map.append(i)
            prev_space = True
        else:
            out.append(ch)
            index_map.append(i)
            prev_space = False
    index_map.append(len(text))
    return "".join(out), index_map


def _find_normalized(text, quote):
    """Locate `quote` in `text` ignoring whitespace differences.
    Returns (start, end) in ORIGINAL offsets, or None."""
    ntext, imap = _normalize(text)
    nquote, _ = _normalize(quote)
    nquote = nquote.strip()
    if not nquote:
        return None
    i = ntext.find(nquote)
    if i == -1:
        return None
    return imap[i], imap[min(i + len(nquote), len(imap) - 1)]


@functools.lru_cache(maxsize=4096)
def features(text: str) -> frozenset:
    """The word bigrams of `text`, with "" standing for its start and its end, so that a
    one-word text has two features and an empty one has one. Words never hold the space that
    joins a pair, so no two pairs share a key."""
    seq = [""] + [w for w in _WS_RE.split(text) if w] + [""]
    return frozenset(a + " " + b for a, b in zip(seq, seq[1:]))


def similarity(a: frozenset, b: frozenset) -> tuple:
    """(shared, all): the Jaccard similarity of two feature sets, as a ratio."""
    shared = len(a & b)
    return shared, len(a) + len(b) - shared


def containment(fragment: frozenset, block: frozenset) -> tuple:
    """(shared, the fragment's own): how much of a fragment a block holds, as a ratio."""
    return len(fragment & block), len(fragment)


def _ge(p, q) -> bool:
    """p >= q, for ratios with positive denominators."""
    return p[0] * q[1] >= q[0] * p[1]


def _ahead(p, q, margin) -> bool:
    """p - q >= margin."""
    return (p[0] * q[1] - q[0] * p[1]) * margin[1] >= margin[0] * p[1] * q[1]


def _choose(scored, pid):
    """(chosen pid, best score, confident) over `scored`, [(pid, ratio)] in block order. The
    best is the first block with the highest score. Among the blocks within MARGIN of it, the
    pid's block is chosen when it is one of them; the choice is confident when the best reaches
    HIGH and either no other block is that close or the pid broke the tie."""
    best = scored[0]
    for s in scored[1:]:
        if not _ge(best[1], s[1]):
            best = s
    near = [s for s in scored if not _ahead(best[1], s[1], MARGIN)]
    by_pid = next((s for s in near if s[0] == pid), None)
    chosen = best if len(near) == 1 or by_pid is None else by_pid
    confident = _ge(best[1], HIGH) and (len(near) == 1 or by_pid is not None)
    return chosen[0], best[1], confident


def _in_block(text, quote, prefix, suffix):
    """(start, end, status) of the quote in one block's text, or None."""
    hits = _all_occurrences(text, quote)
    if len(hits) == 1:
        return hits[0], hits[0] + len(quote), "exact"
    if len(hits) > 1:
        i = _best_by_context(text, hits, quote, prefix, suffix)
        return i, i + len(quote), "context"
    found = _find_normalized(text, quote)
    if found:
        return found[0], found[1], "normalized"
    return None


def _by_quote(quote, prefix, suffix, pid, blocks):
    """The quote placed by itself (step 2), or None when it cannot be placed confidently.
    Every occurrence in every block (the whitespace-normalized match in a block with none
    verbatim) is scored by its context; the best is accepted when that context agrees, or when
    a long quote occurs once in the whole item. A tie across blocks goes to the pid's block."""
    candidates = []  # (bpid, start, end, score, normalized)
    for bpid, text in blocks:
        hits = _all_occurrences(text, quote)
        for i in hits:
            end = i + len(quote)
            candidates.append((bpid, i, end, _score_at(text, i, end, prefix, suffix), False))
        if not hits:
            found = _find_normalized(text, quote)
            if found:
                candidates.append((bpid, found[0], found[1],
                                   _score_at(text, found[0], found[1], prefix, suffix), True))
    if not candidates:
        return None
    best_score = max(c[3] for c in candidates)
    agrees = 2 * best_score >= min(2 * CONTEXT_AGREE, len(prefix) + len(suffix))
    if not agrees and not (len(quote) >= QUOTE_ALONE and len(candidates) == 1):
        return None
    best = [c for c in candidates if c[3] == best_score]
    tied = list(dict.fromkeys(c[0] for c in best))
    if len(tied) > 1 and pid not in tied:
        return None
    bpid = tied[0] if len(tied) == 1 else pid
    c = next(c for c in best if c[0] == bpid)
    if c[4]:
        status = "normalized"
    else:
        status = "exact" if sum(1 for x in candidates if x[0] == bpid) == 1 else "context"
    return Resolution(bpid, c[1], c[2], status)


def resolve(anchor, blocks) -> Resolution:
    """Where `anchor` points among `blocks`, [(pid, text)] in document order (module
    docstring)."""
    quote = anchor.get("quote") or ""
    pid = anchor.get("pid")
    prefix = anchor.get("prefix") or ""
    suffix = anchor.get("suffix") or ""
    texts = dict(blocks)
    refs = [features(anchor[k]) for k in ("seen", "snapshot") if isinstance(anchor.get(k), str)]
    scored = []
    if refs and blocks:
        for bpid, text in blocks:
            scores = [similarity(r, features(text)) for r in refs]
            scored.append((bpid, scores[0] if len(scores) == 1 or _ge(scores[0], scores[1])
                           else scores[1]))
        chosen, _best, confident = _choose(scored, pid)
        if confident:
            if not quote:
                return Resolution(chosen, 0, 0, "block")
            found = _in_block(texts[chosen], quote, prefix, suffix)
            if found:
                return Resolution(chosen, *found)
            return _by_quote(quote, prefix, suffix, pid, blocks) or \
                Resolution(chosen, 0, 0, "changed")
    elif quote and blocks:
        fragment = features(prefix + quote + suffix)
        scored = [(bpid, containment(fragment, features(text))) for bpid, text in blocks]
    if quote:
        placed = _by_quote(quote, prefix, suffix, pid, blocks)
        if placed:
            return placed
    if scored:
        chosen, best, _confident = _choose(scored, pid)
        if _ge(best, LOW):
            return Resolution(chosen, 0, 0, "approximate")
        return Resolution(None, 0, 0, "orphan")
    if not quote and pid in texts:
        return Resolution(pid, 0, 0, "approximate")
    return Resolution(None, 0, 0, "orphan")


def paragraph_number(pid) -> str:
    """'03-p12' -> '12'; any other shape is returned whole (or '' for None)."""
    m = re.search(r"-p(\d+)$", pid or "")
    return m.group(1) if m else (pid or "")


def truncate(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n - 1] + "…"


CAPTION_PID = re.compile(r"-(fig|tab)(\d+)$")


def block_label(pid) -> str:
    """How a header names a block: '03-p12' -> '¶12'; a markdown caption block
    by the label its figure shows, '03-fig2' -> 'Figure 2', '03-tab1' -> 'Table 1'; any other
    shape '¶<pid>'. Mirrored by blockLabel() in web/anchors.js."""
    m = CAPTION_PID.search(pid or "")
    if m:
        return ("Table " if m.group(1) == "tab" else "Figure ") + m.group(2)
    return "¶" + paragraph_number(pid)


def default_header(anchor) -> str:
    """The thread header written when a comment gives none; mirrored by defaultHeader() in
    web/anchors.js. Whitespace in the quote is collapsed so the header is one line."""
    if not anchor or not anchor.get("pid"):
        return "General comment"
    label = block_label(anchor["pid"])
    quote = " ".join((anchor.get("quote") or "").split())
    if quote:
        return f"{label} · “{truncate(quote, 60)}”"
    return label
