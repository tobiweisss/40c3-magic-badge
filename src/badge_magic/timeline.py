"""Compile a timeline of blocks and look lanes into animation frames.

A timeline is plain JSON so the web app and the CLI share it:

    {
      "blocks": [
        {"type": "text", "text": "Hello", "motion": "scroll_in", "hold": 6},
        {"type": "grains", "way": "falls", "material": "sand_slow", "frames": 14},
        {"type": "juggle", "frames": 16},
        {"type": "grains", "way": "rises", "material": "snow", "frames": 14},
        {"type": "text", "text": "Badge"},
        ...
      ],
      "looks": {
        "border": [{"style": "ants", "from": {"block": 0}, "to": {"block": 2, "edge": "start", "offset": -4}}],
        "invert": [{"style": "blink", "invert_blink": 8, "from": {"block": 4}}],
        "blink": []
      }
    }

Every block has a start and an end picture (see CONTEXT.md). Most blocks make both themselves.
Some take one from a neighbour: sand and snow ("grains") either collapse ("way": "falls"), which starts
with the end of the previous block and leaves a pile, or rise ("rises"), which begins with the pile of
the next block's start and leads into it; the transitions lead from the previous end into the next start; a pause ("hold") shows
the previous end, or with "show": "next" the next start; Game of Life with "start": "previous" goes on
from the previous end. The timeline loops, so the block after the last one is the first. Bindings may
chain, but a chain that goes round in a circle cannot be resolved: such a block gets a blank picture
and its segment an "issue".

Games, effects, sand and snow, juggling and jumping texts play in a playing field: the display
minus "margin" pixels on each side.

Looks are drawn over the finished frames by lanes of segments that do not overlap (a later one wins).
Each end of a segment is the "start" or "end" ("edge") of a block, shifted by "offset" frames; without
an edge, "from" is the start of its block and "to" the end of its block, and without an end at all the
segment reaches to the start or end of the show. A transition with "take_looks" makes the
looks at its start and end part of its pictures (e.g. the border falls with the sand); the border and
inversion lanes are not drawn over it then.

A "text" block can have a second text, "text2". With "second": "alternate", both take turns: every
"swap" frames, while the text stands in its place, jumps, or scrolls through. With "second": "line",
it is a second line. Two lines need the small font and fill the display, so there is no outline.

The motions of a text and their settings: "hold" and "move" are frames in which it stands and moves;
"wave" and "glitch" have more. Every setting of every kind of block, its range and default, is in settings.py;
compile_timeline() parses the show with it first, so the code here reads settled values.

A "seed" decides everything random in a block; the same seed always makes the same frames. It is a number
or any other text.

A "pong" or "snake" block is a game that plays itself (see games.py). With "ending": "fails" the player
fails at the end of the block. A "generator" block makes Matrix rain, a starfield, fireworks, an
equalizer, eyes or animals that loop without a jump (see generators.py).

A show is a timeline plus playback settings; show.py compiles it into badge messages.
"""

import json
from dataclasses import dataclass
from functools import lru_cache

from . import games, generators, looks, text, transitions
from .patterns import life_frames
from .picture import Grid, blank, from_rows, to_rows
from .settings import CHANGES, MAX_TOTAL_FRAMES, TRANSITIONS, parse_block, parse_show


def transition(t: dict, a: Grid, b: Grid, margin: int = 0) -> list[Grid]:
    """The frames strictly between a (the previous end) and b (the next start) of a transition block, which is
    checked first (see transitions.transition)."""
    if t.get("type") not in TRANSITIONS:
        raise ValueError(f"unknown transition {t.get('type')!r}")
    return transitions.transition(parse_block(t), a, b, margin)


def text_picture(c: dict) -> Grid:
    """A text as one picture as wide as the text, in the settings of a text block, e.g. to stamp it into a drawing."""
    return text.picture(parse_block({**c, "type": "text"}))


# ---------------------------------------------------------------- the frames of one block
def render(b: dict, a: Grid | None, z: Grid | None) -> list[Grid]:
    """The frames of a block as settings.parse_block() returns it, without looks. `a` is the end of the block
    before and `z` the start of the block after, if the block takes them (see needs()).

    Every edit compiles the whole show again, so a block whose settings and neighbouring pictures have not
    changed is remembered. The frames must not be modified."""
    if b["type"] == "hold":
        return [a if a is not None else z] * b["frames"]
    if b["type"] == "drawing":
        return [from_rows(f) for f in b["frames"]]
    settings = json.dumps({k: v for k, v in b.items() if k != "new_message"}, sort_keys=True)
    return list(_remembered(settings, *(None if g is None else tuple(map(tuple, g)) for g in (a, z))))


@lru_cache(maxsize=256)
def _remembered(settings: str, a: tuple | None, z: tuple | None) -> list[Grid]:
    b = json.loads(settings)
    a, z = (None if g is None else [list(row) for row in g] for g in (a, z))
    kind, margin = b["type"], b.get("margin", 0)
    if kind == "text":
        return text.frames(b, margin)
    if kind == "life":
        return life_frames(b, a)
    if kind == "generator":
        return generators.generate(b, b["length"], margin)
    if kind == "pong":
        return games.pong(b, b["length"], b["every"], margin, paddle=b["paddle"], net=b["net"])
    if kind == "snake":
        return games.snake(b, b["length"], b["every"], margin, start_length=b["start_length"])
    # A collapse leaves its own pile behind, a rise begins with its own pile.
    return transitions.transition(b, a if a is not None else blank(), z if z is not None else blank(), margin) or [a or z]


# ---------------------------------------------------------------- compile
class _Circle(Exception):
    """A block waits for itself through its bindings."""


def needs(b: dict) -> tuple[bool, bool]:
    """Whether a block takes the previous block's end, and whether it takes the next block's start."""
    kind = b["type"]
    if kind == "grains":
        return b["way"] == "falls", b["way"] == "rises"
    if kind in CHANGES:
        return True, True
    if kind == "hold":
        return b["show"] == "previous", b["show"] == "next"
    return kind == "life" and b["start"] == "previous", False


class TooLong(ValueError):
    """The show has more frames than the editor handles."""

    def __init__(self, lengths: list[int]):
        super().__init__(f"more than {MAX_TOTAL_FRAMES} frames")
        self.lengths = lengths  # of the blocks


class _Compiler:
    def __init__(self, show: dict):
        """`show`: as parse_show() returns it."""
        self.blocks = show["timeline"]["blocks"]
        self.lanes = looks.read_lanes(show["timeline"]["looks"])

    def takes_looks(self, i: int) -> bool:
        b = self.blocks[i]
        return b["type"] in TRANSITIONS and b["take_looks"]

    def run(self, known: tuple | None) -> tuple[list[list[Grid]], dict[int, str]]:
        """The frames of each block without looks, and the blocks whose bindings go round in a circle.
        `known`: the spans and the looks of each frame found by the run before, for blocks that take looks along."""
        self.known, self.done, self.waiting, self.issues = known, {}, set(), {}
        self.asking: list[tuple[int, str]] = []  # blocks waiting for a neighbour, and for which one
        return [self.frames(i) for i in range(len(self.blocks))], self.issues

    def frames(self, i: int) -> list[Grid]:
        if i in self.done:
            return self.done[i]
        if i in self.waiting:  # every block from i on waits for the next one in the circle
            circle = self.asking[next(k for k, (j, _) in enumerate(self.asking) if j == i) :]
            for j, side in circle:
                self.issues.setdefault(j, side)
            raise _Circle
        self.waiting.add(i)
        try:
            previous, following = needs(self.blocks[i])
            a = self.neighbour(i, -1) if previous else None
            z = self.neighbour(i, 1) if following else None
            self.done[i] = render(self.blocks[i], a, z)
        finally:
            self.waiting.discard(i)
        return self.done[i]

    def neighbour(self, i: int, step: int) -> Grid:
        """The end of the block before i (step -1) or the start of the one after it (step 1)."""
        j = (i + step) % len(self.blocks)
        self.asking.append((i, "previous" if step < 0 else "next"))
        try:
            frames = self.frames(j)
        except _Circle:
            return blank()
        finally:
            self.asking.pop()
        picture = frames[-1] if step < 0 else frames[0]
        if self.takes_looks(i) and self.known:
            spans, shown, phases = self.known
            start, length = spans[i]
            at = (start - 1 if step < 0 else start + length) % len(shown)
            picture = looks.dressed(picture, shown[at][:2] + (None,), phases[at])
        return picture


@dataclass(frozen=True)
class BlockSpan:
    """Where the frames of a block are in the show, and what it takes from its neighbours."""

    index: int  # of the block, from 0
    type: str
    start: int  # its first frame
    length: int
    needs: tuple[str, ...]  # "previous" if it takes the end of the block before, "next" the start of the block after
    last: Grid  # its last picture, without looks
    issue: str | None = None  # "previous" or "next": that binding goes round in a circle

    def to_json(self) -> dict:
        out = {"index": self.index, "type": self.type, "start": self.start, "length": self.length,
               "needs": list(self.needs), "last": to_rows(self.last)}  # fmt: skip
        return out | ({"issue": self.issue} if self.issue else {})


def _spans(compiler: _Compiler, bodies: list[list[Grid]], spans, issues: dict[int, str]) -> list[BlockSpan]:
    out = []
    for i, (frames, (start, length)) in enumerate(zip(bodies, spans)):
        previous, following = needs(compiler.blocks[i])
        sides = tuple(side for side, needed in (("previous", previous), ("next", following)) if needed)
        out.append(BlockSpan(i, compiler.blocks[i]["type"], start, length, sides, frames[-1], issues.get(i)))
    return out


def compile_timeline(show: dict) -> tuple[list[Grid], list[BlockSpan]]:
    """Return the frames and a BlockSpan for each block.
    Raises ValueError if the show is malformed (see settings.parse_show)."""
    compiler, known = _Compiler(parse_show(show)), None
    # Blocks that take looks along need the looks at their ends, which depend on where the blocks are,
    # and some transitions end early depending on the picture. So repeat until nothing changes.
    for _ in range(4):
        bodies, issues = compiler.run(known)
        spans, start = [], 0
        for frames in bodies:
            spans.append((start, len(frames)))
            start += len(frames)
        if start > MAX_TOTAL_FRAMES:
            raise TooLong([length for _, length in spans])
        taking = [compiler.takes_looks(i) for i in range(len(bodies))]
        shown = looks.frame_looks(compiler.lanes, spans, start, taking)
        phases = looks.phases(shown)
        found = spans, shown, phases
        if not any(taking) or known and found[:2] == known[:2]:
            break
        known = found
    frames = [looks.dressed(f, look, p) for f, look, p in zip((f for body in bodies for f in body), shown, phases)]
    return frames, _spans(compiler, bodies, spans, issues)
