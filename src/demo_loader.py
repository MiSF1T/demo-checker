"""Load a CS2 .dem into the DataFrames used by analysis.py / stats.py (requires demoparser2)."""
from __future__ import annotations

import pandas as pd

TICK_PROPS = ["X", "Y", "Z", "pitch", "yaw", "is_alive", "team_num"]
OPTIONAL_PROPS = {"active_weapon_name": "active_weapon_name",
                  "approximate_spotted_by": "spotted_by",
                  "is_warmup_period": "is_warmup_period",
                  "current_equip_value": "equip",
                  "duck_amount": "duck_amount",            # 0 standing … 1 fully crouched
                  "ducked": "ducked"}


def _col(df: pd.DataFrame, *names, default=None):
    for n in names:
        if n in df.columns:
            return df[n]
    if default is not None or len(df) == 0:
        return pd.Series([default] * len(df), index=df.index, dtype=object)
    raise KeyError(f"none of {names} in columns {list(df.columns)}")


def _sid(series: pd.Series) -> pd.Series:
    def conv(v):
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return None
        if isinstance(v, float):
            return str(int(v))
        return str(v)
    return series.map(conv)


def _ids(v):
    if v is None or isinstance(v, (str, bytes)) or not hasattr(v, "__iter__"):
        return None
    return [str(int(x)) if isinstance(x, float) else str(x) for x in v]


def _event(p, name) -> pd.DataFrame:
    try:
        df = p.parse_event(name)
        return df if isinstance(df, pd.DataFrame) else pd.DataFrame(df)
    except Exception:
        return pd.DataFrame()


def _projectile_kind(v):
    t = str(v).lower()
    if "smoke" in t:
        return "smoke"
    if "flash" in t:
        return "flash"
    if "molotov" in t or "incendiary" in t or "incgrenade" in t:
        return "molotov"
    if "hegrenade" in t or "he_grenade" in t or t.endswith("hegrenadeprojectile") or t == "he":
        return "he"
    if "decoy" in t:
        return "decoy"
    return None


def load_demo(path: str, with_events: bool = False):
    try:
        from demoparser2 import DemoParser
    except ImportError as e:  # pragma: no cover
        raise SystemExit("demoparser2 is not installed: pip install demoparser2") from e

    p = DemoParser(path)
    header = p.parse_header() or {}

    # find which optional props this demo/parser version supports (cheap probe on a few ticks)
    usable = []
    for prop in OPTIONAL_PROPS:
        try:
            p.parse_ticks([prop], ticks=[1000, 2000])
            usable.append(prop)
        except Exception:
            pass
    ticks = p.parse_ticks(TICK_PROPS + usable)
    ticks = ticks.rename(columns={k: v for k, v in OPTIONAL_PROPS.items() if k in usable})
    ticks["steamid"] = _sid(ticks["steamid"])
    if "is_warmup_period" in ticks.columns:
        ticks = ticks[~ticks["is_warmup_period"].fillna(False).astype(bool)]
    if "spotted_by" in ticks.columns:
        ticks["spotted_by"] = ticks["spotted_by"].map(_ids)
    start = int(ticks["tick"].min()) if len(ticks) else 0

    f = _event(p, "weapon_fire")
    fires = pd.DataFrame({"tick": f.get("tick", pd.Series(dtype=int)),
                          "steamid": _sid(_col(f, "user_steamid")), "weapon": _col(f, "weapon")})

    h = _event(p, "player_hurt")
    hurts = pd.DataFrame({"tick": h.get("tick", pd.Series(dtype=int)),
                          "attacker": _sid(_col(h, "attacker_steamid")),
                          "victim": _sid(_col(h, "user_steamid")),
                          "dmg": pd.to_numeric(_col(h, "dmg_health"), errors="coerce").fillna(0),
                          "health": pd.to_numeric(_col(h, "health", default=float("nan")), errors="coerce"),   # left after the hit
                          "weapon": _col(h, "weapon", default=""),
                          "hitgroup": _col(h, "hitgroup", default="")})

    d = _event(p, "player_death")
    deaths = pd.DataFrame({"tick": d.get("tick", pd.Series(dtype=int)),
                           "attacker": _sid(_col(d, "attacker_steamid")),
                           "victim": _sid(_col(d, "user_steamid")),
                           "assister": _sid(_col(d, "assister_steamid", default="")).map(lambda v: v or None),
                           "weapon": _col(d, "weapon", default=""),
                           "headshot": _col(d, "headshot", default=False),
                           "assistedflash": _col(d, "assistedflash", default=False)})

    fires, hurts, deaths = (x[x["tick"] >= start].reset_index(drop=True) for x in (fires, hurts, deaths))
    if not with_events:
        return header, ticks, fires, hurts, deaths

    events = {}
    for name in ("round_freeze_end", "round_end", "bomb_planted", "bomb_defused", "bomb_exploded"):
        e = _event(p, name)
        events[name] = e[e["tick"] >= start].reset_index(drop=True) if len(e) else e
    for name in ("bomb_planted", "bomb_defused"):
        if len(events[name]):
            events[name]["steamid"] = _sid(_col(events[name], "user_steamid"))
    b = _event(p, "player_blind")
    if len(b):
        events["player_blind"] = pd.DataFrame({
            "tick": b["tick"], "attacker": _sid(_col(b, "attacker_steamid")),
            "victim": _sid(_col(b, "user_steamid")),
            "duration": pd.to_numeric(_col(b, "blind_duration", default=0), errors="coerce").fillna(0)})
        events["blind_source"] = "player_blind events"
    # where each grenade went off (thrower + position), for the utility tab and map
    rows = []
    for name, kind in (("flashbang_detonate", "flash"), ("hegrenade_detonate", "he"),
                       ("smokegrenade_detonate", "smoke"), ("molotov_detonate", "molotov")):
        e = _event(p, name)
        if len(e) and "tick" in e.columns:
            rows.append(pd.DataFrame({"tick": e["tick"], "steamid": _sid(_col(e, "user_steamid", default="")),
                                      "kind": kind,
                                      "x": pd.to_numeric(_col(e, "x", default=float("nan")), errors="coerce"),
                                      "y": pd.to_numeric(_col(e, "y", default=float("nan")), errors="coerce")}))
    if rows:
        g = pd.concat(rows, ignore_index=True)
        events["grenades"] = g[g["tick"] >= start].reset_index(drop=True)
    # no player_blind events (some broadcast demos): read flash_duration right after each flash went off
    if "player_blind" not in events and "grenades" in events:
        try:
            fl = events["grenades"][events["grenades"]["kind"] == "flash"]
            if len(fl):
                # flash_duration keeps its last value after the blind wears off, so only a value that
                # changed across the pop is a new blind (otherwise every flash re-blinds everyone flashed earlier)
                pops = sorted({int(x) for x in fl["tick"]})
                fd = p.parse_ticks(["flash_duration"], ticks=sorted({t + 2 for t in pops} | {t - 1 for t in pops}))
                if len(fd) and "flash_duration" in fd.columns:
                    fd["steamid"] = _sid(fd["steamid"])
                    fd["flash_duration"] = pd.to_numeric(fd["flash_duration"], errors="coerce").fillna(0)
                    before = {(int(r.tick) + 1, r.steamid): r.flash_duration for r in fd.itertuples()}
                    fd = fd[fd["tick"].isin({t + 2 for t in pops})]
                    fd = fd[[r.flash_duration > 0 and abs(r.flash_duration - before.get((int(r.tick) - 2, r.steamid), 0)) > 1e-3
                             for r in fd.itertuples()]]
                    thrower = dict(zip(fl["tick"].astype(int) + 2, fl["steamid"]))
                    events["player_blind"] = pd.DataFrame({
                        "tick": fd["tick"].astype(int) - 2, "attacker": fd["tick"].astype(int).map(thrower),
                        "victim": fd["steamid"], "duration": pd.to_numeric(fd["flash_duration"], errors="coerce")
                    }).reset_index(drop=True)
                    events["blind_source"] = "flash_duration (no player_blind events in this demo)"
        except Exception:
            pass
    # grenade flight paths (projectile positions), thinned to ~16 per second
    try:
        gp = p.parse_grenades()
        gp = gp if isinstance(gp, pd.DataFrame) else pd.DataFrame(gp)
        if len(gp):
            cols = {c.lower(): c for c in gp.columns}
            pick = lambda *n: next((cols[x] for x in n if x in cols), None)
            cx, cy, cz, ct = pick("x"), pick("y"), pick("z"), pick("tick")
            ce, ck, cs = pick("grenade_entity_id", "entity_id", "entityid"), pick("grenade_type", "type"), \
                pick("thrower_steamid", "steamid", "user_steamid")
            if cx and cy and ct and ce and ck:
                df = pd.DataFrame({"tick": pd.to_numeric(gp[ct], errors="coerce"), "eid": gp[ce], "x": pd.to_numeric(gp[cx], errors="coerce"),
                                   "y": pd.to_numeric(gp[cy], errors="coerce"),
                                   "z": pd.to_numeric(gp[cz], errors="coerce") if cz else float("nan"),
                                   "steamid": _sid(gp[cs]) if cs else None,
                                   "kind": gp[ck].map(_projectile_kind)})
                df = df[df["kind"].notna() & df["x"].notna() & df["tick"].notna()]
                df = df.assign(tick=df["tick"].astype(int))
                df = df[df["tick"] >= start]
                df = df[(df["tick"] % 4 == 0) | (df.groupby("eid")["tick"].transform("max") == df["tick"])
                        | (df.groupby("eid")["tick"].transform("min") == df["tick"])]
                events["grenade_paths"] = df.sort_values(["eid", "tick"]).reset_index(drop=True)
    except Exception:
        pass

    # what everyone carried the tick before they died (unused grenades = wasted money)
    dts = sorted({int(t) - 1 for t in deaths["tick"]})
    try:
        if dts:
            inv = p.parse_ticks(["inventory"], ticks=dts)
            if len(inv) and "inventory" in inv.columns:
                inv["steamid"] = _sid(inv["steamid"])
                events["inventory"] = inv[["tick", "steamid", "inventory"]].reset_index(drop=True)
    except Exception:
        pass
    # callout name ("Long A", "Ramp") of everyone at each death, for "where does who die" in squad reports
    try:
        if dts:
            pl = p.parse_ticks(["last_place_name"], ticks=dts)
            if len(pl) and "last_place_name" in pl.columns:
                pl["steamid"] = _sid(pl["steamid"])
                events["places"] = pl[["tick", "steamid", "last_place_name"]].rename(
                    columns={"last_place_name": "place"}).reset_index(drop=True)
    except Exception:
        pass
    # callout of everyone once per second, for site positions and setups (tactics.py)
    try:
        if len(ticks):
            sample = list(range(start, int(ticks["tick"].max()) + 1, 64))
            pt = p.parse_ticks(["last_place_name"], ticks=sample)
            if len(pt) and "last_place_name" in pt.columns:
                pt["steamid"] = _sid(pt["steamid"])
                events["place_track"] = pt[["tick", "steamid", "last_place_name"]].rename(
                    columns={"last_place_name": "place"}).reset_index(drop=True)
    except Exception:
        pass
    # what everyone bought: loadout once buying is done (20 s after freeze end, or just before the first kill)
    try:
        fe = events.get("round_freeze_end")
        if fe is not None and len(fe):
            tps = 64
            dt_ = sorted(int(x) for x in deaths["tick"])
            snaps = []
            for f in sorted(int(x) for x in fe["tick"]):
                first = next((d for d in dt_ if d > f), None)
                snaps.append(min(f + 20 * tps, first - 1) if first else f + 20 * tps)
            props = ["inventory", "balance", "armor_value", "has_helmet", "has_defuser", "current_equip_value"]
            try:
                bt = p.parse_ticks(props, ticks=sorted(set(snaps)))
            except Exception:                    # older parser without some of these: keep what it has
                props = ["inventory", "current_equip_value"]
                bt = p.parse_ticks(props, ticks=sorted(set(snaps)))
            if len(bt) and "inventory" in bt.columns:
                bt["steamid"] = _sid(bt["steamid"])
                events["buys"] = bt[["tick", "steamid"] + [c for c in props if c in bt.columns]].reset_index(drop=True)
    except Exception:
        pass
    events["ranks"] = read_ranks(p, int(ticks["tick"].max()) if len(ticks) else 0)
    return header, ticks, fires, hurts, deaths, events


# Premier / competitive rating as the game server knows it. m_iCompetitiveRanking is the rating going into
# the match; the predicted values are what it becomes after a win / loss / tie (the server shows these).
RANK_PROPS = {"rank": ("rank", "CCSPlayerController.m_iCompetitiveRanking"),
              "rank_if_win": ("rank_if_win", "CCSPlayerController.m_iCompetitiveRankingPredicted_Win"),
              "rank_if_loss": ("rank_if_loss", "CCSPlayerController.m_iCompetitiveRankingPredicted_Loss"),
              "rank_if_tie": ("rank_if_tie", "CCSPlayerController.m_iCompetitiveRankingPredicted_Tie"),
              "rank_type": ("comp_rank_type", "CCSPlayerController.m_iCompetitiveRankType"),
              "wins": ("comp_wins", "CCSPlayerController.m_iCompetitiveWins")}


def read_ranks(p, last_tick: int) -> dict:
    """steamid -> {rank, rank_if_win, rank_if_loss, rank_if_tie, rank_type, wins}; {} if unavailable."""
    out: dict = {}
    if not last_tick:
        return out
    probe = [max(1, last_tick - 64 * 30), last_tick - 64, last_tick]
    for key, names in RANK_PROPS.items():
        for name in names:
            try:
                df = p.parse_ticks([name], ticks=probe)
            except Exception:
                continue
            col = name if name in df.columns else next((c for c in df.columns if c not in ("tick", "steamid", "name")), None)
            if col is None or not len(df):
                continue
            df = df.sort_values("tick")
            for sid, g in df.groupby(_sid(df["steamid"])):
                v = pd.to_numeric(g[col], errors="coerce").dropna()
                if len(v):
                    out.setdefault(str(sid), {})[key] = int(v.iloc[-1])
            break
    return out
