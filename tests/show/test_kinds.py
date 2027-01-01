"""The kinds of blocks (kinds.py): every type of block is declared once, and its rules fit its settings."""

import pytest
from badge_magic.show import settings
from badge_magic.show.kinds import ALWAYS, KINDS, holds
from badge_magic.show.timeline import needs


def test_every_type_of_block_has_a_kind_and_settings():
    assert set(KINDS) == set(settings.SETTINGS) == set(settings.BLOCK_TYPES)


@pytest.mark.parametrize("kind", KINDS)
def test_the_rules_of_a_kind_name_only_its_settings(kind):
    k, known = KINDS[kind], settings.SETTINGS[kind]
    if kind == "generator":  # and those of its effects
        known = known | {key: s for options in settings.EFFECT_SETTINGS.values() for key, s in options.items()}
    for cases in (k.previous, k.next, k.random):
        for case in cases:
            assert set(case) <= set(known), (kind, case)
            assert all(known[key].parse(case, key) == value for key, value in case.items()), (kind, case)  # values it can have
    if k.random or k.own_seed:
        assert isinstance(settings.SETTINGS[kind].get("seed"), settings.Seed), kind


def test_a_rule_holds_if_one_of_its_cases_does():
    assert holds(ALWAYS, {}) and not holds((), {"way": "falls"})
    assert holds(({"way": "falls"}, {"way": "rises", "material": "snow"}), {"way": "rises", "material": "snow"})
    assert not holds(({"way": "rises", "material": "snow"},), {"way": "rises", "material": "sand"})


@pytest.mark.parametrize("block, takes", [
    ({"type": "wipe"}, (True, True)), ({"type": "grains"}, (True, False)), ({"type": "grains", "way": "rises"}, (False, True)),
    ({"type": "hold"}, (True, False)), ({"type": "hold", "show": "next"}, (False, True)),
    ({"type": "life", "start": "previous"}, (True, False)), ({"type": "life"}, (False, False)), ({"type": "text"}, (False, False)),
    ({"type": "breakout"}, (True, False)), ({"type": "breakout", "bricks": "wall"}, (False, False)), ({"type": "maze"}, (False, False)),
])  # fmt: skip
def test_which_neighbours_a_block_takes(block, takes):
    assert needs(settings.parse_block(block)) == takes
