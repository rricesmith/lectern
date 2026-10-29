"""web/diff.js, the word diff behind "Show changes" and tracked changes, run under Node."""
import random
from pathlib import Path

from jsharness import run_node

DRIVER = """
import fs from "node:fs";
import * as D from "./web/diff.js";
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const out = {};
out.tokens = input.tokens.map((t) => D.tokens(t));
out.diffs = input.diffs.map(([a, b, opts]) => D.diff(a, b, opts || undefined));
out.maps = input.maps.map(([a, b, s, e]) => D.mapRange(D.diff(a, b), s, e));
out.layouts = input.layouts.map(([a, b, opts]) => D.layout(D.diff(a, b), opts));
out.random = input.random.map(([a, b]) => {
  const ops = D.diff(a, b);
  const old = ops.filter((o) => o.op !== "+").map((o) => o.text).join("");
  const now = ops.filter((o) => o.op !== "-").map((o) => o.text).join("");
  const adjacent = ops.some((o, i) => i > 0 && o.op === ops[i - 1].op);
  const order = ops.some((o, i) => i > 0 && o.op === "-" && ops[i - 1].op === "+");
  return { old: old === a, now: now === b, adjacent: adjacent, order: order,
           empty: ops.some((o) => !o.text) };
});
process.stdout.write(JSON.stringify(out));
"""

LAKES = ("The lakes froze later in the warm winters, and the shallow lakes froze first in every "
         "winter of the record, which the results below make clear.")


def ops(*pairs):
    return [{"op": op, "text": text} for op, text in pairs]


def test_diff_js(tmp_path: Path):
    rng = random.Random(7)
    words = ["lake", "ice", "froze", "early", "late", "the", "a", ",", ".", "winter"]
    rand = []
    for _ in range(60):
        a = " ".join(rng.choice(words) for _ in range(rng.randint(0, 25)))
        b = a.split(" ")
        for _ in range(rng.randint(0, 6)):
            i = rng.randrange(len(b) + 1)
            if rng.random() < 0.5 and i < len(b):
                del b[i]
            else:
                b.insert(i, rng.choice(words))
        rand.append([a, " ".join(b)])
    edited = LAKES.replace("shallow", "smallest")
    q = LAKES.index("shallow lakes")
    payload = {
        "tokens": ["Hello, world  again.", "naïve café", ""],
        "diffs": [
            ["a b c", "a b c", None],
            ["the shallow lakes", "the smallest lakes", None],
            ["lakes froze", "Small lakes froze", None],
            ["lakes froze", "lakes froze early", None],
            ["Small lakes froze", "lakes froze", None],
            ["abc", "xyz", None],
            ["one two three four", "uno two tres four", {"maxCost": 1}],
            ["", "new", None],
        ],
        "maps": [
            [LAKES, edited, 0, 9],                        # untouched, before the edit
            [LAKES, edited, q, q + len("shallow lakes")],  # holds the edited word
            ["keep this gone", "keep gone", 5, 9],        # all deleted
            [LAKES, edited, 5, 5],                        # empty
            [LAKES, "New first words. " + LAKES, 0, 9],   # shifted by an insertion
            [LAKES, edited, q - 4, q + len("shallow")],   # ends on the replaced word
            [LAKES, edited, q + 2, q + 13],               # starts inside it
        ],
        "layouts": [
            [LAKES, edited, {"context": 2}],
            [LAKES, edited, {"context": 2, "mark": [q - 4, q + len("shallow lakes")]}],
            ["a b", "a c", None],
        ],
        "random": rand,
    }
    out = run_node(tmp_path, DRIVER, payload)

    assert out["tokens"][0] == ["Hello", ",", " ", "world", "  ", "again", "."]
    assert out["tokens"][1] == ["naïve", " ", "café"]
    assert out["tokens"][2] == []

    d = out["diffs"]
    assert d[0] == ops(("=", "a b c"))
    assert d[1] == ops(("=", "the "), ("-", "shallow"), ("+", "smallest"), ("=", " lakes"))
    assert d[2] == ops(("+", "Small "), ("=", "lakes froze"))
    assert d[3] == ops(("=", "lakes froze"), ("+", " early"))
    assert d[4] == ops(("-", "Small "), ("=", "lakes froze"))
    assert d[5] == ops(("-", "abc"), ("+", "xyz"))
    # Past the edit bound: the changed middle is shown as all replaced, the common ends kept.
    assert d[6] == ops(("-", "one two three"), ("+", "uno two tres"), ("=", " four"))
    assert d[7] == ops(("+", "new"))

    m = out["maps"]
    assert m[0] == {"start": 0, "end": 9}
    e = edited.index("smallest lakes")
    assert m[1] == {"start": e, "end": e + len("smallest lakes")}
    assert m[2] is None
    assert m[3] is None
    assert m[4] == {"start": len("New first words. "), "end": len("New first words. ") + 9}
    # A range ending inside a replaced word takes in the whole replacement; one starting inside
    # it begins where the replacement begins.
    assert m[5] == {"start": e - 4, "end": e + len("smallest")}
    assert m[6] == {"start": e, "end": e + len("smallest lakes")}

    plain, marked, short = out["layouts"]
    kinds = [p["kind"] for p in plain]
    assert kinds == ["gap", "eq", "del", "ins", "eq", "gap"]
    assert [p["text"] for p in plain if p["kind"] in ("del", "ins")] == ["shallow", "smallest"]
    assert all(p["text"].strip() for p in plain if p["kind"] == "eq")
    # The marked passage is flagged, and its unchanged words are never cut.
    flagged = "".join(p["text"] for p in marked if p["mark"])
    assert flagged == "the shallow lakes"
    assert [p["kind"] for p in short] == ["eq", "del", "ins"]

    for r in out["random"]:
        assert r == {"old": True, "now": True, "adjacent": False, "order": False,
                     "empty": False}
