"""Upload generated animations to a Badge Magic LED badge (11x44) via BLE."""

import argparse
import asyncio
import json
import os

from . import patterns
from .protocol import ANIMATION_FPS, find_badge, upload
from .timeline import frames_show, plan_show, show_payload

DEFAULT_SPEED = {"random": 3, "gun": 3, "sand": 6, "timeline": 4}


def preview(frames) -> None:
    for i, f in enumerate(frames[:5]):
        print(f"frame {i}")
        print("\n".join("".join("█" if c else "·" for c in row) for row in f))


async def send(payload: bytes, address: str | None) -> None:
    if address:
        target = address
    else:
        print("Scanning for badge (press the button on the badge to enable BLE)...")
        target = await find_badge()
        if target is None:
            raise SystemExit("No badge found.")
        print(f"Found {target.name or 'unnamed device'} at {target.address}")
    try:
        await upload(payload, target)
    except Exception as e:
        raise SystemExit(f"Upload failed: {e}")
    print(f"Uploaded {len(payload)} bytes.")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pattern", choices=["random", "gun", "sand", "timeline"], default="random")
    p.add_argument("--timeline", help="show or timeline JSON file (pattern timeline), e.g. exported from the web app")
    p.add_argument("--speed", type=int, choices=range(1, 9), help="1..8 (default per pattern)")
    p.add_argument("--frames", type=int, default=40, help="max generations (random, up to ~120: split into several badge messages)")
    p.add_argument("--density", type=float, default=0.3, help="initial fill ratio (random)")
    p.add_argument("--seed", type=int)
    p.add_argument("--text", default="Hello", help="text (sand)")
    p.add_argument("--hold", type=float, default=3.0, help="seconds text is shown (sand)")
    p.add_argument("--rewind", action="store_true", help="sand flows back into text (sand)")
    p.add_argument(
        "--address",
        default=os.environ.get("BADGE_ADDRESS"),
        help="BLE MAC address, skips the scan (default: $BADGE_ADDRESS)",
    )
    p.add_argument("--dry-run", action="store_true", help="preview only, no upload")
    args = p.parse_args()
    speed = args.speed or DEFAULT_SPEED[args.pattern]

    if args.pattern == "timeline":
        if not args.timeline:
            raise SystemExit("--pattern timeline needs --timeline FILE")
        with open(args.timeline) as f:
            data = json.load(f)
        data = data.get("show", data)  # a project exported from the web app contains the show
        show = data if "timeline" in data else {"timeline": data}
        if args.speed:
            show["speed"] = args.speed
        show.setdefault("speed", speed)
    else:
        if args.pattern == "gun":
            frames = patterns.glider_gun()
        elif args.pattern == "sand":
            hold = max(1, round(args.hold * ANIMATION_FPS[speed - 1]))
            fall = {"type": "hold", "frames": max(1, hold // 2), "transition": {"type": "sand", "seed": args.seed or 1}}
            timeline = {"clips": [{"type": "text", "text": args.text, "hold": hold}, fall]}
            if args.rewind:
                timeline["loop"] = {"type": "rise_sand"}
        else:
            frames = patterns.life(patterns.random_grid(args.density, args.seed), args.frames)
        show = {"speed": speed, "timeline": timeline} if args.pattern == "sand" else frames_show(frames, speed)

    try:
        plan = plan_show(show)
        payload = show_payload(show, plan)
    except ValueError as e:
        raise SystemExit(str(e))
    frames, parts = plan["frames"], plan["parts"]
    print(f"{len(frames)} frames, {len(parts)} badge message{'s' if len(parts) > 1 else ''}, {len(payload)} bytes")
    if len(parts) > 1:
        print("After the upload, press the badge button until it shows M1-8 to play all messages in a row.")

    if args.dry_run:
        preview(frames)
        return
    asyncio.run(send(payload, args.address))


if __name__ == "__main__":
    main()
