"""Round 2 replay: split ladder with valid >=5 MW tranches; production unchanged."""
from bot import strategy_v2 as v2, strategy_v2rs as rs, strategy_v2rb as rb


def ladder(s_hat, d_hat, cap_mw, n, lo, hi):
    import numpy as np
    if n < 2 or rs.OFF == 0 or rs.FRAC <= 0 or v2.BETA != 1.0:
        return rs._base_ladder(s_hat, d_hat, cap_mw, n, lo, hi)
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or s_hat == 0 or cap_mw <= 0:
        return []
    q = min(cap_mw, abs(s_hat) / (2 * v2.K_REAL))
    na = min(n, max(1, round(n * rs.FRAC)))
    # Allocate the number of orders from volume, not volume from the order cap.
    qa, qp = q * rs.FRAC, q * (1 - rs.FRAC)
    ma = min(na, max(1, int(qa // v2.MIN_TRANCHE_MW)))
    mp = min(n - na, max(1, int(qp // v2.MIN_TRANCHE_MW))) if na < n and rs.FRAC < 1 else 0
    out = rs._tranches(s_hat, d_hat, qa, ma, lo, hi, rs.OFF)
    if mp:
        out += rs._tranches(s_hat, d_hat, qp, mp, lo, hi, 0.0)
    return out


def decide(brief, spreads):
    original = v2.ladder
    try:
        v2.ladder = ladder
        return rb.decide(brief, spreads, wind=True, thermal=True)
    finally:
        v2.ladder = original
