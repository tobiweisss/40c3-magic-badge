"""The settings of every kind of block and of a show, and parsing a show from JSON.

Each kind of block declares its settings once (SETTINGS): a number in a named range, a choice, an
on/off switch, a text, a seed or pictures. A setting knows the value that a missing one means
(`default`) and, if that is different, the value a new block starts with in the editor (`new`).

`parse_show` and `parse_block` check a show before it is compiled and return it with every setting
of its blocks present and of the right type; settings a block does not have are dropped. The same rules
hold everywhere: a missing setting or an empty text means the default, numbers are clamped into their
range, an unknown choice or a text where on/off is wanted is an error that names the block.
Parsing is idempotent: a parsed show parses to itself.
"""

from dataclasses import dataclass

from .glitches import GLITCHES
from .font import FONTS
from .games import ENDINGS, LOSERS
from .generators import GENERATOR_OPTIONS, GENERATORS
from .patterns import SCENES
from .picture import H, W, from_rows
from .protocol import BRIGHTNESS
from .transitions import MATERIALS

MAX_BLOCKS = 60
MAX_TOTAL_FRAMES = 400  # generous editing limit; the badge itself plays fewer
MAX_TEXT = 200
# Number settings: name -> (lowest, highest). The web app offers the same ranges.
RANGES = {
    "gap": (0, 8), "raise": (-3, 3), "step": (1, 8), "hold": (0, 200), "move": (4, 120), "frames": (1, 200),
    "generations": (1, MAX_TOTAL_FRAMES), "every": (1, 8), "skip": (0, 2000), "speed": (1, 8),
    "transition_frames": (1, 60), "swap": (1, 100), "outline_blink": (2, 60), "border_dash": (1, 50),
    "border_gap": (1, 50), "border_speed": (0, 8), "border_blink": (2, 60), "invert_blink": (2, 60),
    "invert_sweep": (8, 120),
    "wave_height": (1, 5), "wave_length": (8, 120), "wave_every": (4, 60), "glitch_every": (4, 100),
    "length": (20, MAX_TOTAL_FRAMES), "paddle": (2, 5), "start_length": (2, 20), "margin": (0, 3),
    "offset": (-MAX_TOTAL_FRAMES, MAX_TOTAL_FRAMES), "blink_every": (2, 60),
    "density": (0.05, 0.8),  # share of living cells of a random start picture
}  # fmt: skip

GAMES = ("pong", "snake")
MADE = (*GAMES, "generator")  # blocks that make their frames by themselves from a few settings
CONTENT_TYPES = ("text", "drawing", "life", "hold", *MADE)
SIDES = ("left", "right")  # where a text comes from
OUTLINES = ("solid", "ants", "blink")  # of the letters of a text (see looks.outline)
SECOND_TEXTS = ("alternate", "line")
TEXT_MOTIONS = ("still", "scroll_in", "scroll_through", "typewriter", "run", "jump", "pixels", "wave", "glitch")
# Settings of text motions with a choice: name -> (default, choices)
TEXT_OPTIONS = {
    "glitch_strength": ("medium", tuple(GLITCHES)),
}
WAYS = ("falls", "rises")  # of sand and snow: the previous picture collapses, or the next one rises
# from the previous into the next
CHANGES = ("wipe", "push", "dissolve", "morph", "juggle", "blinds", "iris", "flash", "glitch", "rain")
TRANSITIONS = (*CHANGES, "grains")
BLOCK_TYPES = (*CONTENT_TYPES, *TRANSITIONS)
DIRECTIONS = ("left", "right", "up", "down")
LIFE_STARTS = ("own", "previous", *SCENES)
DEFAULT_TRANSITION_FRAMES = {"wipe": 5, "push": 5, "dissolve": 5, "morph": 6, "juggle": 16, "blinds": 4,
                             "iris": 5, "flash": 2, "glitch": 8, "rain": 16, "grains": 14}  # fmt: skip
# Block types of older shows: what they are now.
FORMER_TYPES = {
    prefix + material: {"type": "grains", "way": way, "material": material, "frames": 12 if material == "sand" else 14}
    for prefix, way in (("", "falls"), ("rise_", "rises"))
    for material in MATERIALS
}
# Further settings by type of transition: name -> (default, choices)
TRANSITION_OPTIONS = {
    "wipe": {
        "edge": ("straight", ("straight", "diagonal", "jagged", "soft", "arrow", "chevron", "pacman")),
        "front": ("hidden", ("hidden", "line", "solid")),  # how the edge itself is drawn
        "lanes": ("together", ("together", "alternating")),  # the ways of the four Pac-Men that go up or down
        "clearance": ("1", ("0", "1", "2", "3", "4", "6", "8")),  # dark pixels between the shape and the pictures
    },
    "morph": {"path": ("straight", ("straight", "arc", "swirl")), "timing": ("together", ("together", "one_by_one"))},
    "juggle": {
        "height": ("medium", ("low", "medium", "high")),
        "air": ("medium", ("few", "medium", "many")),
        "order": ("top", ("top", "left", "right", "middle", "random")),
        "path": ("mixed", ("mixed", "near", "across")),
        "bounces": ("0", ("0", "1", "2")),
    },
    "blinds": {"stripes": ("horizontal", ("horizontal", "vertical")), "width": ("3", ("2", "3", "4", "5", "8"))},
    "iris": {"motion": ("open", ("open", "close")), "shape": ("circle", ("circle", "diamond", "rectangle"))},
    "flash": {"flashes": ("classic", ("classic", "1", "2", "3", "4", "5"))},
    "glitch": {"change": ("torn", ("torn", "flicker", "once")), "strength": ("medium", tuple(GLITCHES))},
    "rain": {
        "by": ("letters", ("letters", "grains")),
        "start": ("left", ("left", "right", "middle", "random")),
        "bounces": ("1", ("0", "1", "2")),
        "old": ("falls", ("falls", "covered", "gone")),
    },
    "grains": {
        "way": ("falls", WAYS),
        "material": ("sand", tuple(MATERIALS)),
        "start": ("auto", ("auto", "top", "bottom", "left", "right", "random")),  # what falls first, or appears first
        "wind": ("none", ("none", "left", "right")),
        "stays": ("medium", ("little", "medium", "all")),
    },
}
MESSAGES = ("auto", "manual")  # how a show is split into badge messages

# ---------------------------------------------------------------- reading single values
SAME = object()  # a new block in the editor starts with the default
OMIT = object()  # the editor does not write the setting into a new block


def _missing(v) -> bool:
    return v is None or v == ""


def number(d: dict, key: str, default, lo, hi, integer: bool = True):
    """A number clamped into lo..hi; missing or empty: the default."""
    v = d.get(key)
    if _missing(v):
        return default
    try:
        v = int(v) if integer else float(v)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key} must be a number") from None
    return max(lo, min(hi, v))


def choice(d: dict, key: str, choices: tuple[str, ...], default: str | None = None) -> str | None:
    """One of the choices; missing or empty: the default. Without a default the setting is optional, and
    "none" means it is off (None)."""
    v = d.get(key)
    if _missing(v) or default is None and v == "none":
        return default
    if str(v) not in choices:
        raise ValueError(f"unknown {key} {v!r}")
    return str(v)


def flag(d: dict, key: str, default: bool) -> bool:
    """A setting that is on or off. A text such as "false" is an error, not a non-empty text that counts as on."""
    v = d.get(key)
    if v is None:
        return default
    if not isinstance(v, bool):
        raise ValueError(f"{key} must be true or false")
    return v


# ---------------------------------------------------------------- kinds of settings
@dataclass(frozen=True)
class Number:
    default: int | float | None  # None: automatic, which the editor writes as ""
    range: str  # the name of its range in RANGES
    new: object = SAME
    integer: bool = True

    def parse(self, d: dict, key: str):
        return number(d, key, self.default, *RANGES[self.range], integer=self.integer)

    def first(self):
        return "" if self.default is None else self.default


@dataclass(frozen=True)
class Choice:
    choices: tuple[str, ...]
    default: str | None  # None: optional, off unless chosen; the editor writes "none"
    new: object = SAME

    def parse(self, d: dict, key: str):
        return choice(d, key, self.choices, self.default)

    def first(self):
        return "none" if self.default is None else self.default


@dataclass(frozen=True)
class Flag:
    default: bool
    new: object = SAME

    def parse(self, d: dict, key: str):
        return flag(d, key, self.default)

    def first(self):
        return self.default


@dataclass(frozen=True)
class Text:
    default: str = ""
    new: object = SAME

    def parse(self, d: dict, key: str):
        v = d.get(key)
        return self.default if v is None else str(v)[:MAX_TEXT]

    def first(self):
        return self.default


@dataclass(frozen=True)
class Seed:
    """A number or text; see seeds.py. It is kept as it is: what the user typed."""

    new: object = ""

    def parse(self, d: dict, key: str):
        v = d.get(key)
        return "" if v is None else v

    def first(self):
        return ""


@dataclass(frozen=True)
class Picture:
    """One picture as rows of '0'/'1'; missing: a dark one."""

    new: object = OMIT

    def parse(self, d: dict, key: str):
        rows = d.get(key)
        if rows is None:
            return ["0" * W] * H
        from_rows(rows)  # raises unless it is a picture
        return list(rows)

    def first(self):
        return ["0" * W] * H


@dataclass(frozen=True)
class Pictures:
    """Frames as rows of '0'/'1', at most MAX_TOTAL_FRAMES; missing or none: a dark one."""

    new: object = OMIT

    def parse(self, d: dict, key: str):
        frames = d.get(key) or []
        if not isinstance(frames, list):
            raise ValueError(f"{key} must be a list")
        frames = frames[:MAX_TOTAL_FRAMES] or [["0" * W] * H]
        for rows in frames:
            from_rows(rows)
        return [list(rows) for rows in frames]

    def first(self):
        return [["0" * W] * H]


def _options(known: dict[str, tuple[str, tuple[str, ...]]]) -> dict[str, Choice]:
    return {key: Choice(choices, default) for key, (default, choices) in known.items()}


# ---------------------------------------------------------------- the settings of every kind of block
_ALL = {"new_message": Flag(False, new=OMIT)}  # with "messages": "manual", a new badge message starts here
_FIELD = {"margin": Number(0, "margin")}  # the playing field: the display minus this margin
IN_FIELD = ("grains", "juggle")  # the transitions that play in a playing field

SETTINGS: dict[str, dict] = {
    "text": {
        "text": Text("", new="Hello"), "font": Choice(tuple(FONTS), "normal"), "gap": Number(None, "gap"),
        "raise": Number(0, "raise"), "outline": Choice(OUTLINES, None), "motion": Choice(TEXT_MOTIONS, "still"),
        "from": Choice(SIDES, "right"), "step": Number(3, "step"), "hold": Number(6, "hold", new=8),
        "move": Number(24, "move"), "outline_blink": Number(8, "outline_blink"), "second": Choice(SECOND_TEXTS, None),
        "text2": Text(""), "swap": Number(6, "swap"), **_FIELD, "wave_height": Number(None, "wave_height"),
        "wave_length": Number(30, "wave_length"), "wave_every": Number(12, "wave_every"),
        "glitch_every": Number(10, "glitch_every"), "seed": Seed(new=1), **_options(TEXT_OPTIONS),
    },
    "drawing": {"frames": Pictures()},
    "life": {
        "start": Choice(LIFE_STARTS, "own", new="previous"), "generations": Number(20, "generations"),
        "wrap": Flag(True), "every": Number(1, "every"), "skip": Number(0, "skip"), "stop_on_repeat": Flag(True),
        "backwards": Flag(False), "grid": Picture(),
        # What the editor makes a random start picture from (see catalogue.random_picture).
        "density": Number(0.25, "density", integer=False), "seed": Seed(),
    },
    "hold": {"show": Choice(("previous", "next"), "previous"), "frames": Number(4, "frames", new=6)},
    "pong": {
        "length": Number(60, "length"), "every": Number(1, "every", new=2), "paddle": Number(3, "paddle"),
        "net": Flag(True), "ending": Choice(ENDINGS, "fails"), "loser": Choice(LOSERS, "random"), "seed": Seed(), **_FIELD,
    },
    "snake": {
        "length": Number(60, "length"), "every": Number(1, "every"), "start_length": Number(4, "start_length"),
        "ending": Choice(ENDINGS, "fails"), "seed": Seed(), **_FIELD,
    },
    # and the settings of its effect: GENERATOR_OPTIONS
    "generator": {"effect": Choice(GENERATORS, "matrix"), "length": Number(40, "length"), "seed": Seed(), **_FIELD},
} | {
    kind: {
        "frames": Number(DEFAULT_TRANSITION_FRAMES[kind], "transition_frames"), "direction": Choice(DIRECTIONS, "left"),
        "seed": Seed(new=1), **(_FIELD if kind in IN_FIELD else {}), "take_looks": Flag(False),
        **_options(TRANSITION_OPTIONS.get(kind, {})),
    }
    for kind in TRANSITIONS
}  # fmt: skip
EFFECT_SETTINGS = {effect: _options(options) for effect, options in GENERATOR_OPTIONS.items()}
# Numbers that are chosen automatically unless they are set; the editor writes "" for them.
AUTO_NUMBERS = sorted({key for known in SETTINGS.values() for key, s in known.items() if isinstance(s, Number) and s.default is None})


def settings_of(b: dict) -> dict:
    """The settings of a block, by its type (and the effect of a generator)."""
    known = SETTINGS[b["type"]]
    if b["type"] == "generator":
        known = known | EFFECT_SETTINGS[known["effect"].parse(b, "effect")]
    return _ALL | known


def editor_defaults() -> dict[str, dict]:
    """Settings of a new block in the editor, by type (without id). A generator has those of all effects."""
    out = {}
    for kind, known in SETTINGS.items():
        if kind == "generator":
            known = known | {k: s for options in EFFECT_SETTINGS.values() for k, s in options.items()}
        out[kind] = {key: s.first() if s.new is SAME else s.new for key, s in (_ALL | known).items() if s.new is not OMIT}
    return out


# ---------------------------------------------------------------- parsing
def modern(b):
    """A block of an older show as it is written now."""
    former = FORMER_TYPES.get(str(b.get("type"))) if isinstance(b, dict) else None
    return {**former, **b, "type": former["type"]} if former else b


def parse_block(b, number: int | None = None) -> dict:
    """A block with all its settings, checked (see the module's docstring). `number` (from 1) names it in errors."""
    where = f"block {number}: " if number else ""
    b = modern(b)
    if not isinstance(b, dict) or b.get("type") not in BLOCK_TYPES:
        raise ValueError(f"{where}unknown type")
    try:
        return {"type": b["type"]} | {key: s.parse(b, key) for key, s in settings_of(b).items()}
    except ValueError as e:
        raise ValueError(f"{where}{e}") from None


def parse_blocks(blocks) -> list[dict]:
    if not isinstance(blocks, list) or not 1 <= len(blocks) <= MAX_BLOCKS:
        raise ValueError(f"a timeline needs 1..{MAX_BLOCKS} blocks")
    return [parse_block(b, i) for i, b in enumerate(blocks, 1)]


def parse_show(show) -> dict:
    """A show with its playback settings and blocks checked. The looks are checked when they are drawn."""
    if not isinstance(show, dict) or not isinstance(show.get("timeline"), dict):
        raise ValueError("a show needs a timeline")
    brightness = show.get("brightness", 100)
    if brightness not in BRIGHTNESS or isinstance(brightness, bool):
        raise ValueError(f"brightness must be one of {', '.join(map(str, BRIGHTNESS))}")
    timeline = show["timeline"]
    return {
        "speed": number(show, "speed", 4, *RANGES["speed"]),
        "brightness": brightness,
        "messages": choice(show, "messages", MESSAGES, "auto"),
        "timeline": {"blocks": parse_blocks(timeline.get("blocks")), "looks": timeline.get("looks") or {}},
    }
