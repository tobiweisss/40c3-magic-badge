"""Local web app: serves the editor and uploads to the badge over BLE.

Run with `uv run badge-web`, then open http://127.0.0.1:8000
"""

import argparse
import asyncio
import logging
import threading
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from bleak import BleakScanner
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import timeline as tl
from . import usb
from .font import CAP_TOP, FONT, SPACING
from .protocol import (
    ANIMATION_FPS, BRIGHTNESS, FRAME_W, H, MAX_ANIMATION_FRAMES, MAX_BYTES, MAX_MESSAGES, MODES, SERVICE_UUID, W,
    find_badge, upload,
)  # fmt: skip

WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="Badge Magic Studio")
# Only this computer's browser may use the server. Together with the origin check in ws_upload(),
# this keeps other websites from uploading to the badge.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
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
        "brightness": sorted(BRIGHTNESS),
        "transitions": tl.TRANSITIONS,
        "transitionFrames": tl.DEFAULT_TRANSITION_FRAMES,
        "font": {
            "capTop": CAP_TOP,
            "spacing": SPACING,
            "glyphs": {ch: {"top": top, "rows": rows} for ch, (top, rows) in FONT.items()},
        },
    }


async def find_usb():
    """The badge connected by USB, or None (also if USB cannot be used at all)."""
    try:
        return await asyncio.to_thread(usb.find)
    except Exception as e:
        log.warning("USB search failed: %s", e)
        return None


@app.get("/api/scan")
async def scan(timeout: float = 6.0):
    """Badges in reach: whether one is connected by USB, and those that are visible over Bluetooth."""
    result = {"usb": await find_usb() is not None, "bluetooth": [], "bluetoothError": None}
    try:
        found = await BleakScanner.discover(timeout=min(timeout, 20), return_adv=True)
    except Exception as e:
        log.warning("scan failed: %s", e)
        return result | {"bluetoothError": f"Bluetooth is not available ({e}). Is it switched on?"}
    devices = [
        {"address": d.address, "name": d.name or ad.local_name, "rssi": ad.rssi}
        for d, ad in found.values()
        if (d.name or "").upper().startswith("LSLED") or SERVICE_UUID in ad.service_uuids
    ]
    return result | {"bluetooth": sorted(devices, key=lambda d: -(d["rssi"] or -999))}


def make_payload(show: dict) -> bytes:
    plan = tl.plan_show(show)
    messages = tl.show_messages(show, plan)
    for i, (part, m) in enumerate(zip(plan["parts"], messages), 1):
        size = f"{part['length']} frames" if part["kind"] == "animation" else f"{part['width']} px wide"
        log.info("message %d: %s mode=%d speed=%d blink=%s marquee=%s %s",
                 i, part["kind"], m.mode, m.speed, m.blink, m.marquee, size)
    return tl.show_payload(show, plan)


@app.post("/api/render")
def render(body: dict):
    """Compile a show into frames (rows of '0'/'1'), segments and the badge-message layout."""
    try:
        plan = tl.plan_show(body.get("show"))
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e))
    plan["frames"] = [["".join(map(str, r)) for r in f] for f in plan["frames"]]
    return plan


@app.post("/api/text-image")
def text_image(body: dict):
    """Render text for scrolling messages (same font and options as text clips)."""
    try:
        g = tl.ticker_image({**body, "custom": False})
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"rows": ["".join(map(str, r)) for r in g]}


@app.websocket("/api/ws")
async def ws_upload(ws: WebSocket):
    """Client sends {"type": "upload", "connection": "auto"|"usb"|"ble", "address": str|None, "show": {...}};
    {"type": "cancel"} aborts. "auto" uses USB if the badge is plugged in, else Bluetooth."""
    # Browsers let any website open a WebSocket to this server, but they say which one it is.
    origin = ws.headers.get("origin")
    if origin and urlsplit(origin).netloc != ws.headers.get("host"):
        log.warning("refused a connection from %s", origin)
        return await ws.close(code=1008)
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

    connection = req.get("connection", "auto")
    try:
        if connection not in ("auto", "usb", "ble"):
            raise ValueError(f"unknown connection {connection!r}")
        payload = make_payload(req.get("show"))
    except (ValueError, KeyError, TypeError) as e:
        return await send("error", message=str(e))
    if upload_lock.locked():
        return await send("error", message="Another upload is still running. Wait a moment and try again.")

    async with upload_lock:
        if connection != "ble":
            device = await find_usb()
            if device is not None:
                return await _upload_usb(payload, device, send)
            if connection == "usb":
                return await send(
                    "error", message="No badge found on USB. Connect it with a USB data cable and click Try again."
                )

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
            await send("connecting", via="ble", address=device.address)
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


async def _upload_usb(payload: bytes, device, send) -> None:
    log.info("found the badge on USB")
    await send("connecting", via="usb")
    loop, stop = asyncio.get_running_loop(), threading.Event()

    def progress(sent: int, total: int):  # called from the upload thread
        asyncio.run_coroutine_threadsafe(send("progress", sent=sent, total=total), loop)

    job = asyncio.create_task(asyncio.to_thread(usb.upload, payload, device, progress, stop))
    try:
        await asyncio.shield(job)
    except asyncio.CancelledError:
        stop.set()
        await asyncio.gather(job, return_exceptions=True)  # keep the lock until the badge is free again
        log.info("upload cancelled")
        return await send("cancelled")
    except Exception as e:
        log.warning("USB upload failed: %s", e)
        return await send("error", message=str(e))
    log.info("uploaded %d bytes over USB", len(payload))
    await send("done", bytes=len(payload))


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


def main() -> None:
    p = argparse.ArgumentParser(description="Badge Magic Studio web app")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    print(f"Badge Magic Studio: http://127.0.0.1:{args.port}")
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
