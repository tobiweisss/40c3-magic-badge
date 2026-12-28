"""A show compiled for the badge: frames, badge messages, the payload and its exact size.

A show is a timeline (see timeline.py) plus playback settings:

    {"speed": 4, "brightness": 100, "blink": false, "messages": "auto", "timeline": {...}}

`compile_show` splits it into badge messages of at most 42 frames each. In M1-8 mode the badge
plays every message once and moves on without a pause, so the split is invisible. With
"messages": "manual", a clip with "new_message": true starts a new badge message and nothing
else is split; each message may then hold at most 42 frames. A scrolling text ("ticker") is
always a message of its own.

Limits are reported in `problems` instead of raised, so an editor can still preview a show
that is too long; `payload` raises them.
"""

from dataclasses import dataclass, field

from .protocol import (
    ANIMATION_FPS, MAX_ANIMATION_FRAMES, MAX_BYTES, MAX_MESSAGES, MODES, Grid,
    Message, animation_frames_that_fit, bitmap_bytes, build_payload, grid_to_bitmap, payload_size,
)  # fmt: skip
from .timeline import RANGES, TICKER_DIRECTIONS, _int, clip_look, compile_with_tickers


@dataclass(frozen=True)
class Part:
    """Where one badge message comes from: frames of the show, or a ticker clip."""

    kind: str  # "animation" or "ticker"
    start: int = 0  # animation: first frame
    length: int = 0  # animation: number of frames
    index: int = -1  # ticker: clip index
    width: int = 0  # ticker: picture width in pixels

    def to_json(self) -> dict:
        if self.kind == "animation":
            return {"kind": self.kind, "start": self.start, "length": self.length}
        return {"kind": self.kind, "index": self.index, "width": self.width, "bytes": bitmap_bytes(self.width)}


@dataclass
class CompiledShow:
    frames: list[Grid]
    segments: list[dict]  # frame ranges of clips and transitions, see timeline.compile_timeline
    parts: list[Part]  # one per badge message, in playback order
    messages: list[Message]
    brightness: int
    speed: int
    problems: list[str] = field(default_factory=list)

    @property
    def bytes(self) -> int:
        """Exactly the size of the payload."""
        return payload_size(self.messages)

    @property
    def max_frames(self) -> int:
        """Animation frames the memory could hold next to the scrolling texts."""
        return animation_frames_that_fit(sum(len(m.bitmap) for p, m in zip(self.parts, self.messages) if p.kind == "ticker"))

    @property
    def seconds(self) -> float:
        """Playing time of the animation frames (scrolling texts not included)."""
        return len(self.frames) / ANIMATION_FPS[self.speed - 1]

    @property
    def payload(self) -> bytes:
        """The complete upload; raises ValueError if the show does not fit on the badge."""
        if self.problems:
            raise ValueError(" ".join(self.problems))
        return build_payload(self.messages, self.brightness)

    def describe(self) -> list[str]:
        """One line per badge message, for logs."""
        out = []
        for i, (p, m) in enumerate(zip(self.parts, self.messages), 1):
            size = f"{p.length} frames" if p.kind == "animation" else f"{p.width} px wide"
            out.append(f"message {i}: {p.kind} mode={m.mode} speed={m.speed} blink={m.blink} marquee={m.marquee} {size}")
        return out

    def to_json(self) -> dict:
        """What the web app shows: frames as rows of '0'/'1', segments, badge messages, memory use and problems."""
        return {
            "frames": [["".join(map(str, row)) for row in f] for f in self.frames],
            "segments": self.segments,
            "parts": [p.to_json() for p in self.parts],
            "bytes": self.bytes,
            "maxFrames": self.max_frames,
            "problems": self.problems,
        }


def _chunks(start: int, n: int) -> list[tuple[int, int]]:
    """Split n frames into as few, evenly sized pieces of at most 42 frames as possible."""
    k = -(-n // MAX_ANIMATION_FRAMES)
    sizes = [n // k + (j < n % k) for j in range(k)]
    out, pos = [], start
    for size in sizes:
        out.append((pos, size))
        pos += size
    return out


def _layout(show: dict, frames: list[Grid], segments: list[dict], tickers: dict[int, Grid]) -> list[Part]:
    clips = show["timeline"]["clips"]
    manual = show.get("messages", "auto") == "manual"
    breaks = set()
    if manual:
        for i, c in enumerate(clips[1:], 1):
            if c.get("new_message"):
                breaks.add(min(sg["start"] for sg in segments if sg["index"] == i and sg["kind"] != "loop"))
    parts: list[Part] = []
    run_start = 0

    def flush(end: int):
        if end <= run_start:
            return
        if not manual:
            parts.extend(Part("animation", s, n) for s, n in _chunks(run_start, end - run_start))
            return
        cuts = [run_start] + sorted(b for b in breaks if run_start < b < end) + [end]
        parts.extend(Part("animation", a, b - a) for a, b in zip(cuts, cuts[1:]))

    for seg in segments:
        if seg.get("ticker"):
            flush(seg["start"])
            run_start = seg["start"]
            parts.append(Part("ticker", index=seg["index"], width=len(tickers[seg["index"]][0])))
    flush(len(frames))
    return parts


def _message(show: dict, part: Part, frames: list[Grid], tickers: dict[int, Grid], speed: int) -> Message:
    blink = bool(show.get("blink"))
    if part.kind == "animation":
        return Message.animation(frames[part.start : part.start + part.length], speed, blink)
    c = show["timeline"]["clips"][part.index]
    direction = c.get("direction", "left")
    if direction not in TICKER_DIRECTIONS:
        raise ValueError(f"unknown scroll direction {direction!r}")
    # Scrolling texts can only have the badge's own border.
    marquee = clip_look(c)[0] is not None
    return Message(grid_to_bitmap(tickers[part.index]), MODES[direction], _int(c, "speed", 4, *RANGES["speed"]), blink, marquee)


def _problems(parts: list[Part], size: int) -> list[str]:
    problems = []
    for n, p in enumerate(parts, 1):
        if p.kind == "animation" and p.length > MAX_ANIMATION_FRAMES:
            problems.append(f"Badge message {n} has {p.length} frames, the badge plays at most "
                            f"{MAX_ANIMATION_FRAMES} per message. Start a new message earlier or switch to automatic.")  # fmt: skip
    if len(parts) > MAX_MESSAGES:
        problems.append(f"The show needs {len(parts)} badge messages, the badge holds {MAX_MESSAGES}. "
                        "Use fewer scrolling texts or fewer frames.")  # fmt: skip
    if size > MAX_BYTES:
        problems.append(f"The show needs {size} bytes, the badge holds {MAX_BYTES}. Shorten it.")
    return problems


def compile_show(show: dict) -> CompiledShow:
    """Compile a show and lay it out as badge messages. Raises ValueError for malformed shows."""
    frames, segments, tickers = compile_with_tickers(show)
    speed = _int(show, "speed", 4, *RANGES["speed"])
    parts = _layout(show, frames, segments, tickers)
    messages = [_message(show, p, frames, tickers, speed) for p in parts]
    compiled = CompiledShow(frames, segments, parts, messages, _int(show, "brightness", 100, 0, 100), speed)
    compiled.problems = _problems(parts, compiled.bytes)
    return compiled
