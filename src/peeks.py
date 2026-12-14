"""How you peeked into each duel, and whether that peek suited the situation.

Peek types (after Styko's peeking guide):
  kill peeks   short strafe · wide swing · crouch peek · Donk slide · crab walk
  info peeks   jiggle (show a shoulder, back to cover, no shot) · jump peek (in the air when the opponent appears)
  hold         you weren't moving: the opponent came to you
Support: duo peek (a teammate within trade distance) · utility peek (the opponent was flashed / hit by an HE
just before) · last alive (1vX: nobody left to trade) · dry solo (teammates alive, none close).
Off guard: the opponent's crosshair over 40° away from you when you appeared (a timing peek).
Execution: counter-strafed = first shot under 34% of the gun's top speed, or crouched on the ground.

Situation checks (the guide's "when to use"):
  wide swing into 2+ enemies           overexposed: slice angles with short strafes instead
  short strafe into an AWP             AWPers hold tight angles: swing wide past them
  jump peek with a rifle out           can't shoot accurately in the air: jump with knife/nade, or an SMG
  shot while still moving              counter-strafe (or crouch) before the click
  dry solo peek                        teammates alive but none close, no utility, and the opponent was watching
                                       your angle: duo peek or flash it (1vX and timings aren't flagged)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from analysis import MAX_SPEED, accurate_speed, weapon_key

TYPES = ["short strafe", "wide swing", "crouch peek", "donk slide", "crab walk", "jiggle", "jump peek", "hold"]
INFO = {"jiggle", "jump peek"}
TRADE_DIST = 600.0          # u: a teammate this close can trade (about 15 m, 2.5 s run)
OFF_GUARD_DEG = 40.0        # his crosshair this far off you when you appeared: a timing, not a dry peek
SPRAY_SMG = ("mac10", "tec9", "mp9", "bizon", "ppbizon")


def _arr(view, col, default=0.0):
    me = view.me
    if col in me.columns:
        return pd.to_numeric(me[col].replace({True: 1, False: 0}), errors="coerce").fillna(default).to_numpy(float)
    return np.full(len(view.ticks), default)


def classify(duels, view, ticks: pd.DataFrame, events: dict, s) -> None:
    """Fill duel.peek, duel.peek_support, duel.peek_flags (situation / execution checks)."""
    if not duels:
        return
    tps = s.tickrate
    T = view.ticks
    x, y = _arr(view, "X"), _arr(view, "Y")
    z = _arr(view, "Z")
    duck = np.maximum(_arr(view, "duck_amount"), _arr(view, "ducked"))
    sp = view.speed

    def airborne(k):
        """Mid-jump: Z above the low points on both sides (a hump, unlike stairs or slopes)."""
        w = int(0.4 * tps)
        lo = max(z[max(0, k - w):k + 1].min(), z[k:k + w + 1].min())
        return z[k] - lo > 12

    # teammates' positions, and every player's weapon, by tick
    xs = ticks.pivot_table(index="tick", columns="steamid", values="X", aggfunc="first").reindex(T)
    ys = ticks.pivot_table(index="tick", columns="steamid", values="Y", aggfunc="first").reindex(T)
    wpn = (ticks.set_index(["steamid", "tick"])["active_weapon_name"].sort_index()
           if "active_weapon_name" in ticks.columns else None)
    pos = ticks.drop_duplicates(["steamid", "tick"]).set_index(["steamid", "tick"])[["X", "Y", "yaw"]].sort_index()
    bl = events.get("player_blind") if events else None
    he = events.get("he_hurts")

    for d in duels:
        i = view.idx(d.seen_tick)
        w = d.weapon
        thr = accurate_speed(w, s)
        top = MAX_SPEED.get(weapon_key(w), 250)
        after = slice(i, min(len(T), i + int(0.25 * tps)))
        shot_i = view.idx(d.first_shot_tick) if d.first_shot_tick else None
        crouched_seen, crouched_shot = duck[i] > 0.5, shot_i is not None and duck[shot_i] > 0.5
        air = airborne(i) or (shot_i is not None and airborne(shot_i))
        moving_in = sp[i] >= s.peek_speed or (duck[i] > 0.5 and sp[i] >= 30)

        # direction change: going back the way you came within 0.5 s (jiggle)
        back = False
        j0, j1 = max(0, i - int(0.15 * tps)), min(len(T) - 1, i + int(0.5 * tps))
        v_in = np.array([x[i] - x[j0], y[i] - y[j0]])
        for j in range(i + 1, j1 + 1):
            v = np.array([x[j] - x[j - 1], y[j] - y[j - 1]])
            if np.linalg.norm(v_in) > 3 and np.dot(v, v_in) < 0 and sp[j] > 60:
                back = True
                break

        if air:
            kind = "jump peek"
        elif not moving_in:
            kind = "hold"
        elif d.first_shot_tick is None and back:
            kind = "jiggle"
        elif crouched_seen and sp[i] < s.peek_speed:
            kind = "crab walk"
        elif crouched_shot:
            spray = shot_i is not None and np.nanmax(sp[shot_i:min(len(T), shot_i + int(0.4 * tps))]) > 30
            kind = "donk slide" if spray else "crouch peek"
        elif np.nanmin(sp[after]) >= 0.5 * top:      # still running a quarter second after he appeared
            kind = "wide swing"
        else:
            kind = "short strafe"
        d.peek = kind

        # support: teammate close enough to trade, or utility on him just before
        mates, alive_mates = 0, 0
        for sid in xs.columns:
            if sid == view.player or view.team_of(sid, d.seen_tick) != view.team_of(view.player, d.seen_tick):
                continue
            if sid in view.alive.columns and not bool(view.alive[sid].iloc[i]):
                continue
            alive_mates += 1
            mx, my = xs[sid].iloc[i], ys[sid].iloc[i]
            if pd.notna(mx) and np.hypot(mx - x[i], my - y[i]) <= TRADE_DIST:
                mates += 1
        util = False
        if bl is not None and len(bl):
            hit = bl[(bl["victim"] == d.enemy) & bl["tick"].between(d.seen_tick - int(2 * tps), d.seen_tick + int(0.3 * tps))
                     & (bl["duration"] >= 0.7)]
            util = any(view.team_of(a, d.seen_tick) == view.team_of(view.player, d.seen_tick) for a in hit["attacker"])
        if not util and he is not None and len(he):
            util = bool(len(he[(he["victim"] == d.enemy) & he["tick"].between(d.seen_tick - int(2 * tps), d.seen_tick)]))
        d.peek_support = ("utility" if util else "duo" if mates else "last alive" if not alive_mates else "dry solo")

        # was he watching you? angle between his view and the line to you; wide = caught off guard (timing)
        d.enemy_aim_deg = None
        try:
            ex, ey, eyaw = pos.loc[(d.enemy, int(T[i]))]
            to_me = np.degrees(np.arctan2(y[i] - ey, x[i] - ex))
            d.enemy_aim_deg = round(float(abs((eyaw - to_me + 180) % 360 - 180)), 1)
        except (KeyError, ValueError, TypeError):
            pass
        try:
            j = view.idx(d.seen_tick - int(0.1 * tps))
            ex0, ey0, _ = pos.loc[(d.enemy, int(T[j]))]
            ex1, ey1, _ = pos.loc[(d.enemy, int(T[i]))]
            d.enemy_speed = round(float(np.hypot(ex1 - ex0, ey1 - ey0) / max(1, T[i] - T[j]) * tps), 1)
        except (KeyError, ValueError, TypeError):
            d.enemy_speed = None
        off_guard = d.enemy_aim_deg is not None and d.enemy_aim_deg > OFF_GUARD_DEG

        # checks
        flags = []
        if kind != "hold" and d.first_shot_tick is not None and not crouched_shot and sp[shot_i] > thr:
            flags.append("shot moving")
        if kind == "wide swing" and d.other_enemies_visible > 0:
            flags.append("wide into 2+")
        enemy_w = ""
        if wpn is not None:
            try:
                enemy_w = weapon_key(str(wpn.loc[(d.enemy, int(T[i]))]))
            except KeyError:
                pass
        d.enemy_weapon = enemy_w
        if kind == "short strafe" and enemy_w == "awp":
            flags.append("short into AWP")
        if kind == "jump peek" and d.first_shot_tick is not None and weapon_key(w) not in SPRAY_SMG:
            flags.append("jump shooting")
        if kind not in ("hold", "jiggle", "jump peek") and d.peek_support == "dry solo" and not off_guard:
            flags.append("dry solo")
        d.peek_flags = flags


def summary(duels) -> dict:
    """Per peek type: how often, won, counter-strafed, supported; and the situation checks."""
    dec = [d for d in duels if d.outcome in ("kill", "died") and getattr(d, "peek", None)]
    rate = lambda xs: (sum(xs) / len(xs)) if xs else None
    by = {}
    for t in TYPES:
        ds = [d for d in dec if d.peek == t]
        if not ds:
            continue
        shot = [d for d in ds if d.first_shot_tick is not None and t != "hold"]
        by[t] = dict(n=len(ds), won=rate([d.outcome == "kill" for d in ds]),
                     stopped=rate(["shot moving" not in d.peek_flags for d in shot]),
                     supported=rate([d.peek_support in ("duo", "utility") for d in ds]) if t != "hold" else None)
    checks = {}
    for f in ("wide into 2+", "short into AWP", "jump shooting", "shot moving", "dry solo"):
        ds = [d for d in dec if f in d.peek_flags]
        if ds:
            checks[f] = dict(n=len(ds), won=rate([d.outcome == "kill" for d in ds]),
                             ticks=[(d.seen_tick, d.outcome == "kill") for d in
                                       sorted(ds, key=lambda d: d.outcome == "kill")][:8])
    peeks = [d for d in dec if d.peek != "hold"]
    sup = {k: [d for d in peeks if d.peek_support == k] for k in ("dry solo", "duo", "utility", "last alive")}
    og = [d for d in peeks if (getattr(d, "enemy_aim_deg", None) or 0) > OFF_GUARD_DEG]
    return dict(types=by, checks=checks, n_peeks=len(peeks),
                off_guard=dict(n=len(og), won=rate([d.outcome == "kill" for d in og])),
                support={k: dict(n=len(v), won=rate([d.outcome == "kill" for d in v])) for k, v in sup.items() if v})
