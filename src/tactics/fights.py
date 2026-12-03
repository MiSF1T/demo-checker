"""Fights and utility: which duels the squad wins, which it keeps taking dry, and pro grenades to learn for them.

duels()      per match: every kill/death of a squad member with both callouts and whether it was flashed for
fight_stats() aggregates duels (one match or a whole period)
learn_list() struggles matched against the pro playbook (flashes that blind that spot, smokes onto it),
             skipping grenades the squad already throws; the UI shows a few at a time
buy_plays()  what wins in pistol / eco / half / full buy rounds
"""
from __future__ import annotations

from collections import Counter

import numpy as np

from .rounds import callout

FLASH_S = 2.0          # enemy blinded this long before the kill = flashed for
BLIND_MIN = 0.7        # s of blindness that matters in a duel
SMOKE_S = 18
PISTOL = {1, 13}
BUY_LABEL = {"pistol": "Pistol", "eco": "Eco (low buy)", "force": "Half buy", "full": "Full buy"}


def place_fn(events):
    """(sid, tick) -> callout, from the death-tick snapshot, else the 1 Hz track (≤ 2 s old)."""
    snap, track = {}, {}
    pl = events.get("places")
    if pl is not None and len(pl):
        for t, s, p in zip(pl["tick"], pl["steamid"], pl["place"]):
            if p:
                snap[(str(s), int(t))] = callout(p)
    pt = events.get("place_track")
    if pt is not None and len(pt):
        for sid, g in pt.sort_values("tick").groupby("steamid"):
            track[str(sid)] = (g["tick"].to_numpy(), g["place"].to_numpy())

    def f(sid, tick):
        sid = str(sid)
        for t in (tick - 1, tick):
            if (sid, t) in snap:
                return snap[(sid, t)]
        a = track.get(sid)
        if a is None:
            return None
        i = np.searchsorted(a[0], tick, side="right") - 1
        return callout(a[1][i]) if i >= 0 and a[1][i] and tick - a[0][i] <= 128 else None
    return f


def duels(events, deaths, rows, team_of, members, tps) -> list[dict]:
    """One entry per kill or death of a squad member: r, side, buy, sid, res (k/d), me / en (callouts),
    sup = flash / smoke / None (enemy blinded or smoked by your team), blind = you were blinded, first = opening duel."""
    members = {str(m) for m in members}
    where = place_fn(events)
    bl = events.get("player_blind")
    if bl is not None and len(bl):
        bl = bl[bl["duration"] >= BLIND_MIN]
    by_round = {x["round"]: x for x in rows}
    starts = sorted((x["start"], x["round"]) for x in rows)
    st = np.array([s for s, _ in starts])
    out, firsts = [], set()
    d = deaths[deaths["attacker"].notna()].sort_values("tick")
    for a, v, t in zip(d["attacker"], d["victim"], d["tick"]):
        a, v, t = str(a), str(v), int(t)
        i = int(np.searchsorted(st, t, side="right")) - 1
        if i < 0:
            continue
        rno = starts[i][1]
        x = by_round[rno]
        first = rno not in firsts
        firsts.add(rno)
        ta, tv = team_of(a, t), team_of(v, t)
        if ta not in (2, 3) or tv not in (2, 3) or ta == tv:
            continue
        me = a if a in members else v if v in members else None
        if me is None:
            continue
        en = v if me == a else a
        my = ta if me == a else tv
        sup, blind = None, False
        if bl is not None and len(bl):
            w = bl[(bl["tick"] <= t) & (bl["tick"] >= t - FLASH_S * tps)]
            for att, vic in zip(w["attacker"], w["victim"]):
                if str(vic) == en and team_of(att, t) == my:
                    sup = "flash"
                if str(vic) == me and team_of(att, t) not in (my, None):
                    blind = True
        en_pl, me_pl = where(en, t), where(me, t)
        if sup is None and en_pl:
            secs = (t - x["start"]) / tps
            if any(n[0] == x["side"] and n[1] == "smoke" and n[3] == en_pl and secs - SMOKE_S <= n[4] <= secs
                   for n in (tuple(n) for n in x.get("nades") or [])):
                sup = "smoke"
        out.append(dict(r=rno, side=x["side"], buy="pistol" if rno in PISTOL else x.get("buy"), sid=me,
                        res="k" if me == a else "d", me=me_pl, en=en_pl, sup=sup, blind=blind, first=first,
                        won=x.get("won")))
    return out


def fight_stats(ds: list[dict]) -> dict:
    """Totals: flashed-for vs dry duels, fights by (side, your spot, enemy spot), dry losses by enemy spot."""
    sup = {k: [0, 0] for k in ("flash", "smoke", "dry")}
    fights, dry, opening = {}, {}, {}
    for x in ds:
        k = x["sup"] or "dry"
        sup[k][0] += 1
        sup[k][1] += x["res"] == "k"
        if x["first"]:
            o = opening.setdefault(x["side"], [0, 0])
            o[0] += 1
            o[1] += x["res"] == "k"
        if x["me"] and x["en"]:
            f = fights.setdefault((x["side"], x["me"], x["en"]), dict(k=0, d=0, dry_d=0, who=Counter()))
            f["k" if x["res"] == "k" else "d"] += 1
            f["who"][x["sid"]] += x["res"] == "k"
        if x["en"] and x["sup"] is None and x["res"] == "d":
            a = dry.setdefault((x["side"], x["en"]), dict(n=0, frm=Counter(), who=Counter(), blind=0))
            a["n"] += 1
            a["frm"][x["me"]] += 1
            a["who"][x["sid"]] += 1
            a["blind"] += x["blind"]
    for (side, me, en), f in fights.items():
        f["dry_d"] = dry.get((side, en), {}).get("frm", Counter()).get(me, 0)
    return dict(sup=sup, fights=fights, dry=dry, opening=opening)


def good_fights(st, min_n=3, n=6):
    out = [(k, f) for k, f in st["fights"].items() if f["k"] + f["d"] >= min_n and f["k"] / (f["k"] + f["d"]) >= .6]
    return sorted(out, key=lambda kv: -(kv[1]["k"] - kv[1]["d"]))[:n]


def struggles(st, min_n=2):
    """Enemy spots your squad keeps dying to without a flash or smoke, worst first."""
    out = [(k, a) for k, a in st["dry"].items() if a["n"] >= min_n]
    return sorted(out, key=lambda kv: -kv[1]["n"])


def own_throws(rows, members) -> Counter:
    """(side, kind, from, to) -> times the squad threw it."""
    members = {str(m) for m in members}
    c = Counter()
    for x in rows:
        for n in (tuple(n) for n in x.get("nades") or []):
            if str(n[5]) in members and n[2] and n[3]:
                c[(n[0], n[1], n[2], n[3])] += 1
    return c


def learn_list(st, pro_pb: dict | None, thrown: Counter, min_n=2) -> list[dict]:
    """Per struggle: the pro flash that blinds that spot and the pro smoke onto it, preferring ones thrown from where
    your players stood. known = your squad already throws it (2+ times)."""
    out = []
    pro_pb = pro_pb or {}
    for (side, en), a in struggles(st, min_n):
        frm = [p for p, _ in a["frm"].most_common() if p]
        item = dict(side=side, en=en, n=a["n"], frm=frm[:2], who=a["who"], blind=a["blind"], flash=None, smoke=None)
        for kind, table in (("flash", pro_pb.get("flash_on", {}).get(f"{side}|{en}", {})),
                            ("smoke", pro_pb.get("smoke_to", {}).get(f"{side}|{en}", {}))):
            opts = []
            for k, v in table.items():
                f, to = k.split("|")
                opts.append((f in frm, v[0], f, to, v))
            opts.sort(key=lambda o: (not o[0], -o[1]))
            for near, cnt, f, to, v in opts:
                if cnt < 2:
                    continue
                known = thrown.get((side, kind, f, to), 0) >= 2
                item[kind] = dict(frm=f, to=to, n=cnt, stat=v[1], demo=v[2] if len(v) > 2 else None,
                                  tick=v[3] if len(v) > 3 else None, known=known, near=near)
                break
        out.append(item)
    return out


def buy_plays(rows, ds) -> dict:
    """buy -> side -> dict(n, w, plan (best T plan or CT setup with its record), k, d)."""
    out = {}
    for x in rows:
        if x["won"] is None:
            continue
        b = "pistol" if x["round"] in PISTOL else x.get("buy")
        if not b:
            continue
        a = out.setdefault(b, {}).setdefault(x["side"], dict(n=0, w=0, plans={}, k=0, d=0))
        a["n"] += 1
        a["w"] += bool(x["won"])
        if x["side"] == "T":
            key = None if x["style"] == "no hit" else f'{x["style"]} {x["site"] or ""}'.strip()
        else:
            s = x.get("setup") or {}
            key = " · ".join(f"{v} {k}" for k, v in s.items() if k != "other") or None
        if key:
            p = a["plans"].setdefault(key, [0, 0])
            p[0] += 1
            p[1] += bool(x["won"])
    for x in ds:
        a = out.get(x["buy"] or "", {}).get(x["side"])
        if a:
            a["k" if x["res"] == "k" else "d"] += 1
    for sides in out.values():
        for a in sides.values():
            best = sorted(((k, p) for k, p in a["plans"].items() if p[0] >= 2), key=lambda kv: (-kv[1][1] / kv[1][0], -kv[1][0]))
            a["best"] = best[0] if best and best[0][1][1] / best[0][1][0] >= .5 else None
    return out


# ----------------------------------------------------------------------------- pro side

def pro_nades(events, grid, team_of, rounds, tps) -> list[dict]:
    """Every grenade with throw / land callouts, tick and the callouts of enemies it blinded (for pro demos)."""
    gp = events.get("grenade_paths")
    if gp is None or not len(gp):
        return []
    from .rounds import _z, det_tick, flash_detonations
    where = place_fn(events)
    bl = events.get("player_blind")
    dets = flash_detonations(events)
    starts = np.array([r["start"] for r in rounds])
    out = []
    for eid, g in gp.groupby("eid"):
        a, b = g.iloc[0], g.iloc[-1]
        i = int(np.searchsorted(starts, a["tick"], side="right")) - 1
        if i < 0 or a["tick"] > rounds[i]["end"] or a["kind"] == "decoy":
            continue
        tm = team_of(a["steamid"], int(a["tick"])) if a["steamid"] else None
        if tm not in (2, 3):
            continue
        spots = []
        if a["kind"] == "flash" and bl is not None and len(bl):
            d = det_tick(dets, a["steamid"], int(a["tick"]), int(b["tick"]), tps)
            bb = bl[(bl["attacker"] == a["steamid"]) & (abs(bl["tick"] - d) <= 2) & (bl["duration"] >= BLIND_MIN)]
            spots = [where(v, int(t)) for v, t in zip(bb["victim"], bb["tick"]) if team_of(v, int(t)) not in (tm, None)]
        out.append(dict(round=i + 1, side="T" if tm == 2 else "CT", kind=a["kind"], frm=grid(a["x"], a["y"], _z(a)),
                        to=grid(b["x"], b["y"], _z(b)), tick=int(a["tick"]), blinded=[s for s in spots if s],
                        won=None if rounds[i].get("winner") is None else rounds[i]["winner"] == tm))
    return out


def pro_aggregate(m: dict, demo: str, nades: list[dict]):
    """flash_on['T|Connector']['Jungle|Connector'] = [times, enemies blinded, demo, tick];
    smoke_to['T|Window']['Top Mid'] = ... keyed 'from|to' too, stat = rounds won."""
    fo, sm = m.setdefault("flash_on", {}), m.setdefault("smoke_to", {})
    for n in nades:
        if not n["frm"] or not n["to"]:
            continue
        k = f'{n["frm"]}|{n["to"]}'
        if n["kind"] == "flash":
            for spot, cnt in Counter(n["blinded"]).items():
                a = fo.setdefault(f'{n["side"]}|{spot}', {}).setdefault(k, [0, 0, demo, n["tick"]])
                a[0] += 1
                a[1] += cnt
        elif n["kind"] == "smoke":
            a = sm.setdefault(f'{n["side"]}|{n["to"]}', {}).setdefault(k, [0, 0, demo, n["tick"]])
            a[0] += 1
            a[1] += bool(n["won"])
