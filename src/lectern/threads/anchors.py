"""Quote + context anchors.

An anchor is {pid, quote, prefix, suffix}. `pid` is a HINT, not the source of
truth: paragraphs get renumbered whenever edits insert or reorder prose, so
resolution falls back to a document-wide search before giving up. The failure
mode is a visible "orphaned" thread, never a comment silently attached to the
wrong sentence.

Resolution.status is one of six values, and web/anchors.js mirrors these
spellings exactly:
    "block"      - paragraph-level comment (no quote); resolved to the pid's
                   block as a whole, no span. Nothing was matched against
                   text, so this is never confused with a real span match.
    "exact"      - the quote occurs exactly once in the named (pid) block.
    "context"    - the quote occurs more than once in the named block;
                   prefix/suffix context picked the right occurrence.
    "normalized" - the quote wasn't found verbatim in the named block, but
                   was found after collapsing whitespace runs.
    "section"    - not found (or not uniquely placeable) in the named block;
                   found elsewhere in the document via a context-scored
                   search across every block, with a single best-scoring
                   block.
    "orphan"     - not found anywhere, OR the cross-block search's best
                   score is tied across more than one DISTINCT BLOCK (at
                   ANY score, including zero). That is the one orphan rule
                   for step 4: ambiguity is about which BLOCK is right, so
                   a tie confined to one block (multiple offsets in the
                   same block scoring equally) is not ambiguous -- the
                   block is right and only the offset is uncertain -- but a
                   tie that spans two or more blocks means the search
                   cannot tell which sentence the comment belongs to, and
                   must say so rather than guess.

This module is pure. web/anchors.js mirrors it; tests/test_anchor_parity.py runs both over
the same fixtures and requires identical results.
"""
from __future__ import annotations

from dataclasses import dataclass

import re

CONTEXT = 32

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
    status: str  # block | exact | context | normalized | section | orphan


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


def resolve(anchor, blocks):
    quote = anchor.get("quote") or ""
    pid = anchor.get("pid")
    prefix = anchor.get("prefix", "")
    suffix = anchor.get("suffix", "")
    by_pid = dict(blocks)

    if not quote:
        # Paragraph-level comment: no span, just the block. Nothing was
        # matched against text, so this must not be reported as "exact" --
        # a caller needs to be able to tell the two apart.
        if pid in by_pid:
            return Resolution(pid, 0, 0, "block")
        return Resolution(None, 0, 0, "orphan")

    # 1 + 2: exact match in the named block, context-disambiguated.
    text = by_pid.get(pid)
    if text is not None:
        hits = _all_occurrences(text, quote)
        if len(hits) == 1:
            return Resolution(pid, hits[0], hits[0] + len(quote), "exact")
        if len(hits) > 1:
            i = _best_by_context(text, hits, quote, prefix, suffix)
            return Resolution(pid, i, i + len(quote), "context")

        # 3: whitespace-normalized retry in the named block.
        found = _find_normalized(text, quote)
        if found:
            return Resolution(pid, found[0], found[1], "normalized")

    # 4: section-wide search, scored GLOBALLY across every block. A
    # block-first "return on the first block containing the quote" would
    # let an exact-quote-but-wrong-context match in an earlier block beat a
    # perfect context match in a later one -- exactly the silent
    # mis-attachment this module exists to prevent. So: gather every
    # candidate span from every block (each exact occurrence, or the
    # normalized match if a block has no exact ones), score each with the
    # same prefix/suffix measure used in-block, and take the single best.
    candidates = []  # (bpid, start, end, score)
    for bpid, btext in blocks:
        hits = _all_occurrences(btext, quote)
        if hits:
            for i in hits:
                end = i + len(quote)
                candidates.append(
                    (bpid, i, end, _score_at(btext, i, end, prefix, suffix)))
        else:
            found = _find_normalized(btext, quote)
            if found:
                start, end = found
                candidates.append(
                    (bpid, start, end,
                     _score_at(btext, start, end, prefix, suffix)))

    if candidates:
        best_score = max(c[3] for c in candidates)
        best_candidates = [c for c in candidates if c[3] == best_score]
        distinct_at_best = {c[0] for c in best_candidates}
        if len(distinct_at_best) > 1:
            # More than one DISTINCT BLOCK ties for the best score -- at
            # ANY score, zero or not. A same-score tie confined to a
            # single block is not ambiguous (the block is right, only the
            # offset is uncertain -- same as in-block _best_by_context);
            # but a tie spanning multiple blocks means the search cannot
            # tell which sentence the comment belongs to. Don't guess --
            # orphan instead of silently attaching to the wrong sentence
            # (or, worse, to whichever block happened to sort first).
            return Resolution(None, 0, 0, "orphan")
        best = best_candidates[0]
        return Resolution(best[0], best[1], best[2], "section")

    # 5: orphan.
    return Resolution(None, 0, 0, "orphan")


def paragraph_number(pid) -> str:
    """'03-p12' -> '12'; any other shape is returned whole (or '' for None)."""
    m = re.search(r"-p(\d+)$", pid or "")
    return m.group(1) if m else (pid or "")


def truncate(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n - 1] + "…"


CAPTION_PID = re.compile(r"-(fig|tab)(\d+)$")


def block_label(pid) -> str:
    """How a header names a block: '03-p12' -> '¶12'; a markdown caption block (P5 spec §7)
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
