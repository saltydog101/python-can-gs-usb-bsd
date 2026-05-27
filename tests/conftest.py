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
