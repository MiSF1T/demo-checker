"""HLTV-style Rating 2.0 (approximation) computed from per-round stats.

Rating 2.0 (approximation): HLTV never published it. This is the community
reverse-engineered fit (flashed.gg; also used by awpy):
  Impact     = 2.13 * KPR + 0.42 * APR - 0.41
  Rating 2.0 ≈ 0.0073*KAST% + 0.3591*KPR - 0.5329*DPR + 0.2372*Impact + 0.0032*ADR + 0.1587

Ratings 2.1 and 3.0 are not published (3.0 adds eco-adjusted sub-ratings and Round Swing,
which need HLTV's win-probability model), so they are not computed.
"""
from __future__ import annotations

from collections import Counter

import numpy as np


def ratings(per_round: list[dict]) -> dict:
    """per_round rows need: kills, assists, died, damage, kast (bool)."""
    n = len(per_round)
    if not n:
        return {}
    k = sum(r["kills"] for r in per_round)
    d = sum(1 for r in per_round if r["died"])
    a = sum(r["assists"] for r in per_round)
    dmg = sum(r["damage"] for r in per_round)
    kast = sum(1 for r in per_round if r["kast"]) / n
    mk = Counter(min(r["kills"], 5) for r in per_round)

    kpr, dpr, apr, adr = k / n, d / n, a / n, dmg / n

    impact = 2.13 * kpr + 0.42 * apr - 0.41
    r2 = 0.0073 * kast * 100 + 0.3591 * kpr - 0.5329 * dpr + 0.2372 * impact + 0.0032 * adr + 0.1587
    return dict(rating2=r2, impact=impact, kpr=kpr, dpr=dpr, apr=apr, adr=adr, kast=kast, multikills=dict(mk))


def scoreboard(view, rounds, hurts, deaths, s) -> list[dict]:
    """Ratings for every player in the match (uses the same rules as round_stats)."""
    tps = s.tickrate
    tw = int(s.trade_window_s * tps)
    deaths = deaths.sort_values("tick")
    players = [p for p in view.team.columns if view.team[p].isin([2, 3]).any()]
    rows = {p: [] for p in players}
    for r in rounds:
        st, en = r["start"], r["end"]
        rd = deaths[deaths["tick"].between(st, en)]
        rh = hurts[hurts["tick"].between(st, en)]
        for p in players:
            team = view.team_of(p, st + 1)
            if team not in (2, 3):
                continue
            enemy = np.array([view.team_of(v, t) not in (None, team) for v, t in zip(rd["victim"], rd["tick"])], dtype=bool)
            kills = int((((rd["attacker"] == p) & (rd["victim"] != p)).to_numpy() & enemy).sum())
            assists = int((rd["assister"] == p).sum()) if "assister" in rd.columns else 0
            my = rd[rd["victim"] == p]
            died, traded = len(my) > 0, False
            if died:
                t0, killer = int(my["tick"].iloc[0]), my["attacker"].iloc[0]
                av = deaths[(deaths["victim"] == killer) & deaths["tick"].between(t0 + 1, t0 + tw)]
                traded = any(view.team_of(x, t) == team for x, t in zip(av["attacker"], av["tick"]))
            h = rh[rh["attacker"] == p]
            if len(h):
                h = h[np.array([view.team_of(v, t) not in (None, team) for v, t in zip(h["victim"], h["tick"])], dtype=bool)]
            dmg = float(h.groupby("victim")["dmg"].sum().clip(upper=100).sum()) if len(h) else 0.0
            rows[p].append(dict(kills=kills, assists=assists, died=died, damage=dmg,
                                kast=kills > 0 or assists > 0 or not died or traded, team=team,
                                mate=team == view.team_of(view.player, st + 1)))
    out = []
    for p, pr in rows.items():
        if not pr:
            continue
        r = ratings(pr)
        # sides swap at half-time: someone who left in the first half keeps a first-half team, so place
        # each player by whether they were on your side in most of the rounds they played
        mine = view.team_of(view.player, int(view.ticks[-1]))
        if mine in (2, 3) and p != view.player:
            friendly = sum(x["mate"] for x in pr) * 2 > len(pr)
            last_team = mine if friendly else 5 - mine
        else:
            last_team = pr[-1]["team"]
        out.append(dict(steamid=p, name=str(view.names.get(p, p)), me=p == view.player, team=last_team,
                        kills=sum(x["kills"] for x in pr), deaths=sum(x["died"] for x in pr),
                        assists=sum(x["assists"] for x in pr), **r))
    out.sort(key=lambda x: (x["team"] != view.team_of(view.player, int(view.ticks[-1])), -x["rating2"]))
    return out


def fix_sides(m: dict, replay: dict | None) -> bool:
    """Older reports: put each scoreboard player on the side they played most rounds with you (2D replay),
    so someone who left before half-time isn't listed with the wrong team. True if anything changed."""
    sb, rp = m.get("scoreboard") or [], replay or {}
    names = [str(p.get("name") or "") for p in rp.get("players") or []]
    me_i = next((i for i, p in enumerate(rp.get("players") or []) if p.get("me")), None)
    me = next((x for x in sb if x.get("me")), None)
    if me_i is None or not me or me.get("team") not in (2, 3):
        return False
    same, seen = {}, {}
    for R in rp.get("rounds") or []:
        t = {q["i"]: q.get("t") for q in R.get("players") or []}
        if t.get(me_i) not in (2, 3):
            continue
        for i, ti in t.items():
            if i != me_i and ti in (2, 3):
                seen[i] = seen.get(i, 0) + 1
                same[i] = same.get(i, 0) + (ti == t[me_i])
    changed = False
    for x in sb:
        if x.get("me") or str(x.get("name")) not in names or names.count(str(x.get("name"))) > 1:
            continue
        i = names.index(str(x["name"]))
        if not seen.get(i):
            continue
        team = me["team"] if same.get(i, 0) * 2 > seen[i] else 5 - me["team"]
        if team != x.get("team"):
            x["team"], changed = team, True
    if changed:
        sb.sort(key=lambda x: (x["team"] != me["team"], -(x.get("rating2") or 0)))
    return changed
