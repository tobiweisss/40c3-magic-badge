"""The editor predicts how long a block gets when its end is dragged (withLength in web/model.js), so that it
can resize blocks at once. These tests check its predictions against the frames the server really makes."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from badge_magic.studio import catalogue
from badge_magic.show.settings import BLOCK_TYPES
from badge_magic.show.compile import compile_show

TEXTS = [{"type": "text", "text": "ABC"}, {"type": "text", "text": "XYZ"}]


def length(block: dict) -> int:
    """The frames of a block between two texts."""
    return compile_show({"timeline": {"blocks": [TEXTS[0], block, TEXTS[1]]}}).spans[1].length


def predict(tmp_path: Path, cases: list[dict]) -> list[dict]:
    info = tmp_path / "info.json"
    info.write_text(json.dumps(catalogue.info()))
    run = subprocess.run(["node", str(Path(__file__).parent / "web" / "lengths.mjs")], input=json.dumps(cases),
                         env={"BADGE_INFO": str(info), "PATH": os.environ["PATH"]}, capture_output=True, text=True, timeout=60)  # fmt: skip
    assert run.returncode == 0, run.stderr[:1500].replace("\n", " | ")
    return json.loads(run.stdout)


VARIANTS = {
    "text": [{"motion": m} for m in ("still", "scroll_in", "typewriter", "run", "jump", "pixels", "wave", "glitch")],
    "life": [{"start": "own", "stop_on_repeat": False}, {"start": "own", "stop_on_repeat": False, "backwards": True}],
    "drawing": [{"frames": [["0" * 44] * 11, ["1" * 44] * 11]}],
}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_editor_knows_how_long_a_block_gets(tmp_path):
    cases = []
    for kind in BLOCK_TYPES:
        for variant in VARIANTS.get(kind, [{}]):
            block = catalogue.BLOCK_DEFAULTS[kind] | {"type": kind} | variant
            now = length(block)
            cases += [{"block": block, "now": now, "target": target} for target in sorted({max(1, now - 3), now + 5, 2 * now})]
    wrong = []
    for case, guess in zip(cases, predict(tmp_path, cases)):
        if guess.get("about") or not guess["changes"]:  # an estimate, or it cannot change
            continue
        real = length(case["block"] | guess["changes"])
        if real != guess["frames"]:
            wrong.append((case["block"]["type"], {k: v for k, v in case["block"].items() if k in ("motion", "ending")}, case["target"], guess["frames"], real))
    assert not wrong, wrong
