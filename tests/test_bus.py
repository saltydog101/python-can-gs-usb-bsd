import threading
import time

import can
import pytest

from python_can_gs_usb_bsd import bus, protocol
from python_can_gs_usb_bsd.errors import GsUsbOpError


def test_bus_init_sends_expected_control_sequence(primed_backend):
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    dev = primed_backend.find_all(protocol.KNOWN_VID_PIDS)[0]
    requests = [(rt, req) for (rt, req, *_rest) in dev.control_log]
    assert (0x41, protocol.GS_USB_BREQ_HOST_FORMAT) in requests
    assert (0xC1, protocol.GS_USB_BREQ_DEVICE_CONFIG) in requests
    assert (0xC1, protocol.GS_USB_BREQ_BT_CONST) in requests
    assert (0x41, protocol.GS_USB_BREQ_BITTIMING) in requests
    assert (0x41, protocol.GS_USB_BREQ_MODE) in requests
    b.shutdown()


def test_bus_init_mode_start_payload(primed_backend):
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    dev = primed_backend.find_all(protocol.KNOWN_VID_PIDS)[0]
    mode_calls = [c for c in dev.control_log if c[1] == protocol.GS_USB_BREQ_MODE]
    assert len(mode_calls) >= 1
    payload = mode_calls[0][4]
    assert int.from_bytes(payload[:4], "little") == protocol.GS_CAN_MODE_START
    b.shutdown()


def test_bus_init_bittiming_payload_matches_solver(primed_backend):
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    dev = primed_backend.find_all(protocol.KNOWN_VID_PIDS)[0]
    bt_calls = [c for c in dev.control_log if c[1] == protocol.GS_USB_BREQ_BITTIMING]
    assert bt_calls
    payload = bt_calls[0][4]
    prop, p1, p2, sjw, brp = [int.from_bytes(payload[i:i+4], "little") for i in (0, 4, 8, 12, 16)]
    achieved = 48_000_000 // (brp * (1 + prop + p1 + p2))
    assert achieved == 1_000_000
    b.shutdown()


def test_send_writes_packed_frame(primed_backend):
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    dev = primed_backend.find_all(protocol.KNOWN_VID_PIDS)[0]
    pre_count = len(dev.tx_log)
    msg = can.Message(arbitration_id=0x321, data=[0x10, 0x20, 0x30], is_extended_id=False)
    b.send(msg)
    assert len(dev.tx_log) == pre_count + 1
    sent = dev.tx_log[-1]
    assert len(sent) == 20
    raw_id = int.from_bytes(sent[4:8], "little")
    assert raw_id == 0x321
    assert sent[8] == 3
    assert sent[12:15] == b"\x10\x20\x30"
    b.shutdown()


def test_send_raises_when_bus_closed(primed_backend):
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    b.shutdown()
    with pytest.raises(GsUsbOpError):
        b.send(can.Message(arbitration_id=1, data=[]))


def _make_rx_frame(can_id: int, data: bytes) -> bytes:
    buf = bytearray(20)
    buf[0:4] = (0xFFFFFFFF).to_bytes(4, "little")
    buf[4:8] = can_id.to_bytes(4, "little")
    buf[8] = len(data)
    buf[12:12 + len(data)] = data
    return bytes(buf)


def test_recv_returns_queued_frames(primed_backend):
    dev = primed_backend.find_all(protocol.KNOWN_VID_PIDS)[0]
    dev.rx_queue.append(_make_rx_frame(0x123, b"\xAA\xBB"))
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    msg = b.recv(timeout=1.0)
    assert msg is not None
    assert msg.arbitration_id == 0x123
    assert list(msg.data) == [0xAA, 0xBB]
    b.shutdown()


def test_recv_timeout_returns_none(primed_backend):
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    msg = b.recv(timeout=0.05)
    assert msg is None
    b.shutdown()


def test_recv_queue_overflow_drops_oldest(primed_backend):
    dev = primed_backend.find_all(protocol.KNOWN_VID_PIDS)[0]
    for i in range(1100):
        dev.rx_queue.append(_make_rx_frame(0x100 + (i & 0xFF), b"\x00"))
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    time.sleep(0.3)
    received = 0
    while True:
        m = b.recv(timeout=0.05)
        if m is None:
            break
        received += 1
        if received > 1100:
            break
    assert received <= 1024
    assert b.rx_overflows > 0
    b.shutdown()


def test_usb_error_during_rx_surfaces_on_next_recv(primed_backend):
    dev = primed_backend.find_all(protocol.KNOWN_VID_PIDS)[0]
    dev.next_bulk_in_error = RuntimeError("simulated unplug")
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    time.sleep(0.2)
    with pytest.raises(GsUsbOpError):
        b.recv(timeout=0.1)
    b.shutdown()


def test_error_frame_surfaces_as_message(primed_backend):
    dev = primed_backend.find_all(protocol.KNOWN_VID_PIDS)[0]
    err_id = protocol.CAN_ERR_FLAG | 0x40
    err_frame = bytearray(20)
    err_frame[0:4] = (0xFFFFFFFF).to_bytes(4, "little")
    err_frame[4:8] = err_id.to_bytes(4, "little")
    err_frame[8] = 8
    dev.rx_queue.append(bytes(err_frame))
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    msg = b.recv(timeout=1.0)
    assert msg is not None
    assert msg.is_error_frame is True
    b.shutdown()


def test_recv_timeout_none_blocks_until_message(primed_backend):
    """timeout=None must block, not poll-and-return."""
    b = bus.GsUsbBus(channel="UUT", bitrate=1_000_000, _backend=primed_backend)
    result = {}

    def reader():
        result["msg"] = b.recv(timeout=None)

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    try:
        # Confirm it's blocking, not returning None immediately.
        t.join(timeout=0.2)
        assert t.is_alive(), "recv(timeout=None) returned without a message"

        # Now deliver a frame and verify the reader gets it.
        dev = primed_backend.find_all(protocol.KNOWN_VID_PIDS)[0]
        dev.rx_queue.append(_make_rx_frame(0x456, b"\x01"))
        t.join(timeout=2.0)
        assert not t.is_alive(), "reader did not wake on delivered frame"
        assert result["msg"] is not None
        assert result["msg"].arbitration_id == 0x456
    finally:
        b.shutdown()
