"""python-can BusABC adapter for gs_usb devices."""
from __future__ import annotations
import logging
from typing import Optional

import can

from python_can_gs_usb_bsd import bittiming, protocol, usb_io
from python_can_gs_usb_bsd.errors import GsUsbInitError, GsUsbOpError
from python_can_gs_usb_bsd.usb_io import UsbBackend, Handle

_log = logging.getLogger(__name__)


class GsUsbBus(can.BusABC):
    """python-can interface for gs_usb-over-libusb devices."""

    def __init__(
        self,
        channel: str,
        bitrate: int = 1_000_000,
        receive_own_messages: bool = False,
        *,
        _backend: Optional[UsbBackend] = None,
        **kwargs,
    ):
        super().__init__(channel=channel, **kwargs)
        self.channel_info = f"gs_usb_bsd channel={channel} bitrate={bitrate}"
        self._backend: UsbBackend = _backend if _backend is not None else usb_io.make_pyusb_backend()
        self._handle: Handle | None = None
        self._receive_own = receive_own_messages

        try:
            self._handle = usb_io.open(channel, self._backend)
            self._configure(bitrate)
        except Exception:
            if self._handle is not None:
                try:
                    self._handle.close()
                except Exception:
                    pass
                self._handle = None
            raise

    def _configure(self, bitrate: int) -> None:
        assert self._handle is not None
        h = self._handle

        # 1. Host format probe
        h.control_out(protocol.GS_USB_BREQ_HOST_FORMAT, 0, 0, protocol.pack_host_format())

        # 2. Device config
        cfg_buf = h.control_in(protocol.GS_USB_BREQ_DEVICE_CONFIG, 0, 0, 12)
        cfg = protocol.unpack_device_config(cfg_buf)
        _log.debug("gs_usb device config: %r", cfg)

        # 3. BT constraints
        bt_buf = h.control_in(protocol.GS_USB_BREQ_BT_CONST, 0, 0, 40)
        bt_const = protocol.unpack_bt_const(bt_buf)
        _log.debug("gs_usb bt_const: %r", bt_const)

        # 4. Compute bittiming for requested bitrate.
        timing = bittiming.compute(bitrate, bt_const)
        h.control_out(
            protocol.GS_USB_BREQ_BITTIMING, 0, 0,
            protocol.pack_bittiming(
                prop_seg=timing.prop_seg,
                phase_seg1=timing.phase_seg1,
                phase_seg2=timing.tseg2,
                sjw=timing.sjw,
                brp=timing.brp,
            ),
        )

        # 5. Start
        h.control_out(
            protocol.GS_USB_BREQ_MODE, 0, 0,
            protocol.pack_mode(start=True, flags=protocol.GS_CAN_MODE_NORMAL),
        )

    def shutdown(self) -> None:
        """Stop the device and release the USB interface."""
        if self._handle is None:
            return
        try:
            self._handle.control_out(
                protocol.GS_USB_BREQ_MODE, 0, 0,
                protocol.pack_mode(start=False, flags=0),
            )
        except Exception as e:
            _log.warning("error sending mode-reset on shutdown: %s", e)
        try:
            self._handle.close()
        finally:
            self._handle = None
        super().shutdown()

    def send(self, msg: can.Message, timeout: Optional[float] = None) -> None:
        if self._handle is None:
            raise GsUsbOpError("send() on closed bus")
        buf = protocol.pack_host_frame(msg, channel=0)
        try:
            self._handle.bulk_write(buf)
        except Exception as e:
            raise GsUsbOpError(f"bulk write failed: {e}") from e

    def _recv_internal(self, timeout: Optional[float]):
        raise NotImplementedError("Task 13")
