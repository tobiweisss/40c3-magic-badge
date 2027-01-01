"""Saved shows keep their frames: a show file must look the same after an update of Badge Magic.

tests/golden/shows.jsonl holds shows as they are saved (every block kind and setting, the looks, the
ready-made shows) with a fingerprint of their frames. A change that is meant to change frames stores
them anew with `uv run python tests/golden/update.py`; review the shows it names before committing.
"""

import json

from golden import SHOWS, fingerprint

CASES = [json.loads(line) for line in SHOWS.read_text().splitlines()]


def test_saved_shows_keep_their_frames():
    changed = [case["name"] for case in CASES if fingerprint(case["show"]) != case["frames"]]
    assert not changed, f"{len(changed)} saved shows make other frames now: {changed[:10]}. If that is meant, run tests/golden/update.py."


def test_there_are_saved_shows_of_every_kind():
    kinds = {b["type"] for case in CASES for b in case["show"]["timeline"]["blocks"]}
    lanes = {lane for case in CASES for lane, segments in case["show"]["timeline"].get("looks", {}).items() if segments}
    assert len(CASES) > 200 and {"text", "drawing", "life", "hold", "pong", "snake", "breakout", "tetris", "dino", "sorting", "maze", "generator", "grains", "wipe"} <= kinds
    assert lanes == {"border", "invert", "blink"}
