"""gs_usb wire protocol: constants, struct layouts, pack/unpack.

All multi-byte fields are little-endian. Reference:
Linux drivers/net/can/usb/gs_usb.c and include/uapi/linux/can/gs_usb.h.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

import can

# Control transfer bRequest values (gs_usb_breq)
GS_USB_BREQ_HOST_FORMAT = 0
GS_USB_BREQ_BITTIMING = 1
GS_USB_BREQ_MODE = 2
GS_USB_BREQ_BERR = 3
GS_USB_BREQ_BT_CONST = 4
GS_USB_BREQ_DEVICE_CONFIG = 5
GS_USB_BREQ_TIMESTAMP = 6
GS_USB_BREQ_IDENTIFY = 7

# Mode values (struct gs_device_mode.mode)
GS_CAN_MODE_RESET = 0
GS_CAN_MODE_START = 1

# Mode flag bits (struct gs_device_mode.flags)
GS_CAN_MODE_NORMAL = 0
GS_CAN_MODE_LISTEN_ONLY = 1 << 0
GS_CAN_MODE_LOOP_BACK = 1 << 1
GS_CAN_MODE_TRIPLE_SAMPLE = 1 << 2
GS_CAN_MODE_ONE_SHOT = 1 << 3
GS_CAN_MODE_HW_TIMESTAMP = 1 << 4

# Host format magic (for endianness probe)
GS_USB_HOST_MAGIC = 0x0000BEEF

# Linux SocketCAN-compatible can_id flag bits, used as-is on the wire.
CAN_EFF_FLAG = 0x80000000
CAN_RTR_FLAG = 0x40000000
CAN_ERR_FLAG = 0x20000000
CAN_EFF_MASK = 0x1FFFFFFF
CAN_SFF_MASK = 0x000007FF

# struct gs_host_frame, classic CAN, no HW timestamp:
#   u32 echo_id; u32 can_id; u8 can_dlc; u8 channel; u8 flags; u8 reserved;
#   u8 data[8];
# Total = 20 bytes.
HOST_FRAME_SIZE = 20

# USB device identifiers known to speak gs_usb. Extend as devices are added.
KNOWN_VID_PIDS: tuple[tuple[int, int], ...] = (
    (0x1D50, 0x606F),  # candleLight reference / CANable v1 / Klipper bridge clones
    (0x1209, 0x2323),  # CANable / clones
)

# USB endpoint addresses (per gs_usb device descriptor, typical layout).
EP_BULK_IN = 0x81
EP_BULK_OUT = 0x02

# Special echo_id value indicating a "received from bus" frame
# (Linux uses 0xFFFFFFFF for "not an echo of host TX").
GS_USB_ECHO_ID_RX = 0xFFFFFFFF

_HOST_FRAME_STRUCT = struct.Struct("<IIBBBB8s")
assert _HOST_FRAME_STRUCT.size == HOST_FRAME_SIZE


def pack_host_frame(msg: can.Message, channel: int = 0, echo_id: int = 0) -> bytes:
    """Serialize a python-can Message into a 20-byte gs_host_frame.

    `echo_id` is sent to the device and echoed back in the corresponding TX
    completion frame; the caller may use it to correlate ACKs. We default to
    0 since Klipper does not consume echoes.
    """
    raw_id = msg.arbitration_id & (CAN_EFF_MASK if msg.is_extended_id else CAN_SFF_MASK)
    if msg.is_extended_id:
        raw_id |= CAN_EFF_FLAG
    if msg.is_remote_frame:
        raw_id |= CAN_RTR_FLAG
    if msg.is_error_frame:
        raw_id |= CAN_ERR_FLAG

    data = bytes(msg.data) if msg.data is not None else b""
    if len(data) > 8:
        raise ValueError(f"classic CAN frame data >8 bytes: {len(data)}")
    data = data.ljust(8, b"\x00")
    dlc = msg.dlc if msg.dlc is not None else len(msg.data or b"")

    return _HOST_FRAME_STRUCT.pack(
        echo_id & 0xFFFFFFFF,
        raw_id & 0xFFFFFFFF,
        dlc & 0xFF,
        channel & 0xFF,
        0,
        0,
        data,
    )


def unpack_host_frame(buf: bytes) -> can.Message:
    """Deserialize a 20-byte gs_host_frame from the device into a Message."""
    if len(buf) < HOST_FRAME_SIZE:
        raise ValueError(f"short frame: {len(buf)} < {HOST_FRAME_SIZE}")
    echo_id, raw_id, dlc, channel, _flags, _reserved, data8 = _HOST_FRAME_STRUCT.unpack(
        buf[:HOST_FRAME_SIZE]
    )
    is_ext = bool(raw_id & CAN_EFF_FLAG)
    is_rtr = bool(raw_id & CAN_RTR_FLAG)
    is_err = bool(raw_id & CAN_ERR_FLAG)
    arb = raw_id & (CAN_EFF_MASK if is_ext else CAN_SFF_MASK)
    dlc = min(dlc, 8)
    return can.Message(
        arbitration_id=arb,
        is_extended_id=is_ext,
        is_remote_frame=is_rtr,
        is_error_frame=is_err,
        dlc=dlc,
        data=bytes(data8[:dlc]),
        channel=channel,
    )


# ---- control transfer payloads ----


def pack_host_format() -> bytes:
    """struct gs_host_config { u32 byte_order; }"""
    return struct.pack("<I", GS_USB_HOST_MAGIC)


def pack_mode(start: bool, flags: int) -> bytes:
    """struct gs_device_mode { u32 mode; u32 flags; }"""
    mode = GS_CAN_MODE_START if start else GS_CAN_MODE_RESET
    return struct.pack("<II", mode, flags)


def pack_bittiming(prop_seg: int, phase_seg1: int, phase_seg2: int, sjw: int, brp: int) -> bytes:
    """struct gs_device_bittiming { u32 prop_seg, phase_seg1, phase_seg2, sjw, brp; }"""
    return struct.pack("<IIIII", prop_seg, phase_seg1, phase_seg2, sjw, brp)


@dataclass(frozen=True)
class DeviceConfig:
    icount: int
    sw_version: int
    hw_version: int


def unpack_device_config(buf: bytes) -> DeviceConfig:
    """struct gs_device_config { u8 r1,r2,r3,icount; u32 sw_version, hw_version; }"""
    _r1, _r2, _r3, icount, sw, hw = struct.unpack("<BBBBII", buf[:12])
    return DeviceConfig(icount=icount, sw_version=sw, hw_version=hw)


@dataclass(frozen=True)
class BtConst:
    feature: int
    fclk_can: int
    tseg1_min: int
    tseg1_max: int
    tseg2_min: int
    tseg2_max: int
    sjw_max: int
    brp_min: int
    brp_max: int
    brp_inc: int


def unpack_bt_const(buf: bytes) -> BtConst:
    """struct gs_device_bt_const (10 x u32)."""
    fields = struct.unpack("<IIIIIIIIII", buf[:40])
    return BtConst(*fields)
