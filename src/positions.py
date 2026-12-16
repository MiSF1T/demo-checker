"""Where a player stands and how they play it, from replay data: per-round records, grouped by callout.

Used to compare you with a pro on the same map ("play like them on CT"). Works on the replay format the
reports save (radar pixels, sampled every `step` ticks), so your old reports and a freshly analysed pro demo
go through the same code.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

CELL = 16                 # radar px per grid cell for callout lookup
SETUP_S = 20              # where you are this long after the freeze ends = your spot for the round
TRADE_S = 5.0
MOVE_S = 3.0              # repositioned = moved this far (u) within MOVE_S after your first kill
MOVE_U = 220
CT, T = 3, 2


# ----------------------------------------------------------------------------- callout grid

def place_grid(pairs) -> dict:
    """[(px, py, place)] -> {"cell": CELL, "g": {"cx,cy": place}} by majority per cell."""
    votes = defaultdict(Counter)
    for x, y, pl in pairs:
        if pl and x is not None and y is not None and not (math.isnan(x) or math.isnan(y)):
            votes[(int(x // CELL), int(y // CELL))][str(pl)] += 1
    return {"cell": CELL, "g": {f"{cx},{cy}": c.most_common(1)[0][0] for (cx, cy), c in votes.items()}}


def grid_from_ticks(ticks, place_track, radar) -> dict:
    """Callout grid from a parsed demo: every sampled player position with its in-game place name."""
    from radar import to_pixel
    if place_track is None or not len(place_track) or radar is None:
        return {"cell": CELL, "g": {}}
    pos = ticks[["tick", "steamid", "X", "Y"]]
    df = place_track.merge(pos, on=["tick", "steamid"], how="inner")
    pairs = []
    for x, y, pl in zip(df["X"].to_numpy(float), df["Y"].to_numpy(float), df["place"]):
        px, py = to_pixel(radar, x, y)
        pairs.append((px, py, pl))
    return place_grid(pairs)


def pairs_from_report(stats: dict, replay: dict) -> list:
    """(px, py, place) from a saved report: the tactics fight list names the callout of both players in each
    of your squad's kills and deaths; the replay has where they stood."""
    tac = (stats or {}).get("tactics") or {}
    names = {str(k): v for k, v in (tac.get("names") or {}).items()}
    idx = {p.get("name"): i for i, p in enumerate(replay.get("players") or [])}
    rounds_ = {r["n"]: r for r in replay.get("rounds") or []}
    seq = defaultdict(list)
    for d in tac.get("duels") or []:
        seq[(d.get("r"), str(d.get("sid")))].append(d)
    out = []
    for (rn, sid), ds in seq.items():
        r, i = rounds_.get(rn), idx.get(names.get(sid))
        if not r or i is None:
            continue
        ev = sorted((k for k in r.get("kills") or [] if k.get("a") == i or k.get("v") == i), key=lambda k: k["tick"])
        ev = [k for k in ev if k.get("a") != k.get("v")]
        for d, k in zip(ds, ev):
            mine_k = k.get("a") == i
            if (d.get("res") == "k") != mine_k:
                break                                   # out of step: stop for this player/round
            me_p, en_p = (k.get("ap"), k.get("vp")) if mine_k else (k.get("vp"), k.get("ap"))
            if me_p and d.get("me"):
                out.append((me_p[0], me_p[1], d["me"]))
            if en_p and d.get("en"):
                out.append((en_p[0], en_p[1], d["en"]))
    return out


def merge_grids(*grids) -> dict:
    """First grid wins per cell (put the densest first)."""
    g = {}
    for x in grids:
        for k, v in ((x or {}).get("g") or {}).items():
            g.setdefault(k, v)
    return {"cell": CELL, "g": g}


def place_at(grid: dict | None, p) -> str | None:
    if not grid or not grid.get("g") or p is None:
        return None
    c = grid.get("cell", CELL)
    cx, cy = int(p[0] // c), int(p[1] // c)
    g = grid["g"]
    for r in range(0, 4):                         # nearest labelled cell, up to 3 cells away
        best = None
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if max(abs(dx), abs(dy)) != r:
                    continue
                v = g.get(f"{cx + dx},{cy + dy}")
                if v and (best is None or dx * dx + dy * dy < best[0]):
                    best = (dx * dx + dy * dy, v)
        if best:
            return best[1]
    return None


def convert(p, src: dict | None, dst: dict | None):
    """Radar px between two radar transforms of the same map (they're usually identical)."""
    if p is None or not src or not dst or all(src.get(k) == dst.get(k) for k in ("pos_x", "pos_y", "scale", "width")):
        return p
    ks, kd = src.get("width", 1024) / 1024.0, dst.get("width", 1024) / 1024.0
    wx = p[0] / ks * src["scale"] + src["pos_x"]
    wy = src["pos_y"] - p[1] / ks * src["scale"]
    return [(wx - dst["pos_x"]) / dst["scale"] * kd, (dst["pos_y"] - wy) / dst["scale"] * kd]


# ----------------------------------------------------------------------------- per-round records

def _me(replay):
    return next((i for i, p in enumerate(replay.get("players") or []) if p.get("me")), None)


def _at(pl, r, tick):
    """(x, y, alive) of a player at a tick, from the sampled track."""
    if not pl or not pl.get("x"):
        return None
    j = max(0, min(len(pl["x"]) - 1, int((tick - r["t0"]) // max(1, r["step"]))))
    alive = (pl.get("l") or "1" * len(pl["x"]))
    return pl["x"][j], pl["y"][j], (alive[j] == "1") if j < len(alive) else True


def rounds(replay: dict, grid: dict | None = None, me: int | None = None, radar_to: dict | None = None) -> list[dict]:
    """One record per round you were alive at the start: spot, callout, first fight, death, trade, utility, moving."""
    me = _me(replay) if me is None else me
    if me is None:
        return []
    tps = float(replay.get("tickrate") or 64)
    radar = replay.get("radar") or {}
    scale = float(radar.get("scale") or 5.0) * 1024.0 / float(radar.get("width") or 1024)
    out = []
    for r in replay.get("rounds") or []:
        team = {p["i"]: p.get("t") for p in r.get("players") or []}
        pl = next((p for p in r.get("players") or [] if p.get("i") == me), None)
        side = team.get(me)
        if not pl or side not in (CT, T):
            continue
        fe = r.get("freeze_end") or r["t0"]
        st = _at(pl, r, fe + SETUP_S * tps)
        kills = sorted((k for k in r.get("kills") or [] if k.get("v") is not None), key=lambda k: k["tick"])
        died = next((k for k in kills if k["v"] == me), None)
        if died and died["tick"] < fe + SETUP_S * tps:          # died before the setup moment: spot = where you died
            spot = died.get("vp")
        elif st and st[2]:
            spot = [st[0], st[1]]
        else:
            continue
        mine = [k for k in kills if (k.get("a") == me or k["v"] == me) and team.get(k.get("a")) != team.get(k["v"])]
        ff = mine[0] if mine else None
        first = None
        if ff:
            ap, vp = ff.get("ap"), ff.get("vp")
            dist = math.dist(ap, vp) * scale if ap and vp else None
            mine_p = ap if ff.get("a") == me else vp
            first = dict(s=round((ff["tick"] - fe) / tps, 1), won=ff.get("a") == me, dist=round(dist) if dist else None,
                         p=convert(mine_p, radar, radar_to) if mine_p else None)
        k_n = sum(1 for k in kills if k.get("a") == me and team.get(k["v"]) != side)
        traded = False
        if died and died.get("a") is not None:
            traded = any(k.get("v") == died["a"] and team.get(k.get("a")) == side and 0 <= k["tick"] - died["tick"] <= TRADE_S * tps
                         for k in kills)
        team_deaths = [k for k in kills if team.get(k["v"]) == side]
        died_first = bool(died and team_deaths and team_deaths[0] is died)
        until = ff["tick"] if ff else (died["tick"] if died else r.get("end") or r.get("t1") or 1e18)
        nades = [n for n in r.get("nades") or [] if n.get("me") and n.get("t", 0) <= until]
        moved = None
        fk = next((k for k in kills if k.get("a") == me and team.get(k["v"]) != side), None)
        if fk:
            a0 = _at(pl, r, fk["tick"])
            a1 = _at(pl, r, fk["tick"] + MOVE_S * tps)
            if a0 and a1 and a1[2]:
                moved = math.dist(a0[:2], a1[:2]) * scale >= MOVE_U
        sp = convert(spot, radar, radar_to)
        out.append(dict(round=r["n"], tick=int((ff or died or {}).get("tick") or fe + SETUP_S * tps), side="CT" if side == CT else "T", p=[round(sp[0], 1), round(sp[1], 1)],
                        place=place_at(grid, sp), kills=k_n, died=bool(died),
                        death_s=round((died["tick"] - fe) / tps, 1) if died else None,
                        died_first=died_first, traded=traded, first=first,
                        nades=dict(Counter(n.get("k") for n in nades)), moved=moved))
    return out


# ----------------------------------------------------------------------------- per callout

def _rate(xs):
    xs = [x for x in xs if x is not None]
    return (sum(1 for x in xs if x) / len(xs)) if xs else None


def _med(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def site_centres(grid: dict | None) -> dict:
    """{'A': (px, py), 'B': ...} from the grid cells named as a bombsite."""
    c = (grid or {}).get("cell", CELL)
    acc = defaultdict(list)
    for k, v in ((grid or {}).get("g") or {}).items():
        lv = str(v).lower().replace("bombsite", "").replace("site", "").strip()
        if lv in ("a", "b"):
            x, y = (int(t) for t in k.split(","))
            acc[lv.upper()].append(((x + .5) * c, (y + .5) * c))
    return {s: (sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)) for s, ps in acc.items() if len(ps) >= 2}


SITE_U = 1100             # within this of a bombsite = playing that site; otherwise mid


def area(p, centres: dict, scale: float) -> str:
    if not centres:
        return "?"
    s, d = min(((k, math.dist(p, c) * scale) for k, c in centres.items()), key=lambda t: t[1])
    return s if d <= SITE_U else "Mid"


def by_place(recs: list[dict], side="CT", key="place") -> dict:
    """callout (or area) -> numbers for that spot."""
    g = defaultdict(list)
    for r in recs:
        if r["side"] == side and r.get(key):
            g[r[key]].append(r)
    out = {}
    for pl, rs in g.items():
        n = len(rs)
        fights = [r["first"] for r in rs if r["first"]]
        out[pl] = dict(
            n=n, rounds=rs,
            survived=sum(1 for r in rs if not r["died"]) / n,
            kills=sum(r["kills"] for r in rs), deaths=sum(1 for r in rs if r["died"]),
            died_first=sum(1 for r in rs if r["died_first"]) / n,
            traded=_rate([r["traded"] for r in rs if r["died"]]),
            fight_won=_rate([f["won"] for f in fights]), fights=len(fights),
            dist=_med([f["dist"] for f in fights]),
            fight_s=_med([f["s"] for f in fights]),
            util=sum(1 for r in rs if r["nades"]) / n,
            nades=sum((Counter(r["nades"]) for r in rs), Counter()),
            moved=_rate([r["moved"] for r in rs]),
            centre=[sum(r["p"][0] for r in rs) / n, sum(r["p"][1] for r in rs) / n],
            places=Counter(r.get("place") or "?" for r in rs),
        )
    return out


def advice(pro: dict, you: dict | None, pro_name: str, scale: float) -> list[str]:
    """What the pro does in this spot that you don't: short, concrete lines."""
    tips = []
    if not you:
        tips.append(f"You didn't play here. {pro_name}'s numbers below show how it's played.")
    if you:
        d = math.dist(pro["centre"], you["centre"]) * scale
        if d >= 250:
            tips.append(f"Different spot: you stand about {d:.0f} u from where {pro_name} holds (see the map).")
        if pro["dist"] and you["dist"] and pro["dist"] >= you["dist"] * 1.3 and pro["dist"] - you["dist"] >= 250:
            tips.append(f"Hold from further back: {pro_name}'s first fights here are at ~{pro['dist']:.0f} u, yours at ~{you['dist']:.0f} u. "
                        "Distance gives you time to react and lets teammates trade.")
        if pro["util"] >= 0.5 and you["util"] <= pro["util"] - 0.3:
            nd = ", ".join(f"{k} ×{v}" for k, v in pro["nades"].most_common(3))
            tips.append(f"Use utility before the fight: {pro_name} threw something before the first contact in {pro['util'] * 100:.0f}% of rounds "
                        f"({nd}); you in {you['util'] * 100:.0f}%.")
        if pro["moved"] is not None and pro["moved"] >= 0.5 and (you["moved"] or 0) <= pro["moved"] - 0.3:
            tips.append(f"Move after a kill: {pro_name} changed position within {MOVE_S:.0f} s of a kill {pro['moved'] * 100:.0f}% of the time, "
                        f"you {(you['moved'] or 0) * 100:.0f}%. The next opponent pre-aims where the shot came from.")
        if you["died_first"] >= pro["died_first"] + 0.2:
            tips.append(f"You're the team's first death here in {you['died_first'] * 100:.0f}% of rounds ({pro_name} {pro['died_first'] * 100:.0f}%): "
                        "on CT, staying alive until help arrives matters more than the first kill.")
        if pro["traded"] is not None and you["traded"] is not None and pro["traded"] >= you["traded"] + 0.25:
            tips.append(f"Play closer to help: when {pro_name} died here they were traded {pro['traded'] * 100:.0f}% of the time, you {you['traded'] * 100:.0f}%.")
        if pro["fight_s"] and you["fight_s"] and pro["fight_s"] - you["fight_s"] >= 8:
            tips.append(f"Later contact: {pro_name}'s first fight here comes ~{pro['fight_s']:.0f} s into the round, yours ~{you['fight_s']:.0f} s. "
                        "Less early aggression, more holding for information.")
        if len(tips) == (1 if d >= 250 else 0):
            if you["survived"] >= pro["survived"] - 0.05 and (you["fight_won"] or 0) >= (pro["fight_won"] or 0) - 0.1:
                tips.append("You play this spot about as well as the pro: keep doing it.")
            else:
                tips.append(f"{pro_name} survived {pro['survived'] * 100:.0f}% of rounds here and won {(pro['fight_won'] or 0) * 100:.0f}% of first fights "
                            f"(you {you['survived'] * 100:.0f}% and {(you['fight_won'] or 0) * 100:.0f}%), with no single habit standing out in this "
                            "sample: watch their rounds below and compare where they look and when they fall back.")
    return tips
