"""Nyan cat and the animals (drawing/effects/nyan.py, drawing/effects/animals.py)."""

import pytest
from badge_magic.drawing.effects import animals
from badge_magic.drawing.picture import H, W
from badge_magic.show.timeline import compile_timeline


def frames(**options):
    return compile_timeline({"timeline": {"blocks": [{"type": "generator"} | options]}})[0]


def mirrored(frame):
    return [row[::-1] for row in frame]


@pytest.mark.parametrize("settings", [{"effect": "nyan"}, *({"effect": "animals", "animal": a} for a in animals.ANIMALS)])
@pytest.mark.parametrize("path", ["across", "stays"])
def test_animals_face_the_way_they_go(settings, path):
    right, left = (frames(**settings, path=path, facing=facing, seed=1) for facing in ("right", "left"))
    assert [mirrored(f) for f in right] == left != right


@pytest.mark.parametrize("animal", animals.ANIMALS)
def test_animals_cross_the_whole_display(animal):
    fs = frames(effect="animals", animal=animal, scenery="off", length=120, seed=1)
    for x in range(W):
        assert any(f[y][x] for f in fs for y in range(H - 2)), x  # above the water
