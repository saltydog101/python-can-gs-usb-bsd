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
