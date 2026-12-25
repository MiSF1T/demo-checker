"""Per-match coaching: the few things that decided your game, against your own usual.

"Usual" = median of your previous reports (same player, earlier matches, up to 15) in the results folder.
Each point needs enough events in this match and a clear gap, so a quiet match says little.
"""
from __future__ import annotations

import json
import math
import statistics as st
from pathlib import Path

LIMIT = 15


def _med(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


def death_ticks(m: dict) -> list[int]:
    by = (((m.get("utility") or {}).get("economy") or {}).get("by_death")) or []
    return [d["tick"] for d in by if d.get("tick") is not None]


def no_fight(m: dict, duels, tps: float = 64.0) -> tuple[int, int, list[int]]:
    """Deaths with no duel against anyone in the 5 s before: you never got a fight."""
    died = [d.seen_tick for d in duels if d.outcome == "died"]
    ts = death_ticks(m)
    miss = [t for t in ts if not any(t - 5 * tps <= s <= t for s in died)]
    return len(miss), len(ts), miss


def _me_index(replay):
    for i, p in enumerate(replay.get("players") or []):
        if p.get("me"):
            return i
    return None


def facing(replay, ticks: list[int]) -> int:
    """How many of these deaths you were looking within 45° of the killer (caught, not flanked)."""
    if not replay:
        return 0
    me = _me_index(replay)
    n = 0
    for r in replay.get("rounds") or []:
        pl = next((p for p in r.get("players") or [] if p.get("i") == me), None)
        if not pl or not pl.get("a"):
            continue
        for k in r.get("kills") or []:
            if k.get("v") != me or k.get("a") is None or not any(abs(k["tick"] - t) <= 4 for t in ticks):
                continue
            j = min(len(pl["a"]) - 1, max(0, (k["tick"] - r["t0"]) // r["step"] - 2))
            ang = math.degrees(math.atan2(-(k["ap"][1] - k["vp"][1]), k["ap"][0] - k["vp"][0]))   # radar y points down
            n += abs((pl["a"][j] - ang + 180) % 360 - 180) <= 45
    return n


def first_deaths(replay) -> tuple[int, int, list[int]]:
    """Rounds where you were your team's first death."""
    if not replay:
        return 0, 0, []
    me = _me_index(replay)
    n, rounds, ticks = 0, 0, []
    for r in replay.get("rounds") or []:
        team = {p["i"]: p.get("t") for p in r.get("players") or []}
        mine = team.get(me)
        ks = sorted((k for k in r.get("kills") or [] if k.get("v") is not None and team.get(k["v"]) == mine),
                    key=lambda k: k["tick"])
        rounds += 1
        if ks and ks[0]["v"] == me:
            n += 1
            ticks.append(ks[0]["tick"])
    return n, rounds, ticks


def metrics(m: dict, duels) -> dict:
    a, rx, cp, du, rs = (m.get("accuracy") or {}, m.get("reaction") or {}, m.get("placement") or {},
                         m.get("duels") or {}, m.get("rounds") or {})
    ec = ((m.get("utility") or {}).get("economy") or {})
    nf, nd, _ = no_fight(m, duels)
    hold = du.get("hold") or {}
    return dict(
        mov1=a.get("moving_first_bullet_rate"), cp=cp.get("median_deg"),
        on2shot=(rx.get("on_to_shot_ms") or {}).get("median"),
        hold_win=hold.get("rate") if (hold.get("n") or 0) >= 4 else None,
        unused=(ec["deaths_with_unused"] / rs["deaths"]) if rs.get("deaths") and ec.get("deaths_with_unused") is not None else None,
        nofight=(nf / nd) if nd else None, kpr=(rs["kills"] / rs["rounds"]) if rs.get("rounds") else None,
        adr=rs.get("adr"), traded=rs.get("traded_death_rate"),
    )


def baseline(folder: Path | None, m: dict) -> dict | None:
    """Your usual: medians over your previous matches in the same results folder."""
    if not folder:
        return None
    root = Path(folder).parent
    if root.name == "players":          # a squad-mate's report: their history isn't kept
        return None
    me, when = m.get("player"), (m.get("match") or {}).get("time") or ""
    rows = []
    try:
        from analysis import load_duels
    except Exception:
        return None
    for f in root.glob("*/stats.json"):
        if f.parent == Path(folder):
            continue
        try:
            o = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        t = (o.get("match") or {}).get("time") or ""
        if o.get("player") != me or not t or (when and t >= when):
            continue
        d = f.parent / "duels.csv"
        try:
            rows.append((t, metrics(o, load_duels(d) if d.exists() else [])))
        except Exception:
            continue
    rows = [r for _, r in sorted(rows, key=lambda x: x[0])[-LIMIT:]]
    if len(rows) < 3:
        return None
    out = {k: _med([r[k] for r in rows]) for k in rows[0]}
    out["n"] = len(rows)
    return out


LOBBY_GAP = 2500                     # CS Rating: one team averaging this much higher is a much stronger lobby
LOBBY_AIM = ("Losing the angles you hold", "Slow to click", "Crosshair off the head", "Lost every opening duel",
             "First of your team to die")       # these drop against better players: context, not a slump


def lobby(m: dict) -> dict | None:
    """Average Premier CS Rating (before the match) of your team and theirs; None without ratings for both."""
    rk, sb = m.get("ranks") or {}, m.get("scoreboard") or []
    me = next((x for x in sb if x.get("me")), None)
    if not me:
        return None
    vals = {True: [], False: []}
    for x in sb:
        r = rk.get(str(x.get("steamid"))) or {}
        if r.get("kind") == "premier" and r.get("before"):
            vals[x.get("team") == me.get("team")].append(r["before"])
    if len(vals[True]) < 2 or len(vals[False]) < 2:
        return None
    us, them = sum(vals[True]) / len(vals[True]), sum(vals[False]) / len(vals[False])
    return dict(us=round(us), them=round(them), gap=round(them - us), n_us=len(vals[True]), n_them=len(vals[False]),
                tough=them - us >= LOBBY_GAP, easy=us - them >= LOBBY_GAP)


def _pct(v):
    return "—" if v is None else f"{v * 100:.0f}%"


def coach(m: dict, duels, replay=None, base: dict | None = None) -> dict:
    """fixes (most important first, at most 3) and strengths (at most 2) for this match."""
    cur = metrics(m, duels)
    b = base or {}
    rs = m.get("rounds") or {}
    def usual(k, f=_pct, worse_if_higher=True):
        if b.get(k) is None or cur.get(k) is None:
            return ""
        gap = (cur[k] - b[k]) if worse_if_higher else (b[k] - cur[k])
        tag = (" (worse than usual)" if gap > .08 * (100 if k == "on2shot" else 1)
               else " (about your usual: a habit, not a one-off)" if gap > -.08 * (100 if k == "on2shot" else 1) else "")
        return f" · your usual {f(b[k])}{tag}"
    fixes, good = [], []

    nf, nd, nf_ticks = no_fight(m, duels)
    if nd >= 5 and cur["nofight"] is not None and cur["nofight"] >= .4:
        fc = facing(replay, nf_ticks)
        seen = f"; in {fc} of them you were looking towards the opponent" if replay and fc else ""
        fixes.append(dict(score=cur["nofight"] + .1, title="Dying without a fight",
                          evidence=f"{nf} of {nd} deaths came with no duel: you never got a shot at the opponent{seen}{usual('nofight')}.",
                          advice="That's position, not aim. Hold spots only one angle can see, stand where a teammate "
                                 "can trade, and change spot after you've been seen or got a kill.",
                          ticks=nf_ticks[:8]))
    fd, rounds, fd_ticks = first_deaths(replay)
    if rounds >= 10 and fd >= max(4, .3 * rounds):
        fixes.append(dict(score=fd / rounds + .05, title="First of your team to die",
                          evidence=f"You were your team's first death in {fd} of {rounds} rounds (an even share is about {rounds // 5}).",
                          advice="Don't take first contact dry. Let the entry happen with a flash, or play second "
                                 "so your death can be traded.", ticks=fd_ticks[:8]))
    if cur["mov1"] is not None and cur["mov1"] >= max(.35, (b.get("mov1") or 0) + .08):
        mv = [d.seen_tick for d in duels if "shot moving" in (d.peek_flags or [])]
        fixes.append(dict(score=cur["mov1"], title="First bullet while moving",
                          evidence=f"{_pct(cur['mov1'])} of your first bullets left while moving{usual('mov1')}.",
                          advice="Stop, then click. Deathmatch with one rule: every kill counter-strafed.", ticks=mv[:8]))
    ec = ((m.get("utility") or {}).get("economy") or {})
    if rs.get("deaths", 0) >= 5 and cur["unused"] is not None and cur["unused"] >= .4:
        ut = [d["tick"] for d in ec.get("by_death") or [] if d.get("value")]
        fixes.append(dict(score=cur["unused"] - .05, title="Grenades left unthrown",
                          evidence=f"{ec['deaths_with_unused']} of {rs['deaths']} deaths with grenades still on you "
                                   f"(${ec.get('unused_value', 0):,}){usual('unused')}.",
                          advice="Before a fight you might lose, throw them: flash the angle, molly the corner, HE the stack.",
                          ticks=ut[:8]))
    if cur["hold_win"] is not None and b.get("hold_win") is not None and cur["hold_win"] <= b["hold_win"] - .15:
        hold = m["duels"]["hold"]
        fixes.append(dict(score=b["hold_win"] - cur["hold_win"] + .2, title="Losing the angles you hold",
                          evidence=f"Holding, you won {hold['wins']} of {hold['n']} ({_pct(cur['hold_win'])}){usual('hold_win', worse_if_higher=False)}.",
                          advice="You're being swung on predictable spots: hold off-angles, jiggle instead of standing still, "
                                 "and fall back after the first contact.", ticks=[]))
    if cur["on2shot"] is not None and cur["on2shot"] >= max(120, (b.get("on2shot") or 0) + 40):
        hs = [d.seen_tick for d in duels if "hesitation" in d.flags or "FREEZE" in d.flags]
        fixes.append(dict(score=.35, title="Slow to click",
                          evidence=f"{cur['on2shot']:.0f} ms from on target to the shot"
                                   f"{usual('on2shot', lambda v: f'{v:.0f} ms')}.",
                          advice="When the crosshair is on the opponent, click: the aim is already there.", ticks=hs[:8]))
    if cur["cp"] is not None and b.get("cp") is not None and cur["cp"] >= max(4.0, b["cp"] + 1.0):
        fixes.append(dict(score=.3, title="Crosshair off the head",
                          evidence=f"Median {cur['cp']:.1f}° from the opponent's head when they appeared · your usual {b['cp']:.1f}°.",
                          advice="Walk with the crosshair at head height on the next corner you'll clear.", ticks=[]))
    if rs.get("opening_attempts", 0) >= 3 and rs.get("opening_wins", 0) == 0:
        fixes.append(dict(score=.3, title="Lost every opening duel",
                          evidence=f"0 of {rs['opening_attempts']} first kills of the round.",
                          advice="Early fights decide rounds: take them with a flash or a teammate, or let someone else open.",
                          ticks=[o["tick"] for o in rs.get("openings") or [] if not o.get("won")][:8]))
    try:
        import peeks
        ch = peeks.summary(duels)["checks"]
        bad = [(k, v) for k, v in ch.items() if k not in ("shot moving",) and v["n"] >= 3 and (v["won"] or 0) <= .4]
        if bad:
            k, v = max(bad, key=lambda kv: kv[1]["n"])
            from report_html import PEEK_CHECKS
            fixes.append(dict(score=.25, title=PEEK_CHECKS[k][0], evidence=f"{v['n']} times, won {_pct(v['won'])}.",
                              advice=PEEK_CHECKS[k][1], ticks=[t for t, _ in v["ticks"]]))
    except Exception:
        pass

    # strengths
    du = m.get("duels") or {}
    if cur["cp"] is not None and cur["cp"] <= min(2.8, (b.get("cp") or 99) - .4):
        good.append(dict(title="Crosshair placement", evidence=f"{cur['cp']:.1f}° from the head when the opponent appeared"
                                                               + (f" · your usual {b['cp']:.1f}°." if b.get('cp') is not None else ".")))
    if rs.get("opening_attempts", 0) >= 3 and rs.get("opening_wins", 0) / rs["opening_attempts"] >= .67:
        good.append(dict(title="Opening duels", evidence=f"{rs['opening_wins']} of {rs['opening_attempts']} first kills won."))
    ov = du.get("overall") or {}
    if (ov.get("n") or 0) >= 10 and (ov.get("rate") or 0) >= .6:
        good.append(dict(title="Duels", evidence=f"{ov['wins']} of {ov['n']} won ({_pct(ov['rate'])})."))
    if cur["hold_win"] is not None and cur["hold_win"] >= .65 and (du["hold"]["n"] >= 6):
        good.append(dict(title="Holding angles", evidence=f"{du['hold']['wins']} of {du['hold']['n']} won · your usual {_pct(b.get('hold_win'))}." if b.get('hold_win') is not None else f"{du['hold']['wins']} of {du['hold']['n']} won."))
    if cur["on2shot"] is not None and cur["on2shot"] <= 70:
        good.append(dict(title="Click timing", evidence=f"{cur['on2shot']:.0f} ms from on target to the shot."))
    if rs.get("trade_kills", 0) >= 3:
        good.append(dict(title="Trading", evidence=f"{rs['trade_kills']} trade kills: you got teammates' killers."))
    fixes.sort(key=lambda f: -f["score"])
    lb = lobby(m)
    if lb and lb["tough"]:                         # aim and duel results drop against much better players
        for f in fixes:
            if f["title"] in LOBBY_AIM:
                f["score"] -= 1
                f["evidence"] += f" · stronger lobby: expected against players averaging {lb['gap']:,} higher"
        fixes.sort(key=lambda f: -f["score"])
    return dict(fixes=fixes[:3], more=fixes[3:], good=good[:2], base_n=b.get("n"), cur=cur, lobby=lb)
