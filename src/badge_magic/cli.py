"""Show texts, Game of Life or a show from the web app on a Badge Magic LED badge (11x44), over USB or Bluetooth."""

import argparse
import asyncio
import json
import os
import sys

from . import timeline as tl
from . import usb
from .effects import BORDERS, FALLS, INVERSIONS, OUTLINES
from .font import FONTS
from .patterns import GOSPER_GUN, SCENES, random_grid
from .protocol import ANIMATION_FPS, BRIGHTNESS, H, W, Grid, find_badge, upload

SPEED = {"text": 7, "life": 6}


# ---------------------------------------------------------------- shows
def text_show(args) -> dict:
    clip = {"type": "text", "text": args.text, "font": args.font, "gap": args.gap, "outline": args.outline,
            "motion": args.motion, "from": args.from_, "hold": args.hold, "move": args.move, "step": args.step}  # fmt: skip
    clips, loop = [clip], None
    if args.collapse:
        clips.append({"type": "hold", "frames": 3, "transition": {"type": args.collapse, "seed": args.seed}})
    if args.collapse and args.rise:  # from one pile to the other
        clips.append({"type": "hold", "frames": 3, "show": "next", "transition": {"type": "juggle", "seed": args.seed}})
    if args.rise:
        loop = {"type": f"rise_{args.rise}", "seed": args.seed}
    return {"timeline": {"clips": clips, "loop": loop}}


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
        grid = random_grid(args.density, args.seed)
    if args.start not in SCENES:
        clip |= {"start": "own", "grid": ["".join(map(str, row)) for row in grid]}
    return {"timeline": {"clips": [clip | {"generations": args.frames or frames}]}}


def file_show(args) -> dict:
    try:
        with open(args.file) as f:
            data = json.load(f)
        data = data.get("show", data)  # a project exported from the web app contains the show
    except (OSError, ValueError, AttributeError) as e:
        raise SystemExit(f"Cannot read {args.file}: {e}")
    return data if "timeline" in data else {"timeline": data}


# ---------------------------------------------------------------- output
def preview(frames: list[Grid], n: int = 5) -> None:
    for i, f in enumerate(frames[:n], 1):
        print(f"frame {i}")
        print("\n".join("".join("█" if c else "·" for c in row) for row in f))


def show_progress(sent: int, total: int) -> None:
    print(f"\r{min(100, sent * 100 // total)} %", end="" if sent < total else "\n", flush=True)


def send(payload: bytes, connection: str, address: str | None) -> None:
    device = usb.find() if connection != "ble" else None
    if device is not None:
        print("Uploading over USB ...")
        usb.upload(payload, device, show_progress)
    elif connection == "usb":
        raise RuntimeError("No badge found on USB.")
    else:
        asyncio.run(send_ble(payload, address))
    print(f"Uploaded {len(payload)} bytes.")


async def send_ble(payload: bytes, address: str | None) -> None:
    print("Looking for the badge over Bluetooth: press its button until the Bluetooth symbol appears ...")
    target = await find_badge(address=address)
    if target is None:
        raise RuntimeError("No badge found.")
    print(f"Uploading to {target.name or 'unnamed device'} at {target.address} ...")
    await upload(payload, target, show_progress)


# ---------------------------------------------------------------- arguments
def number(lo: float, hi: float, kind=int):
    def parse(text: str):
        value = kind(text)
        if not lo <= value <= hi:
            raise argparse.ArgumentTypeError(f"must be between {lo} and {hi}")
        return value

    parse.__name__ = "number"  # for "invalid number value"
    return parse


def parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    g = common.add_argument_group("show")
    g.add_argument("-s", "--speed", type=int, choices=range(1, 9), help="1 (slow) to 8 (fast)")
    g.add_argument("-b", "--brightness", type=int, choices=sorted(BRIGHTNESS), help="percent (default: 100)")
    g.add_argument("-B", "--border", choices=BORDERS, help="line around the display")
    g.add_argument("-I", "--invert", choices=INVERSIONS, help="swap lit and dark pixels")
    g = common.add_argument_group("upload")
    g.add_argument("-c", "--connection", choices=["auto", "usb", "ble"], default="auto",
                   help="auto (default) uses USB if the badge is plugged in, else Bluetooth")  # fmt: skip
    g.add_argument("--address", default=os.environ.get("BADGE_ADDRESS"),
                   help="Bluetooth address of the badge (default: $BADGE_ADDRESS, else the first one found)")  # fmt: skip
    g.add_argument("-n", "--dry-run", action="store_true", help="show the first frames here instead of uploading")

    p = argparse.ArgumentParser(prog="badge", description=__doc__)
    commands = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    c = commands.add_parser("text", parents=[common], help="show an animated text")
    c.set_defaults(show=text_show)
    c.add_argument("text")
    c.add_argument("-m", "--motion", choices=tl.TEXT_MOTIONS, default="still", help="default: still")
    c.add_argument("-f", "--font", choices=FONTS, default="large", help="default: large")
    c.add_argument("-g", "--gap", type=number(0, 8), help="columns between letters (default: chosen automatically)")
    c.add_argument("-O", "--outline", choices=OUTLINES, help="draw only a line around the letters")
    c.add_argument("--from", dest="from_", choices=tl.TICKER_DIRECTIONS, default="right", help="side to enter from")
    c.add_argument("-H", "--hold", type=number(0, 200), default=12, help="frames the text stands still (default: 12)")
    c.add_argument("--move", type=number(4, 120), default=24, help="frames for run, jump and pixels (default: 24)")
    c.add_argument("--step", type=number(1, 8), default=3, help="pixels per frame when scrolling (default: 3)")
    c.add_argument("--collapse", choices=FALLS, help="let the text fall down in the end")
    c.add_argument("--rise", choices=FALLS, help="let the text rise from the ground in the beginning")
    c.add_argument("--seed", type=number(0, 2**31), default=1, help="other randomness for collapse and rise")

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
        for clip in show["timeline"]["clips"]:
            clip.update({k: v for k, v in (("border", args.border), ("invert", args.invert)) if v})
        plan = tl.plan_show(show)
        payload = tl.show_payload(show, plan)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise SystemExit(f"This show cannot be used: {e}")
    frames, parts = plan["frames"], plan["parts"]
    seconds = len(frames) / ANIMATION_FPS[max(1, min(8, int(show["speed"]))) - 1]
    messages = f"{len(parts)} badge message{'s' if len(parts) > 1 else ''}"
    print(f"{len(frames)} frames (about {seconds:.0f} s), {messages}, {len(payload)} bytes")
    if args.dry_run:
        return preview(frames)
    try:
        send(payload, args.connection, args.address)
    except KeyboardInterrupt:
        raise SystemExit("\nCancelled.")
    except Exception as e:
        raise SystemExit(f"Upload failed: {e}")
    if len(parts) > 1:
        print("Press the badge button until it shows M1-8 to play all messages in a row.")


if __name__ == "__main__":
    main()
