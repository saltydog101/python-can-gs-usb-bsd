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
