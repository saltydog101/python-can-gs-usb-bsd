import pytest
from python_can_gs_usb_bsd import bittiming
from python_can_gs_usb_bsd.errors import GsUsbUnsupportedBitrateError
from python_can_gs_usb_bsd.protocol import BtConst


def _stm32_typical_bt_const(fclk: int = 48_000_000) -> BtConst:
    """Constraints typical of STM32 bxCAN-based gs_usb devices."""
    return BtConst(
        feature=0,
        fclk_can=fclk,
        tseg1_min=1, tseg1_max=16,
        tseg2_min=1, tseg2_max=8,
        sjw_max=4,
        brp_min=1, brp_max=1024,
        brp_inc=1,
    )


def test_1mbit_48mhz():
    bt = bittiming.compute(target_bitrate=1_000_000, const=_stm32_typical_bt_const(48_000_000))
    achieved = bt.fclk_can // (bt.brp * (1 + bt.tseg1 + bt.tseg2))
    assert achieved == 1_000_000
    sp = (1 + bt.tseg1) / (1 + bt.tseg1 + bt.tseg2)
    assert 0.825 <= sp <= 0.925


def test_500kbit_48mhz():
    bt = bittiming.compute(target_bitrate=500_000, const=_stm32_typical_bt_const(48_000_000))
    achieved = bt.fclk_can // (bt.brp * (1 + bt.tseg1 + bt.tseg2))
    assert achieved == 500_000


def test_250kbit_48mhz():
    bt = bittiming.compute(target_bitrate=250_000, const=_stm32_typical_bt_const(48_000_000))
    achieved = bt.fclk_can // (bt.brp * (1 + bt.tseg1 + bt.tseg2))
    assert achieved == 250_000


def test_1mbit_80mhz():
    bt = bittiming.compute(target_bitrate=1_000_000, const=_stm32_typical_bt_const(80_000_000))
    achieved = bt.fclk_can // (bt.brp * (1 + bt.tseg1 + bt.tseg2))
    assert achieved == 1_000_000


def test_unrepresentable_bitrate():
    with pytest.raises(GsUsbUnsupportedBitrateError):
        bittiming.compute(target_bitrate=999_991, const=_stm32_typical_bt_const(48_000_000))


def test_sjw_clamped_to_max():
    bt = bittiming.compute(target_bitrate=1_000_000, const=_stm32_typical_bt_const(48_000_000))
    assert 1 <= bt.sjw <= 4
