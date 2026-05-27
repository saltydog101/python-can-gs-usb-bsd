"""USB I/O wrapper.

The module is parameterized over a `backend` object that abstracts the
pyusb / libusb operations we need. Tests inject a fake; in production we
build a `PyUsbBackend` lazily so the package can be imported on hosts
that don't have libusb installed yet.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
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


@dataclass
class Handle:
    """Open USB handle for a gs_usb device. Created by `open()`."""
    device: Any
    backend: UsbBackend
    serial: str
    bulk_timeout_ms: int = 200

    def control_out(self, request: int, wValue: int, wIndex: int, data: bytes) -> None:
        self.backend.control_out(self.device, request, wValue, wIndex, data)

    def control_in(self, request: int, wValue: int, wIndex: int, length: int) -> bytes:
        return self.backend.control_in(self.device, request, wValue, wIndex, length)

    def bulk_write(self, data: bytes) -> int:
        return self.backend.bulk_out(
            self.device, protocol.EP_BULK_OUT, data, self.bulk_timeout_ms
        )

    def bulk_read(self, length: int) -> bytes:
        return self.backend.bulk_in(
            self.device, protocol.EP_BULK_IN, length, self.bulk_timeout_ms
        )

    def close(self) -> None:
        self.backend.release(self.device)


def open(channel: str, backend: UsbBackend) -> Handle:
    """Resolve `channel`, claim the device's interface, return a Handle."""
    device = match_channel(channel, backend)
    backend.claim(device)
    return Handle(device=device, backend=backend, serial=backend.get_serial(device))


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


def make_pyusb_backend() -> "UsbBackend":
    """Construct a production backend backed by pyusb. Lazy import."""
    import usb.core  # type: ignore[import-untyped]
    import usb.util  # type: ignore[import-untyped]

    class _PyUsbBackend:
        def find_all(self, vid_pid_pairs: tuple[tuple[int, int], ...]) -> list[Any]:
            out: list[Any] = []
            for vid, pid in vid_pid_pairs:
                out.extend(usb.core.find(find_all=True, idVendor=vid, idProduct=pid))
            return out

        def get_serial(self, dev: Any) -> str:
            try:
                return usb.util.get_string(dev, dev.iSerialNumber) or ""
            except Exception:
                return ""

        def claim(self, dev: Any) -> None:
            try:
                if dev.is_kernel_driver_active(0):
                    dev.detach_kernel_driver(0)
            except (NotImplementedError, usb.core.USBError):
                pass
            dev.set_configuration()
            usb.util.claim_interface(dev, 0)

        def release(self, dev: Any) -> None:
            try:
                usb.util.release_interface(dev, 0)
            except Exception:
                pass
            usb.util.dispose_resources(dev)

        def control_out(self, dev: Any, request: int, wValue: int, wIndex: int, data: bytes) -> None:
            dev.ctrl_transfer(0x41, request, wValue, wIndex, data)

        def control_in(self, dev: Any, request: int, wValue: int, wIndex: int, length: int) -> bytes:
            return bytes(dev.ctrl_transfer(0xC1, request, wValue, wIndex, length))

        def bulk_out(self, dev: Any, endpoint: int, data: bytes, timeout_ms: int) -> int:
            return dev.write(endpoint, data, timeout_ms)  # type: ignore[no-any-return]

        def bulk_in(self, dev: Any, endpoint: int, length: int, timeout_ms: int) -> bytes:
            try:
                return bytes(dev.read(endpoint, length, timeout_ms))
            except usb.core.USBTimeoutError:
                return b""

    return _PyUsbBackend()
