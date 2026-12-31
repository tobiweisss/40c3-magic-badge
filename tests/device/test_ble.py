"""Bluetooth upload: which devices are badges, paced chunks, retries and drops (device/ble.py)."""

import asyncio
from types import SimpleNamespace

import pytest
from badge_magic.device import ble, protocol
from badge_magic.device.protocol import Message, build_payload

PAYLOAD = build_payload([Message(bytes(11 * 6))])


def test_a_drop_after_all_data_counts_as_success(monkeypatch):
    real = protocol.data_length(PAYLOAD)

    def dropping_at(byte):
        async def once(payload, target, progress=None):
            progress(byte, len(payload))
            raise RuntimeError("link dropped")

        return once

    monkeypatch.setattr(ble, "_upload_once", dropping_at(real))  # only padding was missing
    asyncio.run(ble.upload(PAYLOAD, "badge"))
    monkeypatch.setattr(ble, "_upload_once", dropping_at(real - 16))
    with pytest.raises(RuntimeError, match="link dropped"):
        asyncio.run(ble.upload(PAYLOAD, "badge"))


@pytest.mark.parametrize(
    "name, uuids, badge",
    [("LSLED", [], True), ("lsled_1234", [], True), (None, [ble.SERVICE_UUID], True),
     ("LED_BLE_1234", [], False), (None, [], False), ("Headphones", ["0000180f-0000-1000-8000-00805f9b34fb"], False)],
)  # fmt: skip
def test_which_devices_are_badges(name, uuids, badge):
    assert ble.is_badge(SimpleNamespace(name=name), SimpleNamespace(service_uuids=uuids)) is badge


class FakeClient:
    """A badge over Bluetooth that fails the writes named in `failures`: chunk number -> how often."""

    def __init__(self, failures=None):
        self.failures, self.written, self.attempts = dict(failures or {}), [], {}

    def __call__(self, target):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def write_gatt_char(self, uuid, data, response):
        assert uuid == ble.CHAR_UUID and response
        k = len(self.written)
        self.attempts[k] = self.attempts.get(k, 0) + 1
        if self.failures.get(k, 0):
            self.failures[k] -= 1
            raise OSError("write failed")
        self.written.append(bytes(data))


@pytest.fixture
def pauses(monkeypatch):
    """The pauses the upload makes, without waiting for them."""
    waited = []

    async def sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr(ble.asyncio, "sleep", sleep)
    return waited


def send(monkeypatch, client):
    monkeypatch.setattr(ble, "BleakClient", client)
    progress = []
    asyncio.run(ble._upload_once(PAYLOAD, "badge", lambda sent, total: progress.append((sent, total))))
    return progress


def test_the_payload_goes_in_paced_chunks(monkeypatch, pauses):
    client = FakeClient()
    progress = send(monkeypatch, client)
    assert b"".join(client.written) == PAYLOAD and all(len(c) == ble.CHUNK for c in client.written)
    assert pauses.count(ble.CHUNK_DELAY) == len(client.written)  # the badge drops data that comes faster
    assert progress[-1] == (len(PAYLOAD), len(PAYLOAD))


def test_a_failed_write_is_tried_again(monkeypatch, pauses):
    client = FakeClient({1: 2})
    send(monkeypatch, client)
    assert b"".join(client.written) == PAYLOAD and client.attempts[1] == 3


def test_a_write_that_fails_three_times_ends_the_upload(monkeypatch, pauses):
    with pytest.raises(RuntimeError, match=f"write failed at byte 16/{len(PAYLOAD)}"):
        send(monkeypatch, FakeClient({1: 3}))


def test_padding_is_not_tried_again(monkeypatch, pauses):
    padding = -(-protocol.data_length(PAYLOAD) // ble.CHUNK)  # the first chunk with nothing but padding
    client = FakeClient({padding: 1})
    with pytest.raises(RuntimeError, match="write failed"):
        send(monkeypatch, client)
    assert client.attempts[padding] == 1  # the badge may already have dropped the link: it has all it needs


def test_a_badge_is_looked_for_by_its_address_if_one_is_given(monkeypatch):
    asked = []

    async def by_address(address, timeout):
        asked.append(("address", address))

    async def by_filter(match, timeout):
        asked.append(("filter", match))

    monkeypatch.setattr(ble, "BleakScanner", SimpleNamespace(find_device_by_address=by_address, find_device_by_filter=by_filter))
    asyncio.run(ble.find_badge(1, "AA:BB:CC:DD:EE:FF"))
    asyncio.run(ble.find_badge(1))
    assert asked == [("address", "AA:BB:CC:DD:EE:FF"), ("filter", ble.is_badge)]


def test_visible_badges_come_strongest_first(monkeypatch):
    def seen(address, name, local_name, rssi, uuids=()):
        return address, (SimpleNamespace(address=address, name=name), SimpleNamespace(local_name=local_name, rssi=rssi, service_uuids=list(uuids)))

    found = dict([seen("A", "LSLED", None, -70), seen("B", None, "LSLED2", -40, [ble.SERVICE_UUID]),
                  seen("C", "Phone", "Phone", -30), seen("D", "LSLED", None, None)])  # fmt: skip

    async def discover(timeout, return_adv):
        assert return_adv
        return found

    monkeypatch.setattr(ble, "BleakScanner", SimpleNamespace(discover=discover))
    badges = asyncio.run(ble.visible_badges(1))
    assert [b["address"] for b in badges] == ["B", "A", "D"] and badges[0]["name"] == "LSLED2"
