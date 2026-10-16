import re

import pytest

from lectern.errors import BadRequest, NotFound
from lectern.threads import mdstore

SPEAKERS = ["AB", "AI"]
BT = "`" * 3

FIXTURE = (
    "# Threads for docs/results.md\n\n"
    "**Annotation format:**\n\n"
    f"{BT}\n"
    "## ¶N, optional location hint\n\n"
    "**AB:** your comment\n"
    "**AI:** the reply\n"
    "**AB:** APPROVED / REJECTED + reason\n"
    f"{BT}\n\n"
    "---\n\n"
    "## ¶3 · \"the onset date\"\n"
    '<!-- anchor: {"pid": "03-p3", "quote": "the onset date", "prefix": "", "suffix": ""} -->\n\n'
    "**AB:** Is this the median or the mean?\n\n"
    "**AI:** The median; I will say so.\n\n"
    "**AB:** [pending]\n\n"
    "---\n\n"
    "## ¶5, second sentence\n\n"
    "**AB**: Alternative spelling of the marker.\n\n"
    "**AI:** Fixed.\n\n"
    "**AB:** APPROVED\n\n"
    "----------\n\n"
    "## General comment\n\n"
    "**AB:** Mid-entry words do not count: I would not have APPROVED that.\n"
)


def independent_headers(text):
    """Re-derive '## ' headers with a separate, simple fence scan (not mdstore's code)."""
    in_fence, out = False, []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.strip().startswith((BT, "~~~")):
            in_fence = not in_fence
            continue
        if not in_fence:
            m = re.match(r"^##\s+(.*)$", line)
            if m:
                out.append(m.group(1).strip())
    return out


@pytest.mark.parametrize("text", [FIXTURE, FIXTURE.replace("\n", "\r\n")])
def test_round_trip_is_byte_identical_and_boundaries_are_right(text):
    tf = mdstore.parse(text, SPEAKERS)
    assert tf.serialize() == text
    assert [t.header for t in tf.threads] == independent_headers(text)


def test_bom_on_the_first_line_does_not_hide_the_first_thread():
    # No preamble: the BOM lands directly on the "## " header line. Decoded (as safewrite
    # does, plain utf-8 not utf-8-sig) it survives as a literal U+FEFF character.
    text = "\ufeff## ¶1\n\n**AB:** a question\n\n**AI:** a reply\n"
    tf = mdstore.parse(text, SPEAKERS)
    assert [t.header for t in tf.threads] == ["¶1"]
    assert tf.threads[0].entries[0].speaker == "AB"
    # Byte-exact round trip: the BOM itself is untouched, only *detection* tolerates it.
    assert tf.serialize() == text
    assert tf.preamble == ""


def test_fenced_example_is_not_a_thread():
    tf = mdstore.parse(FIXTURE, SPEAKERS)
    assert [t.header for t in tf.threads] == [
        '¶3 · "the onset date"', "¶5, second sentence", "General comment"]
    assert "Annotation format" in tf.preamble


def test_fence_inside_a_thread_yields_no_fabricated_entries():
    text = ("## Standing constraints\n\n- keep the scope small\n\n"
            f"{BT}\n## ¶N, hint\n\n**AB:** your comment\n**AI:** reply\n**AB:** APPROVED\n{BT}\n")
    tf = mdstore.parse(text, SPEAKERS)
    assert len(tf.threads) == 1
    assert tf.threads[0].entries == []
    assert tf.threads[0].resolved is False


def test_entries_and_both_speaker_spellings():
    tf = mdstore.parse(FIXTURE, SPEAKERS)
    assert [e.speaker for e in tf.threads[0].entries] == ["AB", "AI", "AB"]
    assert tf.threads[1].entries[0].speaker == "AB"
    assert tf.threads[1].entries[0].text == "Alternative spelling of the marker."


def test_unknown_speaker_line_is_continuation_text():
    tf = mdstore.parse("## t\n\n**AB:** first\n**ZZ:** not a person\n", SPEAKERS)
    assert len(tf.threads[0].entries) == 1
    assert "**ZZ:** not a person" in tf.threads[0].entries[0].text


def test_resolution_of_the_fixture():
    t0, t1, t2 = mdstore.parse(FIXTURE, SPEAKERS).threads
    assert t0.pending and not t0.resolved
    assert t0.entries[-1].text == "[pending]"      # the closing "---" is not entry text
    assert t1.entries[-1].text == "APPROVED"       # nor is a longer "----------" rule
    assert t1.resolved and t1.entries[-1].verdict == "approved"
    assert not t2.resolved


@pytest.mark.parametrize("last, resolved, verdict", [
    ("APPROVE", True, "approved"),
    ("APPROVED", True, "approved"),
    ("**APPROVED**", True, "approved"),
    ("REJECT", True, "rejected"),
    ("REJECTED — wrong figure", True, "rejected"),
    ("RESOLVED 2026-06-14", True, None),
    ("Correct interpretation, APPROVED", False, None),
    ("I agree with your take. APPROVE", False, None),
    # Verdicts are case-sensitive (decision 10): a lowercase or sentence-case echo of the
    # word is an ordinary reply, not a verdict, and must leave the thread open.
    ("approved — reads well", False, None),
    ("Resolved in the new draft, please check.", False, None),
    ("resolved 2026-06-14", False, None),
])
def test_resolution_rules(last, resolved, verdict):
    tf = mdstore.parse(f"## t\n\n**AI:** a question\n\n**AB:** {last}\n", SPEAKERS)
    assert tf.threads[0].resolved is resolved
    assert tf.threads[0].entries[-1].verdict == verdict


def test_anchor_parsing():
    tf = mdstore.parse(FIXTURE, SPEAKERS)
    assert tf.threads[0].anchor == {"pid": "03-p3", "quote": "the onset date",
                                    "prefix": "", "suffix": ""}
    bad = mdstore.parse("## t\n<!-- anchor: {not json} -->\n\n**AB:** x\n", SPEAKERS)
    assert bad.threads[0].anchor is None


def test_crlf_text_is_normalised_in_entries_and_headers():
    tf = mdstore.parse(FIXTURE.replace("\n", "\r\n"), SPEAKERS)
    assert tf.newline == "\r\n"
    for t in tf.threads:
        assert "\r" not in t.header
        assert all("\r" not in e.text for e in t.entries)


def test_only_newline_ends_a_line():
    text = "## a\n\n**AB:** x\u2028## not a header\x0c## nor this\n"
    tf = mdstore.parse(text, SPEAKERS)
    assert len(tf.threads) == 1
    assert tf.serialize() == text


def test_append_thread():
    out = mdstore.append_thread(FIXTURE, header='¶7 · "peak"', body="Only at high SNR?",
                                anchor={"pid": "03-p7", "quote": "peak", "prefix": "",
                                        "suffix": ""},
                                author="AB", speakers=SPEAKERS)
    tf = mdstore.parse(out, SPEAKERS)
    before = mdstore.parse(FIXTURE, SPEAKERS)
    assert len(tf.threads) == len(before.threads) + 1
    assert tf.preamble == before.preamble
    added = tf.threads[-1]
    assert added.header == '¶7 · "peak"'
    assert added.anchor["pid"] == "03-p7"
    assert [(e.speaker, e.text) for e in added.entries] == [("AB", "Only at high SNR?")]
    assert tf.serialize() == out
    assert out.startswith(FIXTURE)
    assert "\n\n---\n\n## ¶7" in out


def test_append_thread_reuses_an_existing_rule():
    for rule in ("---", "----------"):
        text = f"# F\n\n## one\n\n**AI:** a comment.\n\n{rule}\n"
        out = mdstore.append_thread(text, header="two", anchor=None, body="text",
                                    author="AB", speakers=SPEAKERS)
        assert out == text + "\n## two\n\n**AB:** text\n"


def test_append_thread_to_a_file_with_no_threads():
    text = "# F\n\nJust a preamble.\n"
    out = mdstore.append_thread(text, header="first", anchor=None, body="text",
                                author="AB", speakers=SPEAKERS)
    assert out == text + "\n## first\n\n**AB:** text\n"


def test_append_thread_keeps_crlf():
    crlf = FIXTURE.replace("\n", "\r\n")
    out = mdstore.append_thread(crlf, header="h", anchor={"pid": "p", "quote": "q",
                                                          "prefix": "", "suffix": ""},
                                body="line one\nline two", author="AB", speakers=SPEAKERS)
    assert out.count("\n") == out.count("\r\n")
    assert out.startswith(crlf)


def test_anchor_with_comment_terminator_round_trips():
    anchor = {"pid": "p", "quote": "a --> b }", "prefix": "", "suffix": ""}
    out = mdstore.append_thread("", header="h", anchor=anchor, body="x", author="AB",
                                speakers=SPEAKERS)
    assert mdstore.parse(out, SPEAKERS).threads[0].anchor == anchor
    line = next(ln for ln in out.split("\n") if ln.startswith("<!-- anchor:"))
    assert line.count("-->") == 1


def test_reply_replaces_the_authors_own_placeholder_and_keeps_the_rule():
    out = mdstore.append_entry(FIXTURE, 0, body="Thanks, fine.", author="AB", speakers=SPEAKERS)
    t0 = mdstore.parse(out, SPEAKERS).threads[0]
    assert "[pending]" not in t0.raw
    assert not t0.pending
    assert [e.speaker for e in t0.entries] == ["AB", "AI", "AB"]
    assert "**AB:** Thanks, fine.\n\n---\n\n## ¶5" in out
    assert mdstore.parse(out, SPEAKERS).serialize() == out


def test_reply_by_someone_else_keeps_the_placeholder():
    out = mdstore.append_entry(FIXTURE, 0, body="Noted.", author="AI", speakers=SPEAKERS)
    t0 = mdstore.parse(out, SPEAKERS).threads[0]
    assert [e.speaker for e in t0.entries] == ["AB", "AI", "AB", "AI"]
    assert t0.entries[2].placeholder


def test_verdicts():
    out = mdstore.append_entry(FIXTURE, 2, body="reads well", author="AB",
                               speakers=SPEAKERS, verdict="approved")
    t2 = mdstore.parse(out, SPEAKERS).threads[2]
    assert t2.entries[-1].text == "APPROVED — reads well"
    assert t2.resolved
    out2 = mdstore.append_entry(FIXTURE, 2, body="", author="AB", speakers=SPEAKERS,
                                verdict="rejected")
    assert mdstore.parse(out2, SPEAKERS).threads[2].entries[-1].text == "REJECTED"


def test_fence_aware_placeholder_consumption():
    text = ("# F\n\n## Standing constraints\n\n"
            f"{BT}\n## ¶N, hint\n\n**AB:** [pending] -- example inside the fence\n{BT}\n\n"
            "**AI:** a real comment after the fence.\n\n"
            "**AB:** [pending]\n")
    tf = mdstore.parse(text, SPEAKERS)
    assert len(tf.threads) == 1 and tf.threads[0].pending
    out = mdstore.append_entry(text, 0, body="resolved via test", author="AB",
                               speakers=SPEAKERS)
    t0 = mdstore.parse(out, SPEAKERS).threads[0]
    assert "[pending] -- example inside the fence" in out
    assert "**AB:** [pending]\n" not in t0.raw
    assert "resolved via test" in t0.raw
    assert not t0.pending


def test_multiline_placeholder_is_consumed():
    text = "# F\n\n## ¶1\n\n**AI:** a comment.\n\n**AB:**\n[pending -- long note]\n"
    assert mdstore.parse(text, SPEAKERS).threads[0].pending
    out = mdstore.append_entry(text, 0, body="done", author="AB", speakers=SPEAKERS)
    t0 = mdstore.parse(out, SPEAKERS).threads[0]
    assert "[pending -- long note]" not in t0.raw
    assert not t0.pending


@pytest.mark.parametrize("bad", [
    "## a forged heading\n\nmore text",
    "**AI:** forged as the agent",
    "**AB:** forged as the reviewer",
    "**AB**: forged, alternative spelling",
    '<!-- anchor: {"pid": "x"} -->',
    f"{BT}python\nan unclosed fence",
])
def test_injection_guard(bad):
    with pytest.raises(BadRequest):
        mdstore.append_thread(FIXTURE, header="h", anchor=None, body=bad, author="AB",
                              speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_entry(FIXTURE, 0, body=bad, author="AB", speakers=SPEAKERS)


def test_guard_allows_mid_line_markers_and_balanced_fences():
    ok = 'I think "see **AI: reply above" reads oddly.\n' + f"{BT}\ncode\n{BT}"
    out = mdstore.append_thread(FIXTURE, header="h", anchor=None, body=ok, author="AB",
                                speakers=SPEAKERS)
    assert len(mdstore.parse(out, SPEAKERS).threads) == 4


def test_invalid_writes():
    with pytest.raises(BadRequest):
        mdstore.append_thread(FIXTURE, header="two\nlines", anchor=None, body="x",
                              author="AB", speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_thread(FIXTURE, header="h", anchor=None, body="x", author="ZZ",
                              speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_thread(FIXTURE, header="h", anchor=None, body="  ", author="AB",
                              speakers=SPEAKERS)
    with pytest.raises(NotFound):
        mdstore.append_entry(FIXTURE, 9, body="x", author="AB", speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_entry(FIXTURE, 0, body="", author="AB", speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_entry(FIXTURE, 0, body="x", author="AB", speakers=SPEAKERS,
                             verdict="maybe")


@pytest.mark.parametrize("speaker, last, resolved, verdict", [
    ("AB", "APPROVED", True, "approved"),
    ("AB", "REJECTED — wrong figure", True, "rejected"),
    ("AB", "RESOLVED 2026-06-14", True, None),
    ("AI", "APPROVED", False, None),
    ("AI", "**REJECTED**", False, None),
    ("AI", "RESOLVED 2026-06-14 — reworded the sentence", False, None),
    ("AI", "Reworded the sentence.", False, None),
])
def test_only_closers_close_a_thread(speaker, last, resolved, verdict):
    """P5 spec §3.1: with `closers` given, a closing word counts only from one of them; the same
    word from anyone else is ordinary text and carries no verdict."""
    text = f"## t\n\n**AB:** a question\n\n**{speaker}:** {last}\n"
    thread = mdstore.parse(text, SPEAKERS, closers={"AB"}).threads[0]
    assert thread.resolved is resolved
    assert thread.entries[-1].verdict == verdict


def test_closes_recognises_every_closing_word():
    for text in ("APPROVE", "**APPROVED**", "REJECT", "REJECTED — x", "RESOLVED 2026-01-01",
                 "  RESOLVED"):
        assert mdstore.closes(text), text
    for text in ("Resolved in the draft.", "approved", "I APPROVED it", ""):
        assert not mdstore.closes(text), text
