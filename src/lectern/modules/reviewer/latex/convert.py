"""The LaTeX conversion engine (P4 spec §3.3, §4): tokens -> nodes in one pass over the body,
inputs inlined as they are met.

The engine reads tokens (expanding user macros), keeps the output sinks (the top level makes
paragraph blocks; a container -- a list, a table, a caption -- builds one block's HTML), the
formatting frames that close and reopen across paragraph breaks, the counters and the labels.
What each command and environment does is in `handlers.py`, looked up in the tables the reader
passes in, so a project plugin can subclass the reader with extended tables (spec §4.9).

Anything only known after the whole pass -- a number the `.aux` may override, a reference, a
citation -- is written as a placeholder `\\x00D<n>\\x00` and resolved by the reader
(`Converter.deferred`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import mathenv
from .lexer import (ALIGN, BGROUP, CS, EGROUP, MATH, PAR, PARAM, RAWARG, SPACE, SPECIAL_KINDS,
                    TEXT, TILDE, VERB, VERBATIM, Token, detokenize)
from .macros import MAX_DEPTH, MAX_TOKENS, substitute
from .nodes import (PLACEHOLDER, Block, Heading, ItemEnd, Numbered, Slot, esc, letters,
                    text_html)
from .sources import FileSet

LEVELS = {"part": -1, "chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3,
          "paragraph": 4, "subparagraph": 5}
COUNTER_OF_LEVEL = ("chapter", "section", "subsection", "subsubsection", "paragraph",
                    "subparagraph")
KIND_NAMES = {"chapter": "Chapter", "section": "Section", "subsection": "Section",
              "subsubsection": "Section", "paragraph": "Section", "subparagraph": "Section",
              "figure": "Figure", "subfigure": "Figure", "table": "Table",
              "equation": "Equation", "item": "Item", "footnote": "Footnote"}
MAX_INPUT_DEPTH = 20    # nested \input / \include files
# Runs inside runs (arguments, cells, floats; spec §4.9): far below Python's recursion limit
# (up to about 14 frames a level), far above any real document.
MAX_NESTING = 30
# What an item-making include sets aside of the main body's context (spec §3.2: the main body
# between includes is not rendered, so nothing it leaves open reaches an item).
CONTEXT = ("sinks", "frames", "env_stack", "floats", "pending_slots", "enum_depth")


class TopSink:
    """Paragraphs and block nodes at the top level of the body."""
    container = False

    def __init__(self, conv):
        self.conv = conv
        self.nodes = []
        self.parts = None
        self.start = self.end = None
        self.content = False
        self.node = None

    def _open(self, tok):
        self.parts = [self.conv.reopen_tags(self)]
        self.start = self.end = (tok.src, tok.line)
        self.content = False

    def inline(self, html, tok):
        if self.parts is None:
            self._open(tok)
        self.parts.append(html)
        self.end = (tok.src, tok.line)
        self.content = True

    def space(self, tok):
        if self.parts is not None and self.content and not self.parts[-1].endswith(" "):
            self.parts.append(" ")

    def linebreak(self, tok):
        if self.parts is not None and self.content:
            self.inline("<br>", tok)

    def emit_tag(self, html):
        if self.parts is not None:
            self.parts.append(html)

    def is_open(self):
        return self.parts is not None

    def par(self):
        if self.parts is None:
            return
        parts, self.parts = self.parts, None
        if not self.content:
            return
        inner = "".join(parts).rstrip(" ") + self.conv.close_tags(self)
        self.nodes.append(Block("p", inner, self.start, self.end))

    def add(self, node):
        self.par()
        self.nodes.append(node)


class ContainerSink:
    """One block's inner HTML (a list, a quotation, a table float, a caption, a heading title):
    a paragraph break inside it is a line break, and block constructs are drawn inline."""
    container = True

    def __init__(self, conv, kind, tok, node=None):
        self.conv = conv
        self.kind = kind
        self.parts = []
        self.start = self.end = (tok.src, tok.line)
        self.content = False
        self.fresh = True             # nothing since the last item or line break
        self.node = node
        self.list_tag = None
        self.item_open = False
        self.counter = 0
        self.enum_level = 0

    def inline(self, html, tok):
        self.parts.append(html)
        self.end = (tok.src, tok.line)
        if html.strip():
            self.content = True
            self.fresh = False

    def space(self, tok):
        if self.parts and not self.fresh and not self.parts[-1].endswith(" "):
            self.parts.append(" ")

    def linebreak(self, tok):
        if not self.fresh:
            self.parts.append("<br>")
            self.fresh = True

    def emit_tag(self, html):
        self.parts.append(html)

    def is_open(self):
        return True

    def par(self):
        self.linebreak(None)

    def add(self, node):
        self.inline(node.html() if isinstance(node, Block) else "", Token(TEXT, "", *node.end))

    def html(self) -> str:
        out = "".join(self.parts)
        while out.endswith("<br>"):
            out = out[:-4]
        return out.strip()


class NullSink(ContainerSink):
    """Output that is thrown away: the preamble, the inside of a figure environment. Remembers
    whether any text arrived (spec §5.1: other text in a figure is a check note)."""

    def inline(self, html, tok):
        if PLACEHOLDER.sub("", re.sub(r"<[^>]*>", "", html)).strip():
            self.content = True

    def emit_tag(self, html):
        pass

    def linebreak(self, tok):
        pass

    def add(self, node):
        pass


@dataclass
class Tag:
    open: str
    close: str
    reopen: str
    sink: object
    typewriter: bool = False
    emitted: bool = False


@dataclass
class Frame:
    tags: list = field(default_factory=list)
    arg: bool = False             # a command's argument or an environment: no } closes it
    tok: Token | None = None      # the { that opened it (None: not a { group)
    envs: int = 0                 # environments open when it was pushed


@dataclass
class EnvEntry:
    name: str
    end: object                   # callable(tok)
    tok: Token
    frame: Frame | None = None    # the group the environment is (spec §4.2), set by \begin
    origin: int = 0               # a user environment: the expansion its code belongs to


@dataclass
class InputCtx:
    """One input file being read. Its end closes what the file opened and left open (spec
    §3.3: a block never crosses an input boundary); what was open before it started stays
    open. An item-making include runs in a clean top-level context, the main body's own
    (`saved`) set aside until the file ends."""
    src: int
    top: bool
    mark: tuple                   # Converter.mark() once the file started
    saved: tuple | None = None


@dataclass
class SubGroup:
    """One open subfigure: its images, and its letter and caption once \\caption gives them
    (before or after the images: \\subfloat[caption]{...} names it first)."""
    panels: list = field(default_factory=list)
    letter: str | None = None
    caption_html: str | None = None
    numbered: object = None       # what a \label in it names (spec §5.1: "3.2a")
    saved: object = None          # what a \label named before it began


@dataclass
class FigCtx:
    slot: Slot
    groups: list = field(default_factory=list)   # open subfigures (SubGroup)


@dataclass
class TableCtx:
    node: Block


class Stream:
    def __init__(self):
        self.stack = []

    def push(self, tokens):
        if tokens:
            self.stack.append([tokens, 0])

    def next(self):
        while self.stack:
            frame = self.stack[-1]
            tokens, i = frame
            if i < len(tokens):
                frame[1] = i + 1
                return tokens[i]
            self.stack.pop()
        return None

    def peek(self):
        for tokens, i in reversed(self.stack):
            if i < len(tokens):
                return tokens[i]
        return None


def _kept(stack, earlier) -> int:
    """How many entries at the bottom of `stack` are still those of `earlier`, a copy taken
    before: everything above them was opened since."""
    n = 0
    while n < len(stack) and n < len(earlier) and stack[n] is earlier[n]:
        n += 1
    return n


class Converter:
    def __init__(self, files: FileSet, main_dir: Path, *, commands, environments, notes=(),
                 ignore=None, numbering="chapter", split="file"):
        self.files = files
        self.main_dir = Path(main_dir)
        self.commands = commands
        self.environments = environments
        self.note_colours = {n.split(":", 1)[1] for n in notes if n.startswith("textcolor:")}
        self.note_commands = {n for n in notes if not n.startswith("textcolor:")}
        self.ignore = dict(ignore or {})
        self.numbering = numbering
        self.split = split
        self.secnumdepth = None
        self.stream = Stream()
        self.last = None
        self.macros, self.env_macros, self.aliases = {}, {}, {}
        self.origins = {}
        self.next_origin = 1
        self.top = TopSink(self)
        self.sinks = [self.top]
        self.frames = [Frame()]
        self.arg_frames = {}          # serial of an endframe token -> the frame it closes
        self.env_markers = {}         # serial of an endenv token -> the environment it ends
        self.serial = 0
        self.env_stack = []
        self.floats = []
        self.pending_slots = []
        self.counters = dict.fromkeys(COUNTER_OF_LEVEL + ("figure", "table", "equation",
                                                          "footnote"), 0)
        self.appendix = False
        self.label_target = None
        self.awaiting = None          # a heading whose \label would name its item
        self.labels = {}              # label -> (Numbered | None, src, line)
        self.slots = []
        self.fids = set()
        self.last_subcount = 0        # subfigures of the last figure environment
        self.stray_aligns = 0         # & converted as text (one in a table cell: rows lost)
        self.deferred = []
        self.problems = []            # (src | None, line, message)
        self.unknown_commands = {}    # name -> [count, src, line]
        self.unknown_envs = {}
        self.graphicspath = []
        self.bibliography = []
        self.preamble = False
        self.quiet = False
        self.file_depth = 0
        self.nesting = 0              # run_tokens() runs open, one inside another
        self.inputs = []              # InputCtx of each input file being read, innermost last
        self.main_src = None          # the main file (set by the reader): never input again
        self.encoding_reported = set()  # srcs whose decode problem is already reported
        self.in_item = False
        self.enum_depth = 0
        self.unresolved_seen = set()  # (key, src, line) already reported
        self.bib = None               # {key: description} once the .bib files are read

    # -- reporting --------------------------------------------------------------------------
    @property
    def sink(self):
        return self.sinks[-1]

    def problem(self, tok, message: str):
        self.problems.append((tok.src if tok else None, tok.line if tok else 0, message))

    def defer(self, fn) -> str:
        self.deferred.append(fn)
        return f"\x00D{len(self.deferred) - 1}\x00"

    # -- the stream ---------------------------------------------------------------------------
    def next(self):
        tok = self.stream.next()
        if tok is not None and tok.kind not in SPECIAL_KINDS:
            self.last = tok
        return tok

    def peek(self):
        return self.stream.peek()

    @staticmethod
    def at_end(tok) -> bool:
        """Nothing a command may read: the tokens ran out, or a converter marker (the end of an
        argument, of a file, of a run) comes next. A command never consumes one."""
        return tok is None or tok.kind in SPECIAL_KINDS

    def unread(self, tok):
        self.stream.push([tok])

    def skip_spaces(self):
        while True:
            t = self.peek()
            if t is None or t.kind != SPACE:
                return
            self.next()

    def read_star(self) -> bool:
        self.skip_spaces()
        t = self.peek()
        if t is not None and t.kind == TEXT and t.value == "*":
            self.next()
            return True
        return False

    def read_optional(self):
        """Tokens of a [...] argument, or None when there is none."""
        self.skip_spaces()
        t = self.peek()
        if t is None or t.kind != TEXT or t.value != "[":
            return None
        self.next()
        out, depth = [], 0
        while True:
            t = self.next()
            if t is None or t.kind in SPECIAL_KINDS or t.kind == PAR:
                if t is not None:
                    self.unread(t)
                self.problem(self.last, "unterminated optional argument [ ...")
                return out
            if t.kind == BGROUP:
                depth += 1
            elif t.kind == EGROUP:
                depth -= 1
            elif t.kind == TEXT and t.value == "]" and depth == 0:
                return out
            out.append(t)

    def read_group(self, open_tok):
        """The tokens up to the EGROUP matching an already consumed BGROUP."""
        out, depth = [], 0
        while True:
            t = self.next()
            if t is None or t.kind in SPECIAL_KINDS:
                if t is not None:
                    self.unread(t)
                self.problem(open_tok, "unbalanced braces: a { is never closed")
                return out
            if t.kind == BGROUP:
                depth += 1
            elif t.kind == EGROUP:
                if depth == 0:
                    return out
                depth -= 1
            out.append(t)

    def read_arg(self):
        """A mandatory argument: a group's tokens, or one token (one character of a text
        run)."""
        self.skip_spaces()
        t = self.next()
        if t is None:
            return []
        if t.kind in SPECIAL_KINDS or t.kind == PAR:
            self.unread(t)
            return []
        if t.kind == BGROUP:
            return self.read_group(t)
        if t.kind == TEXT and len(t.value) > 1:
            self.unread(Token(TEXT, t.value[1:], t.src, t.line, t.depth, t.origin))
            return [Token(TEXT, t.value[0], t.src, t.line, t.depth, t.origin)]
        return [t]

    def text_of(self, tokens) -> str:
        return detokenize(self.expand_all(tokens)).strip()

    def read_text_arg(self) -> str:
        return self.text_of(self.read_arg())

    def consume(self, spec: str):
        """Skip arguments by spec: '*' an optional star, '[]' an optional argument, '{}' a
        mandatory one."""
        i = 0
        while i < len(spec):
            if spec[i] == "*":
                self.read_star()
                i += 1
            elif spec.startswith("[]", i):
                self.read_optional()
                i += 2
            elif spec.startswith("{}", i):
                self.read_arg()
                i += 2
            else:
                i += 1

    # -- macros -------------------------------------------------------------------------------
    def expandable(self, tok) -> bool:
        return tok.kind == CS and tok.value in self.macros

    def expand(self, tok) -> bool:
        """Push the expansion of macro `tok`. False (and a raw rendering) when it cannot."""
        macro = self.macros[tok.value]
        if macro.unsupported:
            self.raw(tok, "\\" + tok.value)
            self.problem(tok, f"macro \\{tok.value} is not expanded: {macro.unsupported}")
            return False
        out = self.expansion(tok, "\\" + tok.value, macro.body, macro)
        if out is None:
            return False
        self.stream.push(out)
        return True

    def expansion(self, tok, what: str, body, defn=None, origin=0):
        """The tokens of one expansion invoked by `tok`: the arguments `defn` declares (a
        Macro or an EnvMacro; None for none) read and substituted into `body`, one level
        deeper. Macros and user environments share the limits of spec §4.3 -- nesting depth,
        and tokens per top-level expansion (`origin`, else the one `tok` came from, else a new
        one): past either, `what` renders as source, check reports it, and this is None."""
        if tok.depth >= MAX_DEPTH:
            self.raw(tok, what)
            self.problem(tok, f"macro expansion deeper than {MAX_DEPTH} at {what}; "
                              "rendered as source")
            return None
        args = []
        if defn is not None and defn.nargs:
            if defn.default is not None:
                opt = self.read_optional()
                args.append(defn.default if opt is None else opt)
            while len(args) < defn.nargs:
                args.append(self.read_arg())
        origin = origin or tok.origin
        if not origin:
            origin = self.next_origin
            self.next_origin += 1
        out = substitute(body, args, tok, origin)
        self.origins[origin] = self.origins.get(origin, 0) + len(out)
        if self.origins[origin] > MAX_TOKENS:
            self.raw(tok, what)
            self.problem(tok, f"macro expansion of more than {MAX_TOKENS} tokens at "
                              f"{what}; rendered as source")
            return None
        return out

    def expand_all(self, tokens) -> list:
        """`tokens` with every user macro expanded (math, paths, keys, labels)."""
        if not any(t.kind == CS and t.value in self.macros for t in tokens):
            return list(tokens)
        saved, saved_last = self.stream, self.last
        self.stream = Stream()
        self.stream.push(list(tokens))
        out = []
        try:
            while True:
                t = self.stream.next()
                if t is None:
                    break
                if self.expandable(t):
                    macro = self.macros[t.value]
                    if not macro.unsupported and t.depth < MAX_DEPTH:
                        sink_len = len(self.sinks)
                        self.sinks.append(NullSink(self, "x", t))
                        try:
                            if self.expand(t):
                                continue
                        finally:
                            del self.sinks[sink_len:]
                out.append(t)
        finally:
            self.stream, self.last = saved, saved_last
        return out

    # -- formatting frames ------------------------------------------------------------------
    def reopen_tags(self, sink) -> str:
        out = []
        for frame in self.frames:
            for tag in frame.tags:
                if tag.sink is sink:
                    out.append(tag.reopen if tag.emitted else tag.open)
                    tag.emitted = True
        return "".join(out)

    def close_tags(self, sink) -> str:
        return "".join(tag.close for frame in reversed(self.frames)
                       for tag in reversed(frame.tags) if tag.sink is sink)

    def add_tag(self, open_, close, reopen=None, typewriter=False):
        sink = self.sink
        tag = Tag(open_, close, reopen if reopen is not None else open_, sink, typewriter)
        self.frames[-1].tags.append(tag)
        if sink.is_open():
            sink.emit_tag(open_)
            tag.emitted = True

    def push_frame(self, arg=False, tok=None):
        self.frames.append(Frame(arg=arg, tok=tok, envs=len(self.env_stack)))

    def pop_frame(self, tok):
        if len(self.frames) == 1:
            self.problem(tok, "unbalanced braces: a } closes nothing")
            return
        frame = self.frames.pop()
        sink = self.sink
        if sink.is_open():
            for tag in reversed(frame.tags):
                if tag.sink is sink:
                    sink.emit_tag(tag.close)

    def with_frame(self, tokens, open_="", close="", reopen=None, typewriter=False):
        """Run `tokens` inside a new frame carrying one tag (none when `open_` is empty)."""
        self.push_frame(arg=True)
        self.serial += 1
        self.arg_frames[self.serial] = self.frames[-1]
        if open_:
            self.add_tag(open_, close, reopen, typewriter)
        self.stream.push(list(tokens) + [Token("endframe", str(self.serial), 0, 0)])

    def typewriter(self) -> bool:
        return any(tag.typewriter for frame in self.frames for tag in frame.tags)

    # -- output ---------------------------------------------------------------------------------
    def touch(self):
        self.awaiting = None

    def inline(self, html, tok):
        self.sink.inline(html, tok)
        if html.strip():
            self.touch()

    def raw(self, tok, source: str):
        self.inline('<span class="tex-raw">' + esc(source) + "</span>", tok)

    def add_block(self, node):
        self.touch()
        sink = self.sink
        sink.add(node)
        if sink is self.top:
            self.flush_slots()

    def flush_slots(self):
        for slot in self.pending_slots:
            self.top.nodes.append(slot)
            if slot.caption is not None:
                self.top.nodes.append(slot.caption)
        self.pending_slots = []

    def target_node(self, node):
        """What a reference to something inside the current output should scroll to: the
        node itself at the top level, else the outermost container's block."""
        for sink in self.sinks[1:]:
            if sink.node is not None:
                return sink.node
        return node

    def push_sink(self, sink):
        self.sinks.append(sink)

    def pop_sink(self):
        return self.sinks.pop()

    def run(self, stop=None):
        while True:
            tok = self.next()
            if tok is None or tok is stop:
                return
            self.dispatch(tok)

    def run_tokens(self, tokens):
        """Convert `tokens` into the current sink, then close the environments and groups
        that they opened and did not close. A run nested more than MAX_NESTING deep in others
        shows its tokens as source instead (each level costs Python stack)."""
        if self.nesting >= MAX_NESTING:
            if tokens:
                self.raw(tokens[0], detokenize(tokens))
                self.problem(tokens[0], f"nested more than {MAX_NESTING} levels deep "
                                        "(arguments, cells, floats); shown as source")
            return
        stop = Token("stop", "", 0, 0)
        mark = self.mark()
        self.stream.push(list(tokens) + [stop])
        self.nesting += 1
        try:
            self.run(stop)
            self.close_since(mark, self.last)
        finally:
            self.nesting -= 1

    def mark(self) -> tuple:
        """The environments and groups open now, for close_since()."""
        return tuple(self.env_stack), tuple(self.frames)

    def close_since(self, mark, end_tok=None):
        """Close every environment and group opened since `mark` and still open, innermost
        first, each reported where it was opened (spec §4.1); an environment ends at `end_tok`
        (where its file or run ends). What `mark` held stays open. Each pass closes something
        and the base frame is never popped, so this always ends."""
        envs, frames = mark
        while True:
            kept_envs = _kept(self.env_stack, envs)
            kept_frames = max(_kept(self.frames, frames), 1)
            open_envs = len(self.env_stack) > kept_envs
            if len(self.frames) > kept_frames and (
                    not open_envs or self.frames[-1].envs >= len(self.env_stack)):
                frame = self.frames[-1]
                if frame.tok is not None:
                    self.problem(frame.tok, "unbalanced braces: a { is never closed")
                self.pop_frame(frame.tok or self.last)
            elif open_envs:
                entry = self.opener(kept_envs)
                self.problem(entry.tok, f"\\begin{{{entry.name}}} is never ended")
                self.end_env_now(entry, end_tok or self.last or entry.tok)
            else:
                return

    def opener(self, kept: int):
        """The open environment above `kept` to end first: the innermost, unless a user
        environment's code began it -- then the outermost such one, whose end code ends it
        too, as an \\end written there would (one problem for one missing \\end)."""
        top = self.env_stack[-1]
        if top.tok.origin:
            for entry in self.env_stack[kept:-1]:
                if entry.origin == top.tok.origin:
                    return entry
        return top

    # -- ending environments (LaTeX's \end: the end code, then the check, then the group) --
    def end_env(self, name, tok):
        """\\end{name} at `tok`. A user environment's end code runs first, with the
        environment still open, and an `endenv` marker naming it does the check afterwards (the
        code may close what its own \\begin code opened); any other is checked and ended at
        once."""
        entry = next((e for e in reversed(self.env_stack) if e.name == name), None)
        if entry is None:
            self.problem(tok, f"\\end{{{name}}} without a matching \\begin")
        elif entry.origin:
            self.serial += 1
            self.env_markers[self.serial] = entry
            self.stream.push([Token("endenv", str(self.serial), tok.src, tok.line)])
            entry.end(tok)
        else:
            self.end_checked(entry, tok, run_end=True)

    def end_checked(self, entry, tok, run_end=False):
        """The check of an \\end at `tok` for the open environment `entry`: one opened inside it
        and still open is reported and ended first; then `entry` ends (the groups opened in it
        close, then its own end runs if `run_end`). Ending an inner one can end `entry` as well
        (a user environment's end code may end what is around it): then nothing is left."""
        while self.is_open(entry) and self.env_stack[-1] is not entry:
            inner = self.env_stack[-1]
            self.problem(inner.tok, f"\\begin{{{inner.name}}} is ended by \\end{{{entry.name}}}")
            self.end_env_now(inner, tok)
        if not self.drop_env(entry):
            return
        self.end_group(entry.frame)
        if run_end:
            entry.end(tok)

    def end_env_now(self, entry, tok):
        """End the open environment `entry` as an \\end{name} at `tok` would, converting what
        that runs at once (its problem is already reported). It is closed first, so a user
        environment's end code runs around it, never into a check of itself; and that code is
        not run a second time when it is what found the problem."""
        if not self.drop_env(entry):
            return
        if not entry.origin:
            self.end_group(entry.frame)
            entry.end(tok)
            return
        if not any(e is entry for e in self.env_markers.values()):
            stop = Token("stop", "", 0, 0)
            self.stream.push([stop])
            entry.end(tok)
            self.run(stop)
        self.end_group(entry.frame)

    def is_open(self, entry) -> bool:
        return any(e is entry for e in self.env_stack)

    def drop_env(self, entry) -> bool:
        for i, e in enumerate(self.env_stack):
            if e is entry:
                del self.env_stack[i]
                return True
        return False

    def end_group(self, frame):
        """End the group `frame` (an environment's or an argument's) and every group still
        open inside it, if it is still open; a { among them was never closed."""
        if frame is None or frame is self.frames[0] or not any(f is frame for f in self.frames):
            return
        while True:
            top = self.frames[-1]
            if top.tok is not None:
                self.problem(top.tok, "unbalanced braces: a { is never closed")
            self.pop_frame(top.tok or self.last)
            if top is frame:
                return

    def render_inline(self, tokens, tok, node=None, kind="inline") -> str:
        """The HTML of `tokens` (a heading's title, a caption, a footnote, a table cell, ...),
        which run as a group of their own, as LaTeX runs them: a declaration among them
        (\\bfseries) ends with them, its tag closed inside this HTML."""
        sink = ContainerSink(self, kind, tok, node)
        self.push_sink(sink)
        self.push_frame(arg=True)
        frame = self.frames[-1]
        try:
            self.run_tokens(tokens)
            self.end_group(frame)        # into this sink, while it is still the current one
        finally:
            self.pop_sink()
        return sink.html()

    def dispatch(self, tok):
        k = tok.kind
        if k == TEXT:
            self.inline(text_html(tok.value, self.typewriter()), tok)
        elif k == SPACE:
            self.sink.space(tok)
        elif k == PAR:
            self.sink.par()
        elif k == CS:
            self.command(tok)
        elif k == BGROUP:
            self.push_frame(tok=tok)
        elif k == EGROUP:
            if self.frames[-1].arg:
                self.problem(tok, "unbalanced braces: a } closes nothing")
            else:
                self.pop_frame(tok)
        elif k == "endframe":
            frame = self.arg_frames.pop(int(tok.value), None)
            if frame is not None:        # None, or no longer open: an \end closed it early
                self.end_group(frame)
        elif k == "endenv":              # a user environment's end code has run
            entry = self.env_markers.pop(int(tok.value), None)
            if entry is not None:
                self.end_checked(entry, tok)
        elif k == MATH:
            self.dollar(tok)
        elif k == TILDE:
            self.inline("\N{NO-BREAK SPACE}", tok)
        elif k == ALIGN:                 # an & no tabular split: a table checks for these
            self.stray_aligns += 1
            self.inline("&amp;", tok)
        elif k == PARAM:
            self.inline("#", tok)
        elif k == VERB:
            self.inline("<code>" + esc(tok.value) + "</code>", tok)
        elif k == VERBATIM:
            self.verbatim(tok)
        elif k == RAWARG:
            self.inline(esc(tok.value), tok)
        elif k == "boundary":
            self.boundary(tok)

    def command(self, tok):
        name = tok.value
        if name in self.macros:
            self.expand(tok)
            return
        if name in self.note_commands:
            self.note(tok)
            return
        name = self.aliases.get(name, name)
        handler = self.commands.get(name)
        if handler is not None:
            handler(self, tok)
        elif name in self.ignore:
            self.read_star()
            while self.read_optional() is not None:
                pass
            for _ in range(self.ignore[name]):
                self.read_arg()
                while self.read_optional() is not None:
                    pass
        else:
            self.unknown(tok)

    def note(self, tok):
        """A note marker written as a command, e.g. \\todo[opts]{x} (spec §4.8): its argument
        highlighted, still text."""
        self.read_optional()
        self.with_frame(self.read_arg(), '<span class="tex-note">', "</span>",
                        '<span class="tex-note cont">')

    def unknown(self, tok):
        """Show the command and the groups right after it as source (spec §4.9)."""
        parts = []
        t = self.peek()
        if t is not None and t.kind == TEXT and t.value == "*":
            parts.append(self.next())
        while True:
            t = self.peek()
            if t is not None and t.kind == BGROUP:
                self.next()
                parts += [t] + self.read_group(t) + [Token(EGROUP, "}", t.src, t.line)]
            elif t is not None and t.kind == TEXT and t.value == "[":
                self.next()
                inner = self.read_optional_after_bracket()
                parts += [t] + inner + [Token(TEXT, "]", t.src, t.line)]
            else:
                break
        self.raw(tok, "\\" + tok.value + detokenize(parts))
        if not self.quiet:
            entry = self.unknown_commands.setdefault(tok.value, [0, tok.src, tok.line])
            entry[0] += 1

    def read_optional_after_bracket(self):
        out, depth = [], 0
        while True:
            t = self.next()
            if t is None or t.kind in SPECIAL_KINDS or t.kind == PAR:
                if t is not None:
                    self.unread(t)
                return out
            if t.kind == BGROUP:
                depth += 1
            elif t.kind == EGROUP:
                depth -= 1
            elif t.kind == TEXT and t.value == "]" and depth == 0:
                return out
            out.append(t)

    # -- inputs ---------------------------------------------------------------------------------
    def end_paragraph(self):
        """A paragraph at the top level ends here (an input boundary, the end of the body);
        inside a container, one block's inner HTML goes on."""
        if not self.sink.container:
            self.sink.par()

    def boundary(self, tok):
        self.end_paragraph()
        if tok.value == "start":
            top = tok.arg == "top"
            saved = None
            if top:                      # an item: a clean top level, the main body's aside
                saved = tuple(getattr(self, name) for name in CONTEXT)
                self.sinks, self.frames, self.env_stack = [self.top], [Frame()], []
                self.floats, self.pending_slots, self.enum_depth = [], [], 0
                self.in_item = True
                self.quiet = False
            self.inputs.append(InputCtx(tok.src, top, self.mark(), saved))
            self.file_depth += 1
            return
        while self.inputs:               # this file, and any whose end was never seen
            ctx = self.inputs.pop()
            self.end_input(ctx, tok)
            if ctx.src == tok.src:
                return

    def end_input(self, ctx, tok):
        """The end of input file `ctx` at `tok`: what it opened closes, and an item-making
        include gives the main body its context back."""
        self.close_since(ctx.mark, tok)
        self.end_paragraph()             # with what the end code of an environment wrote
        self.file_depth -= 1
        if ctx.top:
            self.top.par()
            self.flush_slots()
            self.top.nodes.append(ItemEnd())
            for name, value in zip(CONTEXT, ctx.saved):
                setattr(self, name, value)
            self.in_item = False
            self.quiet = self.split == "file"

    def refuse_input(self, src):
        """Why file `src` is not input here, or None: it is already being read (an input
        cycle), or inputs are nested too deep."""
        if src == self.main_src or any(ctx.src == src for ctx in self.inputs):
            return f"{self.files.rel(src)} is already being read (an input cycle); not read"
        if len(self.inputs) >= MAX_INPUT_DEPTH:
            return f"inputs nested deeper than {MAX_INPUT_DEPTH}; not read"
        return None

    def push_file(self, src, top):
        tokens = self.files.tokens[src]
        last = tokens[-1].line if tokens else 1
        flag = "top" if top else ""
        self.stream.push([Token("boundary", "start", src, 1, arg=flag), *tokens,
                          Token("boundary", "end", src, last, arg=flag)])

    # -- environments ---------------------------------------------------------------------------
    def env_name(self) -> str:
        return self.read_text_arg()

    def collect_env(self, name, open_tok):
        """The raw tokens up to the matching \\end{name} (consumed)."""
        out, depth = [], 0
        while True:
            t = self.next()
            if t is None or t.kind in SPECIAL_KINDS:
                if t is not None:
                    self.unread(t)
                self.problem(open_tok, f"\\begin{{{name}}} is never ended")
                return out
            if t.kind == CS and t.value in ("begin", "end"):
                group = self.read_arg()
                inner = detokenize(group).strip()
                if inner == name:
                    if t.value == "begin":
                        depth += 1
                    elif depth == 0:
                        return out
                    else:
                        depth -= 1
                out += [t, Token(BGROUP, "{", t.src, t.line), *group,
                        Token(EGROUP, "}", t.src, t.line)]
                continue
            out.append(t)

    def verbatim(self, tok):
        body = tok.value
        if tok.arg == "comment":
            return
        if tok.arg == "lstlisting":
            body = re.sub(r"^\s*\[[^\]]*\]", "", body, count=1)
        elif tok.arg == "minted":
            body = re.sub(r"^\s*(\[[^\]]*\])?\s*\{[^}]*\}", "", body, count=1)
        body = body.strip("\n")
        start = (tok.src, tok.line)
        end = (tok.src, tok.line + tok.value.count("\n"))
        self.add_block(Block("pre", esc(body), start, end))

    # -- math -------------------------------------------------------------------------------------
    def collect_math(self, closer, tok):
        """Tokens up to `closer(t)`; None when a paragraph ends or the file runs out first."""
        out = []
        while True:
            t = self.next()
            if t is None or t.kind in SPECIAL_KINDS or t.kind == PAR:
                if t is not None:
                    self.unread(t)
                return out, False
            if closer(t):
                return out, True
            out.append(t)

    def math_source(self, tokens) -> str:
        return mathenv.fix(detokenize(self.expand_all(tokens))).strip()

    def inline_math(self, tokens, tok):
        src, labels = mathenv.strip_labels(self.math_source(tokens))
        for label in labels:
            self.add_label(label, tok)
        self.inline('<span class="math" data-display="0">' + esc(src) + "</span>", tok)

    def dollar(self, tok):
        nxt = self.peek()
        if nxt is not None and nxt.kind == MATH:
            self.next()

            def closer(t):
                if t.kind == MATH:
                    after = self.peek()
                    if after is not None and after.kind == MATH:
                        self.next()
                        return True
                return False
            body, ok = self.collect_math(closer, tok)
            if not ok:
                self.raw(tok, ("$$" + detokenize(body)).rstrip())
                self.problem(tok, "unterminated math: $$ is never closed")
                return
            self.display_math("equation*", body, tok)
            return
        body, ok = self.collect_math(lambda t: t.kind == MATH, tok)
        if not ok:
            self.raw(tok, ("$" + detokenize(body)).rstrip())
            self.problem(tok, "unterminated math: $ is never closed")
            return
        self.inline_math(body, tok)

    def display_math(self, env, tokens, tok, env_arg=""):
        out_env, rows, numbered, single = mathenv.plan(env, self.math_source(tokens))
        end = self.last or tok
        node = Block("div", "", (tok.src, tok.line), (end.src, end.line), ' class="equation"')
        target = self.target_node(node)
        saved = self.label_target         # an equation's number names nothing after it ends
        tags = [None] * len(rows)
        if single:
            labels = [label for r in rows for label in r.labels]
            explicit = next((r.tag for r in rows if r.tag is not None), None)
            if explicit is not None:
                num = Numbered("equation", explicit, node=target)
            elif numbered and all(r.numbered for r in rows):
                num = self.refstep("equation", target)
                tags[-1] = self.number_placeholder(num)
            else:
                num = None
            if num is not None:
                self.label_target = num
            for label in labels:
                self.add_label(label, tok)
        else:
            for i, row in enumerate(rows):
                if row.tag is not None:
                    num = Numbered("equation", row.tag, node=target)
                elif numbered and row.numbered:
                    num = self.refstep("equation", target)
                    tags[i] = self.number_placeholder(num)
                else:
                    num = None
                if num is not None:
                    self.label_target = num
                for label in row.labels:
                    self.add_label(label, tok)
        self.label_target = saved
        katex = mathenv.render(out_env, rows, tags, env_arg)
        node.inner = '<span class="math" data-display="1">' + esc(katex) + "</span>"
        self.add_block(node)

    # -- numbering ------------------------------------------------------------------------------
    def top_counter(self) -> str:
        return "chapter" if self.numbering == "chapter" else "section"

    def fmt_top(self, value: int) -> str:
        if self.appendix:
            return letters(value)
        return str(value)

    def number_of(self, kind: str) -> str:
        c = self.counters
        if self.numbering == "chapter":
            ch = self.fmt_top(c["chapter"])
            if kind == "chapter":
                return ch
            if kind in ("figure", "table", "equation"):
                return f"{ch}.{c[kind]}"
            if kind == "footnote":
                return str(c[kind])
            depth = COUNTER_OF_LEVEL.index(kind)
            return ".".join([ch] + [str(c[COUNTER_OF_LEVEL[i]]) for i in range(1, depth + 1)])
        if kind == "chapter":
            return str(c["chapter"])
        if kind in ("figure", "table", "equation", "footnote"):
            return str(c[kind])
        depth = COUNTER_OF_LEVEL.index(kind)
        sec = self.fmt_top(c["section"])
        return ".".join([sec] + [str(c[COUNTER_OF_LEVEL[i]]) for i in range(2, depth + 1)])

    def resets(self, name: str) -> tuple:
        if name in COUNTER_OF_LEVEL:
            below = COUNTER_OF_LEVEL[COUNTER_OF_LEVEL.index(name) + 1:]
            if name == "chapter" and self.numbering == "chapter":
                below += ("figure", "table", "equation", "footnote")
            return below
        return ()

    def refstep(self, name: str, node=None) -> Numbered:
        self.counters[name] += 1
        for other in self.resets(name):
            self.counters[other] = 0
        num = Numbered(name, self.number_of(name), node=node,
                       appendix=self.appendix and name == self.top_counter())
        self.label_target = num
        return num

    def number_placeholder(self, num: Numbered) -> str:
        """A placeholder for `num`'s final number as HTML text (escaped: an .aux number is
        whatever the file says). Every use lands in HTML; an equation tag too, which the
        browser reads back as text for KaTeX."""
        return self.defer(lambda aux, num=num: esc(num.final(aux)))

    def add_label(self, key: str, tok):
        key = key.strip()
        if not key:
            return
        if key in self.labels:
            prev = self.labels[key]
            where = self.files.rel(prev[1]) if prev[1] is not None else "?"
            self.problem(tok, f"duplicate \\label{{{key}}} (first at {where}:{prev[2]})")
            return
        target = self.label_target
        if target is not None:
            target.labels.append(key)
        self.labels[key] = (target, tok.src, tok.line)

    # -- references and citations, resolved after the pass --------------------------------
    def render_ref(self, kind, keys, tok, aux):
        """A reference's HTML once every label is known (spec §4.5): its number (from the aux
        where it has one), a link to the target, or `??` and a check problem."""
        parts = []
        for key in keys:
            found = self.labels.get(key)
            num = found[0] if found else None
            if num is None:
                if (key, tok.src, tok.line) not in self.unresolved_seen:
                    self.unresolved_seen.add((key, tok.src, tok.line))
                    why = "unresolved" if found is None else "names nothing numbered"
                    self.problem(tok, f"\\{kind}{{{key}}}: {why}")
                parts.append('<span class="ref unresolved">??</span>')
                continue
            number = num.final(aux)
            if kind == "pageref" or kind == "cpageref":
                text = next((aux[label][1] for label in num.labels if label in aux), "?")
            elif kind == "eqref":
                text = f"({number})"
            elif kind in ("autoref", "Autoref", "cref", "Cref", "vref"):
                name = "Appendix" if num.appendix and num.kind == "chapter" else \
                    KIND_NAMES.get(num.kind, "")
                text = (f"{name} ({number})" if num.kind == "equation"
                        else f"{name} {number}".strip())
            else:
                text = number
            parts.append(self.ref_link(num.node, esc(text)))
        return ", ".join(parts)

    def ref_link(self, node, text_html_):
        if isinstance(node, Heading) and node.block is not None:
            node = node.block
        item = getattr(node, "item", None)
        if item is None:
            return f'<span class="ref">{text_html_}</span>'
        # data-target-*, never data-pid: every [data-pid] on the page is a commentable block.
        attr = ""
        if isinstance(node, Block) and node.pid:
            attr = f' data-target-pid="{esc(node.pid)}"'
        elif isinstance(node, Slot):
            attr = f' data-target-fid="{esc(node.fid)}"'
        return f'<a class="ref" href="#/reviewer/{esc(item)}"{attr}>{text_html_}</a>'

    def render_cite(self, keys, pre, post, tok):
        """A citation's HTML once the .bib files are read (spec §4.7)."""
        classes = ["cite"]
        if any(k.startswith("TODO") for k in keys):
            classes.append("todo")
        title = ""
        if self.bib is not None:
            missing = [k for k in keys if k not in self.bib and not k.startswith("TODO")]
            for key in missing:
                if (key, tok.src, tok.line) not in self.unresolved_seen:
                    self.unresolved_seen.add((key, tok.src, tok.line))
                    self.problem(tok, f"cite key {key!r} is in no .bib file")
            if missing:
                classes.append("missing")
            title = "; ".join(self.bib[k] for k in keys if k in self.bib)
        body = esc(", ".join(keys))
        if pre:
            body = pre + " " + body
        if post:
            body = body + ", " + post
        title_attr = f' title="{esc(title)}"' if title else ""
        return (f'<span class="{" ".join(classes)}" data-key="{esc(",".join(keys))}"'
                f"{title_attr}>[{body}]</span>")
