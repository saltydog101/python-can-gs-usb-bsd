import pytest
from python_can_gs_usb_bsd import bus, protocol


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


import can

from python_can_gs_usb_bsd.errors import GsUsbOpError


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
