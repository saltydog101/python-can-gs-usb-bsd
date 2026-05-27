from python_can_gs_usb_bsd import protocol


def test_breq_constants():
    assert protocol.GS_USB_BREQ_HOST_FORMAT == 0
    assert protocol.GS_USB_BREQ_BITTIMING == 1
    assert protocol.GS_USB_BREQ_MODE == 2
    assert protocol.GS_USB_BREQ_BT_CONST == 4
    assert protocol.GS_USB_BREQ_DEVICE_CONFIG == 5


def test_mode_constants():
    assert protocol.GS_CAN_MODE_RESET == 0
    assert protocol.GS_CAN_MODE_START == 1


def test_mode_flag_constants():
    assert protocol.GS_CAN_MODE_NORMAL == 0
    assert protocol.GS_CAN_MODE_LISTEN_ONLY == (1 << 0)
    assert protocol.GS_CAN_MODE_LOOP_BACK == (1 << 1)
    assert protocol.GS_CAN_MODE_ONE_SHOT == (1 << 3)


def test_known_vid_pids():
    assert (0x1D50, 0x606F) in protocol.KNOWN_VID_PIDS
    assert len(protocol.KNOWN_VID_PIDS) >= 1


def test_frame_size_classic():
    assert protocol.HOST_FRAME_SIZE == 20


def test_can_flags():
    assert protocol.CAN_EFF_FLAG == 0x80000000
    assert protocol.CAN_RTR_FLAG == 0x40000000
    assert protocol.CAN_ERR_FLAG == 0x20000000
    assert protocol.CAN_EFF_MASK == 0x1FFFFFFF
    assert protocol.CAN_SFF_MASK == 0x000007FF


import can


def test_pack_host_frame_standard_data():
    msg = can.Message(
        arbitration_id=0x123,
        is_extended_id=False,
        data=[0xDE, 0xAD, 0xBE, 0xEF],
    )
    buf = protocol.pack_host_frame(msg, channel=0)
    assert len(buf) == 20
    assert buf[0:4] == b"\x00\x00\x00\x00"
    assert buf[4:8] == (0x123).to_bytes(4, "little")
    assert buf[8] == 4
    assert buf[9] == 0
    assert buf[10] == 0
    assert buf[11] == 0
    assert buf[12:16] == b"\xDE\xAD\xBE\xEF"


def test_pack_host_frame_extended_id():
    msg = can.Message(arbitration_id=0x1ABCDEF, is_extended_id=True, data=[0x01])
    buf = protocol.pack_host_frame(msg, channel=0)
    raw_id = int.from_bytes(buf[4:8], "little")
    assert raw_id & protocol.CAN_EFF_FLAG
    assert (raw_id & protocol.CAN_EFF_MASK) == 0x1ABCDEF


def test_pack_host_frame_remote_frame():
    msg = can.Message(arbitration_id=0x100, is_extended_id=False, is_remote_frame=True, dlc=0)
    buf = protocol.pack_host_frame(msg, channel=0)
    raw_id = int.from_bytes(buf[4:8], "little")
    assert raw_id & protocol.CAN_RTR_FLAG


def test_unpack_host_frame_standard_data():
    buf = bytearray(20)
    buf[0:4] = (0xFFFFFFFF).to_bytes(4, "little")
    buf[4:8] = (0x456).to_bytes(4, "little")
    buf[8] = 3
    buf[9] = 0
    buf[12:15] = b"\x11\x22\x33"
    msg = protocol.unpack_host_frame(bytes(buf))
    assert msg.arbitration_id == 0x456
    assert msg.is_extended_id is False
    assert msg.is_remote_frame is False
    assert msg.is_error_frame is False
    assert list(msg.data) == [0x11, 0x22, 0x33]
    assert msg.dlc == 3
    assert msg.channel == 0


def test_unpack_host_frame_extended_id():
    buf = bytearray(20)
    buf[0:4] = (0xFFFFFFFF).to_bytes(4, "little")
    raw_id = (0x1ABCDEF) | protocol.CAN_EFF_FLAG
    buf[4:8] = raw_id.to_bytes(4, "little")
    buf[8] = 0
    msg = protocol.unpack_host_frame(bytes(buf))
    assert msg.arbitration_id == 0x1ABCDEF
    assert msg.is_extended_id is True


def test_unpack_host_frame_error_frame():
    buf = bytearray(20)
    buf[0:4] = (0xFFFFFFFF).to_bytes(4, "little")
    buf[4:8] = (protocol.CAN_ERR_FLAG | 0x40).to_bytes(4, "little")
    buf[8] = 8
    msg = protocol.unpack_host_frame(bytes(buf))
    assert msg.is_error_frame is True


def test_pack_unpack_roundtrip():
    original = can.Message(arbitration_id=0x7FF, data=[0xAA, 0xBB], is_extended_id=False)
    buf = protocol.pack_host_frame(original, channel=0)
    buf = bytes((0xFF,) * 4) + buf[4:]
    decoded = protocol.unpack_host_frame(buf)
    assert decoded.arbitration_id == 0x7FF
    assert list(decoded.data) == [0xAA, 0xBB]
    assert decoded.dlc == 2


def test_pack_host_format():
    buf = protocol.pack_host_format()
    assert len(buf) == 4
    assert int.from_bytes(buf, "little") == protocol.GS_USB_HOST_MAGIC


def test_pack_mode():
    buf = protocol.pack_mode(start=True, flags=protocol.GS_CAN_MODE_NORMAL)
    assert len(buf) == 8
    mode, flags = int.from_bytes(buf[:4], "little"), int.from_bytes(buf[4:], "little")
    assert mode == protocol.GS_CAN_MODE_START
    assert flags == 0


def test_pack_mode_reset():
    buf = protocol.pack_mode(start=False, flags=0)
    mode = int.from_bytes(buf[:4], "little")
    assert mode == protocol.GS_CAN_MODE_RESET


def test_pack_bittiming():
    buf = protocol.pack_bittiming(prop_seg=1, phase_seg1=12, phase_seg2=3, sjw=1, brp=3)
    assert len(buf) == 20
    vals = [int.from_bytes(buf[i:i+4], "little") for i in (0, 4, 8, 12, 16)]
    assert vals == [1, 12, 3, 1, 3]


def test_unpack_device_config():
    raw = bytes([0, 0, 0, 0]) + (0x12345678).to_bytes(4, "little") + (0xAABBCCDD).to_bytes(4, "little")
    cfg = protocol.unpack_device_config(raw)
    assert cfg.icount == 0
    assert cfg.sw_version == 0x12345678
    assert cfg.hw_version == 0xAABBCCDD


def test_unpack_bt_const():
    raw = b"".join([
        (0).to_bytes(4, "little"),
        (48_000_000).to_bytes(4, "little"),
        (1).to_bytes(4, "little"),
        (16).to_bytes(4, "little"),
        (1).to_bytes(4, "little"),
        (8).to_bytes(4, "little"),
        (4).to_bytes(4, "little"),
        (1).to_bytes(4, "little"),
        (1024).to_bytes(4, "little"),
        (1).to_bytes(4, "little"),
    ])
    bt = protocol.unpack_bt_const(raw)
    assert bt.fclk_can == 48_000_000
    assert bt.tseg1_max == 16
    assert bt.brp_max == 1024
