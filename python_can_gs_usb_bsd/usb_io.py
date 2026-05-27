"""USB I/O wrapper.

The module is parameterized over a `backend` object that abstracts the
pyusb / libusb operations we need. Tests inject a fake; in production we
build a `PyUsbBackend` lazily so the package can be imported on hosts
that don't have libusb installed yet.
"""
from __future__ import annotations
import re
from typing import Any, Protocol

from python_can_gs_usb_bsd import protocol
from python_can_gs_usb_bsd.errors import (
    GsUsbAmbiguousChannelError,
    GsUsbNoDeviceError,
)

_INDEX_CHANNEL_RE = re.compile(r"^gs_usb(\d+)$")


class UsbBackend(Protocol):
    def find_all(self, vid_pid_pairs: tuple[tuple[int, int], ...]) -> list[Any]: ...
    def get_serial(self, dev: Any) -> str: ...
    def claim(self, dev: Any) -> None: ...
    def release(self, dev: Any) -> None: ...
    def control_out(self, dev: Any, request: int, wValue: int, wIndex: int, data: bytes) -> None: ...
    def control_in(self, dev: Any, request: int, wValue: int, wIndex: int, length: int) -> bytes: ...
    def bulk_out(self, dev: Any, endpoint: int, data: bytes, timeout_ms: int) -> int: ...
    def bulk_in(self, dev: Any, endpoint: int, length: int, timeout_ms: int) -> bytes: ...


def enumerate(backend: UsbBackend) -> list[Any]:
    """All connected devices whose VID/PID is in KNOWN_VID_PIDS."""
    return backend.find_all(protocol.KNOWN_VID_PIDS)


def match_channel(channel: str, backend: UsbBackend) -> Any:
    """Resolve a Klipper `canbus_interface` value to one device.

    Accepts a serial number (preferred, stable across reboots) or a
    `gs_usb<N>` index alias.
    """
    devices = enumerate(backend)
    if not devices:
        raise GsUsbNoDeviceError("no gs_usb-compatible devices found on USB bus")

    m = _INDEX_CHANNEL_RE.match(channel)
    if m is not None:
        idx = int(m.group(1))
        if idx >= len(devices):
            raise GsUsbNoDeviceError(
                f"channel {channel!r}: only {len(devices)} device(s) present"
            )
        return devices[idx]

    matches = [d for d in devices if backend.get_serial(d) == channel]
    if len(matches) == 0:
        raise GsUsbNoDeviceError(f"no gs_usb device with serial {channel!r}")
    if len(matches) > 1:
        raise GsUsbAmbiguousChannelError(
            f"multiple devices report serial {channel!r}; report this as a bug"
        )
    return matches[0]
