"""Local web app: serves the editor and uploads to the badge over USB or BLE.

Run with `uv run badge-web`, then open http://127.0.0.1:8000
"""

import argparse
import asyncio
import logging
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import catalogue

from . import samples
from ..show import settings

from ..device import uploader
from ..device.uploader import UploadError, find_badges, upload_to_badge
from ..drawing.picture import to_rows
from ..show.compile import compile_show
from ..show.timeline import TooLong, text_picture

WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="Badge Magic Studio")
# Only this computer's browser may use the server. Together with the origin check in ws_upload(),
# this keeps other websites from uploading to the badge.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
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
    """The badge's limits and everything the editor offers, with its labels (see catalogue.py)."""
    return catalogue.info()


@app.post("/api/random-picture")
def random_picture(body: dict):
    """A random start picture for the Game of Life: {"density": 0.25, "seed": ""} -> {"rows": [...], "seed": "123"}."""
    try:
        return catalogue.random_picture(body.get("density", 0.25), body.get("seed", ""))
    except (TypeError, ValueError) as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/open")
def open_file(body: dict):
    """A show file as the editor opens it: {"file": its JSON} -> {"version", "ledColor", "show"}, of this format
    version, with every setting the show leaves out written (see settings.complete)."""
    try:
        return settings.open_file(body.get("file"))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/ready-made")
def ready_made():
    """The ready-made shows: name, description, show, and its frames as a preview."""
    return samples.ready_made()


@app.post("/api/previews")
def previews(body: dict):
    """What each entry of the block picker would look like between two pictures:
    {"before": rows, "after": rows} -> a list of frames for each entry, in the order of the picker."""
    try:
        return samples.previews(body.get("before"), body.get("after"))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/scan")
async def scan(timeout: float = 6.0):
    """Badges in reach: whether one is connected by USB, and those that are visible over Bluetooth."""
    return await find_badges(timeout)


def make_payload(show: dict) -> bytes:
    compiled = compile_show(show)
    for line in compiled.describe():
        log.info(line)
    return compiled.payload


@app.post("/api/render")
def render(body: dict):
    """Compile a show into frames (rows of '0'/'1'), where the blocks are (spans) and the badge messages."""
    try:
        return compile_show(body.get("show")).to_json()
    except TooLong as e:  # with the lengths of the blocks, so the web app can offer to shorten them
        return JSONResponse({"detail": str(e), "lengths": e.lengths}, 400)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e))


@app.post("/api/text-image")
def text_image(body: dict):
    """A text as a picture as wide as the text, in the fonts of text blocks (for stamps)."""
    try:
        g = text_picture(body)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"rows": to_rows(g)}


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
    loop = asyncio.get_running_loop()
    sending: list[asyncio.Task] = []

    async def send(event: dict):
        try:
            await ws.send_json(event)
        except Exception:
            pass  # client is gone; the upload itself may still finish

    def forward(event: dict):
        sending.append(loop.create_task(send(event)))

    async def finish(event: dict):
        await asyncio.gather(*sending, return_exceptions=True)  # events first, in order
        await send(event)

    try:
        payload = make_payload(req.get("show"))
    except (ValueError, KeyError, TypeError) as e:
        return await finish(uploader.failed(str(e)))
    try:
        await upload_to_badge(payload, req.get("connection", "auto"), req.get("address") or None, forward)
    except asyncio.CancelledError:
        return await finish(uploader.cancelled())
    except UploadError as e:
        return await finish(uploader.failed(str(e)))
    await finish(uploader.done(len(payload)))


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


def main() -> None:
    p = argparse.ArgumentParser(description="Badge Magic Studio web app")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    print(f"Badge Magic Studio: http://127.0.0.1:{args.port}")
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
