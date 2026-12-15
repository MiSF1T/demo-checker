"""Opening duels (first kill of each round), from the 2D replay data: yours and your team's."""
from __future__ import annotations

TRADE_S = 5


def openings(m: dict, replay: dict) -> dict | None:
    if not replay or not replay.get("rounds"):
        return None
    me = next((i for i, p in enumerate(replay.get("players") or []) if p.get("me")), None)
    won = {r["round"]: r.get("won") for r in (m.get("rounds") or {}).get("per_round") or []}
    tps = (m.get("settings") or {}).get("tickrate") or 64
    mine, team_w, team_n = [], 0, 0
    for r in replay["rounds"]:
        team = {p["i"]: p.get("t") for p in r.get("players") or []}
        us = team.get(me)
        ks = sorted((k for k in r.get("kills") or [] if k.get("v") is not None and k.get("a") is not None
                     and team.get(k["a"]) != team.get(k["v"])), key=lambda k: k["tick"])
        if not ks or us is None:
            continue
        first = ks[0]
        n = r.get("n")
        team_n += 1
        team_w += team.get(first["a"]) == us
        if me not in (first["a"], first["v"]):
            continue
        w = first["a"] == me
        traded = None
        if not w:                               # did a teammate kill your killer within 5 s?
            traded = any(k["v"] == first["a"] and team.get(k["a"]) == us and 0 <= k["tick"] - first["tick"] <= TRADE_S * tps
                         for k in ks[1:])
        side = "T" if us == 2 else "CT"
        mine.append(dict(round=n, won=w, side=side, traded=traded, tick=first["tick"], round_won=won.get(n)))
    rate = lambda a, b: (a / b) if b else None
    wins = [o for o in mine if o["won"]]
    losses = [o for o in mine if not o["won"]]
    by_side = {s: (sum(o["won"] for o in mine if o["side"] == s), sum(o["side"] == s for o in mine)) for s in ("T", "CT")}
    return dict(list=mine, n=len(mine), w=len(wins), rounds=team_n, share=rate(len(mine), team_n),
                win=rate(len(wins), len(mine)), by_side=by_side,
                traded=(sum(bool(o["traded"]) for o in losses), len(losses)),
                after_win=(sum(bool(o["round_won"]) for o in wins), len(wins)),
                after_loss=(sum(bool(o["round_won"]) for o in losses), len(losses)),
                team=(team_w, team_n))
