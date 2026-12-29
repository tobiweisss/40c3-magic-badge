"""A show compiled for the badge: frames, badge messages, the payload and its exact size.

A show is a timeline (see timeline.py) plus playback settings:

    {"speed": 4, "brightness": 100, "messages": "auto", "timeline": {...}}

`compile_show` splits it into badge messages of at most 42 frames each. In M1-8 mode the badge
plays every message once and moves on without a pause, so the split is invisible. With
"messages": "manual", a block with "new_message": true starts a new badge message and nothing
else is split; each message may then hold at most 42 frames. Everything is drawn into the frames:
the badge's own scrolling, blinking and marquee are not used.

Limits are reported in `problems` instead of raised, so an editor can still preview a show
that is too long; `payload` raises them.
"""

from dataclasses import dataclass, field

from .protocol import (
    ANIMATION_FPS, MAX_ANIMATION_FRAMES, MAX_BYTES, MAX_MESSAGES, Grid, Message, animation_frames_that_fit,
    build_payload, payload_size,
)  # fmt: skip
from .timeline import RANGES, _int, compile_timeline


@dataclass(frozen=True)
class Part:
    """The frames of the show that one badge message plays."""

    start: int
    length: int

    def to_json(self) -> dict:
        return {"start": self.start, "length": self.length}


@dataclass
class CompiledShow:
    frames: list[Grid]
    segments: list[dict]  # frame ranges of the blocks, see timeline.compile_timeline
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
        """Frames the badge's memory holds."""
        return animation_frames_that_fit()

    @property
    def seconds(self) -> float:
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
            out.append(f"message {i}: mode={m.mode} speed={m.speed} {p.length} frames")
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


def _layout(show: dict, frames: list[Grid], segments: list[dict]) -> list[Part]:
    if show.get("messages", "auto") != "manual":
        return [Part(s, n) for s, n in _chunks(0, len(frames))] if frames else []
    blocks = show["timeline"]["blocks"]
    cuts = sorted({0, len(frames)} | {seg["start"] for seg in segments if seg["index"] and blocks[seg["index"]].get("new_message")})
    return [Part(a, b - a) for a, b in zip(cuts, cuts[1:]) if b > a]


def _problems(parts: list[Part], size: int, segments: list[dict]) -> list[str]:
    problems = []
    for seg in segments:
        if "issue" in seg:
            side = "end of the block before" if seg["issue"] == "previous" else "start of the block after"
            problems.append(f"Block {seg['index'] + 1} cannot show the {side}: the blocks wait for each other in a circle.")
    for n, p in enumerate(parts, 1):
        if p.length > MAX_ANIMATION_FRAMES:
            problems.append(f"Badge message {n} has {p.length} frames, the badge plays at most "
                            f"{MAX_ANIMATION_FRAMES} per message. Start a new message earlier or switch to automatic.")  # fmt: skip
    if len(parts) > MAX_MESSAGES:
        problems.append(f"The show needs {len(parts)} badge messages, the badge holds {MAX_MESSAGES}. "
                        "Start fewer new messages.")  # fmt: skip
    if size > MAX_BYTES:
        problems.append(f"The show needs {size} bytes, the badge holds {MAX_BYTES}. Shorten it.")
    return problems


def compile_show(show: dict) -> CompiledShow:
    """Compile a show and lay it out as badge messages. Raises ValueError for malformed shows."""
    frames, segments = compile_timeline(show)
    speed = _int(show, "speed", 4, *RANGES["speed"])
    parts = _layout(show, frames, segments)
    messages = [Message.animation(frames[p.start : p.start + p.length], speed) for p in parts]
    compiled = CompiledShow(frames, segments, parts, messages, _int(show, "brightness", 100, 0, 100), speed)
    compiled.problems = _problems(parts, compiled.bytes, segments)
    return compiled
