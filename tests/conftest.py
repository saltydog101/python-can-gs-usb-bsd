from __future__ import annotations
from dataclasses import dataclass, field
from typing import Callable
import pytest


@dataclass
class FakeDevice:
    idVendor: int
    idProduct: int
    serial_number: str
    bus: int = 1
    address: int = 2
    rx_queue: list[bytes] = field(default_factory=list)
    tx_log: list[bytes] = field(default_factory=list)
    control_log: list[tuple[int, int, int, int, bytes | int]] = field(default_factory=list)
    control_in_responses: dict[tuple[int, int], bytes] = field(default_factory=dict)
    closed: bool = False
    next_bulk_in_error: Exception | None = None


class FakeUsbBackend:
    """Stands in for the small slice of pyusb we use."""

    def __init__(self, devices: list[FakeDevice]):
        self._devices = devices

    def find_all(self, vid_pid_pairs: tuple[tuple[int, int], ...]) -> list[FakeDevice]:
        return [d for d in self._devices if (d.idVendor, d.idProduct) in vid_pid_pairs]

    def get_serial(self, dev: FakeDevice) -> str:
        return dev.serial_number

    def claim(self, dev: FakeDevice) -> None:
        pass

    def release(self, dev: FakeDevice) -> None:
        dev.closed = True

    def control_out(self, dev: FakeDevice, request: int, wValue: int, wIndex: int, data: bytes) -> None:
        dev.control_log.append((0x41, request, wValue, wIndex, data))

    def control_in(self, dev: FakeDevice, request: int, wValue: int, wIndex: int, length: int) -> bytes:
        dev.control_log.append((0xC1, request, wValue, wIndex, length))
        return dev.control_in_responses.get((request, wValue), bytes(length))

    def bulk_out(self, dev: FakeDevice, endpoint: int, data: bytes, timeout_ms: int) -> int:
        dev.tx_log.append(bytes(data))
        return len(data)

    def bulk_in(self, dev: FakeDevice, endpoint: int, length: int, timeout_ms: int) -> bytes:
        if dev.next_bulk_in_error is not None:
            err = dev.next_bulk_in_error
            dev.next_bulk_in_error = None
            raise err
        if not dev.rx_queue:
            return b""
        return dev.rx_queue.pop(0)


@pytest.fixture
def fake_backend() -> Callable[[list[FakeDevice]], FakeUsbBackend]:
    return FakeUsbBackend


def make_default_bt_const_bytes(fclk: int = 48_000_000) -> bytes:
    import struct
    return struct.pack(
        "<IIIIIIIIII",
        0,                # feature
        fclk,             # fclk_can
        1, 16,            # tseg1 min/max
        1, 8,             # tseg2 min/max
        4,                # sjw_max
        1, 1024, 1,       # brp min/max/inc
    )


def make_default_device_config_bytes() -> bytes:
    import struct
    return struct.pack("<BBBBII", 0, 0, 0, 0, 0x00010203, 0x04050607)


@pytest.fixture
def primed_backend():
    """A FakeUsbBackend with one device pre-loaded with config responses."""
    dev = FakeDevice(idVendor=0x1D50, idProduct=0x606F, serial_number="UUT")
    dev.control_in_responses[(5, 0)] = make_default_device_config_bytes()  # GS_USB_BREQ_DEVICE_CONFIG
    dev.control_in_responses[(4, 0)] = make_default_bt_const_bytes()       # GS_USB_BREQ_BT_CONST
    return FakeUsbBackend([dev])
