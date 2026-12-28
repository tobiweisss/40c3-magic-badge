"""Local web app: serves the editor and uploads to the badge over BLE.

Run with `uv run badge-web`, then open http://127.0.0.1:8000
"""

import argparse
import asyncio
import logging
from pathlib import Path

import uvicorn
from bleak import BleakScanner
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import timeline as tl
from .font import CAP_TOP, FONT, SPACING
from .protocol import (
    ANIMATION_FPS, FRAME_W, H, MAX_ANIMATION_FRAMES, MAX_BYTES, MAX_MESSAGES, MODES, SERVICE_UUID, W,
    Message, build_payload, find_badge, grid_to_bitmap, upload,
)  # fmt: skip

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_IMAGE_W = 8 * (MAX_BYTES // H)

app = FastAPI(title="Badge Magic Studio")
upload_lock = asyncio.Lock()
WAIT_FOR_BADGE_S = 30
UPLOAD_ROUNDS = 3
RETRY_PAUSE_S = 3.0
log = logging.getLogger("badge")
log.setLevel(logging.INFO)
_h = logging.StreamHandler()
_h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
log.addHandler(_h)
log.propagate = False


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/info")
def info():
    return {
        "width": W,
        "height": H,
        "frameWidth": FRAME_W,
        "maxBytes": MAX_BYTES,
        "maxMessages": MAX_MESSAGES,
        "maxAnimationFrames": MAX_ANIMATION_FRAMES,
        "modes": MODES,
        "animationFps": ANIMATION_FPS,
        "transitions": tl.TRANSITIONS,
        "transitionFrames": tl.DEFAULT_TRANSITION_FRAMES,
        "font": {
            "capTop": CAP_TOP,
            "spacing": SPACING,
            "glyphs": {ch: {"top": top, "rows": rows} for ch, (top, rows) in FONT.items()},
        },
    }


@app.get("/api/scan")
async def scan(timeout: float = 6.0):
    found = await BleakScanner.discover(timeout=min(timeout, 20), return_adv=True)
    devices = [
        {"address": d.address, "name": d.name or ad.local_name, "rssi": ad.rssi}
        for d, ad in found.values()
        if (d.name or "").upper().startswith("LSLED") or SERVICE_UUID in ad.service_uuids
    ]
    return sorted(devices, key=lambda d: -(d["rssi"] or -999))


def _parse_grid(rows, width: int | None = None) -> list[list[int]]:
    if not isinstance(rows, list) or len(rows) != H:
        raise ValueError(f"grid needs {H} rows")
    w = len(rows[0])
    if not 1 <= w <= MAX_IMAGE_W or (width is not None and w != width):
        raise ValueError("bad grid width")
    grid = []
    for row in rows:
        if not isinstance(row, str) or len(row) != w or set(row) - {"0", "1"}:
            raise ValueError("rows must be equal-length strings of 0/1")
        grid.append([c == "1" for c in row])
    return grid


def _parse_message(m: dict) -> Message:
    speed = int(m.get("speed", 4))
    blink, marquee = bool(m.get("blink")), bool(m.get("marquee"))
    if m.get("kind") == "animation":
        frames = [_parse_grid(f, W) for f in m.get("frames", [])]
        if not frames:
            raise ValueError("animation has no frames")
        msg = Message.animation(frames, speed)
    else:
        mode = int(m.get("mode", 0))
        if mode not in MODES.values() or mode == MODES["animation"]:
            raise ValueError("bad mode for image")
        msg = Message(grid_to_bitmap(_parse_grid(m.get("image"))), mode, speed)
    msg.blink, msg.marquee = blink, marquee
    return msg


def make_payload(messages: list[dict]) -> bytes:
    parsed = [_parse_message(m) for m in messages]
    for i, (m, p) in enumerate(zip(messages, parsed), 1):
        size = f"{len(m.get('frames', []))} frames" if m.get("kind") == "animation" else f"{len(p.bitmap) // H * 8} px wide"
        log.info("message %d: %s mode=%d speed=%d blink=%s marquee=%s %s",
                 i, m.get("kind"), p.mode, p.speed, p.blink, p.marquee, size)
    return build_payload(parsed)


@app.post("/api/render")
def render(body: dict):
    """Compile a timeline into frames (rows of '0'/'1') plus segment info."""
    try:
        frames, segments = tl.compile_timeline(body.get("timeline", {}))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {
        "frames": [["".join(map(str, r)) for r in f] for f in frames],
        "segments": segments,
    }


@app.post("/api/text-image")
def text_image(body: dict):
    """Render text for scrolling messages (same font and options as text clips)."""
    g = tl.text_image(str(body.get("text", ""))[: tl.MAX_TEXT], bool(body.get("bold")), int(body.get("raise", 0)))
    return {"rows": ["".join(map(str, r)) for r in g]}


@app.post("/api/payload-size")
def payload_size(body: dict):
    try:
        return {"bytes": len(make_payload(body.get("messages", [])))}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.websocket("/api/ws")
async def ws_upload(ws: WebSocket):
    """Client sends {"type": "upload", "address": str|None, "messages": [...]}; {"type": "cancel"} aborts."""
    await ws.accept()
    job: asyncio.Task | None = None
    try:
        while True:
            req = await ws.receive_json()
            if req.get("type") == "upload" and not (job and not job.done()):
                job = asyncio.create_task(_handle_upload(ws, req))
            elif req.get("type") == "cancel" and job:
                job.cancel()
    except WebSocketDisconnect:
        pass
    finally:
        if job and not job.done():
            job.cancel()  # browser closed or cancelled: free the badge for the next upload


async def _handle_upload(ws: WebSocket, req: dict) -> None:
    async def send(kind: str, **kw):
        try:
            await ws.send_json({"type": kind, **kw})
        except Exception:
            pass  # client is gone; the upload itself may still finish

    try:
        payload = make_payload(req.get("messages", []))
    except ValueError as e:
        return await send("error", message=str(e))
    if upload_lock.locked():
        return await send("error", message="Another upload is still running. Wait a moment and try again.")

    async with upload_lock:
        address = req.get("address") or None
        loop = asyncio.get_running_loop()

        def progress(sent: int, total: int):
            loop.create_task(send("progress", sent=sent, total=total))

        reason = None
        for rnd in range(1, UPLOAD_ROUNDS + 1):
            # The badge leaves BLE mode when the link drops, so every round waits for a
            # fresh button press instead of reconnecting blindly.
            if reason:
                # Let BlueZ finish tearing down the dropped link and give the badge time to
                # leave its broken transfer; rescanning at once never found it again.
                await asyncio.sleep(RETRY_PAUSE_S)
            await send("waiting", seconds=WAIT_FOR_BADGE_S, reason=reason, round=rnd)
            log.info("round %d: waiting up to %d s for the badge", rnd, WAIT_FOR_BADGE_S)
            try:
                device = await find_badge(timeout=WAIT_FOR_BADGE_S, address=address)
            except asyncio.CancelledError:
                return await send("cancelled")
            except Exception as e:
                log.exception("scan failed")
                return await send("error", message=f"Bluetooth scan failed: {e}. Is Bluetooth switched on?")
            if device is None:
                log.warning("round %d: badge not seen within %d s", rnd, WAIT_FOR_BADGE_S)
                return await send(
                    "error",
                    message=f"The badge did not show up within {WAIT_FOR_BADGE_S} s. Press its button "
                    "until the Bluetooth symbol appears, then click Upload again.",
                )
            log.info("round %d: found %s, connecting", rnd, device.address)
            await send("connecting", address=device.address)
            try:
                await upload(payload, device, progress, attempts=1)
            except asyncio.CancelledError:
                log.info("upload cancelled")
                return await send("cancelled")
            except Exception as e:
                log.warning("round %d: upload failed: %s", rnd, e)
                reason = "The badge dropped the connection. Press its button again to retry."
                continue
            log.info("uploaded %d bytes to %s", len(payload), device.address)
            return await send("done", bytes=len(payload))
        await send(
            "error",
            message=f"The badge dropped the connection {UPLOAD_ROUNDS} times. Move it closer to the "
            "computer, press its button and click Try again.",
        )


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


def main() -> None:
    p = argparse.ArgumentParser(description="Badge Magic Studio web app")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    print(f"Badge Magic Studio: http://127.0.0.1:{args.port}")
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
