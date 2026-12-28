import asyncio

import pytest
from badge_magic import protocol, uploader
from badge_magic.protocol import MODES, Message, build_payload
from badge_magic.uploader import Policy, UploadError, upload_to_badge

PAYLOAD = build_payload([Message(bytes(11 * 6), MODES["left"])])
FAST = Policy(wait_for_badge=1, rounds=3, retry_pause=0)


class FakeTransport:
    """A transport in memory: finds `device`, and fails the first `failures` sends."""

    def __init__(self, via="ble", device=None, failures=0, find_error=None, block=False):
        self.via, self.seconds_per_byte = via, 0.01
        self.device, self.failures, self.find_error, self.block = device, failures, find_error, block
        self.sent: list[bytes] = []
        self.started = asyncio.Event()

    async def find(self, timeout, address):
        if self.find_error:
            raise self.find_error
        return self.device

    async def send(self, device, payload, progress):
        self.started.set()
        if self.block:
            await asyncio.sleep(60)
        progress(len(payload) // 2, len(payload))
        if self.failures:
            self.failures -= 1
            raise RuntimeError("link dropped")
        progress(len(payload), len(payload))
        self.sent.append(payload)


class Badge:
    address = "AA:BB:CC:DD:EE:FF"


def run(connection="auto", usb=None, ble=None, policy=FAST):
    events = []
    usb, ble = usb or FakeTransport("usb"), ble or FakeTransport("ble")
    asyncio.run(upload_to_badge(PAYLOAD, connection, None, events.append, usb_transport=usb, ble_transport=ble, policy=policy))
    return events, usb, ble


def types(events):
    return [e["type"] for e in events]


def test_usb_is_preferred():
    events, usb, ble = run(usb=FakeTransport("usb", device="badge"), ble=FakeTransport(device=Badge()))
    assert usb.sent == [PAYLOAD] and ble.sent == []
    assert types(events) == ["connecting", "progress", "progress"] and events[0]["via"] == "usb"
    assert events[1]["secondsLeft"] == round(len(PAYLOAD) / 2 * 0.01 + 0.5)


def test_bluetooth_when_no_badge_is_plugged_in():
    events, _, ble = run(ble=FakeTransport(device=Badge()))
    assert ble.sent == [PAYLOAD]
    assert events[0] == {"type": "waiting", "seconds": 1, "reason": None, "round": 1, "rounds": 3}
    assert events[1] == {"type": "connecting", "via": "ble", "address": Badge.address}


def test_bluetooth_only_ignores_usb():
    _, usb, ble = run("ble", usb=FakeTransport("usb", device="badge"), ble=FakeTransport(device=Badge()))
    assert usb.sent == [] and ble.sent == [PAYLOAD]


def test_usb_only_needs_a_plugged_in_badge():
    with pytest.raises(UploadError, match="No badge found on USB"):
        run("usb", ble=FakeTransport(device=Badge()))


def test_a_dropped_link_waits_for_a_new_button_press():
    events, _, ble = run(ble=FakeTransport(device=Badge(), failures=2))
    waits = [e for e in events if e["type"] == "waiting"]
    assert [w["round"] for w in waits] == [1, 2, 3] and ble.sent == [PAYLOAD]
    assert waits[0]["reason"] is None and "dropped" in waits[1]["reason"]


def test_gives_up_after_the_last_round():
    with pytest.raises(UploadError, match="dropped the connection 3 times"):
        run(ble=FakeTransport(device=Badge(), failures=3))


def test_a_badge_that_does_not_show_up():
    with pytest.raises(UploadError, match="did not show up within 1 s"):
        run(ble=FakeTransport())


def test_bluetooth_that_does_not_work():
    with pytest.raises(UploadError, match="Is Bluetooth switched on"):
        run(ble=FakeTransport(find_error=FileNotFoundError("no D-Bus")))


def test_unknown_connection():
    with pytest.raises(UploadError, match="unknown connection"):
        run("wifi")


def test_cancel_frees_the_badge_for_the_next_upload():
    async def scenario():
        ble = FakeTransport(device=Badge(), block=True)
        job = asyncio.create_task(upload_to_badge(PAYLOAD, "ble", ble_transport=ble, policy=FAST))
        await ble.started.wait()
        with pytest.raises(UploadError, match="still running"):
            await upload_to_badge(PAYLOAD, "ble", ble_transport=ble, policy=FAST)
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await job
        assert not uploader._lock.locked()

    asyncio.run(scenario())


def test_a_drop_after_all_data_counts_as_success(monkeypatch):
    real = protocol.data_length(PAYLOAD)

    def dropping_at(byte):
        async def once(payload, target, progress=None):
            progress(byte, len(payload))
            raise RuntimeError("link dropped")

        return once

    monkeypatch.setattr(protocol, "_upload_once", dropping_at(real))  # only padding was missing
    asyncio.run(protocol.upload(PAYLOAD, "badge", attempts=1))
    monkeypatch.setattr(protocol, "_upload_once", dropping_at(real - 16))
    with pytest.raises(RuntimeError, match="link dropped"):
        asyncio.run(protocol.upload(PAYLOAD, "badge", attempts=1))
