"""Flick shape at the start of each duel: clean, overshoot or undershoot.

The crosshair's error to the opponent's head is a 2D vector (yaw, pitch). Project it on the starting error:
  over   it went past the opponent by more than max(1.5°, 15% of the flick) before the shot
  under  it stopped short (still > max(1.5°, 20% of the flick) away, after covering 30%+ of it)
         and needed a second movement to get there
  clean  reached the opponent in one movement
Only flicks of 5°+ count, and only when the opponent didn't move much on your screen meanwhile (their own drift
under 30% of the flick), so a strafing enemy doesn't read as your overshoot.
Many overshoots and few undershoots suggests the sensitivity is high for you; the reverse, low.
"""
from __future__ import annotations

import numpy as np

MIN_FLICK = 5.0


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def classify(duels, view, s) -> None:
    if not duels:
        return
    tps = s.tickrate
    yaw = view.me["yaw"].to_numpy(float)
    pitch = view.me["pitch"].to_numpy(float)
    for d in duels:
        d.flick, d.flick_deg = "", None
        e = view.enemies.get(d.enemy)
        if e is None:
            continue
        i0 = view.idx(d.seen_tick)
        end_t = d.first_shot_tick if d.first_shot_tick else d.seen_tick + int(0.6 * tps)
        i1 = min(view.idx(min(end_t, d.seen_tick + int(0.8 * tps))), len(view.ticks) - 1)
        if i1 - i0 < 3:
            continue
        ex = e["head_yaw_signed"][i0:i1 + 1]
        ey = e["head_pitch_err"][i0:i1 + 1]
        if np.isnan(ex).any() or np.isnan(ey).any():
            continue
        err = np.stack([ex, ey], 1)
        size = float(np.hypot(*err[0]))
        if size < MIN_FLICK:
            continue
        u = err[0] / size
        p = err @ u                                       # distance left to go along the flick
        my = np.stack([_wrap(np.diff(yaw[i0:i1 + 1])), np.diff(pitch[i0:i1 + 1])], 1)
        w = np.hypot(my[:, 0], my[:, 1])                  # how far the crosshair moved each tick (deg)
        # his own drift on your screen = change of error not explained by your movement
        mine = np.concatenate([[0], np.cumsum(my @ u)])
        drift = np.abs((p - p[0]) - mine).max()
        if drift > 0.3 * size:
            continue
        d.flick_deg = round(size, 1)
        past = -p.min()
        if past > max(1.5, 0.15 * size):
            d.flick = "over"
            continue
        moving = np.nonzero(w > 0.5)[0]
        if not len(moving):
            continue
        start = moving[0]
        short = False
        for j in range(start + 1, len(w) - 1):
            covered = 1 - p[j + 1] / size
            if covered >= 0.3 and p[j + 1] > max(1.5, 0.2 * size) and w[j] < 0.15 and w[j + 1] < 0.15:
                rest = p[j + 1:]
                if len(rest) > 1 and rest.min() < p[j + 1] - 1.0:   # then moved on toward him
                    short = True
                break
        if short:
            d.flick = "under"
        elif (np.hypot(err[:, 0], err[:, 1]) <= 1.5).any():
            d.flick = "clean"


SUGGEST_N = 40           # flicks needed before a concrete number is suggested


def sensitivity(duels, min_n: int = 15) -> dict | None:
    """Overshoot vs undershoot over many flicks -> a hint, never a number."""
    fl = [d for d in duels if getattr(d, "flick", "") in ("clean", "over", "under")]
    if len(fl) < min_n:
        return dict(n=len(fl), verdict=None) if fl else None
    n = len(fl)
    over = sum(d.flick == "over" for d in fl) / n
    under = sum(d.flick == "under" for d in fl) / n
    big = [d for d in fl if (d.flick_deg or 0) >= 15]
    # conservative on purpose: a few flicks either way flip a small sample, and tension or tiredness
    # also cause overshoots. Clear = big, lopsided gap; lean = a noticeable gap that isn't a reason to change yet.
    verdict, gap = "fits", over - under
    if over >= .30 and over >= 2.5 * max(under, .01) and gap >= .15:
        verdict = "high"
    elif under >= .30 and under >= 2.5 * max(over, .01) and -gap >= .15:
        verdict = "low"
    elif gap >= .10:
        verdict = "lean_high"
    elif -gap >= .10:
        verdict = "lean_low"
    rate = lambda xs, k: (sum(d.flick == k for d in xs) / len(xs)) if xs else None
    return dict(n=n, over=over, under=under, clean=1 - over - under, verdict=verdict,
                big_n=len(big), big_over=rate(big, "over"), big_under=rate(big, "under"))


def cm360(sens: float, dpi: float) -> float:
    """Mouse travel for a full turn (CS2 yaw = 0.022° per count)."""
    return 360 / (0.022 * sens) / dpi * 2.54


def suggest(sn: dict | None, sens: float | None, dpi: float | None) -> dict | None:
    """Turn a clear verdict (40+ flicks) into a sensitivity to try: 3-8% in the direction the flicks point."""
    if not sens or not dpi:
        return None
    out = dict(sens=sens, dpi=dpi, edpi=sens * dpi, cm=cm360(sens, dpi))
    if not sn or sn.get("verdict") not in ("high", "low") or sn.get("n", 0) < SUGGEST_N:
        return out
    step = min(8, max(3, round(abs(sn["over"] - sn["under"]) * 20)))
    f = 1 - step / 100 if sn["verdict"] == "high" else 1 + step / 100
    new = round(sens * f, 2)
    out.update(step=step, new_sens=new, new_edpi=new * dpi, new_cm=cm360(new, dpi))
    return out
