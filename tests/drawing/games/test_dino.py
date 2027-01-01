"""The dinosaur: it never touches an obstacle until it should, and its run loops (drawing/games/dino.py)."""

import itertools
import random

import pytest
from badge_magic.drawing.games import dino
from badge_magic.drawing.picture import H, to_pixels
from .helpers import SEEDS, blinks_at_the_end, frames


def touching(monkeypatch, **settings):
    """In which frames the dinosaur overlaps an obstacle."""
    seen = []
    real = dino._dino

    def watched(ahead, k):
        body = real(ahead, k)
        cells = {(x + dx, dy - (dino.BIRD_UP if kind == "bird" else 0)) for x, kind, sprite in ahead
                 for dx, dy in (dino.BIRD[k // 3 % 2] if kind == "bird" else sprite)}  # fmt: skip
        seen.append(bool(cells & set(body)))
        return body

    monkeypatch.setattr(dino, "_dino", watched)
    fs = dino.frames({key: default for key, (default, _) in dino.OPTIONS.items()} | settings, 0)
    monkeypatch.setattr(dino, "_dino", real)
    return seen, fs


@pytest.mark.parametrize("amount, tempo", list(itertools.product(dino.ROOM, dino.SPEED)))
def test_the_dinosaur_gets_past_everything(monkeypatch, amount, tempo):
    for seed in range(12):
        for length in (20, 60):
            seen, _ = touching(monkeypatch, seed=seed, length=length, amount=amount, tempo=tempo)
            assert len(seen) == length and not any(seen), (seed, length)


def test_birds_and_cacti_are_mixed():
    chosen = {key: default for key, (default, _) in dino.OPTIONS.items()}
    for seed in range(30):
        for around in (120, 250):
            kinds = [kind for _, kind, _ in dino._obstacles(around, chosen, random.Random(seed))]
            assert set(kinds) == {"bird", "cactus"}
            if len(kinds) > 3:  # never three of a kind in a row
                assert all(len({kinds[i - 2], kinds[i - 1], kinds[i]}) == 2 for i in range(len(kinds)))


def test_it_runs_into_the_last_cactus():
    for seed in SEEDS:
        assert blinks_at_the_end(frames(type="dino", seed=seed, ending="fails"))


def test_a_run_that_goes_on_loops_without_a_jump():
    """From the last frame to the first, the ground moves on as from any frame to the next."""
    for seed in SEEDS:
        fs = frames(type="dino", seed=seed, scenery="off")
        ground = ["".join(map(str, f[H - 1])) for f in fs]
        assert ground[0][:-2] == ground[-1][2:] and ground[1][:-2] == ground[0][2:]


def test_without_scenery_there_is_no_cloud():
    for seed in SEEDS:
        fs = frames(type="dino", seed=seed, scenery="off", obstacles="cacti")
        assert not any(y < 3 and x > 12 for f in fs for x, y in to_pixels(f))
