"""HLTV Rating 3.0-style estimate (experimental, not used in the reports yet).

HLTV publishes the structure and the weights of Rating 3.0 but not the formula:
  six sub-ratings  Kills 25% · Damage 15% · Multi-kills 4% · Round Swing 33% · Survival 15% · KAST 8%
  economy-adjusted, Round Swing = change in round win probability credited to players.

This module rebuilds that structure from demo events. Everything HLTV doesn't publish is a
parameter in rating3_params.json (defaults below), which rating3_calibrate.py fits against
HLTV's published ratings for pro matches:
  * win-probability model (logistic on players alive, bomb planted, equipment difference)
  * how a kill's swing is shared (killer / damage dealers / flash assist), trade refunds
  * the economy discount for kills and damage
  * per-sub-rating average and spread, and the global spread k:
        rating = a + k * sum_i  w_i * (x_i - mean_i) / sd_i            (shape "linear")
        rating = exp(c + k * sum_i  w_i * (x_i - mean_i) / sd_i)        (shape "exp")
    The calibrator keeps whichever shape predicts HLTV better. On pro data HLTV's scale
    behaves multiplicatively: big games stretch upward, bad games flatten out above 0.
"""
from __future__ import annotations

import copy
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

PARAMS_FILE = Path("rating3_params.json")
CACHE = Path("cache/r3")
SUBS = ["kills", "damage", "multi", "swing", "survival", "kast"]

DEFAULTS = {
    "version": 1,
    "calibrated": False,
    "weights": {"kills": 0.25, "damage": 0.15, "multi": 0.04, "swing": 0.33, "survival": 0.15, "kast": 0.08},
    # per-map averages and spreads of the raw values (pro-level guesses until calibrated)
    "means": {"kills": 0.68, "damage": 78.0, "multi": 1.30, "swing": 0.0, "survival": 0.32, "kast": 0.72},
    "sds": {"kills": 0.17, "damage": 18.0, "multi": 0.55, "swing": 0.030, "survival": 0.10, "kast": 0.09},
    "k": 0.30,
    "shape": "linear",          # "linear" or "exp" (set by calibration)
    "c": 0.0,                   # offset for the exp shape
    "a": 1.0,                   # average rating for the linear shape (HLTV's pro average is above 1)
    # P(T wins round) = sigmoid(b0 + b_diff*(alive T - alive CT) + b_planted*planted + b_eq*(equip T - equip CT)/1000)
    "winprob": {"b0": -0.10, "b_diff": 0.75, "b_planted": 0.90, "b_eq": 0.06},
    "swing_shares": {"killer": 0.45, "damage": 0.40, "flash": 0.15},
    "traded_death_refund": 0.30,   # share of a traded death's loss given back (taken from the trader's kill credit)
    "victim_loss_share": 1.0,      # share of a death's loss the victim carries; the rest is spread over teammates alive
    "swing_scale": 1.0,            # display scale so Swing % lines up with HLTV's (fitted; doesn't change the rating)
    "eco": {"per_1000": 0.05, "min": 0.6, "max": 1.4},
    "trade_window_s": 5.0,
    "tickrate": 64.0,
}


def load_params(path: Path | None = None) -> dict:
    path = path or PARAMS_FILE
    p = copy.deepcopy(DEFAULTS)
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        for k, v in saved.items():
            if isinstance(v, dict) and isinstance(p.get(k), dict):
                p[k].update(v)
            else:
                p[k] = v
    return p


def save_params(p: dict, path: Path | None = None):
    path = path or PARAMS_FILE
    path.write_text(json.dumps(p, indent=2), encoding="utf-8")


# ----------------------------------------------------------------------------- extraction

def _sid(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, float):
        return str(int(v))
    s = str(v)
    return s if s and s not in ("0", "None", "nan") else None


def extract(path: str | Path, use_cache=True) -> dict:
    """Everything the estimate needs, as plain JSON (cached in cache/r3/<demo>.json)."""
    path = Path(path)
    CACHE.mkdir(parents=True, exist_ok=True)
    cf = CACHE / f"{path.stem}.json"
    if use_cache and cf.exists() and cf.stat().st_mtime >= path.stat().st_mtime:
        return json.loads(cf.read_text(encoding="utf-8"))

    from demoparser2 import DemoParser
    from demo_loader import _col, _event
    from stats import _winner

    p = DemoParser(str(path))
    header = p.parse_header() or {}
    fe = _event(p, "round_freeze_end")
    re_ = _event(p, "round_end")
    starts = sorted(int(t) for t in fe["tick"]) if len(fe) else []
    ends = re_.sort_values("tick") if len(re_) else None

    # players, teams and equipment at the start of each round
    snap = {}
    if starts:
        cols = ["team_num", "is_alive", "current_equip_value"]
        try:
            tk = p.parse_ticks(cols, ticks=[t + 1 for t in starts])
        except Exception:
            tk = p.parse_ticks(["team_num", "is_alive"], ticks=[t + 1 for t in starts])
        for r in tk.to_dict("records"):
            sid = _sid(r.get("steamid"))
            if not sid or r.get("team_num") not in (2, 3):
                continue
            snap.setdefault(int(r["tick"]) - 1, {})[sid] = dict(
                team=int(r["team_num"]), eq=float(r.get("current_equip_value") or 0), name=str(r.get("name", "")))

    rounds = []
    for i, st in enumerate(starts):
        nxt = starts[i + 1] if i + 1 < len(starts) else 10 ** 12
        if ends is None:
            break
        e = ends[(ends["tick"] > st) & (ends["tick"] <= nxt)]
        if not len(e) or st not in snap:
            continue
        row = e.iloc[0]
        w = _winner(row.get("winner"))
        if w not in (2, 3):
            continue
        rounds.append(dict(start=st, end=int(row["tick"]), winner=w, players=snap[st]))

    d = _event(p, "player_death")
    deaths = [dict(tick=int(t), attacker=_sid(a), victim=_sid(v), assister=_sid(s), flash=bool(f) if f is not None else False,
                   weapon=str(w or ""))
              for t, a, v, s, f, w in zip(d.get("tick", []), _col(d, "attacker_steamid"), _col(d, "user_steamid"),
                                          _col(d, "assister_steamid", default=None), _col(d, "assistedflash", default=False),
                                          _col(d, "weapon", default=""))] if len(d) else []
    h = _event(p, "player_hurt")
    hurts = [dict(tick=int(t), attacker=_sid(a), victim=_sid(v), dmg=float(x or 0))
             for t, a, v, x in zip(h.get("tick", []), _col(h, "attacker_steamid"), _col(h, "user_steamid"),
                                   _col(h, "dmg_health"))] if len(h) else []
    bomb = []
    for name, kind in (("bomb_planted", "plant"), ("bomb_defused", "defuse"), ("bomb_exploded", "explode")):
        b = _event(p, name)
        if len(b):
            bomb += [dict(tick=int(t), kind=kind, player=_sid(u)) for t, u in zip(b["tick"], _col(b, "user_steamid", default=None))]
    names = {}
    for r in rounds:
        for sid, info in r["players"].items():
            if info["name"]:
                names[sid] = info["name"]
    out = dict(demo=path.name, map=header.get("map_name", ""), tickrate=64.0, rounds=rounds, deaths=deaths,
               hurts=hurts, bomb=sorted(bomb, key=lambda x: x["tick"]), names=names)
    cf.write_text(json.dumps(out), encoding="utf-8")
    return out


# ----------------------------------------------------------------------------- win probability

def _sig(x):
    return 1.0 / (1.0 + math.exp(-max(-30, min(30, x))))


def win_prob_t(nT, nCT, planted, eqdiff, wp):
    if nCT <= 0:
        return 1.0
    if nT <= 0 and not planted:
        return 0.0
    return _sig(wp["b0"] + wp["b_diff"] * (nT - nCT) + wp["b_planted"] * planted + wp["b_eq"] * eqdiff / 1000.0)


def round_timeline(ev: dict, r: dict):
    """Ordered state changes in one round: (tick, kind, payload)."""
    items = [(d["tick"], 0, "death", d) for d in ev["deaths"] if r["start"] <= d["tick"] <= r["end"]]
    items += [(b["tick"], 1, b["kind"], b) for b in ev["bomb"] if r["start"] <= b["tick"] <= r["end"]]
    return [(t, k, p) for t, _, k, p in sorted(items, key=lambda x: (x[0], x[1]))]


def states_for_fit(ev: dict):
    """(features, T won) at round start and after every death / plant: training data for the win model."""
    X, y = [], []
    for r in ev["rounds"]:
        alive = {sid: info for sid, info in r["players"].items()}
        planted = 0

        def feat():
            nT = sum(1 for i in alive.values() if i["team"] == 2)
            nC = sum(1 for i in alive.values() if i["team"] == 3)
            eq = sum(i["eq"] for i in alive.values() if i["team"] == 2) - sum(i["eq"] for i in alive.values() if i["team"] == 3)
            return nT, nC, eq

        def add():
            nT, nC, eq = feat()
            if nT > 0 and nC > 0 or (nT == 0 and planted and nC > 0):
                X.append([1.0, nT - nC, planted, eq / 1000.0])
                y.append(1.0 if r["winner"] == 2 else 0.0)
        add()
        for _, kind, pl in round_timeline(ev, r):
            if kind == "death":
                alive.pop(pl["victim"], None)
            elif kind == "plant":
                planted = 1
            elif kind in ("defuse", "explode"):
                break
            add()
    return X, y


def fit_winprob(X, y, l2=1.0, iters=50):
    X, y = np.asarray(X, float), np.asarray(y, float)
    w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -30, 30)))
        g = X.T @ (p - y) + l2 * np.r_[0, w[1:]]
        H = (X.T * (p * (1 - p))) @ X + l2 * np.diag(np.r_[0, np.ones(len(w) - 1)])
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return dict(b0=float(w[0]), b_diff=float(w[1]), b_planted=float(w[2]), b_eq=float(w[3]))


# ----------------------------------------------------------------------------- per-player raw values

def spread_swing(acc, alive, team, side, gain, credit_to=None):
    """Zero-sum: `side` gains `gain` (to credit_to, or shared by its living players), the other side
    loses it, shared by its living players."""
    winners = [credit_to] if credit_to else ([s for s in alive if team[s] == side] or [s for s in team if team[s] == side])
    losers = [s for s in alive if team[s] != side] or [s for s in team if team[s] != side]
    for s in winners:
        acc[s]["swing"] += gain / len(winners)
    for s in losers:
        acc[s]["swing"] -= gain / len(losers)


def _round_hurts(ev, r):
    """Damage events of one round (indexed once per match: calibration calls this many times)."""
    idx = ev.get("_hurts_idx")
    if idx is None:
        import bisect
        hs = sorted(ev["hurts"], key=lambda h: h["tick"])
        idx = ev["_hurts_idx"] = (hs, [h["tick"] for h in hs])
    hs, ticks = idx
    import bisect
    return hs[bisect.bisect_left(ticks, r["start"]):bisect.bisect_right(ticks, r["end"])]


def eco_factor(killer_eq, victim_eq, eco):
    return max(eco["min"], min(eco["max"], 1.0 + eco["per_1000"] * (victim_eq - killer_eq) / 1000.0))


def player_values(ev: dict, params: dict) -> dict:
    """Raw sub-rating values and counting stats for every player in the match."""
    wp, sh, eco = params["winprob"], params["swing_shares"], params["eco"]
    tw = params["trade_window_s"] * ev.get("tickrate", params["tickrate"])
    acc = defaultdict(lambda: defaultdict(float))
    team_of_last, names = {}, ev.get("names", {})

    for r in ev["rounds"]:
        players = r["players"]
        team = {s: i["team"] for s, i in players.items()}
        eq = {s: i["eq"] for s, i in players.items()}
        for s, t in team.items():
            team_of_last[s] = t
            acc[s]["rounds"] += 1
            acc[s]["rounds_won"] += r["winner"] == t
        alive = set(players)
        planted = 0
        kills_r, assist_r, died_r, traded_r = defaultdict(int), set(), set(), set()
        dmg_on = defaultdict(lambda: defaultdict(float))       # victim -> attacker -> damage this round
        dmg_r = defaultdict(lambda: defaultdict(float))        # attacker -> victim -> eco-adjusted damage
        dmg_raw = defaultdict(lambda: defaultdict(float))      # attacker -> victim -> damage (plain ADR)
        round_deaths = [d for d in ev["deaths"] if r["start"] <= d["tick"] <= r["end"] + tw]
        for hh in _round_hurts(ev, r):
            if hh["attacker"] in team and hh["victim"] in team and team[hh["attacker"]] != team[hh["victim"]]:
                dmg_r[hh["attacker"]][hh["victim"]] += hh["dmg"] * eco_factor(eq[hh["attacker"]], eq[hh["victim"]], eco)
                dmg_on[hh["victim"]][hh["attacker"]] += hh["dmg"]
                dmg_raw[hh["attacker"]][hh["victim"]] += hh["dmg"]
        for a, vs in dmg_r.items():
            acc[a]["damage_adj"] += sum(min(100.0, d) for d in vs.values())
        for a, vs in dmg_raw.items():
            acc[a]["damage_raw"] += sum(min(100.0, d) for d in vs.values())

        def p_t():
            nT = sum(1 for s in alive if team[s] == 2)
            nC = sum(1 for s in alive if team[s] == 3)
            eqd = sum(eq[s] for s in alive if team[s] == 2) - sum(eq[s] for s in alive if team[s] == 3)
            return win_prob_t(nT, nC, planted, eqd, wp)

        P = p_t()
        death_log = []
        ended = False
        for tick, kind, pl in round_timeline(ev, r):
            if kind == "death":
                v, k = pl["victim"], pl["attacker"]
                if v not in alive:
                    continue
                before = P
                alive.discard(v)
                P = p_t()
                vt = team.get(v)
                gain_t = P - before                         # change for T
                gain_v_team = gain_t if vt == 2 else -gain_t  # change for the victim's team (negative)
                died_r.add(v)
                vs_ = params.get("victim_loss_share", 1.0)
                mates = [s for s in alive if team[s] == vt]
                if mates and vs_ < 1.0:
                    acc[v]["swing"] += gain_v_team * vs_       # the victim carries most of his team's loss ...
                    for s in mates:                            # ... teammates still alive share the rest
                        acc[s]["swing"] += gain_v_team * (1 - vs_) / len(mates)
                else:
                    acc[v]["swing"] += gain_v_team
                death_log.append((tick, v, k, -gain_v_team))
                if k and k in team and team[k] != vt:
                    kills_r[k] += 1
                    acc[k]["kills_adj"] += eco_factor(eq[k], eq[v], eco)
                    gain = -gain_v_team
                    shares = defaultdict(float)
                    fl = pl["assister"] if pl.get("flash") and pl.get("assister") in team and team.get(pl["assister"]) == team[k] else None
                    shares[k] += sh["killer"] + (0 if fl else sh["flash"])
                    if fl:
                        shares[fl] += sh["flash"]
                    dd = {a: x for a, x in dmg_on[v].items() if team.get(a) == team[k] and a in team}
                    tot = sum(dd.values())
                    if tot > 0:
                        for a, x in dd.items():
                            shares[a] += sh["damage"] * x / tot
                    else:
                        shares[k] += sh["damage"]
                    for a, s_ in shares.items():
                        acc[a]["swing"] += gain * s_
                    if pl.get("assister") in team and team.get(pl["assister"]) == team[k] and pl["assister"] != k:
                        assist_r.add(pl["assister"])
            elif kind == "plant":
                before = P
                planted = 1
                P = p_t()
                planter = pl.get("player") if pl.get("player") in alive else None
                spread_swing(acc, alive, team, 2, P - before, credit_to=planter)
            elif kind == "defuse":
                defuser = pl.get("player") if pl.get("player") in alive else None
                spread_swing(acc, alive, team, 3, P, credit_to=defuser)    # CT went from 1-P to 1
                P = 0.0
                ended = True
                break
            elif kind == "explode":
                spread_swing(acc, alive, team, 2, 1 - P)
                P = 1.0
                ended = True
                break
        # what is left of the round's swing goes to the players still alive (saving costs)
        final = 1.0 if r["winner"] == 2 else 0.0
        resid = final - P
        if not ended and abs(resid) > 1e-9:
            spread_swing(acc, alive, team, 2, resid)
        # trades and KAST
        for tick, v, k, _loss in death_log:
            if not k:
                continue
            avenger = next((d["attacker"] for d in round_deaths if d["victim"] == k and d["attacker"] in team
                            and team.get(d["attacker"]) == team.get(v) and tick < d["tick"] <= tick + tw), None)
            if avenger:
                traded_r.add(v)
                refund = params["traded_death_refund"] * _loss
                acc[v]["swing"] += refund               # zero-sum: the trade kill partly just undoes the loss
                acc[avenger]["swing"] -= refund
        for s in team:
            k_ = kills_r.get(s, 0)
            acc[s]["kills"] += k_
            acc[s]["multi_sum"] += k_ ** 2
            acc[s]["deaths"] += s in died_r
            acc[s]["assists"] += s in assist_r
            acc[s]["kast"] += bool(k_ or s in assist_r or s not in died_r or s in traded_r)

    out = {}
    for s, a in acc.items():
        n = a["rounds"] or 1
        out[s] = dict(steamid=s, name=names.get(s, s), team=team_of_last.get(s), rounds=int(a["rounds"]),
                      kills_n=int(a["kills"]), deaths_n=int(a["deaths"]), assists_n=int(a["assists"]), rounds_won=int(a["rounds_won"]),
                      kills=a["kills_adj"] / n, damage=a["damage_adj"] / n, multi=a["multi_sum"] / n,
                      swing=a["swing"] / n * params.get("swing_scale", 1.0), survival=1 - a["deaths"] / n, kast=a["kast"] / n,
                      kpr=a["kills"] / n, adr=a["damage_raw"] / n)
    return out


def rating(vals: dict, params: dict) -> dict:
    w, mu, sd, k = params["weights"], params["means"], params["sds"], params["k"]
    subs = {s: (vals[s] - mu[s]) / sd[s] for s in SUBS}
    if params.get("shape") == "exp":
        c = params.get("c", 0.0)
        f = lambda z: math.exp(c + k * z)
    else:
        a = params.get("a", 1.0)
        f = lambda z: a + k * z
    return dict(rating3=f(sum(w[s] * subs[s] for s in SUBS)), subs={s: f(subs[s]) for s in SUBS})


def rating2_from_values(v: dict) -> float:
    """Rating 2.0≈ from the same counts (community fit), for side-by-side comparison."""
    n = v["rounds"] or 1
    kpr, dpr = v["kills_n"] / n, v["deaths_n"] / n
    impact = 2.13 * kpr + 0.42 * (v.get("assists_n", 0) / n) - 0.41
    return 0.0073 * v["kast"] * 100 + 0.3591 * kpr - 0.5329 * dpr + 0.2372 * impact + 0.0032 * v["adr"] + 0.1587


def estimate(demo_path, params=None) -> list[dict]:
    params = params or load_params()
    ev = extract(demo_path)
    vals = player_values(ev, params)
    out = []
    for s, v in vals.items():
        r = rating(v, params)
        out.append(dict(v, rating3=r["rating3"], sub=r["subs"], rating2=rating2_from_values(v), map=ev.get("map", ""), demo=ev["demo"]))
    return sorted(out, key=lambda x: -x["rating3"])


def for_match(demo_path, player: str | None = None, params=None) -> dict:
    """Rating 3.0≈ for every player of one match, in the shape the reports store in stats.json."""
    params = params or load_params()
    players = {}
    for p in estimate(demo_path, params):
        players[str(p["steamid"])] = dict(rating3=round(p["rating3"], 3), swing_pct=round(p["swing"] * 100, 2),
                                          sub={k: round(v, 3) for k, v in p["sub"].items()})
    cal = params.get("calibration") or {}
    return dict(players=players, me=players.get(str(player)) if player else None,
                calibrated=bool(params.get("calibrated")), player_maps=cal.get("player_maps"),
                calibrated_on=cal.get("date"))
