"""How you play under pressure vs normal: sprays, first bullet, duels, peeks.

Situations, from the round state when the spray or duel started (2D replay data):
  outnumbered   your team had fewer players alive (not last alive)
  clutch        you were last alive against 1+
  late & close  round 18+ with the score within 2, or match point
  normal        none of these
Built from saved files (shots.csv, duels, replay.json, stats.json): no re-analyse needed.
"""
from __future__ import annotations

from collections import defaultdict

SITUATIONS = [("normal", "Normal"), ("outnumbered", "Outnumbered"), ("clutch", "Clutch (last alive)"),
              ("late", "Late & close / match point"), ("any", "Any pressure")]
SPRAY_CLASSES = ("rifle", "smg", "lmg", "machinegun")


def _states(m: dict, replay: dict):
    """-> function(tick) -> set of situations (empty = normal), or None outside a round."""
    if not replay or not replay.get("rounds"):
        return None
    me = next((i for i, p in enumerate(replay.get("players") or []) if p.get("me")), None)
    wins = [r.get("won") for r in (m.get("rounds") or {}).get("per_round") or []]
    us, them = [0], [0]
    for w in wins:
        us.append(us[-1] + bool(w))
        them.append(them[-1] + (not w))
    rounds = replay["rounds"]
    tps = (m.get("settings") or {}).get("tickrate") or 64

    def at(tick):
        for k, r in enumerate(rounds):
            end = rounds[k + 1]["t0"] if k + 1 < len(rounds) else 10 ** 12
            if r["t0"] - 20 * tps <= tick < end:
                team = {p["i"]: p.get("t") for p in r.get("players") or []}
                mine = team.get(me)
                if mine is None:
                    return None
                dead = {x["v"] for x in r.get("kills") or [] if x.get("v") is not None and x["tick"] < tick}
                ours = sum(1 for i, t in team.items() if t == mine and i not in dead)
                theirs = sum(1 for i, t in team.items() if t != mine and i not in dead)
                n = r.get("n", k + 1)
                s = set()
                if ours == 1 and theirs >= 1:
                    s.add("clutch")
                elif ours < theirs:
                    s.add("outnumbered")
                if n - 1 < len(us):
                    a, b = us[n - 1], them[n - 1]
                    if (n >= 18 and abs(a - b) <= 2) or max(a, b) >= 12:
                        s.add("late")
                return s
        return None
    return at


def counts(m: dict, duels, shots, replay) -> dict | None:
    """Raw counts per situation (summed over matches in the progress report)."""
    at = _states(m, replay)
    if at is None:
        return None
    c = defaultdict(lambda: defaultdict(float))
    if shots is not None and len(shots):
        sh = shots[shots["class"].isin(SPRAY_CLASSES)] if "class" in shots.columns else shots
        for _, g in sh.groupby("burst"):
            if "spotted" in g.columns and not g["spotted"].any():
                continue                                  # spam / wallbangs: not a fight
            s = at(int(g["tick"].iloc[0]))
            if s is None:
                continue
            for k in (s | {"any"} if s else {"normal"}):
                x = c[k]
                x["sprays"] += 1
                x["long"] += len(g) >= 8
                x["bullets"] += len(g)
                x["hits"] += int(g["hit"].sum())
                x["fb_hit"] += bool(g["hit"].iloc[0])
                x["fb_mov"] += bool(g["moving"].iloc[0]) if "moving" in g.columns else 0
    for d in duels:
        if d.outcome not in ("kill", "died"):
            continue
        s = at(d.seen_tick)
        if s is None:
            continue
        for k in (s | {"any"} if s else {"normal"}):
            x = c[k]
            x["duels"] += 1
            x["won"] += d.outcome == "kill"
            if d.peeking:
                x["peeks"] += 1
                x["peeks_won"] += d.outcome == "kill"
    return {k: dict(v) for k, v in c.items()}


def merge(many) -> dict:
    out = defaultdict(lambda: defaultdict(float))
    for c in many:
        for k, v in (c or {}).items():
            for kk, n in v.items():
                out[k][kk] += n
    return {k: dict(v) for k, v in out.items()}


def rows(c: dict) -> list[dict]:
    """Rates per situation for display."""
    r = lambda a, b: (a / b) if b else None
    out = []
    for key, label in SITUATIONS:
        x = c.get(key) or {}
        out.append(dict(key=key, label=label, sprays=int(x.get("sprays", 0)), duels=int(x.get("duels", 0)),
                        long=r(x.get("long", 0), x.get("sprays", 0)), per=r(x.get("bullets", 0), x.get("sprays", 0)),
                        hit=r(x.get("hits", 0), x.get("bullets", 0)), fb=r(x.get("fb_hit", 0), x.get("sprays", 0)),
                        mov=r(x.get("fb_mov", 0), x.get("sprays", 0)), won=r(x.get("won", 0), x.get("duels", 0)),
                        peeks=int(x.get("peeks", 0)), peek_won=r(x.get("peeks_won", 0), x.get("peeks", 0))))
    return out


def notes(c: dict, min_n: int = 8) -> list[str]:
    """Plain findings where the gap is clear enough."""
    rs = {x["key"]: x for x in rows(c)}
    n = rs["normal"]
    out = []
    pr = rs["any"]
    if pr["sprays"] >= min_n and n["sprays"] >= min_n and pr["long"] is not None and n["long"] is not None:
        if pr["long"] >= n["long"] + .06:
            out.append(f"You spray longer under pressure: {pr['long'] * 100:.0f}% of sprays run 8+ bullets "
                       f"(normal {n['long'] * 100:.0f}%). Reset your grip in freeze time and plan a 3–5 bullet burst.")
        if pr["hit"] is not None and n["hit"] is not None and pr["hit"] <= n["hit"] - .05:
            out.append(f"Bullets hit less under pressure: {pr['hit'] * 100:.0f}% vs {n['hit'] * 100:.0f}% normally.")
    for key in ("late", "clutch", "outnumbered"):
        x = rs[key]
        peek_note = (x["peeks"] >= min_n and n["peeks"] >= min_n and x["peek_won"] is not None
                     and n["peek_won"] is not None and x["peek_won"] <= n["peek_won"] - .1)
        if peek_note:
            out.append(f"Peeks go wrong when it's {x['label'].lower()}: {x['peek_won'] * 100:.0f}% won vs "
                       f"{n['peek_won'] * 100:.0f}% normally. Make them come to you: hold, delay with utility, "
                       f"peek only with a flash or a teammate.")
        if x["duels"] >= min_n and n["duels"] >= min_n and x["won"] is not None and n["won"] is not None \
                and x["won"] <= n["won"] - .1 and not peek_note:
            out.append(f"Duels drop when it's {x['label'].lower()}: {x['won'] * 100:.0f}% won vs {n['won'] * 100:.0f}%.")
    return out
