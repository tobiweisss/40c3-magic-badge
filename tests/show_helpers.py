"""Helpers that build shows for the tests."""

from badge_magic.show import timeline as tl
from badge_magic.drawing.looks import RING
from badge_magic.drawing.picture import H, W
from badge_magic.show.compile import compile_show


BLANK = [[0] * W for _ in range(H)]


def text(content="HELLO", **options):
    return {"type": "text", "text": content, "hold": 3} | options


def plan(*blocks, looks=None, **playback):
    return compile_show({"timeline": {"blocks": list(blocks), "looks": looks or {}}} | playback)


def lit(frame):
    return sum(map(sum, frame))


def frames_of(result, index):
    """The frames of block `index`."""
    seg = result.spans[index]
    return result.frames[seg.start : seg.start + seg.length]


def pause(show="previous", frames=2):
    return {"type": "hold", "show": show, "frames": frames}


def block(kind, **options):
    return {"type": kind} | options


def fall(material="sand", **options):
    return block("grains", material=material) | options


def rise(material="sand", **options):
    return fall(material, way="rises") | options


def whole(lane, **look):
    """Looks with one segment over the whole show."""
    return {lane: [look]}


def ring(frame):
    return [frame[y][x] for x, y in RING]


def differences(a, b):
    return sum(x != y for row, other in zip(a, b) for x, y in zip(row, other))


def change(kind, a, b, frames=20, **options):
    return tl.transition({"type": kind, "frames": frames} | options, a, b)


def picture(content):
    return plan(text(content)).frames[0]
