"""Saved shows and a fingerprint of their frames (see test_saved_shows.py)."""

import hashlib
import json
from pathlib import Path

from badge_magic.show.compile import compile_show

SHOWS = Path(__file__).parent / "golden" / "shows.jsonl"  # one {"name", "show", "frames"} per line


def fingerprint(show: dict) -> str:
    """A hash of the frames a show makes, and of its problems."""
    compiled = compile_show(show)
    return hashlib.sha256(json.dumps([compiled.frames, compiled.problems]).encode()).hexdigest()[:16]
