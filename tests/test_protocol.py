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
