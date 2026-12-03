"""Round-by-round tactics: what your team tried, what worked, what could have been tried.

Per round: buy, side, T plan (site, rush / execute / default / late hit, utility used),
CT setup (players per site ~15 s in), enemy hit and the result (held, retaken, lost).
Per player: site holds, retakes and post-plants, and the habits that cost those rounds.
Site positions come from the map's own callouts ("BombsiteA"/"BombsiteB") or plant spots.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import playbook

SITE_R = 750            # u from a site centre counts as "on site"
SETUP_S = 15            # CT setup read this long after freeze end
RUSH_S = 25
LATE_S = 60
UTIL_WINDOW_S = 15      # T utility before the hit that counts towards an execute
TRADE_S = 5.0
WALK_MAX = 150          # u/s; running with a rifle is ~215-250, shift-walking ~110-130
APPROACH_S = 6
ZTOL = 250              # u; one floor. Only used where the sites are stacked (Nuke)
# stacked maps: CT setup by callout (Ramp sits above B, so distance and height can't tell)
SITE_AREAS = {"de_nuke": {"A": {"A site", "Heaven", "Hut", "Hut Roof", "Mini", "Squeaky", "Rafters"},
                          "B": {"B site", "Ramp", "Decon", "Vents"}}}
PRICE = {"flash": 200, "smoke": 300, "he": 300, "molotov": 400, "incendiary": 500}


def _buy(v):
    if v is None or not np.isfinite(v):
        return None
    return "eco" if v < 1500 else "force" if v < 3800 else "full"


def site_centres(ticks, events) -> dict[str, tuple]:
    """{'A': (x, y), 'B': (x, y)} from callout samples, else from plant positions.
    Stacked sites (Nuke) get a z too, so a player is only on a site on its floor."""
    pt = events.get("place_track")
    out = {}
    has_z = "Z" in ticks
    if pt is not None and len(pt):
        s = pt[pt["place"].astype(str).str.lower().str.startswith("bombsite")]
        if len(s):
            pos = ticks[["tick", "steamid", "X", "Y"] + (["Z"] if has_z else [])].merge(s, on=["tick", "steamid"])
            for letter, g in pos.groupby(pos["place"].str[-1].str.upper()):
                if letter in "AB" and len(g) >= 5:
                    out[letter] = (float(g["X"].median()), float(g["Y"].median())) + \
                        ((float(g["Z"].median()),) if has_z else ())
    if len(out) == 2 and np.hypot(out["A"][0] - out["B"][0], out["A"][1] - out["B"][1]) >= 2 * SITE_R:
        out = {k: c[:2] for k, c in out.items()}
    else:
        out = {k: c for k, c in out.items()}
    bp = events.get("bomb_planted")
    if len(out) < 2 and bp is not None and len(bp) and "steamid" in bp:
        pos = ticks[["tick", "steamid", "X", "Y"]].merge(bp[["tick", "steamid"]], on=["tick", "steamid"])
        if len(pos):
            xy = pos[["X", "Y"]].to_numpy()
            if len(out) == 1:                  # the other site = plants far from the known one
                k = next(iter(out))
                far = xy[np.hypot(*(xy - np.array(out[k][:2])).T) > 2 * SITE_R]
                if len(far):
                    out["B" if k == "A" else "A"] = tuple(np.median(far, axis=0))
    return out


def callout(s):
    """'BombsiteA' -> 'A site', 'LongA' -> 'Long A', 'CTSpawn' -> 'CT Spawn'."""
    import re
    s = str(s or "")
    m = re.fullmatch(r"Bombsite([A-Z])", s)
    if m:
        return f"{m.group(1)} site"
    s = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[A-Z])(?=[A-Z][a-z])", " ", s)
    s = re.sub(r"\b(Top|Back|Bottom|Side|End)of\b", r"\1 of", s)       # 'TopofMid' -> 'Top of Mid'
    return s or None


class PlaceGrid:
    """Callout for any map position: the most common callout of players seen in each 128 u cell."""
    CELL = 128
    CELL_Z = 128            # floors: Nuke B sits ~350 u under A

    def __init__(self, ticks, place_track):
        self.cells, self.cells3 = {}, {}
        if place_track is None or not len(place_track):
            return
        has_z = "Z" in ticks
        pos = ticks[["tick", "steamid", "X", "Y"] + (["Z"] if has_z else [])].merge(place_track, on=["tick", "steamid"])
        pos = pos[(pos["place"].astype(str) != "") & np.isfinite(pos["X"]) & np.isfinite(pos["Y"])]   # no position: coach, disconnect
        cx, cy = (pos["X"] // self.CELL).astype(int), (pos["Y"] // self.CELL).astype(int)
        places = pos["place"].to_numpy()
        for k, g in pd.Series(places, index=pd.MultiIndex.from_arrays([cx, cy])).groupby(level=[0, 1]):
            self.cells[k] = callout(g.value_counts().index[0])
        if has_z:
            ok = np.isfinite(pos["Z"]).to_numpy()
            cz = (pos["Z"][ok] // self.CELL_Z).astype(int)
            idx = pd.MultiIndex.from_arrays([cx[ok], cy[ok], cz])
            for k, g in pd.Series(places[ok], index=idx).groupby(level=[0, 1, 2]):
                self.cells3[k] = callout(g.value_counts().index[0])

    def __call__(self, x, y, z=None):
        if not self.cells or x is None or not np.isfinite(x):
            return None
        cx, cy = int(x // self.CELL), int(y // self.CELL)
        if z is not None and np.isfinite(z) and self.cells3:
            cz = int(z // self.CELL_Z)
            for dzs, rr in (((0,), 5), ((-1, 1), 3)):        # same floor first, never another floor's label
                for r in range(rr):
                    for dz in dzs:
                        for dx in range(-r, r + 1):
                            for dy in range(-r, r + 1):
                                v = self.cells3.get((cx + dx, cy + dy, cz + dz))
                                if v:
                                    return v
            return None
        for r in range(4):                      # nearest labelled cell within ~0.5k u
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    v = self.cells.get((cx + dx, cy + dy))
                    if v:
                        return v
        return None


def _z(row, col="z"):
    v = row.get(col) if hasattr(row, "get") else None
    return None if v is None or v != v else float(v)


def flash_windows(gp):
    """eid -> (start, end) for flashes: from the throw to 1.5 s after the path's last sample, cut at the
    thrower's next flash. Blind events are matched by thrower inside it (path end and detonation can differ)."""
    f = gp[gp["kind"] == "flash"]
    if not len(f):
        return {}
    se = f.groupby("eid").agg(sid=("steamid", "first"), t0=("tick", "min"), t1=("tick", "max")).reset_index()
    out = {}
    for sid, g in se.sort_values("t0").groupby("sid"):
        rows = list(g.itertuples())
        for i, r in enumerate(rows):
            nxt = rows[i + 1].t0 if i + 1 < len(rows) else None
            end = int(r.t1) + 96
            out[r.eid] = (int(r.t0), end if nxt is None else min(end, int(nxt)))
    return out


def blinded_by(bl, sid, win, tm, team_of, min_s=1.0):
    """Enemy blind events from this thrower's flash."""
    if bl is None or not len(bl) or win is None:
        return bl.iloc[0:0] if bl is not None else None
    b = bl[(bl["attacker"] == sid) & (bl["tick"] >= win[0]) & (bl["tick"] < win[1]) & (bl["duration"] >= min_s)]
    return b[np.array([team_of(v, int(t)) not in (tm, None) for v, t in zip(b["victim"], b["tick"])], dtype=bool)]


def grenade_list(events, grid, team_of, rounds, tps) -> dict[int, list]:
    """round no -> [(side, kind, throw_place, land_place, t_from_start, steamid, enemies_blinded)] from flight paths."""
    gp = events.get("grenade_paths")
    out = {}
    if gp is None or not len(gp):
        return out
    bl = events.get("player_blind")
    wins = flash_windows(gp)
    starts = np.array([r["start"] for r in rounds])
    for eid, g in gp.groupby("eid"):
        a, b = g.iloc[0], g.iloc[-1]
        i = int(np.searchsorted(starts, a["tick"], side="right")) - 1
        if i < 0 or a["tick"] > rounds[i]["end"] or a["kind"] == "decoy":
            continue
        sid = a["steamid"]
        tm = team_of(sid, int(a["tick"])) if sid else None
        if tm not in (2, 3):
            continue
        blinded = 0
        if a["kind"] == "flash" and bl is not None and len(bl):
            blinded = len(blinded_by(bl, sid, wins.get(eid), tm, team_of))
        out.setdefault(i + 1, []).append(("T" if tm == 2 else "CT", a["kind"], grid(a["x"], a["y"], _z(a)), grid(b["x"], b["y"], _z(b)),
                                          round((a["tick"] - rounds[i]["start"]) / tps, 1), sid, blinded))
    return out


class Frames:
    """Alive players' positions at a given tick (nearest earlier tick in the data)."""

    def __init__(self, ticks, step: int = 32, extra=()):
        t0 = int(ticks["tick"].min()) if len(ticks) else 0
        keep = ((ticks["tick"] - t0) % step == 0) | ticks["tick"].isin(set(int(x) for x in extra))
        t = ticks.loc[keep, ["tick", "steamid", "X", "Y", "is_alive", "team_num"] + [c for c in ("Z", "equip") if c in ticks]]
        self.t = t.sort_values("tick")
        self.all = np.sort(self.t["tick"].unique())
        self.by = {k: g for k, g in self.t.groupby("tick")}

    def at(self, tick, floor=None):
        """Frame at or just before `tick`; None if that is before `floor` (e.g. the previous round)."""
        i = np.searchsorted(self.all, tick, side="right") - 1
        if not len(self.all) or i < 0 or (floor is not None and self.all[i] < floor):
            return None
        return self.by.get(int(self.all[i]))


def approach_speed(fr, hit_tick, centre, start, tps):
    """Median speed (u/s) of the Ts closing on the site over the APPROACH_S before the hit."""
    if centre is None:
        return None
    step = int(tps // 2) or 32
    ticks = list(range(max(start, hit_tick - int(APPROACH_S * tps)), hit_tick + 1, step))
    frames = [f for f in (fr.at(x, floor=start) for x in ticks) if f is not None]
    if len(frames) < 3:
        return None
    last = frames[-1]
    ids = last.loc[(last["team_num"] == 2) & last["is_alive"].astype(bool) & _near(last, centre, SITE_R * 2), "steamid"]
    speeds = []
    for sid in ids:
        xy = [f.loc[f["steamid"] == sid, ["X", "Y"]].to_numpy() for f in frames]
        xy = np.array([a[0] for a in xy if len(a)])
        if len(xy) >= 3:
            speeds.append(np.hypot(*np.diff(xy, axis=0).T).sum() / ((len(xy) - 1) * step / tps))
    return float(np.median(speeds)) if speeds else None


def _near(df, c, r=SITE_R):
    ok = np.hypot(df["X"].to_numpy() - c[0], df["Y"].to_numpy() - c[1]) <= r
    if len(c) > 2 and "Z" in df:
        ok &= np.abs(df["Z"].to_numpy() - c[2]) <= ZTOL
    return ok


def onsite_track(place_track):
    """(sorted track ticks, {tick: {letter: {steamids}}}) of players whose callout is a bombsite."""
    if place_track is None or not len(place_track):
        return None
    s = place_track[place_track["place"].astype(str).str.lower().str.startswith("bombsite")]
    out = {}
    for t, sid, pl in zip(s["tick"], s["steamid"], s["place"].astype(str)):
        out.setdefault(int(t), {}).setdefault(pl[-1].upper(), set()).add(str(sid))
    return np.sort(place_track["tick"].unique()), out


def analyse(ticks, deaths, events, rounds, player: str, team_of, members: list[str], names: dict,
            tickrate: float, mapname: str) -> dict:
    tps = float(tickrate)
    sites = site_centres(ticks, events)
    bp, bd, be = (events.get(k) for k in ("bomb_planted", "bomb_defused", "bomb_exploded"))
    extra = list(deaths["tick"] - 1) + (list(bp["tick"]) if bp is not None and len(bp) else [])
    fr = Frames(ticks, extra=extra)
    grid = PlaceGrid(ticks, events.get("place_track"))
    gl = grenade_list(events, grid, team_of, rounds, tps)
    track = onsite_track(events.get("place_track"))
    from .fights import place_fn
    where = place_fn(events) if events.get("place_track") is not None else None
    nades = events.get("grenades")
    blinds = events.get("player_blind")
    inv = events.get("inventory")
    members = [str(m) for m in members]
    d = deaths[deaths["attacker"].notna()].sort_values("tick")
    rows, per = [], {m: _blank() for m in members}

    def in_round(df, r):
        return df[(df["tick"] >= r["start"]) & (df["tick"] <= r["end"])] if df is not None and len(df) else None

    def site_of(x, y, z=None, r=SITE_R * 1.6):
        ok = {k: c for k, c in sites.items() if np.hypot(x - c[0], y - c[1]) <= r
              and (len(c) < 3 or z is None or abs(z - c[2]) <= ZTOL)}
        return min(ok, key=lambda k: np.hypot(x - ok[k][0], y - ok[k][1])) if ok else None

    for i, r in enumerate(rounds, 1):
        my = team_of(player, r["start"] + 10)
        if my not in (2, 3):
            continue
        side = "T" if my == 2 else "CT"
        won = None if r.get("winner") is None else r["winner"] == my
        f0 = fr.at(r["start"] + int(20 * tps))
        buy = None
        if f0 is not None and "equip" in f0:
            mine = f0[f0["team_num"] == my]
            buy = _buy(float(mine["equip"].mean())) if len(mine) else None

        # plant / defuse
        plant = in_round(bp, r)
        plant = plant.iloc[0] if plant is not None and len(plant) else None
        p_site = None
        if plant is not None:
            fp = fr.at(int(plant["tick"]))
            pr = fp[fp["steamid"] == plant.get("steamid")] if fp is not None and "steamid" in plant else None
            if pr is not None and len(pr):
                p_site = site_of(float(pr["X"].iloc[0]), float(pr["Y"].iloc[0]),
                                 float(pr["Z"].iloc[0]) if "Z" in pr else None)
        defused = in_round(bd, r) is not None and len(in_round(bd, r)) > 0
        exploded = in_round(be, r) is not None and len(in_round(be, r)) > 0

        # T hit: first moment 2+ alive Ts are on a site (the map's bombsite callout; distance if no callouts)
        hit_tick, hit_site = None, None
        for t in range(r["start"], r["end"], int(tps // 2) or 32):
            f = fr.at(t, floor=r["start"])
            if f is None:
                continue
            ts = f[(f["team_num"] == 2) & f["is_alive"].astype(bool)]
            if track is not None:
                j = np.searchsorted(track[0], t, side="right") - 1
                tt = int(track[0][j]) if j >= 0 and track[0][j] >= r["start"] else None
                on = track[1].get(tt, {}) if tt is not None else {}
                alive = set(ts["steamid"].astype(str))
                for k in sites:
                    if len(on.get(k, set()) & alive) >= 2:
                        hit_tick, hit_site = t, k
                        break
            else:
                for k, c in sites.items():
                    if _near(ts, c).sum() >= 2:
                        hit_tick, hit_site = t, k
                        break
            if hit_tick:
                break
        if plant is not None and (hit_tick is None or plant["tick"] < hit_tick):
            hit_tick, hit_site = int(plant["tick"]), p_site or hit_site
        hit_s = None if hit_tick is None else (hit_tick - r["start"]) / tps

        # T utility thrown at the hit site before the hit
        util = 0
        if hit_tick and nades is not None and len(nades) and hit_site in sites:
            n = nades[(nades["tick"] >= hit_tick - UTIL_WINDOW_S * tps) & (nades["tick"] <= hit_tick + 3 * tps)
                      & nades["kind"].isin(["smoke", "flash", "molotov", "he"])]
            if len(n):
                n = n[np.array([team_of(s, t) == 2 for s, t in zip(n["steamid"], n["tick"])], dtype=bool)]
                n = n[np.isfinite(n["x"])]
                util = int((np.hypot(n["x"] - sites[hit_site][0], n["y"] - sites[hit_site][1]) <= SITE_R * 2).sum())
        walk = None if hit_tick is None else approach_speed(fr, hit_tick, sites.get(hit_site), r["start"], tps)
        if hit_tick is None:
            style = "no hit"
        elif util == 0 and walk is not None and walk <= WALK_MAX:
            style = "contact"                       # no utility, walking in quietly
        elif hit_s <= RUSH_S:
            f = fr.at(hit_tick + int(8 * tps))
            n_on = 0 if f is None else int(_near(f[(f["team_num"] == 2)], sites.get(hit_site, (0, 0))).sum())
            style = "rush" if n_on >= 3 or util < 3 else "fast execute"
        elif util >= 3:
            style = "execute"
        elif hit_s >= LATE_S:
            style = "late hit"
        else:
            style = "default hit"

        # CT setup ~15 s in
        setup = {}
        fs = fr.at(r["start"] + int(SETUP_S * tps))
        if fs is not None and sites:
            cts = fs[(fs["team_num"] == 3) & fs["is_alive"].astype(bool)]
            setup = {k: 0 for k in sites}
            areas = SITE_AREAS.get(mapname)
            if areas and where is not None:
                for sid in cts["steamid"]:
                    pl = where(sid, r["start"] + int(SETUP_S * tps))
                    k = next((k for k, s in areas.items() if pl in s and k in setup), None)
                    if k:
                        setup[k] += 1
            else:
                zs = cts["Z"].to_numpy() if "Z" in cts else [None] * len(cts)
                for x, y, z in zip(cts["X"].to_numpy(), cts["Y"].to_numpy(), zs):
                    k = site_of(x, y, z)              # each player counts for one site at most
                    if k:
                        setup[k] += 1
            setup["other"] = int(len(cts) - sum(setup.values()))
        stack = next((k for k, v in setup.items() if k in sites and v >= 3), None)

        rd = in_round(d, r)
        first = rd.iloc[0] if rd is not None and len(rd) else None
        opening = None if first is None else ("won" if team_of(first["attacker"], int(first["tick"])) == my else "lost")
        reason = _reason(r, plant is not None, defused, exploded)
        if side == "T":
            result = ("planted, won" if plant is not None and won else "planted, lost (retaken)" if plant is not None
                      else "won without plant" if won else "no plant, lost")
        else:
            result = ("held the hit" if won and hit_tick and plant is None else "retook" if won and plant is not None
                      else "won before a hit" if won else "lost the site" if plant is not None else "lost before a plant")
        alive, post_spots, ct_spots = {}, [], []
        if plant is not None:
            fp = fr.at(int(plant["tick"]))
            if fp is not None:
                al = fp[fp["is_alive"].astype(bool)]
                alive = dict(T=int((al["team_num"] == 2).sum()), CT=int((al["team_num"] == 3).sum()))
            f5 = fr.at(int(plant["tick"]) + int(5 * tps), floor=r["start"])
            if f5 is not None:
                post_spots = _spots(grid, f5[(f5["team_num"] == 2) & f5["is_alive"].astype(bool)])
        if fs is not None:
            ct_spots = _spots(grid, fs[(fs["team_num"] == 3) & fs["is_alive"].astype(bool)])
        rows.append(dict(round=i, side=side, won=won, winner=None if r.get("winner") is None else
                         ("T" if r["winner"] == 2 else "CT"), buy=buy, style=style, site=hit_site,
                         hit_s=None if hit_s is None else round(hit_s), util=util, planted=plant is not None,
                         plant_site=p_site, plant_tick=None if plant is None else int(plant["tick"]), defused=defused,
                         exploded=exploded, setup=setup, stack=stack, opening=opening, result=result, reason=reason,
                         start=r["start"], hit_tick=hit_tick, alive_at_plant=alive, post_spots=post_spots,
                         ct_spots=ct_spots, nades=gl.get(i, [])))

        # ---- per player: holds (CT), retakes (CT), post-plants (T)
        if rd is None:
            rd = d.iloc[0:0]
        my_deaths = rd[np.array([team_of(v, int(t)) == my for v, t in zip(rd["victim"], rd["tick"])], dtype=bool)]
        for sid in members:
            if team_of(sid, r["start"] + 10) != my:
                continue
            p = per[sid]
            dd = my_deaths[my_deaths["victim"] == sid]
            death = dd.iloc[0] if len(dd) else None
            dtick = None if death is None else int(death["tick"])
            if side == "CT" and hit_tick and hit_site:
                f = fr.at(hit_tick)
                me = f[(f["steamid"] == sid) & f["is_alive"].astype(bool)] if f is not None else f
                if me is not None and len(me) and _near(me, sites[hit_site], SITE_R * 1.3).any():
                    held = plant is None or p_site not in (None, hit_site)
                    a = p["hold"].setdefault(hit_site, dict(n=0, held=0))
                    a["n"] += 1
                    a["held"] += held
                    if not held:
                        _costs(p, sid, death, dtick, my_deaths, rd, blinds, inv, team_of, my, tps, "hold", r=i)
            if plant is not None and (dtick is None or dtick > plant["tick"]):
                f = fr.at(int(plant["tick"]))
                alive = f is not None and len(f[(f["steamid"] == sid) & f["is_alive"].astype(bool)])
                if alive:
                    key = "post" if side == "T" else "retake"
                    p[key]["n"] += 1
                    p[key]["won"] += bool(won)
                    if not won:
                        _costs(p, sid, death, dtick, my_deaths, rd, blinds, inv, team_of, my, tps, key, r=i,
                               plant_xy=_xy(f, sid), death_xy=_xy(fr.at(dtick - 1), sid) if dtick else None)

    out = dict(sites=sorted(sites), rounds=rows, players=per, names={s: names.get(s, s) for s in members},
               map=mapname)
    out["summary"] = summarise(rows)
    out["insights"] = insights(out, mapname)
    return out


def _spots(grid, df):
    zs = df["Z"].to_numpy() if "Z" in df else [None] * len(df)
    return [p for p in (grid(x, y, z) for x, y, z in zip(df["X"].to_numpy(), df["Y"].to_numpy(), zs)) if p]


def _xy(f, sid):
    r = f[f["steamid"] == sid] if f is not None else None
    return None if r is None or not len(r) else (float(r["X"].iloc[0]), float(r["Y"].iloc[0]))


def _blank():
    return dict(hold={}, retake=dict(n=0, won=0), post=dict(n=0, won=0), costs={}, cost_rounds={})


def _costs(p, sid, death, dtick, my_deaths, rd, blinds, inv, team_of, my, tps, phase, r, plant_xy=None, death_xy=None):
    """Habits that cost a lost hold / retake / post-plant: died first, untraded, blind, holding utility, left spot."""
    if death is None:
        return
    found = []
    if len(my_deaths) and my_deaths.iloc[0]["victim"] == sid:
        found.append("died first")
    killer = death["attacker"]
    avenged = rd[(rd["victim"] == killer) & (rd["tick"] > dtick) & (rd["tick"] <= dtick + TRADE_S * tps)]
    if not len(avenged):
        found.append("died untraded")
    if blinds is not None and len(blinds):
        b = blinds[(blinds["victim"] == sid) & (blinds["tick"] <= dtick) & (dtick <= blinds["tick"] + blinds["duration"] * tps)]
        if len(b):
            found.append("died blind")
    if inv is not None and len(inv):
        it = inv[(inv["steamid"] == sid) & (inv["tick"] == dtick - 1)]
        if len(it):
            kinds = [str(x).lower() for x in (it["inventory"].iloc[0] or [])]
            val = sum(v for k, v in PRICE.items() for x in kinds if k in x)
            if val >= 400:
                found.append("died holding utility")
    if phase == "post" and plant_xy and death_xy and np.hypot(plant_xy[0] - death_xy[0], plant_xy[1] - death_xy[1]) > 700:
        found.append("left post-plant spot")
    for c in found:
        k = f"{phase}:{c}"
        p["costs"][k] = p["costs"].get(k, 0) + 1
        p["cost_rounds"].setdefault(k, []).append(r)


def _reason(r, planted, defused, exploded):
    if exploded:
        return "bomb exploded"
    if defused:
        return "defused"
    return "eliminated / time" + (" after plant" if planted else "")


def summarise(rows) -> dict:
    t = [x for x in rows if x["side"] == "T"]
    ct = [x for x in rows if x["side"] == "CT"]
    plans = {}
    for x in t:
        k = f'{x["style"]}' + (f' {x["site"]}' if x["site"] else "")
        a = plans.setdefault(k, dict(n=0, w=0))
        a["n"] += 1
        a["w"] += bool(x["won"])
    holds = {}
    for x in ct:
        if x["site"]:
            a = holds.setdefault(x["site"], dict(hits=0, held=0, retook=0, lost=0))
            a["hits"] += 1
            a["held"] += x["result"] == "held the hit"
            a["retook"] += x["result"] == "retook"
            a["lost"] += x["result"] == "lost the site"
    post = [x for x in t if x["planted"]]
    return dict(t_plans=plans, ct_sites=holds,
                post_plant=dict(n=len(post), w=sum(1 for x in post if x["won"])),
                retakes=dict(n=sum(1 for x in ct if x["planted"]), w=sum(1 for x in ct if x["planted"] and x["won"])),
                t=dict(n=len(t), w=sum(1 for x in t if x["won"])), ct=dict(n=len(ct), w=sum(1 for x in ct if x["won"])),
                rush=dict(n=sum(1 for x in t if x["style"] == "rush"), w=sum(1 for x in t if x["style"] == "rush" and x["won"])),
                execute=dict(n=sum(1 for x in t if x["style"] in ("execute", "fast execute")),
                             w=sum(1 for x in t if x["style"] in ("execute", "fast execute") and x["won"])),
                contact=dict(n=sum(1 for x in t if x["style"] == "contact"),
                             w=sum(1 for x in t if x["style"] == "contact" and x["won"])),
                stacks={k: sum(1 for x in t if x["stack"] == k) for k in ("A", "B")})


def insights(tac: dict, mapname: str) -> dict:
    """worked / failed / could have tried, from the summary, with ideas from playbook.MAPS."""
    s, rows = tac["summary"], tac["rounds"]
    pb, G = playbook.for_map(mapname), playbook.GENERIC
    worked, failed, ideas = [], [], []
    rate = lambda a: a["w"] / a["n"] if a["n"] else None
    for k, a in sorted(s["t_plans"].items(), key=lambda kv: -kv[1]["n"]):
        if a["n"] >= 2 and a["w"] / a["n"] >= 0.6:
            worked.append(f"T: {k} won {a['w']} of {a['n']}.")
        elif a["n"] >= 2 and a["w"] / a["n"] <= 0.34:
            failed.append(f"T: {k} won only {a['w']} of {a['n']}.")
    for k, a in s["ct_sites"].items():
        if a["hits"] >= 2 and (a["held"] + a["retook"]) / a["hits"] >= 0.6:
            worked.append(f"CT: {k} held or retaken {a['held'] + a['retook']} of {a['hits']} hits.")
        if a["lost"] >= 2 and a["lost"] / a["hits"] >= 0.5:
            failed.append(f"CT: lost {k} {a['lost']} of {a['hits']} times it was hit.")
            ideas.append(f"{k} keeps falling on CT. {G['ct_stack']}" + (f" Standard: {pb['ct']}" if pb.get("ct") else ""))
    # T side ideas
    t = [x for x in rows if x["side"] == "T"]
    if s["rush"]["n"] >= 2 and rate(s["rush"]) is not None and rate(s["rush"]) <= 0.34:
        ideas.append(f"Rushes won {s['rush']['w']} of {s['rush']['n']}: they're expecting it. {G['slow']}")
    if len(t) >= 6 and s["execute"]["n"] == 0:
        site = max(("A", "B"), key=lambda k: -sum(1 for x in t if x["site"] == k and not x["won"]))
        ideas.append(f"No utility executes on T. {G['execute']}" + (f" On this map, {site}: {pb[site]}" if pb.get(site) else ""))
    for k in ("A", "B"):
        hits = [x for x in t if x["site"] == k]
        other = "B" if k == "A" else "A"
        if len(hits) >= 3 and sum(1 for x in hits if not x["won"]) >= 0.67 * len(hits):
            ideas.append(f"Hit {k} {len(hits)} times, lost {sum(1 for x in hits if not x['won'])}. Try {other} or a fake: "
                         f"{G['fake']}" + (f" {other}: {pb[other]}" if pb.get(other) else ""))
        if s["stacks"].get(k, 0) >= 2:
            ideas.append(f"CTs stacked {k} with 3+ players in {s['stacks'][k]} T rounds: punish it by hitting "
                         f"{other} fast" + (f" ({pb[other]})" if pb.get(other) else "."))
    contact = [x for x in t if x["style"] == "contact"]
    loud = [x for x in t if x["style"] in ("execute", "fast execute")]
    if not contact and len(loud) >= 3 and sum(1 for x in loud if not x["won"]) >= 2:
        ideas.append(f"Executes lost {sum(1 for x in loud if not x['won'])} of {len(loud)} and no contact plays: CTs may be "
                     f"waiting for your utility. {G['contact']}")
    if len(contact) >= 2 and not any(x["won"] for x in contact):
        failed.append(f"Contact plays lost all {len(contact)}.")
    pp = s["post_plant"]
    if pp["n"] >= 3 and pp["w"] / pp["n"] < 0.5:
        failed.append(f"Post-plant won only {pp['w']} of {pp['n']}.")
        ideas.append(G["post_plant"])
    rt = s["retakes"]
    if rt["n"] >= 3 and rt["w"] / rt["n"] < 0.3:
        failed.append(f"Retakes won {rt['w']} of {rt['n']}.")
        ideas.append(G["ct_retake"])
    if pb.get("mid") and len(t) >= 6 and not any(x["style"] in ("default hit", "late hit") and x["won"] for x in t):
        ideas.append(f"No slow round worked on T. Map control idea: {pb['mid']}")
    ct = [x for x in rows if x["side"] == "CT"]
    rushes_lost = sum(1 for x in rows if x["side"] == "CT" and x["style"] == "rush" and not x["won"])
    if rushes_lost >= 2:
        ideas.append(f"Lost {rushes_lost} CT rounds to rushes. {G['anti_rush']}")
    if len(ct) >= 6 and not any(x["opening"] == "won" for x in ct[:6]):
        ideas.append(G["ct_aggr"])
    return dict(worked=worked, failed=failed, ideas=list(dict.fromkeys(ideas)))


# ----------------------------------------------------------------------------- best spots

def best_spots(events, deaths, rounds, team_of, members, place_track) -> dict:
    """sid -> side -> [(callout, kills, deaths)], best first. Callout = where the player stood at the kill/death."""
    if place_track is None or not len(place_track):
        return {}
    pt = place_track.sort_values("tick")
    last = {}
    for sid, g in pt.groupby("steamid"):
        last[sid] = (g["tick"].to_numpy(), g["place"].to_numpy())

    def place(sid, t):
        a = last.get(sid)
        if a is None:
            return None
        i = np.searchsorted(a[0], t, side="right") - 1
        return callout(a[1][i]) if i >= 0 and a[1][i] else None

    out = {}
    for r in deaths.itertuples():
        for sid, k in ((r.attacker, "k"), (r.victim, "d")):
            if sid not in members:
                continue
            tm = team_of(sid, int(r.tick))
            pl = place(sid, int(r.tick))
            if tm not in (2, 3) or not pl:
                continue
            side = "T" if tm == 2 else "CT"
            a = out.setdefault(sid, {}).setdefault(side, {}).setdefault(pl, dict(k=0, d=0))
            a[k] += 1
    return {sid: {side: sorted(((pl, a["k"], a["d"]) for pl, a in spots.items()), key=lambda x: (-(x[1] - x[2]), -x[1]))
                  for side, spots in sides.items()} for sid, sides in out.items()}


def suggest_setup(spots: dict, names: dict) -> list[tuple[str, str, int, int]]:
    """CT: give each player their best callout, one player per callout (greedy by kill-death margin)."""
    cand = sorted(((k - d, sid, pl, k, d) for sid, sides in spots.items() for pl, k, d in sides.get("CT", [])
                   if k + d >= 2), reverse=True)
    used_p, used_s, out = set(), set(), []
    for margin, sid, pl, k, d in cand:
        if sid in used_p or pl in used_s or margin < 0:
            continue
        used_p.add(sid)
        used_s.add(pl)
        out.append((names.get(sid, sid), pl, k, d))
    return out
