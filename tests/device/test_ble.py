"""Bluetooth upload: which devices are badges, paced chunks, retries and drops (device/ble.py)."""

import asyncio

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
