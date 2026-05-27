"""Compute classic CAN bit timing from a target bitrate.

Solver tries every (brp, total_tq) combination compatible with the device
constraints, accepts only solutions that exactly hit the target bitrate
(fclk % (brp * total_tq) == 0 and fclk / (brp * total_tq) == target), and
picks the candidate whose sample point is closest to the conventional
87.5% target.
"""
from __future__ import annotations
from dataclasses import dataclass

from python_can_gs_usb_bsd.errors import GsUsbUnsupportedBitrateError
from python_can_gs_usb_bsd.protocol import BtConst

_PREFERRED_SAMPLE_POINT = 0.875


@dataclass(frozen=True)
class BitTiming:
    fclk_can: int
    brp: int
    tseg1: int
    tseg2: int
    sjw: int

    @property
    def prop_seg(self) -> int:
        return max(1, self.tseg1 // 2)

    @property
    def phase_seg1(self) -> int:
        return self.tseg1 - self.prop_seg


def compute(target_bitrate: int, const: BtConst) -> BitTiming:
    if target_bitrate <= 0:
        raise GsUsbUnsupportedBitrateError(f"non-positive bitrate {target_bitrate}")

    best: tuple[float, BitTiming] | None = None

    for brp in range(const.brp_min, const.brp_max + 1, max(1, const.brp_inc)):
        if (const.fclk_can % brp) != 0:
            continue
        per_tq = const.fclk_can // brp
        if (per_tq % target_bitrate) != 0:
            continue
        total_tq = per_tq // target_bitrate
        if total_tq < 1 + const.tseg1_min + const.tseg2_min:
            continue
        if total_tq > 1 + const.tseg1_max + const.tseg2_max:
            continue
        tq_minus_one = total_tq - 1
        ideal_tseg1 = round(_PREFERRED_SAMPLE_POINT * total_tq) - 1
        tseg1 = max(const.tseg1_min, min(const.tseg1_max, ideal_tseg1))
        tseg2 = tq_minus_one - tseg1
        if not (const.tseg2_min <= tseg2 <= const.tseg2_max):
            ok = False
            for t1 in range(const.tseg1_min, const.tseg1_max + 1):
                t2 = tq_minus_one - t1
                if const.tseg2_min <= t2 <= const.tseg2_max:
                    tseg1, tseg2 = t1, t2
                    ok = True
                    break
            if not ok:
                continue
        sjw = min(const.sjw_max, max(1, tseg2))
        sp = (1 + tseg1) / total_tq
        err = abs(sp - _PREFERRED_SAMPLE_POINT)
        cand = BitTiming(fclk_can=const.fclk_can, brp=brp, tseg1=tseg1, tseg2=tseg2, sjw=sjw)
        if best is None or err < best[0]:
            best = (err, cand)

    if best is None:
        raise GsUsbUnsupportedBitrateError(
            f"bitrate {target_bitrate} not representable with fclk={const.fclk_can}"
        )
    return best[1]
