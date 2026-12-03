"""Squad = you plus the teammates you queued with (not the randoms on your team).

CS2 doesn't record parties (checked: the .dem.info reservation lists only account ids), so it is
guessed: teammates who were on your team in another match you've checked. Your squad list in
Settings always adds people; "never in my squad" always removes them.

squad_stats() then looks at how the squad plays together: trading, spacing at the moment someone
dies, flash-supported vs dry fights, who flashes / trades for whom, and team flashes inside the squad.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

CAUGHT_S = 3.0          # two stacked deaths this close, same enemy or a grenade = caught together
NADE_WEAPONS = {"hegrenade", "inferno", "molotov", "incgrenade"}
TRADE_S = 5.0           # a death is traded if a teammate kills the killer within this many seconds
SUPPORT_S = 2.5         # a fight is flash-supported if a team flash went off this long before it ...
SUPPORT_RANGE = 1200    # ... within this distance (units) of the player
BLIND_MIN = 1.0
# nearest living teammate at death; labels: metres + rifle run time (see units.py)
SPACING = [(0, 300, "stacked", "under 8 m, <1.5 s run"), (300, 900, "trade range", "8–23 m, 1.5–4 s run"),
           (900, 1500, "far", "23–38 m, 4–7 s run"), (1500, 10 ** 9, "alone", "over 38 m, >7 s run")]
# deaths with no teammate left alive say nothing about spacing: they get their own bucket
LAST = "last alive"


# ----------------------------------------------------------------------------- who is in the squad

def teammate_history(player: str, results: Path = Path("results"), skip_demo: str | None = None) -> dict[str, int]:
    """steamid -> number of other checked matches they were on your team."""
    counts: dict[str, int] = {}
    for f in results.glob("*/stats.json"):
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if skip_demo and (s.get("match") or {}).get("demo") == skip_demo:
            continue
        sb = s.get("scoreboard") or []
        me = next((x for x in sb if str(x.get("steamid")) == str(player)), None)
        if not me:
            continue
        for x in sb:
            if x.get("team") == me.get("team") and str(x.get("steamid")) != str(player):
                counts[str(x["steamid"])] = counts.get(str(x["steamid"]), 0) + 1
    return counts


def detect_squad(player: str, scoreboard: list[dict], cfg: dict, history: dict[str, int],
                 party: list[str] | None = None) -> dict:
    """Returns {members: [sid...] (you first), how: {sid: reason}, source: "valve" | "guess"}.

    Your saved squad list decides; Valve party data (if ever present) adds to it. The match-history
    guess is used only while the list is empty."""
    me = next((x for x in scoreboard if str(x["steamid"]) == str(player)), None)
    if not me:
        return dict(members=[str(player)], how={}, source="valve" if party else "guess")
    mates = [x for x in scoreboard if x["team"] == me["team"] and str(x["steamid"]) != str(player)]
    saved = {str(v).strip().lower() for v in cfg.get("squad", [])}
    never = {str(v).strip().lower() for v in cfg.get("not_squad", [])}
    in_party = set(party or [])
    how = {}
    for x in mates:
        sid, name = str(x["steamid"]), str(x.get("name", "")).strip().lower()
        if sid in never or name in never:
            continue
        if sid in in_party:
            how[sid] = "queued with you (Valve match data)"
        elif sid in saved or name in saved:
            how[sid] = "in your squad list"
        elif party is None and not saved and history.get(sid, 0) >= 1:   # guess only without a squad list
            how[sid] = f"guess: on your team in {history[sid] + 1} matches"
    return dict(members=[str(player)] + list(how), how=how, source="valve" if party is not None else "guess")


# ----------------------------------------------------------------------------- stats

def _bucket(d):
    for lo, hi, key, _ in SPACING:
        if lo <= d < hi:
            return key
    return "alone"


def squad_stats(view, ticks, deaths, events, rounds, squad: list[str], names: dict[str, str], tickrate: float) -> dict:
    tps = float(tickrate)
    sq = [str(s) for s in squad]
    if len(sq) < 2 or not len(deaths):
        return dict(members=sq, size=len(sq))
    team = lambda sid, t: view.team_of(sid, t)
    blinds = events.get("player_blind") if events else None
    nades = events.get("grenades") if events else None
    flashes = nades[nades["kind"] == "flash"] if nades is not None and len(nades) else pd.DataFrame(columns=["tick", "steamid", "x", "y"])

    need = sorted({int(t) - 1 for t in deaths["tick"]})
    pos = ticks[ticks["tick"].isin(need)][["tick", "steamid", "X", "Y", "is_alive"]]
    pos_by = {t: g for t, g in pos.groupby("tick")}

    def where(sid, t):
        g = pos_by.get(int(t) - 1)
        if g is None:
            return None
        r = g[g["steamid"] == sid]
        return None if r.empty else (float(r["X"].iloc[0]), float(r["Y"].iloc[0]))

    def nearest_mate(sid, t):
        g = pos_by.get(int(t) - 1)
        me = where(sid, t)
        if g is None or me is None:
            return None, None
        tm = team(sid, t)
        best, who = None, None
        for r in g.itertuples():
            if r.steamid == sid or not r.is_alive or team(r.steamid, t) != tm:
                continue
            d = float(np.hypot(r.X - me[0], r.Y - me[1]))
            if best is None or d < best:
                best, who = d, r.steamid
        return best, who

    def support(sid, t):
        """Which team flash (if any) went off near this player just before tick t: 'mate' / 'self' / None."""
        if not len(flashes):
            return None
        me = where(sid, t)
        if me is None:
            return None
        f = flashes[(flashes["tick"] <= t) & (flashes["tick"] >= t - SUPPORT_S * tps)]
        kind = None
        for r in f.itertuples():
            if not r.steamid or team(r.steamid, r.tick) != team(sid, t):
                continue
            if np.isfinite(r.x) and np.hypot(r.x - me[0], r.y - me[1]) <= SUPPORT_RANGE:
                if r.steamid != sid:
                    return "mate"
                kind = "self"
        return kind

    d = deaths[deaths["attacker"].notna() & (deaths["attacker"] != deaths["victim"])].sort_values("tick")
    d = d[np.array([team(a, t) is not None and team(a, t) != team(v, t) for a, v, t in zip(d["attacker"], d["victim"], d["tick"])], dtype=bool)]
    from stats import in_rounds
    d = in_rounds(d, rounds)                     # kills after the round is decided (exit frags) don't count
    first_of_round = set()
    for r in rounds:
        rd = d[(d["tick"] >= r["start"]) & (d["tick"] <= r["end"])]
        if len(rd):
            first_of_round.add(int(rd.index[0]))

    mem = {s: dict(sid=s, name=names.get(s, s), kills=0, deaths=0, traded=0, trade_kills=0, alone=0, dist=[],
                   open_k=0, open_d=0, open_d_traded=0, sup_w=0, sup_l=0, self_w=0, self_l=0, dry_w=0, dry_l=0,
                   mate_near_untraded=0, flash_help=0, team_flashes=0) for s in sq}
    pairs_trade, pairs_flash, pairs_tf = {}, {}, {}
    kill_spots = []
    pl = events.get("places") if events else None
    places = {(int(r.tick), str(r.steamid)): r.place for r in pl.itertuples()} if pl is not None and len(pl) else {}
    place_of = lambda sid, t: places.get((int(t) - 1, sid)) or None
    spacing = {k: dict(n=0, traded=0) for _, _, k, _ in SPACING}
    spacing[LAST] = dict(n=0, traded=0)
    events_out = []

    for row in d.itertuples():
        v, a, t = row.victim, row.attacker, int(row.tick)
        opening = row.Index in first_of_round
        if v in mem:                                     # a squad member died
            m = mem[v]
            m["deaths"] += 1
            avenger = d[(d["victim"] == a) & (d["tick"] > t) & (d["tick"] <= t + TRADE_S * tps)]
            avenger = avenger[np.array([team(x, tt) == team(v, t) for x, tt in zip(avenger["attacker"], avenger["tick"])], dtype=bool)] \
                if len(avenger) else avenger
            trader = str(avenger["attacker"].iloc[0]) if len(avenger) else None
            dist, near = nearest_mate(v, t)
            b = LAST if dist is None else _bucket(dist)
            spacing[b]["n"] += 1
            if dist is not None:
                m["dist"].append(dist)
            if b == "alone":
                m["alone"] += 1
            if trader:
                m["traded"] += 1
                spacing[b]["traded"] += 1
                key = (trader if trader in mem else "random", v)
                pairs_trade.setdefault(key, []).append(t)          # tick of the death that got traded
            elif b in ("stacked", "trade range") and near in mem:
                m["mate_near_untraded"] += 1
            if opening:
                m["open_d"] += 1
                m["open_d_traded"] += bool(trader)
            sp = support(v, t)
            m[{"mate": "sup_l", "self": "self_l"}.get(sp, "dry_l")] += 1
            xy = where(v, t)
            events_out.append(dict(tick=t, round=_round_no(rounds, t), who=v, kind="death", traded=bool(trader),
                                   trader=trader, dist=None if dist is None else round(dist), spacing=b,
                                   support=sp or "dry", opening=opening, place=place_of(v, t), by=a, near=near,
                                   weapon=str(getattr(row, "weapon", "") or ""),
                                   x=None if xy is None else round(xy[0]), y=None if xy is None else round(xy[1])))
        if a in mem:                                     # a squad member got a kill
            m = mem[a]
            m["kills"] += 1
            if opening:
                m["open_k"] += 1
            prev = d[(d["attacker"] == v) & (d["tick"] < t) & (d["tick"] >= t - TRADE_S * tps)]
            if len(prev) and any(team(x, tt) == team(a, t) for x, tt in zip(prev["victim"], prev["tick"])):
                m["trade_kills"] += 1
            sp = support(a, t)
            m[{"mate": "sup_w", "self": "self_w"}.get(sp, "dry_w")] += 1
            kill_spots.append(dict(tick=t, round=_round_no(rounds, t), who=a, place=place_of(a, t), opening=opening))
            if blinds is not None and len(blinds):     # was the victim blind from a squad mate's flash?
                bl = blinds[(blinds["victim"] == v) & (blinds["tick"] <= t) & (blinds["duration"] >= BLIND_MIN)
                            & (t <= blinds["tick"] + (blinds["duration"] + 0.5) * tps)]
                for fl in set(bl["attacker"]):
                    if fl in mem and fl != a:
                        mem[fl]["flash_help"] += 1
                        pairs_flash.setdefault((fl, a), []).append(t)

    if blinds is not None and len(blinds):              # team flashes inside the squad
        tf = blinds[blinds["attacker"].isin(sq) & blinds["victim"].isin(sq) & (blinds["attacker"] != blinds["victim"])
                    & (blinds["duration"] >= BLIND_MIN)]
        for r in tf.itertuples():
            mem[r.attacker]["team_flashes"] += 1
            pairs_tf.setdefault((r.attacker, r.victim), []).append(int(r.tick))

    members = []
    for s in sq:
        m = mem[s]
        dist = m.pop("dist")
        m["median_dist"] = float(np.median(dist)) if dist else None
        m["traded_rate"] = m["traded"] / m["deaths"] if m["deaths"] else None
        members.append(m)
    tot = lambda k: sum(m[k] for m in members)
    fights = dict(supported=dict(w=tot("sup_w"), l=tot("sup_l")), self=dict(w=tot("self_w"), l=tot("self_l")),
                  dry=dict(w=tot("dry_w"), l=tot("dry_l")))
    for f in fights.values():
        f["n"] = f["w"] + f["l"]
        f["rate"] = f["w"] / f["n"] if f["n"] else None
    out = dict(members=sq, size=len(sq), player_stats=members, spacing=spacing, fights=fights,
               deaths=tot("deaths"), traded=tot("traded"),
               traded_rate=tot("traded") / tot("deaths") if tot("deaths") else None,
               open_k=tot("open_k"), open_d=tot("open_d"), open_d_traded=tot("open_d_traded"),
               near_untraded=tot("mate_near_untraded"),
               pairs_trade=_pairs(pairs_trade, "by", "of", rounds),
               pairs_flash=_pairs(pairs_flash, "by", "to", rounds),
               pairs_team_flash=_pairs(pairs_tf, "by", "on", rounds), kill_spots=kill_spots,
               events=events_out)
    mark_caught(events_out, tps)
    out["tendencies"] = squad_tendencies(out, names)
    return out


def mark_caught(events: list[dict], tps: float):
    """Flag stacked deaths where the nearest teammate also died within CAUGHT_S to the same enemy
    or to a grenade: evidence that standing together cost both, not just that they were close."""
    for e in events:
        if e.get("spacing") != "stacked" or not e.get("near"):
            continue
        for o in events:
            if o["who"] == e["near"] and o is not e and abs(o["tick"] - e["tick"]) <= CAUGHT_S * tps \
                    and (o.get("by") == e.get("by") or {o.get("weapon"), e.get("weapon")} & NADE_WEAPONS):
                e["caught_with"] = o["who"]
                o["caught_with"] = e["who"]


def caught_pairs(events: list[dict]) -> int:
    present = {(e["who"], e["round"]) for e in events}
    return len({(frozenset((e["who"], e["caught_with"])), e["round"]) for e in events
                if e.get("caught_with") and (e["caught_with"], e["round"]) in present})


def _pairs(acc: dict, a: str, b: str, rounds) -> list[dict]:
    """{(x, y): [ticks]} -> [{a: x, b: y, n, events: [{tick, round}]}], most frequent first."""
    return [{a: k[0], b: k[1], "n": len(v), "events": [dict(tick=t, round=_round_no(rounds, t)) for t in sorted(v)]}
            for k, v in sorted(acc.items(), key=lambda kv: -len(kv[1]))]


def _round_no(rounds, t):
    for i, r in enumerate(rounds, 1):
        if r["start"] <= t <= r["end"] + 128:
            return i
    return None


def squad_tendencies(q: dict, names: dict) -> list[tuple[str, str]]:
    """Plain-language good / bad patterns of the squad as a unit."""
    out = []
    nm = lambda s: names.get(s, "random teammate" if s == "random" else s)
    pct = lambda v: f"{v * 100:.0f}%"
    sp, f = q["spacing"], q["fights"]
    if q["deaths"] >= 6:
        tr = q["traded_rate"]
        if tr is not None and tr >= 0.35:
            out.append(("good", f"Good trading: {q['traded']} of {q['deaths']} squad deaths were traded within 5 s ({pct(tr)})."))
        elif tr is not None and tr < 0.2:
            out.append(("bad", f"Deaths rarely traded: only {q['traded']} of {q['deaths']} ({pct(tr)}). Play closer together on contacts."))
    alone = sp["alone"]["n"] + sp["far"]["n"]
    with_mates = q["deaths"] - sp.get(LAST, {}).get("n", 0)    # a teammate was still alive somewhere
    if with_mates >= 6 and alone / with_mates >= 0.5:
        out.append(("bad", f"Spread too thin: {alone} of {with_mates} deaths with teammates still alive had none within 23 m (~4 s run) "
                           f"(only {sp['alone']['traded'] + sp['far']['traded']} traded)."))
    tr_range = sp["trade range"]
    if tr_range["n"] >= 4:
        r = tr_range["traded"] / tr_range["n"]
        if r >= 0.45:
            out.append(("good", f"In trade range (8–23 m, 1.5–4 s run) the squad trades well: {tr_range['traded']} of {tr_range['n']} deaths traded."))
        elif r < 0.25:
            out.append(("warn", f"Teammate close enough but no trade: {tr_range['n'] - tr_range['traded']} of {tr_range['n']} deaths "
                                "8–23 m away (1.5–4 s run) weren't traded. Be ready to swing right after a teammate's contact."))
    st = sp.get("stacked", {})
    if st.get("n", 0) >= 4 and st["traded"] / st["n"] >= 0.4:
        out.append(("good", f"Tight pairs trade: {st['traded']} of {st['n']} deaths with a teammate under 8 m away "
                            "were traded straight away."))
    caught = caught_pairs(q.get("events") or [])          # stacking only flagged when it actually cost two lives
    if caught >= 2 and caught * 2 >= 0.08 * q["deaths"]:
        out.append(("warn", f"Caught together {caught} times: two of you died within {CAUGHT_S:.0f} s, under 8 m apart, "
                            "to the same enemy or grenade. Leave a gap through chokes, or clear them with utility first."))
    sup, dry = f["supported"], f["dry"]
    if sup["n"] >= 4 and dry["n"] >= 4 and sup["rate"] is not None and dry["rate"] is not None:
        if sup["rate"] - dry["rate"] >= 0.12:
            out.append(("good", f"Flash support pays off: fights after a teammate's flash won {pct(sup['rate'])} ({sup['n']}), "
                                f"dry fights {pct(dry['rate'])} ({dry['n']}). Do it more."))
    if dry["n"] >= 6 and sup["n"] + f["self"]["n"] < dry["n"] * 0.35:
        out.append(("warn", f"Mostly dry fights: {dry['n']} fights without a team flash nearby vs {sup['n'] + f['self']['n']} with one."))
    if q["open_d"] >= 4:
        r = q["open_d_traded"] / q["open_d"]
        if r < 0.3:
            out.append(("bad", f"Opening deaths left alone: {q['open_d'] - q['open_d_traded']} of {q['open_d']} first deaths of a round "
                               "weren't traded. The entry needs someone right behind."))
    for p in q["pairs_trade"][:2]:
        if p["n"] >= 3 and p["by"] != "random":
            out.append(("good", f"{nm(p['by'])} traded {nm(p['of'])} {p['n']} times: a working pair."))
    for p in q["pairs_flash"][:1]:
        if p["n"] >= 2:
            out.append(("good", f"{nm(p['by'])} flashed {p['n']} enemies that {nm(p['to'])} then killed."))
    for p in q["pairs_team_flash"][:2]:
        if p["n"] >= 2:
            out.append(("bad", f"{nm(p['by'])} flashed {nm(p['on'])} {p['n']} times. Call your flashes."))
    for m in q["player_stats"]:
        if m["deaths"] >= 6 and m["traded_rate"] is not None and m["traded_rate"] < 0.15 and m["alone"] >= m["deaths"] / 2:
            out.append(("warn", f"{m['name']} often dies alone: {m['alone']} of {m['deaths']} deaths with no teammate near, "
                                f"{m['traded']} traded."))
    return out


SUGGEST_MIN = 3          # matches on your team before someone is suggested for your squad


def suggestions(player: str, results: Path = Path("results"), cfg: dict | None = None, limit: int = 15) -> list[dict]:
    """Teammates who keep showing up on your team, for 'add to my squad' in Settings.
    -> [{steamid, name, matches, wins, losses, last, in_squad, excluded}], most frequent first (SUGGEST_MIN+ matches)."""
    cfg = cfg or {}
    saved = {str(v).strip().lower() for v in cfg.get("squad", [])}
    never = {str(v).strip().lower() for v in cfg.get("not_squad", [])}
    acc: dict[str, dict] = {}
    for f in results.glob("*/stats.json"):
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        sb = s.get("scoreboard") or []
        me = next((x for x in sb if str(x.get("steamid")) == str(player)), None)
        if not me:
            continue
        rs = s.get("rounds") or {}
        won, lost = rs.get("rounds_won"), rs.get("rounds_lost")
        when = (s.get("match") or {}).get("time") or ""
        for x in sb:
            sid = str(x.get("steamid"))
            if sid == str(player) or x.get("team") != me.get("team"):
                continue
            a = acc.setdefault(sid, dict(steamid=sid, name=x.get("name", sid), matches=0, wins=0, losses=0, last=""))
            a["matches"] += 1
            if won is not None and won != lost:
                a["wins" if won > lost else "losses"] += 1
            if when >= a["last"]:
                a["last"], a["name"] = when, x.get("name", sid)
    # a new user with only one or two analysed matches gets everyone who was on their team so far,
    # so the squad can be set up from the very first demo
    n_matches = sum(1 for f in results.glob("*/stats.json") if _has_player(f, player))
    need = SUGGEST_MIN if n_matches >= SUGGEST_MIN else 1
    out = []
    for a in acc.values():
        if a["matches"] < need:
            continue
        a["in_squad"] = a["steamid"] in saved or a["name"].strip().lower() in saved
        a["excluded"] = a["steamid"] in never or a["name"].strip().lower() in never
        out.append(a)
    return sorted(out, key=lambda a: (-a["matches"], a["name"].lower()))[:limit]


def _has_player(f: Path, player: str) -> bool:
    try:
        s = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return False
    return any(str(x.get("steamid")) == str(player) for x in s.get("scoreboard") or [])


def checked_matches(player: str, results: Path = Path("results"), skip_demo: str | None = None) -> int:
    """How many other analysed matches you appear in (0 = this is your first)."""
    n = 0
    for f in results.glob("*/stats.json"):
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if skip_demo and (s.get("match") or {}).get("demo") == skip_demo:
            continue
        n += any(str(x.get("steamid")) == str(player) for x in s.get("scoreboard") or [])
    return n


def resolve_from_reports(name: str, results: Path = Path("results")) -> str | None:
    """SteamID of the tracked player from saved reports, when Settings holds a name instead of an id."""
    for f in results.glob("*/stats.json"):
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if name.lower() in str(s.get("player_name", "")).lower() and s.get("player"):
            return str(s["player"])
    return None


def restrict(q: dict | None, members: set[str]) -> dict | None:
    """A stored squad analysis cut down to `members` (you + saved friends present in the match).
    Rebuilt from the per-death events and per-player counts. None if fewer than 2 remain."""
    if not q or "events" not in q:
        return None
    ps = [p for p in q.get("player_stats") or [] if p["sid"] in members]
    if len(ps) < 2:
        return None
    ev = [e for e in q["events"] if e["who"] in members and e.get("kind", "death") == "death"]
    sp = {k: dict(n=0, traded=0) for _, _, k, _ in SPACING}
    sp[LAST] = dict(n=0, traded=0)
    for e in ev:
        b = sp.setdefault(e["spacing"], dict(n=0, traded=0))
        b["n"] += 1
        b["traded"] += e["traded"]
    fights = {}
    for k, w, l in (("supported", "sup_w", "sup_l"), ("self", "self_w", "self_l"), ("dry", "dry_w", "dry_l")):
        f = dict(w=sum(p[w] for p in ps), l=sum(p[l] for p in ps))
        f["n"] = f["w"] + f["l"]
        f["rate"] = f["w"] / f["n"] if f["n"] else None
        fights[k] = f
    keep = lambda r, a, b: r[a] in members and r[b] in members
    deaths, traded = len(ev), sum(e["traded"] for e in ev)
    out = dict(q, members=[s for s in q["members"] if s in members] or [p["sid"] for p in ps], size=len(ps),
               player_stats=ps, spacing=sp, fights=fights, deaths=deaths, traded=traded,
               traded_rate=traded / deaths if deaths else None,
               open_k=sum(p["open_k"] for p in ps), open_d=sum(1 for e in ev if e.get("opening")),
               open_d_traded=sum(1 for e in ev if e.get("opening") and e["traded"]),
               near_untraded=sum(p.get("mate_near_untraded", 0) for p in ps),
               pairs_trade=[r for r in q.get("pairs_trade") or [] if keep(r, "by", "of")],
               pairs_flash=[r for r in q.get("pairs_flash") or [] if keep(r, "by", "to")],
               pairs_team_flash=[r for r in q.get("pairs_team_flash") or [] if keep(r, "by", "on")],
               kill_spots=[k for k in q.get("kill_spots") or [] if k["who"] in members], events=ev)
    out["tendencies"] = squad_tendencies(out, {p["sid"]: p["name"] for p in ps})
    return out
