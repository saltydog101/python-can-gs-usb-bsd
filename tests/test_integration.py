"""Opt-in hardware-in-loop tests.

Set GS_USB_HW_TEST=1 and ensure a real gs_usb device is connected (and
ideally CAN_H/CAN_L looped back to itself with a 120 Ω terminator) before
running.
"""
import os
import time

import pytest
import can

from python_can_gs_usb_bsd import bus


pytestmark = pytest.mark.skipif(
    os.environ.get("GS_USB_HW_TEST") != "1",
    reason="set GS_USB_HW_TEST=1 to run hardware tests",
)


def test_open_and_close():
    """Open the first detected device and immediately close it."""
    b = bus.GsUsbBus(channel="gs_usb0", bitrate=1_000_000)
    b.shutdown()


def test_loopback_roundtrip():
    """Requires CAN_H/CAN_L looped back through a second device or self-loop."""
    b = bus.GsUsbBus(channel="gs_usb0", bitrate=1_000_000, receive_own_messages=True)
    try:
        out = can.Message(arbitration_id=0x123, data=[1, 2, 3, 4], is_extended_id=False)
        b.send(out)
        deadline = time.time() + 2.0
        seen = None
        while time.time() < deadline:
            msg = b.recv(timeout=0.5)
            if msg is not None and msg.arbitration_id == 0x123:
                seen = msg
                break
        assert seen is not None, "did not see loopback frame"
        assert list(seen.data) == [1, 2, 3, 4]
    finally:
        b.shutdown()
