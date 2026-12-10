"""Compact per-round position data for the 2D top-down review in the HTML report."""
from __future__ import annotations

import numpy as np
import pandas as pd

from analysis import Settings, View, is_gun
from radar import to_pixel

GRID = 160   # silhouette resolution when no radar image is available


def _fallback_transform(ticks: pd.DataFrame) -> dict:
    alive = ticks[ticks["is_alive"].fillna(False).astype(bool)]
    x, y = alive["X"].astype(float), alive["Y"].astype(float)
    x0, x1, y0, y1 = x.quantile(0.001), x.quantile(0.999), y.quantile(0.001), y.quantile(0.999)
    span = max(x1 - x0, y1 - y0) * 1.08 or 1.0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = dict(source="outline", pos_x=cx - span / 2, pos_y=cy + span / 2, scale=span / 1024.0,
             width=1024, height=1024, img=None, lower_img=None, lower_max_z=None)
    # occupancy grid of everywhere anyone walked -> drawn as the map outline
    px, py = to_pixel(r, x.to_numpy()[::4], y.to_numpy()[::4])
    gx = np.clip((px / 1024 * GRID).astype(int), 0, GRID - 1)
    gy = np.clip((py / 1024 * GRID).astype(int), 0, GRID - 1)
    grid = np.zeros((GRID, GRID), dtype=np.uint8)
    grid[gy, gx] = 1
    r["outline"] = dict(n=GRID, rows=["".join("1" if v else "0" for v in row) for row in grid])
    return r


NADE_LIFE_S = {"smoke": 18.0, "molotov": 7.0, "flash": 0.6, "he": 0.6}   # how long each grenade stays drawn
NADE_RADIUS = {"smoke": 144, "molotov": 120, "flash": 60, "he": 90}       # world units


def _loadout(items) -> dict:
    """Inventory list -> primary, pistol, grenades (kinds)."""
    from analysis import weapon_class, weapon_name
    from utility import _inv_kind
    out = dict(gun=None, gc=None, pistol=None, nades=[])
    for it in items if isinstance(items, (list, tuple)) else []:
        k = _inv_kind(it)
        if k:
            out["nades"].append(k)
            continue
        c = weapon_class(it)
        if c == "pistol":
            out["pistol"] = weapon_name(it)
        elif c in ("rifle", "sniper", "smg", "shotgun", "heavy"):
            out["gun"], out["gc"] = weapon_name(it), c
    return out


def _round_buy(buys, t0, t1, pidx, view) -> list | None:
    """Each player's loadout once buying is done: weapons, grenades, armour, kit, money left, equipment value."""
    if buys is None or not len(buys):
        return None
    b = buys[buys["tick"].between(t0, t1)]
    if b.empty:
        return None
    b = b[b["tick"] == b["tick"].min()]
    num = lambda v: 0 if v is None or v != v else int(v)
    out = []
    for r in b.itertuples():
        if r.steamid not in pidx:
            continue
        lo = _loadout(getattr(r, "inventory", None))
        out.append(dict(i=pidx[r.steamid], tm=view.team_of(r.steamid, int(r.tick)),
                        eq=num(getattr(r, "current_equip_value", 0)), m=num(getattr(r, "balance", 0)),
                        a=num(getattr(r, "armor_value", 0)) > 0, h=bool(getattr(r, "has_helmet", False)),
                        k=bool(getattr(r, "has_defuser", False)), **lo))
    return out or None


def _flights(g: pd.DataFrame) -> list:
    """One entity id = several grenades (the game reuses ids), and a landed grenade keeps reporting its
    position: split where the samples jump in time or space, and drop the resting tail."""
    g = g.sort_values("tick")
    tk, x, y = g["tick"].to_numpy(), g["x"].to_numpy(float), g["y"].to_numpy(float)
    cut = np.flatnonzero((np.diff(tk) > 24) | (np.hypot(np.diff(x), np.diff(y)) > 300)) + 1
    out = []
    for part in np.split(np.arange(len(g)), cut):
        if len(part) < 2:
            continue
        px, py = x[part], y[part]
        moving = np.flatnonzero(np.hypot(np.diff(px), np.diff(py)) > 2)
        end = moving[-1] + 2 if len(moving) else 1
        out.append(g.iloc[part[:end]])
    return out


def _round_blinds(blinds, t0, t1, pidx, tps) -> list:
    """Who was flashed and for how long (ticks), for the white glow on their dot."""
    if blinds is None or not len(blinds):
        return []
    b = blinds[blinds["tick"].between(t0, t1) & (blinds["duration"] >= 0.3)]
    return [dict(i=pidx[r.victim], t=int(r.tick), d=int(round(float(r.duration) * tps)), a=pidx.get(r.attacker))
            for r in b.itertuples() if r.victim in pidx]


def build_replay(ticks, view: View, rounds, deaths, fires, duels, radar, s: Settings, hz: int = 8,
                 grenades=None, paths=None, buys=None, blinds=None) -> dict:
    radar = radar or _fallback_transform(ticks)
    step = max(1, int(round(s.tickrate / hz)))
    tail = int(2 * s.tickrate)
    me = view.player

    players = sorted(ticks["steamid"].dropna().unique(), key=lambda p: (p != me, str(view.names.get(p, p))))
    players = [p for p in players if ticks.loc[ticks["steamid"] == p, "team_num"].isin([2, 3]).any()]
    pidx = {p: i for i, p in enumerate(players)}
    pinfo = [dict(name=str(view.names.get(p, p)), me=p == me) for p in players]

    out_rounds = []
    for n, r in enumerate(rounds, 1):
        t0, t1 = int(r["start"]), int(r["end"]) + tail
        tk = np.arange(t0, t1 + 1, step)
        sub = ticks[ticks["tick"].isin(tk)]
        if sub.empty:
            continue
        idx = pd.Index(tk)
        wide = {c: sub.pivot_table(index="tick", columns="steamid", values=c, aggfunc="first").reindex(idx)
                for c in ("X", "Y", "Z", "yaw", "team_num")}
        alive = (sub.assign(a=sub["is_alive"].fillna(False).astype(bool).astype(int))
                 .pivot_table(index="tick", columns="steamid", values="a", aggfunc="first")
                 .reindex(idx).fillna(0))
        rp = []
        for p in players:
            if p not in wide["X"].columns:
                continue
            team = wide["team_num"][p].dropna()
            if team.empty or int(team.iloc[0]) not in (2, 3):
                continue
            x = wide["X"][p].ffill().bfill().to_numpy(float)
            y = wide["Y"][p].ffill().bfill().to_numpy(float)
            px, py = to_pixel(radar, x, y)
            entry = dict(i=pidx[p], t=int(team.iloc[0]),
                         x=np.round(px).astype(int).tolist(), y=np.round(py).astype(int).tolist(),
                         a=np.round(wide["yaw"][p].ffill().fillna(0).to_numpy(float)).astype(int).tolist(),
                         l="".join("1" if v else "0" for v in alive[p].to_numpy()) if p in alive.columns else "")
            if radar.get("lower_max_z") is not None:
                z = wide["Z"][p].ffill().bfill().to_numpy(float)
                entry["z"] = "".join("1" if v < radar["lower_max_z"] else "0" for v in z)
            rp.append(entry)

        rd = deaths[deaths["tick"].between(t0, t1)]
        kills = []
        for d in rd.itertuples():
            ai, vi = view.idx(d.tick), view.idx(d.tick)
            def pos(sid):
                row = ticks[(ticks["steamid"] == sid) & (ticks["tick"] <= d.tick)].tail(1)
                if row.empty:
                    return None
                return [round(v) for v in to_pixel(radar, float(row["X"].iloc[0]), float(row["Y"].iloc[0]))]
            kills.append(dict(tick=int(d.tick), a=pidx.get(d.attacker), v=pidx.get(d.victim),
                              ap=pos(d.attacker) if d.attacker else None, vp=pos(d.victim),
                              hs=bool(getattr(d, "headshot", False) or False),
                              w=str(getattr(d, "weapon", "") or "")))
        shots = fires[(fires["steamid"] == me) & fires["tick"].between(t0, t1) & fires["weapon"].map(is_gun)]
        flagged = [dict(tick=int(d.seen_tick), kind="FREEZE" if "FREEZE" in d.flags else "hesitation",
                        ms=None if d.on_to_shot_ms is None else round(d.on_to_shot_ms))
                   for d in duels if t0 <= d.seen_tick <= t1 and ({"FREEZE", "hesitation"} & set(d.flags))]
        nades = []
        if grenades is not None and len(grenades):
            g = grenades[grenades["tick"].between(t0, t1)]
            for row in g.itertuples():
                if not (np.isfinite(row.x) and np.isfinite(row.y)):
                    continue
                px_, py_ = to_pixel(radar, float(row.x), float(row.y))
                k = row.kind
                tm = view.team_of(row.steamid, int(row.tick)) if row.steamid else None
                nades.append(dict(t=int(row.tick), k=k, p=[round(px_), round(py_)],
                                  r=round(float(NADE_RADIUS.get(k, 80) / radar["scale"] * radar.get("width", 1024) / 1024.0), 1),
                                  d=int(NADE_LIFE_S.get(k, 1) * s.tickrate), tm=tm, me=row.steamid == me))
        trails = []
        if paths is not None and len(paths):
            pr = paths[paths["tick"].between(t0, t1)]
            for eid, whole in pr.groupby("eid", sort=False):
                for gdf in _flights(whole):
                    if len(gdf) < 2:
                        continue
                    px_, py_ = to_pixel(radar, gdf["x"].to_numpy(float), gdf["y"].to_numpy(float))
                    sid = gdf["steamid"].iloc[0] if "steamid" in gdf.columns else None
                    trails.append(dict(k=gdf["kind"].iloc[0], tk=gdf["tick"].astype(int).tolist(),
                                       x=np.round(px_).astype(int).tolist(), y=np.round(py_).astype(int).tolist(),
                                       tm=view.team_of(sid, int(gdf["tick"].iloc[0])) if sid else None, me=sid == me))
        out_rounds.append(dict(n=n, t0=t0, t1=t1, step=step, freeze_end=int(r["start"]), trails=trails,
                               end=int(r["end"]), players=rp, kills=kills,
                               shots=shots["tick"].astype(int).tolist(), flagged=flagged, nades=nades,
                               buy=_round_buy(buys, t0, int(r["end"]), pidx, view),
                               blinds=_round_blinds(blinds, t0, t1, pidx, s.tickrate)))

    my_kills, my_deaths = [], []
    for d in deaths.itertuples():
        if d.attacker == me and d.victim != me or d.victim == me:
            row = ticks[(ticks["steamid"] == me) & (ticks["tick"] <= d.tick)].tail(1)
            if row.empty:
                continue
            p = [round(v) for v in to_pixel(radar, float(row["X"].iloc[0]), float(row["Y"].iloc[0]))]
            rnd = next((k for k, r in enumerate(rounds, 1) if r["start"] <= d.tick <= r["end"] + tail), None)
            (my_deaths if d.victim == me else my_kills).append(dict(p=p, tick=int(d.tick), round=rnd))

    return dict(tickrate=s.tickrate, radar={k: v for k, v in radar.items() if k != "outline"},
                outline=radar.get("outline"), players=pinfo, rounds=out_rounds,
                my_kills=my_kills, my_deaths=my_deaths)
