"""Seeds: a number or text that decides everything random in a block.

Every block reads its seed the same way: a number is taken as it is, any other text is hashed, and an
empty seed is 1. So "7", 7 and " 7" are the same seed everywhere.
"""

import random


def seed_number(seed) -> int:
    """The number of a seed, 0 .. 2**32 - 1."""
    s = "" if seed is None else str(seed).strip()
    if not s:
        return 1
    try:
        return int(s) % 2**32
    except ValueError:
        h = 2166136261  # FNV-1a
        for ch in s:
            h = ((h ^ ord(ch)) * 16777619) % 2**32
        return h


def rng(seed, salt: str = "") -> random.Random:
    """A random generator for a seed. A `salt` gives one more, independent generator of the same seed."""
    number = seed_number(seed)
    return random.Random(f"{salt} {number}" if salt else number)
