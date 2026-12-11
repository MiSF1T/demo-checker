"""Duel detection, visibility and hesitation metrics for CS2 demos.

Works on plain pandas DataFrames so it can be tested without a demo file.
`demo_loader.load_demo()` produces these frames from a real .dem file.

Frames (column names after normalisation):
  ticks : tick, steamid, name, X, Y, Z, pitch, yaw, is_alive, team_num,
          active_weapon_name (optional), spotted_by (list[str] or None),
          place (optional)
  fires : tick, steamid, weapon
  hurts : tick, attacker, victim, dmg, weapon (optional), hitgroup (optional)
  deaths: tick, attacker, victim, weapon (optional), headshot (optional), assister (optional)
"""
from __future__ import annotations

from pathlib import Path

from dataclasses import dataclass, asdict, field
import math

import numpy as np
import pandas as pd

EYE_HEIGHT = 64.0          # standing eye height (units)
HEAD_HEIGHT = 64.0         # standing head centre, used for crosshair placement
AIM_POINT_HEIGHT = 58.0    # between head and upper chest, used for "on target"
NON_GUN_KEYWORDS = ("knife", "bayonet", "grenade", "flashbang", "smoke", "molotov",
                    "incgrenade", "decoy", "c4", "taser", "zeus", "inferno", "world", "fists",
                    "melee", "axe", "hammer", "spanner")


@dataclass
class Settings:
    tickrate: float = 64.0
    hit_radius: float = 14.0        # units around the aim point that count as "on target"
    min_on_target_deg: float = 1.0  # floor for the on-target cone at long range
    fov_half_yaw: float = 50.0      # enemy must be inside your view cone to count as "seen"
    fov_half_pitch: float = 35.0
    new_duel_gap_s: float = 0.75    # enemy unseen this long -> next sighting is a new duel
    dropout_s: float = 0.25         # brief loss of sight that does not end a duel
    max_duel_s: float = 4.0
    prefiring_window_s: float = 0.25  # already shooting just before sighting -> "prefire"
    hesitation_ms: float = 150.0    # on-target -> click longer than this = hesitation
    use_spotted: bool = True        # use the demo's spotted mask (line of sight)
    peek_speed: float = 100.0       # u/s at sighting above which you count as the peeker
    burst_gap_s: float = 0.20       # gap between shots that starts a new burst
    accurate_speed: float = 75.0    # u/s; fallback when the weapon's max speed is unknown (34% of a rifle's)
    accurate_share: float = 0.34    # a first shot is accurate below 34% of the weapon's max speed
    trade_window_s: float = 5.0


@dataclass
class Duel:
    round_tick: int
    enemy: str
    enemy_name: str
    weapon: str
    distance: float
    seen_tick: int
    on_target_tick: int | None = None
    first_shot_tick: int | None = None
    first_damage_tick: int | None = None
    enemy_first_damage_tick: int | None = None
    kill_tick: int | None = None
    outcome: str = "none"           # kill / died / traded_damage / none
    prefire: bool = False
    other_enemies_visible: int = 0
    my_speed: float = 0.0           # u/s at the moment of sighting
    peeking: bool = False
    cp_error_deg: float | None = None   # crosshair-to-head angle at sighting
    cp_pitch_deg: float | None = None   # signed: + = crosshair below head, - = above
    cp_yaw_deg: float | None = None     # horizontal distance to head
    cp_yaw_signed: float | None = None  # + = crosshair left of head, - = right
    place: str = ""
    flags: list[str] = field(default_factory=list)
    # derived (ms)
    seen_to_on_ms: float | None = None
    seen_to_shot_ms: float | None = None
    on_to_shot_ms: float | None = None
    seen_to_damage_ms: float | None = None
    seen_to_kill_ms: float | None = None
    first_to_damage: bool | None = None
    # how you peeked (peeks.py)
    peek: str = ""                  # short strafe / wide swing / crouch peek / donk slide / crab walk / jiggle / jump peek / hold
    peek_support: str = ""          # duo / utility / dry solo
    peek_flags: list[str] = field(default_factory=list)
    enemy_weapon: str = ""
    enemy_aim_deg: float | None = None   # his crosshair's angle off you at sighting
    enemy_speed: float | None = None     # his speed at sighting (u/s): he was the one peeking
    flick: str = ""                 # clean / over / under (flicks.py), "" = no 5°+ flick
    flick_deg: float | None = None

    def row(self) -> dict:
        d = asdict(self)
        d["flags"] = ";".join(self.flags)
        d["peek_flags"] = ";".join(self.peek_flags)
        return d


# ----------------------------------------------------------------------------- helpers

def _wrap180(a):
    return (a + 180.0) % 360.0 - 180.0


def _angles(px, py, pz, ex, ey, ez, height):
    """Yaw/pitch (CS convention: pitch positive = looking down) from P's eye to a point on E."""
    dx, dy = ex - px, ey - py
    dz = (ez + height) - (pz + EYE_HEIGHT)
    horiz = np.hypot(dx, dy)
    yaw = np.degrees(np.arctan2(dy, dx))
    pitch = -np.degrees(np.arctan2(dz, horiz))
    dist = np.sqrt(horiz ** 2 + dz ** 2)
    return yaw, pitch, dist


# run speed with each weapon in hand (u/s, CS2 weapon data); accurate below accurate_share of it
MAX_SPEED = {
    "ak47": 215, "m4a4": 225, "m4a1": 225, "m4a1s": 225, "m4a1silencer": 225, "m4a1_silencer": 225, "famas": 220, "galilar": 215,
    "aug": 220, "sg553": 210, "sg556": 210, "awp": 200, "ssg08": 230, "g3sg1": 215, "scar20": 215,
    "mp9": 240, "mac10": 240, "mp7": 220, "mp5sd": 235, "ump45": 230, "p90": 230, "ppbizon": 240, "bizon": 240,
    "nova": 220, "xm1014": 215, "mag7": 225, "sawedoff": 210, "negev": 150, "m249": 195,
    "glock": 240, "glock18": 240, "usps": 240, "uspsilencer": 240, "usp_silencer": 240, "hkp2000": 240, "p2000": 240, "p250": 240,
    "fiveseven": 240, "tec9": 240, "cz75a": 240, "cz75auto": 240, "elite": 240, "dualberettas": 240,
    "deagle": 230, "deserteagle": 230, "revolver": 220, "r8revolver": 220,
}


def accurate_speed(weapon: str, s: "Settings") -> float:
    """Speed under which a shot with this weapon is accurate (34% of its max speed; 81.6 u/s with a pistol)."""
    v = MAX_SPEED.get(weapon_key(weapon) if weapon else "")
    return v * s.accurate_share if v else s.accurate_speed


def weapon_key(w) -> str:
    if not isinstance(w, str):
        return ""
    w = w.lower().strip()
    for p in ("weapon_", "item_"):
        if w.startswith(p):
            w = w[len(p):]
    return w.replace("-", "").replace(" ", "")


def is_gun(weapon) -> bool:
    if not weapon or not isinstance(weapon, str):
        return True  # unknown -> don't exclude
    w = weapon.lower()
    return not any(k in w for k in NON_GUN_KEYWORDS)


_is_gun = is_gun  # backwards compatibility

WEAPON_CLASS = {
    "rifle": ("ak47", "m4a1", "m4a4", "m4a1silencer", "m4a1_silencer", "m4a1s", "galil", "galilar", "famas", "aug", "sg556", "sg553"),
    "sniper": ("awp", "ssg08", "scout", "g3sg1", "scar20"),
    "smg": ("mp9", "mac10", "mp7", "mp5", "mp5sd", "ump45", "ump", "p90", "bizon", "ppbizon"),
    "shotgun": ("nova", "xm1014", "mag7", "sawedoff"),
    "heavy": ("negev", "m249"),
    "pistol": ("glock", "glock18", "usp", "usps", "uspsilencer", "hkp2000", "p2000", "p250", "deagle",
               "deserteagle", "fiveseven", "tec9", "cz75a", "cz75auto", "elite", "dualberettas",
               "revolver", "r8revolver"),
}


WEAPON_NAMES = {
    "ak47": "AK-47", "m4a1": "M4A4", "m4a4": "M4A4", "m4a1_silencer": "M4A1-S", "m4a1silencer": "M4A1-S",
    "galilar": "Galil AR", "famas": "FAMAS", "aug": "AUG", "sg556": "SG 553", "awp": "AWP", "ssg08": "SSG 08",
    "g3sg1": "G3SG1", "scar20": "SCAR-20", "mp9": "MP9", "mac10": "MAC-10", "mp7": "MP7", "mp5sd": "MP5-SD",
    "ump45": "UMP-45", "p90": "P90", "bizon": "PP-Bizon", "nova": "Nova", "xm1014": "XM1014", "mag7": "MAG-7",
    "sawedoff": "Sawed-Off", "negev": "Negev", "m249": "M249", "glock": "Glock-18", "usp_silencer": "USP-S",
    "uspsilencer": "USP-S", "hkp2000": "P2000", "p250": "P250", "deagle": "Desert Eagle", "fiveseven": "Five-SeveN",
    "tec9": "Tec-9", "cz75a": "CZ75-Auto", "elite": "Dual Berettas", "revolver": "R8 Revolver", "taser": "Zeus x27",
}


def weapon_name(w) -> str:
    k = weapon_key(w)
    return WEAPON_NAMES.get(k, WEAPON_NAMES.get(k.replace("_", ""), str(w)))


def weapon_class(w) -> str:
    k = weapon_key(w)
    for cls, names in WEAPON_CLASS.items():
        if k in names or any(k.startswith(n) for n in names):
            return cls
    return "other"


def resolve_player(ticks: pd.DataFrame, who: str) -> str:
    ids = ticks[["steamid", "name"]].drop_duplicates()
    if who in set(ids["steamid"]):
        return who
    hit = ids[ids["name"].astype(str).str.lower().str.contains(who.lower(), na=False, regex=False)]
    if len(hit["steamid"].unique()) == 1:
        return hit["steamid"].iloc[0]
    names = ", ".join(f"{r.name} ({r.steamid})" for r in ids.itertuples())
    if not len(hit):
        raise SystemExit(f"Your player ({who}) is not in this demo. Players: {names}")
    raise SystemExit(f"Could not uniquely match player '{who}'. Players: {names}")


# ----------------------------------------------------------------------------- visibility

@dataclass
class View:
    """Everything about the player's point of view, aligned on one tick index."""
    player: str
    ticks: np.ndarray            # sorted unique ticks
    me: pd.DataFrame             # player's rows reindexed on ticks
    speed: np.ndarray            # horizontal speed u/s
    enemies: dict                # steamid -> dict of arrays
    names: dict
    team: pd.DataFrame           # wide: tick x steamid -> team_num
    alive: pd.DataFrame          # wide: tick x steamid -> bool

    def idx(self, tick) -> int:
        i = int(np.searchsorted(self.ticks, tick, side="right")) - 1
        return max(0, min(i, len(self.ticks) - 1))

    def any_enemy_visible(self, i: int) -> bool:
        return any(e["visible"][i] for e in self.enemies.values())

    def team_of(self, sid, tick):
        if sid not in self.team.columns:
            return None
        v = self.team[sid].iloc[self.idx(tick)]
        return None if pd.isna(v) else int(v)


def compute_view(ticks: pd.DataFrame, player: str, s: Settings) -> View:
    ticks = ticks.sort_values("tick")
    all_ticks = np.sort(ticks["tick"].unique())
    idx = pd.Index(all_ticks)

    me = ticks[ticks["steamid"] == player].drop_duplicates("tick").set_index("tick").reindex(idx)
    if me["X"].isna().all():
        raise SystemExit(f"No tick data for player {player}")
    names = ticks.drop_duplicates("steamid").set_index("steamid")["name"].to_dict()

    x, y = me["X"].to_numpy(float), me["Y"].to_numpy(float)
    dt = np.diff(all_ticks, prepend=all_ticks[0] - 1).astype(float)
    step = np.hypot(np.diff(x, prepend=x[0]), np.diff(y, prepend=y[0]))
    speed = np.nan_to_num(step / np.maximum(dt, 1) * s.tickrate)
    speed[speed > 1000] = 0.0       # teleports (round start)

    team = ticks.pivot_table(index="tick", columns="steamid", values="team_num", aggfunc="first").reindex(idx)
    alive = (ticks.assign(a=ticks["is_alive"].fillna(False).astype(bool).astype(int))
             .pivot_table(index="tick", columns="steamid", values="a", aggfunc="first")
             .reindex(idx).fillna(0).astype(bool))

    enemies_ids = [sid for sid in ticks["steamid"].unique()
                   if sid != player and ticks.loc[ticks["steamid"] == sid, "team_num"].isin([2, 3]).any()]
    my_alive = me["is_alive"].fillna(False).astype(bool).to_numpy()
    my_team = me["team_num"].to_numpy()
    mp, myaw = me["pitch"].to_numpy(float), me["yaw"].to_numpy(float)
    z = me["Z"].to_numpy(float)

    per = {}
    for e in enemies_ids:
        en = ticks[ticks["steamid"] == e].drop_duplicates("tick").set_index("tick").reindex(idx)
        enemy_now = (en["team_num"].to_numpy() != my_team) & np.isin(en["team_num"].to_numpy(), [2, 3])
        both_alive = my_alive & en["is_alive"].fillna(False).astype(bool).to_numpy() & enemy_now
        ex, ey, ez = en["X"].to_numpy(float), en["Y"].to_numpy(float), en["Z"].to_numpy(float)
        yaw_b, pitch_b, dist = _angles(x, y, z, ex, ey, ez, AIM_POINT_HEIGHT)
        yaw_h, pitch_h, _ = _angles(x, y, z, ex, ey, ez, HEAD_HEIGHT)

        dyaw = np.abs(_wrap180(yaw_b - myaw))
        dpitch = np.abs(pitch_b - mp)
        ang_err = np.hypot(dyaw, dpitch)
        in_fov = (dyaw <= s.fov_half_yaw) & (dpitch <= s.fov_half_pitch)
        if s.use_spotted and "spotted_by" in en.columns:
            spotted = np.array([isinstance(v, (list, tuple, set, np.ndarray)) and player in
                                {str(q) for q in v} for v in en["spotted_by"].to_numpy()])
        else:
            spotted = np.ones(len(idx), dtype=bool)
        visible = both_alive & in_fov & spotted & ~np.isnan(dist)
        cone = np.maximum(np.degrees(np.arctan2(s.hit_radius, np.nan_to_num(dist, nan=1e9))),
                          s.min_on_target_deg)
        per[e] = dict(
            visible=visible,
            on_target=both_alive & (ang_err <= cone),
            dist=dist,
            head_yaw_err=np.abs(_wrap180(yaw_h - myaw)),
            head_yaw_signed=_wrap180(myaw - yaw_h),   # + = crosshair to the left of the head
            head_pitch_err=mp - pitch_h,          # + = crosshair below head
        )
    return View(player, all_ticks, me, speed, per, names, team, alive)


# ----------------------------------------------------------------------------- duels

def find_duels(ticks, fires, hurts, deaths, player: str, s: Settings | None = None,
               view: View | None = None) -> list[Duel]:
    s = s or Settings()
    tps = s.tickrate
    view = view or compute_view(ticks, player, s)
    all_ticks, me = view.ticks, view.me

    my_fires = np.sort(fires.loc[(fires["steamid"] == player) & fires["weapon"].map(is_gun), "tick"].to_numpy())
    gap, drop = int(s.new_duel_gap_s * tps), int(s.dropout_s * tps)
    max_len, pre = int(s.max_duel_s * tps), int(s.prefiring_window_s * tps)
    has_place = "place" in me.columns

    def first_in(arr, lo, hi):
        i = np.searchsorted(arr, lo, side="left")
        return int(arr[i]) if i < len(arr) and arr[i] <= hi else None

    duels: list[Duel] = []
    for e, d in view.enemies.items():
        vis = d["visible"]
        pos = np.flatnonzero(vis)
        if not len(pos):
            continue
        starts = [pos[0]] + [pos[i] for i in range(1, len(pos))
                             if all_ticks[pos[i]] - all_ticks[pos[i - 1]] > gap]
        for st in starts:
            seen = int(all_ticks[st])
            j, end = st, st
            while j < len(vis) and all_ticks[j] - seen <= max_len:
                if vis[j]:
                    end = j
                elif all_ticks[j] - all_ticks[end] > drop:
                    break
                j += 1
            end_tick = int(all_ticks[end])
            for victim in (e, player):
                dd = deaths[(deaths["victim"] == victim) & deaths["tick"].between(seen, end_tick + drop)]
                if len(dd):
                    end_tick = min(end_tick, int(dd["tick"].min()))
            window_end = end_tick + drop

            weapon = me["active_weapon_name"].iloc[st] if "active_weapon_name" in me.columns else None
            hy, hp = float(d["head_yaw_err"][st]), float(d["head_pitch_err"][st])
            duel = Duel(round_tick=seen, enemy=e, enemy_name=str(view.names.get(e, e)),
                        weapon=str(weapon) if isinstance(weapon, str) else "",
                        distance=float(d["dist"][st]), seen_tick=seen,
                        my_speed=float(view.speed[st]),
                        cp_yaw_deg=hy, cp_pitch_deg=hp, cp_yaw_signed=float(d["head_yaw_signed"][st]), cp_error_deg=float(math.hypot(hy, hp)),
                        place=str(me["place"].iloc[st]) if has_place and isinstance(me["place"].iloc[st], str) else "")
            duel.peeking = duel.my_speed >= s.peek_speed

            ot = np.flatnonzero(d["on_target"][st:min(len(vis), end + 1 + drop)])
            if len(ot):
                duel.on_target_tick = int(all_ticks[st + ot[0]])
            duel.first_shot_tick = first_in(my_fires, seen, window_end)
            duel.prefire = first_in(my_fires, seen - pre, seen - 1) is not None

            h_me = hurts[(hurts["attacker"] == player) & (hurts["victim"] == e) & hurts["tick"].between(seen, window_end)]
            h_en = hurts[(hurts["attacker"] == e) & (hurts["victim"] == player) & hurts["tick"].between(seen - pre, window_end)]
            duel.first_damage_tick = int(h_me["tick"].min()) if len(h_me) else None
            duel.enemy_first_damage_tick = int(h_en["tick"].min()) if len(h_en) else None

            killed = deaths[(deaths["victim"] == e) & (deaths["attacker"] == player)
                            & deaths["tick"].between(seen, window_end + drop)]
            died = deaths[(deaths["victim"] == player) & (deaths["attacker"] == e)
                          & deaths["tick"].between(seen, window_end + drop)]
            if len(killed):
                duel.outcome, duel.kill_tick = "kill", int(killed["tick"].min())
            elif len(died):
                duel.outcome = "died"
            elif duel.first_damage_tick or duel.enemy_first_damage_tick:
                duel.outcome = "traded_damage"
            duel.other_enemies_visible = int(sum(o["visible"][st] for k, o in view.enemies.items() if k != e))

            _derive(duel, tps, s)
            if (duel.first_shot_tick is None and duel.first_damage_tick is None
                    and duel.enemy_first_damage_tick is None and duel.outcome == "none"):
                continue
            duels.append(duel)

    duels.sort(key=lambda x: x.seen_tick)
    return duels


def _derive(d: Duel, tps: float, s: Settings):
    ms = lambda a, b: None if a is None or b is None else (b - a) * 1000.0 / tps
    d.seen_to_on_ms = ms(d.seen_tick, d.on_target_tick)
    d.seen_to_shot_ms = ms(d.seen_tick, d.first_shot_tick)
    d.seen_to_damage_ms = ms(d.seen_tick, d.first_damage_tick)
    d.seen_to_kill_ms = ms(d.seen_tick, d.kill_tick)
    if d.on_target_tick is not None and d.first_shot_tick is not None:
        d.on_to_shot_ms = ms(d.on_target_tick, d.first_shot_tick)
    if d.first_damage_tick is not None or d.enemy_first_damage_tick is not None:
        mine = d.first_damage_tick if d.first_damage_tick is not None else math.inf
        theirs = d.enemy_first_damage_tick if d.enemy_first_damage_tick is not None else math.inf
        d.first_to_damage = mine <= theirs

    if d.prefire:
        d.flags.append("prefire")
    if d.other_enemies_visible:
        d.flags.append("multi_enemy")
    if not is_gun(d.weapon):
        d.flags.append("non_gun")
    if d.on_target_tick is not None and d.first_shot_tick is None and d.outcome == "died":
        d.flags.append("FREEZE")
    elif d.on_to_shot_ms is not None and d.on_to_shot_ms > s.hesitation_ms:
        d.flags.append("hesitation")
    if d.on_to_shot_ms is not None and d.on_to_shot_ms < 0:
        d.flags.append("shot_before_on_target")


# ----------------------------------------------------------------------------- summary

def clean(duels: list[Duel]) -> list[Duel]:
    """Duels usable for reaction stats: a gun, a single enemy, not already shooting."""
    return [d for d in duels if not ({"prefire", "multi_enemy", "non_gun"} & set(d.flags))]


def _stats(vals):
    v = np.array([x for x in vals if x is not None and not (isinstance(x, float) and math.isnan(x))], dtype=float)
    if not len(v):
        return None
    return dict(n=int(len(v)), median=float(np.median(v)), mean=float(np.mean(v)),
                p25=float(np.percentile(v, 25)), p75=float(np.percentile(v, 75)))


def summarize(duels: list[Duel], s: Settings | None = None) -> dict:
    s = s or Settings()
    c = clean(duels)
    dwell = [d.on_to_shot_ms for d in c if d.on_to_shot_ms is not None and d.on_to_shot_ms >= 0]
    freezes = [d for d in c if "FREEZE" in d.flags]
    hes = [d for d in c if "hesitation" in d.flags]
    aimed = [d for d in c if d.on_target_tick is not None]
    ftd = [d.first_to_damage for d in c if d.first_to_damage is not None]

    med = float(np.median(dwell)) if dwell else None
    if med is None:
        severity = "unknown (no clean duels)"
    elif med < 120 and not freezes:
        severity = "low"
    elif med < 200:
        severity = "moderate"
    else:
        severity = "severe"

    return dict(
        duels_total=len(duels), duels_clean=len(c),
        seen_to_on_ms=_stats([d.seen_to_on_ms for d in c]),
        seen_to_shot_ms=_stats([d.seen_to_shot_ms for d in c if d.seen_to_shot_ms is not None and d.seen_to_shot_ms >= 0]),
        on_to_shot_ms=_stats(dwell),
        seen_to_damage_ms=_stats([d.seen_to_damage_ms for d in c]),
        seen_to_kill_ms=_stats([d.seen_to_kill_ms for d in c]),
        hesitation_rate=(len(hes) + len(freezes)) / len(aimed) if aimed else None,
        freezes=len(freezes),
        first_to_damage_rate=(sum(ftd) / len(ftd)) if ftd else None,
        kills=sum(d.outcome == "kill" for d in duels),
        deaths=sum(d.outcome == "died" for d in duels),
        severity=severity,
        hesitation_threshold_ms=s.hesitation_ms,
    )


def load_duels(path) -> list[Duel]:
    """Duels back from a report's duels.csv (re-rendering without the demo)."""
    import dataclasses
    import pandas as pd
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        return []
    df = pd.read_csv(p, dtype={"enemy": str, "enemy_name": str, "place": str, "flags": str, "peek_flags": str,
                               "peek": str, "peek_support": str, "enemy_weapon": str, "flick": str}, float_precision="round_trip")
    fs = {f.name: str(f.type) for f in dataclasses.fields(Duel)}
    out = []
    for r in df.to_dict("records"):
        kw = {}
        for k, v in r.items():
            if k not in fs:
                continue
            if isinstance(v, float) and v != v:
                v = None
            if k in ("flags", "peek_flags"):
                v = [x for x in str(v or "").split(";") if x]
            elif v is not None and "int" in fs[k] and "float" not in fs[k]:
                v = int(v)
            elif v is not None and fs[k].startswith("bool"):
                v = bool(v)
            elif k in ("enemy", "enemy_name", "place", "weapon", "outcome", "peek", "peek_support", "enemy_weapon", "flick"):
                v = "" if v is None else str(v)
            if v is None and fs[k] in ("str", "float", "int", "bool"):
                continue                                    # keep the dataclass default
            kw[k] = v
        out.append(Duel(**kw))
    return out
