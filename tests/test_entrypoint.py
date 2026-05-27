import can
from python_can_gs_usb_bsd import bus
from tests.conftest import FakeUsbBackend, FakeDevice, make_default_bt_const_bytes, make_default_device_config_bytes


def test_can_factory_resolves_gs_usb_bsd():
    dev = FakeDevice(idVendor=0x1D50, idProduct=0x606F, serial_number="UUT")
    dev.control_in_responses[(5, 0)] = make_default_device_config_bytes()
    dev.control_in_responses[(4, 0)] = make_default_bt_const_bytes()
    backend = FakeUsbBackend([dev])
    b = can.Bus(interface="gs_usb_bsd", channel="UUT", bitrate=1_000_000, _backend=backend)
    assert isinstance(b, bus.GsUsbBus)
    b.shutdown()
