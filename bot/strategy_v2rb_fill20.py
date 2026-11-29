"""Replay-only execution probe: shift the base ladder by one fixed 20 EUR/MWh."""
from bot import strategy_v2 as v2, strategy_v2rb as rb

SHIFT = 20.0
_original = v2.ladder


def shifted(s_hat, d_hat, cap_mw, n, lo, hi):
    sign = 1.0 if s_hat > 0 else -1.0
    return [(side, round(min(hi, max(lo, price + sign * SHIFT)), 2), volume)
            for side, price, volume in _original(s_hat, d_hat, cap_mw, n, lo, hi)]


def decide(brief, spreads):
    try:
        v2.ladder = shifted
        return rb.decide(brief, spreads, wind=False)
    finally:
        v2.ladder = _original
