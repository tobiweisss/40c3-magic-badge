import pytest
from badge_magic.drawing.seeds import rng, seed_number
from badge_magic.show.compile import compile_show


def test_a_seed_is_a_number_or_a_hashed_text():
    assert seed_number("42") == seed_number(42) == seed_number(" 42 ") == 42
    assert seed_number("-1") == 2**32 - 1
    assert seed_number("abc") == seed_number("abc") != seed_number("abd")
    assert seed_number("") == seed_number(None) == seed_number("  ") == 1
    for odd in ("--5", "²", "1.5", "♥", "9" * 5000):
        assert 0 <= seed_number(odd) < 2**32


def test_a_salt_makes_another_generator_of_the_same_seed():
    assert rng("7").random() == rng(7).random()
    assert rng("7", "pong").random() == rng(" 7", "pong").random() != rng("7", "snake").random()


@pytest.mark.parametrize("block", [{"type": "pong", "length": 30}, {"type": "snake", "length": 30},
                                   {"type": "generator", "effect": "fireworks", "length": 30},
                                   {"type": "text", "text": "Hi", "motion": "glitch", "hold": 20}])  # fmt: skip
def test_every_block_reads_its_seed_the_same_way(block):
    frames = [compile_show({"timeline": {"blocks": [block | {"seed": seed}]}}).frames for seed in ("7", 7, " 7")]
    assert frames[0] == frames[1] == frames[2]
    assert compile_show({"timeline": {"blocks": [block | {"seed": ""}]}}).frames == compile_show({"timeline": {"blocks": [block | {"seed": "1"}]}}).frames
