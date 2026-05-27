"""python-can BusABC adapter for gs_usb devices."""
from __future__ import annotations
import logging
import queue
import threading
from typing import Optional

import can

from python_can_gs_usb_bsd import bittiming, protocol, usb_io
from python_can_gs_usb_bsd.errors import GsUsbOpError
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
        **kwargs: object,
    ):
        super().__init__(channel=channel, **kwargs)  # type: ignore[arg-type]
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

        self._rx_queue: queue.Queue[can.Message] = queue.Queue(maxsize=1024)
        self.rx_overflows = 0
        self._rx_stop = threading.Event()
        self._rx_error: Exception | None = None
        self._rx_thread = threading.Thread(
            target=self._rx_loop, name="gs_usb_rx", daemon=True
        )
        self._rx_thread.start()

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

    def _rx_loop(self) -> None:
        assert self._handle is not None
        h = self._handle
        while not self._rx_stop.is_set():
            try:
                buf = h.bulk_read(protocol.HOST_FRAME_SIZE)
            except Exception as e:
                self._rx_error = e
                _log.warning("gs_usb RX thread exiting on error: %s", e)
                return
            if not buf:
                continue
            try:
                msg = protocol.unpack_host_frame(buf)
            except Exception as e:
                _log.warning("dropping malformed gs_usb frame: %s", e)
                continue
            echo_id = int.from_bytes(buf[0:4], "little")
            if not self._receive_own and echo_id != protocol.GS_USB_ECHO_ID_RX:
                continue
            try:
                self._rx_queue.put_nowait(msg)
            except queue.Full:
                self.rx_overflows += 1
                try:
                    self._rx_queue.get_nowait()
                except queue.Empty:
                    pass
                try:
                    self._rx_queue.put_nowait(msg)
                except queue.Full:
                    pass

    def shutdown(self) -> None:
        """Stop the device and release the USB interface."""
        if self._handle is None:
            return
        self._rx_stop.set()
        if self._rx_thread.is_alive():
            self._rx_thread.join(timeout=1.0)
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

    def _recv_internal(self, timeout: Optional[float]) -> tuple[Optional[can.Message], bool]:
        if self._rx_error is not None:
            raise GsUsbOpError(f"RX thread failed: {self._rx_error}") from self._rx_error
        try:
            if timeout is None:
                msg = self._rx_queue.get(block=True)
            elif timeout == 0:
                msg = self._rx_queue.get_nowait()
            else:
                msg = self._rx_queue.get(block=True, timeout=timeout)
        except queue.Empty:
            if self._rx_error is not None:
                raise GsUsbOpError(f"RX thread failed: {self._rx_error}") from self._rx_error
            return (None, False)
        return (msg, False)
