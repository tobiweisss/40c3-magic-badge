"""Show texts, Game of Life or a show from the web app on a Badge Magic LED badge (11x44), over USB or Bluetooth."""

import argparse
import asyncio
import json
import os
import sys

from . import settings
from .effects import BORDER_DIRECTIONS, BORDER_PRESETS, BORDER_SIDES, BORDERS, INVERSIONS, MATERIALS, OUTLINES
from .font import FONTS
from .patterns import GOSPER_GUN, SCENES, lively_seed, random_grid
from .picture import H, W, Grid, to_rows
from .protocol import BRIGHTNESS
from .show import compile_show
from .uploader import CONNECTIONS, UploadError, upload_to_badge

SPEED = {"text": 7, "life": 6}
BORDER_SETTINGS = ("border_dash", "border_gap", "border_speed", "border_direction", "border_blink", "border_sides")
INVERT_SETTINGS = ("invert_blink", "invert_sweep")
MOTION_NUMBERS = {  # settings of text motions: name -> help
    "wave_height": "pixels up and down (default: as fits)", "wave_length": "pixels from wave to wave (default: 30)",
    "wave_every": "frames per wave (default: 12)", "glitch_every": "frames from glitch to glitch (default: 10)",
}  # fmt: skip


# ---------------------------------------------------------------- shows
def text_show(args) -> dict:
    clip = {"type": "text", "text": args.text, "font": args.font, "gap": args.gap, "outline": args.outline,
            "motion": args.motion, "from": args.from_, "hold": args.hold, "move": args.move, "step": args.step,
            "outline_blink": args.outline_blink, "swap": args.swap, "seed": args.seed}  # fmt: skip
    clip |= {k: v for k in (*settings.TEXT_OPTIONS, *MOTION_NUMBERS) if (v := getattr(args, k)) is not None}
    if args.alternate is not None:
        clip |= {"second": "alternate", "text2": args.alternate}
    elif args.second_line is not None:
        clip |= {"second": "line", "text2": args.second_line}
    blocks = [clip]
    if args.collapse:
        blocks.append({"type": "grains", "way": "falls", "material": args.collapse, "seed": args.seed})
    if args.collapse and args.rise:  # from one pile to the other
        blocks.append({"type": "juggle", "seed": args.seed})
    if args.rise:  # rises into the text, which follows again
        blocks.append({"type": "grains", "way": "rises", "material": args.rise, "seed": args.seed})
    return {"timeline": {"blocks": blocks}}


def life_show(args) -> dict:
    clip = {"type": "life", "start": args.start, "every": args.every, "backwards": args.backwards}
    frames = 40
    if args.start in SCENES:
        frames = SCENES[args.start][1]
    elif args.start == "gun":
        grid = [[int((x - 1, y) in GOSPER_GUN) for x in range(W)] for y in range(H)]
        clip |= {"wrap": False, "skip": 120}  # until the first gliders have left the display
        frames = 30
    else:
        seed = lively_seed(args.density) if args.seed is None else args.seed
        print(f"Random start: --seed {seed} --density {args.density} shows it again")
        grid = random_grid(args.density, seed)
    if args.start not in SCENES:
        clip |= {"start": "own", "grid": to_rows(grid)}
    return {"timeline": {"blocks": [clip | {"generations": args.frames or frames}]}}


def file_show(args) -> dict:
    try:
        with open(args.file) as f:
            data = json.load(f)
        data = data.get("show", data)  # a project exported from the web app contains the show
    except (OSError, ValueError, AttributeError) as e:
        raise SystemExit(f"Cannot read {args.file}: {e}")
    return data if "timeline" in data else {"timeline": data}


def add_looks(timeline: dict, args) -> None:
    """Look segments over the whole show from the look options."""
    looks = timeline.setdefault("looks", {})

    def settings(keys) -> dict:
        return {k: v for k in keys if (v := getattr(args, k)) is not None}

    if args.border:
        looks["border"] = [{"style": args.border} | settings(BORDER_SETTINGS)]
    if args.invert:
        looks["invert"] = [{"style": args.invert} | settings(INVERT_SETTINGS)]
    if args.blink:
        looks["blink"] = [{"blink_every": args.blink}]


# ---------------------------------------------------------------- output
def preview(frames: list[Grid], n: int = 5) -> None:
    for i, f in enumerate(frames[:n], 1):
        print(f"frame {i}")
        print("\n".join("".join("█" if c else "·" for c in row) for row in f))


def show_event(event: dict) -> None:
    """Print what the upload is doing."""
    if event["type"] == "waiting":
        if event["reason"]:
            print(f"{event['reason']} (attempt {event['round']} of {event['rounds']})")
        print(f"Looking for the badge over Bluetooth for {event['seconds']:g} s: "
              "press its button until the Bluetooth symbol appears ...")  # fmt: skip
    elif event["type"] == "connecting":
        print("Uploading over USB ..." if event["via"] == "usb" else f"Uploading to the badge at {event['address']} ...")
    elif event["type"] == "progress":
        sent, total = event["sent"], event["total"]
        print(f"\r{min(100, sent * 100 // total)} %", end="" if sent < total else "\n", flush=True)


def send(payload: bytes, connection: str, address: str | None) -> None:
    asyncio.run(upload_to_badge(payload, connection, address, show_event))
    print(f"Uploaded {len(payload)} bytes.")


# ---------------------------------------------------------------- arguments
def number(lo: float, hi: float, kind=int):
    def parse(text: str):
        value = kind(text)
        if not lo <= value <= hi:
            raise argparse.ArgumentTypeError(f"must be between {lo} and {hi}")
        return value

    parse.__name__ = "number"  # for "invalid number value"
    return parse


def border_sides(text: str) -> list[str]:
    sides = text.split(",")
    if unknown := [side for side in sides if side not in BORDER_SIDES]:
        raise argparse.ArgumentTypeError(f"unknown side {unknown[0]!r}, choose from {', '.join(BORDER_SIDES)}")
    return sides


def parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    g = common.add_argument_group("show")
    g.add_argument("-s", "--speed", type=int, choices=range(1, 9), help="1 (slow) to 8 (fast)")
    g.add_argument("-b", "--brightness", type=int, choices=sorted(BRIGHTNESS), help="percent (default: 100)")
    g.add_argument("-B", "--border", choices=(*BORDERS, *BORDER_PRESETS),
                   help="line around the display; ants and chase are certain dashes")  # fmt: skip
    g.add_argument("-I", "--invert", choices=INVERSIONS, help="swap lit and dark pixels")

    def look(key: str, kind, text: str):
        g.add_argument(f"--{key.replace('_', '-')}", type=number(*settings.RANGES[key], kind), help=text)

    look("border_dash", int, "pixels of each dash")
    look("border_gap", int, "pixels between the dashes")
    look("border_speed", float, "pixels per frame that the dashes move")
    g.add_argument("--border-direction", choices=BORDER_DIRECTIONS, help="where the dashes move")
    look("border_blink", int, "frames per blink of the border (default: 8)")
    g.add_argument("--border-sides", type=border_sides, metavar="SIDE,...",
                   help="sides of the border: top, bottom, left, right (default: all)")  # fmt: skip
    look("invert_blink", int, "frames per blink of the inversion (default: 8)")
    look("invert_sweep", int, "frames per sweep of the inverted band (default: 32)")
    g.add_argument("--blink", type=number(*settings.RANGES["blink_every"]), metavar="FRAMES",
                   help="let the whole display blink about every FRAMES frames")  # fmt: skip
    g = common.add_argument_group("upload")
    g.add_argument("-c", "--connection", choices=CONNECTIONS, default="auto",
                   help="auto (default) uses USB if the badge is plugged in, else Bluetooth")  # fmt: skip
    g.add_argument("--address", default=os.environ.get("BADGE_ADDRESS"),
                   help="Bluetooth address of the badge (default: $BADGE_ADDRESS, else the first one found)")  # fmt: skip
    g.add_argument("-n", "--dry-run", action="store_true", help="show the first frames here instead of uploading")

    p = argparse.ArgumentParser(prog="badge", description=__doc__)
    commands = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    c = commands.add_parser("text", parents=[common], help="show an animated text")
    c.set_defaults(show=text_show)
    c.add_argument("text")
    c.add_argument("-m", "--motion", choices=settings.TEXT_MOTIONS, default="still", help="default: still")
    c.add_argument("-f", "--font", choices=FONTS, default="large", help="default: large")
    c.add_argument("-g", "--gap", type=number(0, 8), help="columns between letters (default: chosen automatically)")
    c.add_argument("-O", "--outline", choices=OUTLINES, help="draw only a line around the letters")
    c.add_argument("--outline-blink", type=number(*settings.RANGES["outline_blink"]), default=8,
                   help="frames per blink of the outline (default: 8)")  # fmt: skip
    second = c.add_mutually_exclusive_group()
    second.add_argument("-a", "--alternate", metavar="TEXT", help="a second text that takes turns with the first")
    second.add_argument("-l", "--second-line", metavar="TEXT", help="a second line (both in the small font)")
    c.add_argument("--swap", type=number(*settings.RANGES["swap"]), default=6, help="frames until the texts swap (default: 6)")
    c.add_argument("--from", dest="from_", choices=settings.SIDES, default="right", help="side to enter from")
    c.add_argument("-H", "--hold", type=number(0, 200), default=12, help="frames the text stands still (default: 12)")
    c.add_argument("--move", type=number(4, 120), default=24, help="frames for run, jump, pixels and wave (default: 24)")  # fmt: skip
    for key, text in MOTION_NUMBERS.items():
        c.add_argument(f"--{key.replace('_', '-')}", type=number(*settings.RANGES[key]), help=text)
    for key, (default, choices) in settings.TEXT_OPTIONS.items():
        c.add_argument(f"--{key.replace('_', '-')}", choices=choices, help=f"default: {default}")
    c.add_argument("--step", type=number(1, 8), default=3, help="pixels per frame when scrolling (default: 3)")
    c.add_argument("--collapse", choices=MATERIALS, help="let the text fall down in the end")
    c.add_argument("--rise", choices=MATERIALS, help="let the text rise from the ground in the beginning")
    c.add_argument("--seed", type=number(0, 2**31), default=1, help="other randomness for pixels, glitch, collapse and rise")

    c = commands.add_parser("life", parents=[common], help="show Conway's Game of Life")
    c.set_defaults(show=life_show)
    c.add_argument("start", nargs="?", choices=["random", "gun", *SCENES], default="random", help="default: random")
    c.add_argument("-F", "--frames", type=number(1, 200), help="default: 40, or until it repeats")
    c.add_argument("-e", "--every", type=number(1, 8), default=1, help="generations per frame (default: 1)")
    c.add_argument("-r", "--backwards", action="store_true", help="then play it backwards")
    c.add_argument("--density", type=number(0, 1, float), default=0.3, help="share of living cells (random; default: 0.3)")
    c.add_argument("--seed", type=int, help="always the same start (random; default: the liveliest of 30)")

    c = commands.add_parser("show", parents=[common], help="show a JSON file exported from the web app")
    c.set_defaults(show=file_show)
    c.add_argument("file")
    return p


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if any(arg.startswith("--pattern") for arg in argv):
        raise SystemExit("--pattern is gone. Use: badge life, badge life gun, badge text TEXT --collapse sand, "
                         "or badge show FILE. See badge --help.")  # fmt: skip
    args = parser().parse_args(argv)
    show = args.show(args)
    show["speed"] = args.speed or show.get("speed") or SPEED.get(args.command, 4)
    show["brightness"] = args.brightness or show.get("brightness", 100)
    try:
        add_looks(show["timeline"], args)
        compiled = compile_show(show)
        payload = compiled.payload
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise SystemExit(f"This show cannot be used: {e}")
    frames, parts = compiled.frames, compiled.parts
    messages = f"{len(parts)} badge message{'s' if len(parts) > 1 else ''}"
    print(f"{len(frames)} frames (about {compiled.seconds:.0f} s), {messages}, {len(payload)} bytes")
    if args.dry_run:
        return preview(frames)
    try:
        send(payload, args.connection, args.address)
    except KeyboardInterrupt:
        raise SystemExit("\nCancelled.")
    except UploadError as e:
        raise SystemExit(f"Upload failed: {e}")
    if len(parts) > 1:
        print("Press the badge button until it shows M1-8 to play all messages in a row.")


if __name__ == "__main__":
    main()
