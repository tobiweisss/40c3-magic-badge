import pytest
from badge_magic.studio import server
from badge_magic.device import uploader
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

SHOW = {"timeline": {"blocks": [{"type": "text", "text": "HELLO"}]}}


@pytest.fixture
def client():
    return TestClient(server.app, base_url="http://127.0.0.1:8000")


LOCAL = {"host": "127.0.0.1:8000"}  # the test client would call WebSocket hosts "testserver"


def test_render(client):
    plan = client.post("/api/render", json={"show": SHOW}).json()
    assert len(plan["frames"]) == 6 and plan["problems"] == []


@pytest.mark.parametrize(
    "show",
    [None, [], {}, {"timeline": []}, {"timeline": {"blocks": [{"type": "drawing", "frames": 3}]}},
     {"timeline": {"blocks": [{"type": "text", "hold": "x"}]}}],
)  # fmt: skip
def test_malformed_shows_are_explained(client, show):
    answer = client.post("/api/render", json={"show": show})
    assert answer.status_code == 400 and answer.json()["detail"]


def test_files_open_as_the_server_plays_them(client):
    opened = client.post("/api/open", json={"file": {"show": {"timeline": {"blocks": [{"type": "pong"}]}}}}).json()
    [pong] = opened["show"]["timeline"]["blocks"]
    assert (opened["version"], pong["every"], pong["seed"]) == (1, 1, "")
    assert client.post("/api/open", json={"file": {"version": 99, "show": {"timeline": {"blocks": []}}}}).status_code == 400
    assert "not a Badge Magic show file" in client.post("/api/open", json={"file": {"timeline": {"blocks": []}}}).json()["detail"]


def test_text_image(client):
    assert len(client.post("/api/text-image", json={"text": "HI"}).json()["rows"]) == 11
    assert client.post("/api/text-image", json={"text": "HI", "raise": "high"}).status_code == 400


def test_scan_without_bluetooth(client, monkeypatch):
    async def fail(**_):
        raise FileNotFoundError("no D-Bus")

    monkeypatch.setattr(uploader.ble.BleakScanner, "discover", fail)
    monkeypatch.setattr(uploader.usb, "find", lambda: object())
    found = client.get("/api/scan").json()
    assert found["usb"] and found["bluetooth"] == [] and "no D-Bus" in found["bluetoothError"]


def test_other_websites_cannot_upload(client):
    for headers in (LOCAL | {"origin": "http://evil.example"}, {"host": "evil.example"}):
        with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/ws", headers=headers):
            pass
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400
    with client.websocket_connect("/api/ws", headers=LOCAL | {"origin": "http://127.0.0.1:8000"}) as ws:
        ws.send_json({"type": "upload", "show": None})
        assert ws.receive_json()["type"] == "error"


def upload(client, connection):
    """Upload the show and return the messages until the end, without the progress."""
    messages = []
    with client.websocket_connect("/api/ws", headers=LOCAL) as ws:
        ws.send_json({"type": "upload", "connection": connection, "show": SHOW})
        while not messages or messages[-1]["type"] not in ("done", "error", "cancelled"):
            message = ws.receive_json()
            if message["type"] != "progress":
                messages.append(message)
    return messages


def test_auto_prefers_usb(client, monkeypatch):
    sent = []
    monkeypatch.setattr(uploader.usb, "find", lambda: "device")
    monkeypatch.setattr(uploader.usb, "upload", lambda payload, device, progress, stop: sent.append((payload, device)))
    messages = upload(client, "auto")
    assert [m["type"] for m in messages] == ["connecting", "done"] and messages[0]["via"] == "usb"
    assert sent[0][1] == "device" and sent[0][0][64:] == server.make_payload(SHOW)[64:]


def test_auto_falls_back_to_bluetooth(client, monkeypatch):
    async def nothing(**_):
        return None

    monkeypatch.setattr(uploader.usb, "find", lambda: None)
    monkeypatch.setattr(uploader.ble, "find_badge", nothing)
    assert [m["type"] for m in upload(client, "auto")] == ["waiting", "error"]
    assert "USB" in upload(client, "usb")[0]["message"]
    monkeypatch.setattr(uploader.usb, "find", lambda: 1 / 0)  # must not matter for Bluetooth
    assert [m["type"] for m in upload(client, "ble")] == ["waiting", "error"]


def test_usb_problems_are_explained(client, monkeypatch):
    def fail(*_):
        raise RuntimeError("no permission")

    monkeypatch.setattr(uploader.usb, "find", lambda: "device")
    monkeypatch.setattr(uploader.usb, "upload", fail)
    assert upload(client, "usb")[-1] == {"type": "error", "message": "no permission"}


def test_cancel_stops_the_usb_transfer(client, monkeypatch):
    stopped = []

    def slow(payload, device, progress, stop):
        progress(64, len(payload))
        stopped.append(stop.wait(5))
        raise uploader.usb.Cancelled

    monkeypatch.setattr(uploader.usb, "find", lambda: "device")
    monkeypatch.setattr(uploader.usb, "upload", slow)
    with client.websocket_connect("/api/ws", headers=LOCAL) as ws:
        ws.send_json({"type": "upload", "show": SHOW})
        assert [ws.receive_json()["type"] for _ in range(2)] == ["connecting", "progress"]
        ws.send_json({"type": "cancel"})
        assert ws.receive_json()["type"] == "cancelled"
    assert stopped == [True] and not uploader._lock.locked()


def test_info(client):
    info = client.get("/api/info").json()
    assert info["maxShowFrames"] == 123 and info["stamps"]


def test_random_picture(client):
    rows = client.post("/api/random-picture", json={"density": 0.3, "seed": "7"}).json()["rows"]
    new = client.post("/api/random-picture", json={"density": 0.3}).json()
    assert client.post("/api/random-picture", json={"density": 0.3, "seed": new["seed"]}).json() == new
    assert len(rows) == 11 and rows == client.post("/api/random-picture", json={"density": 0.3, "seed": "7"}).json()["rows"]
    assert client.post("/api/random-picture", json={"density": "much"}).status_code == 400


def test_too_long_shows_tell_the_lengths_of_their_blocks(client):
    show = {"timeline": {"blocks": [{"type": "text", "text": "A", "hold": hold} for hold in (200, 50, 180)]}}
    answer = client.post("/api/render", json={"show": show})
    assert answer.status_code == 400
    assert "400" in answer.json()["detail"] and answer.json()["lengths"] == [200, 50, 180]


def test_ready_made_shows_and_previews(client):
    shows = client.get("/api/ready-made").json()
    assert all(client.post("/api/render", json={"show": s["show"]}).json()["problems"] == [] for s in shows)
    entries = sum(len(group) for _, group in client.get("/api/info").json()["picker"])
    assert len(client.post("/api/previews", json={}).json()) == entries
    assert client.post("/api/previews", json={"before": ["1"], "after": None}).status_code < 500
