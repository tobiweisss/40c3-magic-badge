"""The editor repeats some rules of the server, to answer at once while the server computes the frames (see
also test_lengths.py). These tests check them against what the server really does:

- on which frames a look is shown (lookSpan in web/model.js), to draw the look lanes;
- which blocks wait for each other in a circle (conflicts), to offer ways out;
- that a file plays the same after the editor opened and saved it, as the command line plays it.
"""

import itertools
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from badge_magic.studio import catalogue
from badge_magic.drawing.looks import frame_looks, read_lanes
from badge_magic.show.settings import parse_looks
from badge_magic.show.showfile import open_file
from badge_magic.show.compile import compile_show
from golden import SHOWS

BLOCKS = [
    {"type": "text", "text": "AB", "hold": 4},
    {"type": "wipe", "frames": 5},
    {"type": "text", "text": "CDE", "hold": 7},
    {"type": "hold", "frames": 3},
]


def editor(tmp_path: Path, rule: str, **ask) -> list:
    """What a rule of the editor says, see tests/studio/web/editor_rules.mjs."""
    info = tmp_path / "info.json"
    info.write_text(json.dumps(catalogue.info()))
    run = subprocess.run(["node", str(Path(__file__).parent / "web" / "editor_rules.mjs")], input=json.dumps({"rule": rule} | ask),
                         env={"BADGE_INFO": str(info), "PATH": os.environ["PATH"]}, capture_output=True, text=True, timeout=60)  # fmt: skip
    assert run.returncode == 0, run.stderr[:1500].replace("\n", " | ")
    return json.loads(run.stdout)


def ends(side):
    """Ends of a look segment in the editor's form (by block id), and nothing: the start or end of the show."""
    yield None
    for i, edge, offset in itertools.product(range(len(BLOCKS)), ("start", "end", None), (0, -2, 3)):
        yield {"id": f"b{i}", "offset": offset} | ({"edge": edge} if edge else {})


def for_server(end):
    return None if end is None else {"block": int(end["id"][1:])} | {k: v for k, v in end.items() if k != "id"}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_editor_knows_where_a_look_is_shown(tmp_path):
    compiled = compile_show({"timeline": {"blocks": BLOCKS}})
    spans = [(s.start, s.length) for s in compiled.spans]
    segments = [{"from": a, "to": b} for a, b in itertools.product(ends("from"), ends("to"))]
    guesses = editor(tmp_path, "lookSpan", blocks=[{"id": f"b{i}"} | b for i, b in enumerate(BLOCKS)],
                     spans=[{"start": s, "length": n} for s, n in spans], segments=segments)  # fmt: skip
    wrong = []
    for seg, guess in zip(segments, guesses, strict=True):
        server = {k: for_server(v) for k, v in seg.items() if v is not None}
        lanes = read_lanes(parse_looks({"border": [server | {"style": "solid"}]}, len(BLOCKS)))
        shown = [f for f, look in enumerate(frame_looks(lanes, spans, len(compiled.frames), [False] * len(spans))) if look[0]]
        if guess["length"] != len(shown) or (shown and guess["start"] != shown[0]):
            wrong.append((seg, guess, (shown[0], len(shown)) if shown else None))
    assert len(segments) > 1000 and not wrong, wrong[:5]


# Blocks with every kind of binding: their own pictures, the end of the block before, the start of the block after, or both.
KINDS = [
    {"type": "text", "text": "A"},
    {"type": "wipe", "frames": 3},
    {"type": "grains", "way": "falls", "frames": 4},
    {"type": "grains", "way": "rises", "frames": 4},
    {"type": "hold", "show": "previous", "frames": 2},
    {"type": "hold", "show": "next", "frames": 2},
    {"type": "life", "start": "previous", "generations": 3},
    {"type": "life", "start": "squadron", "generations": 3},
    {"type": "breakout", "bricks": "previous", "length": 20},
]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_editor_knows_which_blocks_wait_for_each_other(tmp_path):
    shows = [list(blocks) for n in (1, 2, 3) for blocks in itertools.product(KINDS, repeat=n)]
    found = editor(tmp_path, "conflicts", shows=[[catalogue.BLOCK_DEFAULTS[b["type"]] | b for b in blocks] for blocks in shows])
    wrong = []
    for blocks, conflicts in zip(shows, found, strict=True):
        circle = any(span.issue for span in compile_show({"timeline": {"blocks": blocks}}).spans)
        if bool(conflicts) != circle:
            wrong.append(([b["type"] + "/" + str(b.get("way") or b.get("show") or b.get("start") or "") for b in blocks], conflicts, circle))
    assert len(shows) > 500 and not wrong, wrong[:5]


# Files that leave settings out: the editor used to fill them in with the settings of a new block, and seeds at random.
SPARSE = [
    {"speed": 5, "timeline": {"blocks": [{"type": "text", "text": "Hi", "motion": "scroll_in"}, {"type": "hold"}, {"type": "wipe"},
                                         {"type": "pong", "length": 20}, {"type": "life", "generations": 5}, {"type": "text"}]}},
    {"timeline": {"blocks": [{"type": "snake"}, {"type": "generator", "effect": "fireworks"}, {"type": "grains"}, {"type": "text", "text": "A"}],
                  "looks": {"border": [{"style": "chase", "from": {"block": 1}}], "invert": [{"style": "blink"}], "blink": [{}]}}},
    {"timeline": {"blocks": [{"type": "grains", "way": "rises"}, {"type": "text", "text": "Up"}, {"type": "dissolve"}]}},
]  # fmt: skip


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_file_plays_the_same_after_the_editor_opened_and_saved_it(tmp_path):
    shows = SPARSE + [json.loads(line)["show"] for line in SHOWS.read_text().splitlines()]
    opened = [open_file({"show": show}) for show in shows]
    saved = editor(tmp_path, "opened", files=opened)
    differ = [i for i, (o, s) in enumerate(zip(opened, saved)) if compile_show(s).frames != compile_show(o["show"]).frames]
    assert not differ, f"shows {differ[:10]} play differently after the editor saved them"
    for show, o in zip(SPARSE, opened):  # and as the show itself plays
        assert compile_show(o["show"]).frames == compile_show(show).frames

