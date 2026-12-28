import pytest
from badge_magic import server
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

SHOW = {"timeline": {"clips": [{"type": "text", "text": "HELLO"}]}}


@pytest.fixture
def client():
    return TestClient(server.app, base_url="http://127.0.0.1:8000")


def test_render(client):
    plan = client.post("/api/render", json={"show": SHOW}).json()
    assert len(plan["frames"]) == 6 and plan["problems"] == []


@pytest.mark.parametrize(
    "show",
    [None, [], {}, {"timeline": []}, {"timeline": {"clips": [{"type": "drawing", "frames": 3}]}},
     {"timeline": {"clips": [{"type": "text", "hold": "x"}]}}],
)  # fmt: skip
def test_malformed_shows_are_explained(client, show):
    answer = client.post("/api/render", json={"show": show})
    assert answer.status_code == 400 and answer.json()["detail"]


def test_text_image(client):
    assert len(client.post("/api/text-image", json={"text": "HI"}).json()["rows"]) == 11
    assert client.post("/api/text-image", json={"text": "HI", "raise": None}).status_code == 400


def test_scan_without_bluetooth(client, monkeypatch):
    async def fail(**_):
        raise FileNotFoundError("no D-Bus")

    monkeypatch.setattr(server.BleakScanner, "discover", fail)
    answer = client.get("/api/scan")
    assert answer.status_code == 503 and "Bluetooth" in answer.json()["detail"]


def test_other_websites_cannot_upload(client):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/ws", headers={"origin": "http://evil.example"}):
        pass
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400
    headers = {"origin": "http://127.0.0.1:8000", "host": "127.0.0.1:8000"}
    with client.websocket_connect("/api/ws", headers=headers) as ws:
        ws.send_json({"type": "upload", "show": None})
        assert ws.receive_json()["type"] == "error"
