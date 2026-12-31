"""Helpers shared by the tests of the effects."""

from badge_magic.show.timeline import compile_timeline


def frames(**options):
    return compile_timeline({"timeline": {"blocks": [{"type": "generator"} | options]}})[0]
