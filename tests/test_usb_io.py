import pytest
from python_can_gs_usb_bsd import usb_io
from python_can_gs_usb_bsd.errors import (
    GsUsbNoDeviceError,
)
from tests.conftest import FakeDevice, FakeUsbBackend


def _devs():
    return [
        FakeDevice(idVendor=0x1D50, idProduct=0x606F, serial_number="AAAA1111"),
        FakeDevice(idVendor=0x1D50, idProduct=0x606F, serial_number="BBBB2222"),
        FakeDevice(idVendor=0x1209, idProduct=0x2323, serial_number="CCCC3333"),
    ]


def test_enumerate_returns_only_known_vid_pids():
    backend = FakeUsbBackend(_devs() + [FakeDevice(idVendor=0x0BDA, idProduct=0x1234, serial_number="X")])
    found = usb_io.enumerate(backend)
    assert sorted(d.serial_number for d in found) == ["AAAA1111", "BBBB2222", "CCCC3333"]


def test_match_channel_by_serial():
    backend = FakeUsbBackend(_devs())
    dev = usb_io.match_channel("BBBB2222", backend)
    assert dev.serial_number == "BBBB2222"


def test_match_channel_by_index_alias():
    backend = FakeUsbBackend(_devs())
    dev0 = usb_io.match_channel("gs_usb0", backend)
    dev1 = usb_io.match_channel("gs_usb1", backend)
    assert dev0.serial_number != dev1.serial_number
    assert dev0 is usb_io.enumerate(backend)[0]


def test_match_channel_no_device():
    backend = FakeUsbBackend([])
    with pytest.raises(GsUsbNoDeviceError):
        usb_io.match_channel("anything", backend)


def test_match_channel_serial_not_found():
    backend = FakeUsbBackend(_devs())
    with pytest.raises(GsUsbNoDeviceError):
        usb_io.match_channel("NOPE", backend)


def test_match_channel_index_out_of_range():
    backend = FakeUsbBackend(_devs())
    with pytest.raises(GsUsbNoDeviceError):
        usb_io.match_channel("gs_usb9", backend)


def test_open_claims_and_close_releases():
    backend = FakeUsbBackend(_devs())
    handle = usb_io.open("AAAA1111", backend)
    assert handle.serial == "AAAA1111"
    assert handle.device.closed is False
    handle.close()
    assert handle.device.closed is True


def test_handle_control_out_records():
    backend = FakeUsbBackend(_devs())
    handle = usb_io.open("AAAA1111", backend)
    handle.control_out(request=0x02, wValue=0, wIndex=0, data=b"\x01\x00\x00\x00")
    assert handle.device.control_log[-1] == (0x41, 0x02, 0, 0, b"\x01\x00\x00\x00")


def test_handle_control_in_returns_response():
    devs = _devs()
    devs[0].control_in_responses[(0x05, 0)] = b"\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08"
    backend = FakeUsbBackend(devs)
    handle = usb_io.open("AAAA1111", backend)
    got = handle.control_in(request=0x05, wValue=0, wIndex=0, length=12)
    assert got == b"\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08"


def test_handle_bulk_write_records():
    backend = FakeUsbBackend(_devs())
    handle = usb_io.open("AAAA1111", backend)
    handle.bulk_write(b"x" * 20)
    assert handle.device.tx_log[-1] == b"x" * 20


def test_handle_bulk_read_returns_queued_data():
    devs = _devs()
    devs[0].rx_queue.append(b"y" * 20)
    backend = FakeUsbBackend(devs)
    handle = usb_io.open("AAAA1111", backend)
    assert handle.bulk_read(20) == b"y" * 20


def test_handle_bulk_read_empty_means_timeout():
    backend = FakeUsbBackend(_devs())
    handle = usb_io.open("AAAA1111", backend)
    assert handle.bulk_read(20) == b""


def test_handle_bulk_read_raises_on_usb_error():
    devs = _devs()
    devs[0].next_bulk_in_error = RuntimeError("usb disconnected")
    backend = FakeUsbBackend(devs)
    handle = usb_io.open("AAAA1111", backend)
    with pytest.raises(RuntimeError):
        handle.bulk_read(20)
