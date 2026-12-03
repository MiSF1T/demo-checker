"""Utility (grenade) stats for the match report: what was thrown, what each flash did, grenade
damage, utility per round and side, where it landed, and a comparison with everyone in the lobby."""
from __future__ import annotations

import numpy as np
import pandas as pd

from analysis import weapon_key

KINDS = ("flash", "he", "smoke", "molotov")
KIND_LABEL = {"flash": "Flashbang", "he": "HE grenade", "smoke": "Smoke", "molotov": "Molotov / incendiary"}
DETONATE_EVENTS = {"flashbang_detonate": "flash", "hegrenade_detonate": "he",
                   "smokegrenade_detonate": "smoke", "molotov_detonate": "molotov"}
FIRE_WEAPONS = ("inferno", "molotov", "incgrenade")
PRICE = {"flash": 200, "smoke": 300, "he": 300, "molotov": 400, "incendiary": 500, "decoy": 50}
BLIND_MIN = 1.0          # seconds: a flash that blinds for less than this barely matters
FLASH_KILL_GRACE = 0.5   # seconds after the blind wears off that a kill still counts as flash-enabled


def _kind_of_weapon(w):
    w = weapon_key(w)
    if "flash" in w:
        return "flash"
    if "hegrenade" in w:
        return "he"
    if "smoke" in w:
        return "smoke"
    if "molotov" in w or "incgrenade" in w:
        return "molotov"
    return None


def grenades_of(player, fires, events) -> pd.DataFrame:
    """One row per grenade: tick, kind, x, y. Uses detonation events (with positions) when the demo has
    them, otherwise the throws from weapon_fire (no positions)."""
    g = events.get("grenades") if events else None
    if g is not None and len(g):
        g = g[g["steamid"] == player]
        return g[["tick", "kind", "x", "y"]].sort_values("tick").reset_index(drop=True)
    f = fires[fires["steamid"] == player].copy()
    f["kind"] = f["weapon"].map(_kind_of_weapon)
    f = f[f["kind"].notna()]
    return pd.DataFrame({"tick": f["tick"].astype(int), "kind": f["kind"], "x": np.nan, "y": np.nan}).reset_index(drop=True)


def _inv_kind(item):
    t = str(item).lower()
    if "flash" in t:
        return "flash"
    if "smoke" in t:
        return "smoke"
    if "high explosive" in t or "hegrenade" in t or t.startswith("he "):
        return "he"
    if "incendiary" in t or "incgrenade" in t:
        return "incendiary"
    if "molotov" in t:
        return "molotov"
    if "decoy" in t:
        return "decoy"
    return None


def unused_at_death(player, deaths, events, rounds):
    """Grenades still in your inventory when you died: per death, kinds and their buy value."""
    inv = events.get("inventory") if events else None
    if inv is None or not len(inv) or not len(deaths):
        return None
    mine = inv[inv["steamid"] == player]
    out = []
    for d in deaths[deaths["victim"] == player].itertuples():
        row = mine[mine["tick"] == int(d.tick) - 1]
        if not len(row):
            continue
        items = row["inventory"].iloc[0]
        if items is None or isinstance(items, float):
            items = []
        kinds = [k for k in (_inv_kind(i) for i in items) if k]
        ri = _round_of(rounds, int(d.tick))
        out.append(dict(tick=int(d.tick), round=None if ri is None else ri + 1,
                        kinds=kinds, value=sum(PRICE.get(k, 0) for k in kinds)))
    return out


def _round_of(rounds, tick):
    for i, r in enumerate(rounds):
        if r["start"] <= tick <= r["end"]:
            return i
    return None


def utility_for(view, player, fires, hurts, deaths, events, rounds, tickrate) -> dict:
    p = player
    tps = float(tickrate)
    team_at = lambda sid, t: view.team_of(sid, t)
    g = grenades_of(p, fires, events)
    thrown = {k: int((g["kind"] == k).sum()) for k in KINDS}
    n_rounds = len(rounds) or 1

    # ---- flashes: who each one blinded, and whether it led to a kill
    blinds = events.get("player_blind") if events else None
    b = blinds[blinds["attacker"] == p].copy() if blinds is not None and len(blinds) else pd.DataFrame(
        columns=["tick", "attacker", "victim", "duration"])
    if len(b):
        my_team = np.array([team_at(p, t) for t in b["tick"]])
        v_team = np.array([team_at(v, t) for v, t in zip(b["victim"], b["tick"])])
        b["rel"] = np.where(b["victim"] == p, "self", np.where(v_team == my_team, "mate", "enemy"))
        b["duration"] = b["duration"].astype(float)
    else:
        b["rel"] = []
    enemy_b = b[(b["rel"] == "enemy") & (b["duration"] >= BLIND_MIN)]
    mate_b = b[(b["rel"] == "mate") & (b["duration"] >= BLIND_MIN)]
    self_b = b[(b["rel"] == "self") & (b["duration"] >= BLIND_MIN)]

    # kills on enemies while they were blind from your flash (by you or a teammate)
    flash_kills, flash_kills_own, flashed_victims = 0, 0, []
    if len(enemy_b) and len(deaths):
        for d in deaths.itertuples():
            hit = enemy_b[(enemy_b["victim"] == d.victim) & (enemy_b["tick"] <= d.tick)
                          & (d.tick <= enemy_b["tick"] + (enemy_b["duration"] + FLASH_KILL_GRACE) * tps)]
            if len(hit) and d.attacker and team_at(d.attacker, d.tick) == team_at(p, d.tick):
                flash_kills += 1
                flash_kills_own += d.attacker == p
                flashed_victims.append(int(hit["tick"].iloc[-1]))
    assists = None
    if "assistedflash" in deaths.columns:
        assists = int(((deaths["assister"] == p) & deaths["assistedflash"].fillna(False).astype(bool)).sum())

    # per flash: enemies / teammates blinded (blind events land on the detonation tick)
    flash_ticks = g.loc[g["kind"] == "flash", "tick"].tolist()
    if not any(np.isfinite(g.loc[g["kind"] == "flash", "x"])) and len(b):
        # no detonation events: one "flash" per cluster of blind events
        ts = sorted(set(int(t) for t in b["tick"]))
        flash_ticks_det = [t for i, t in enumerate(ts) if i == 0 or t - ts[i - 1] > 4]
    else:
        flash_ticks_det = flash_ticks
    per_flash = []
    for t in flash_ticks_det:
        near = b[(b["tick"] - t).abs() <= 4]
        per_flash.append(dict(tick=int(t),
                              enemies=int(((near["rel"] == "enemy") & (near["duration"] >= BLIND_MIN)).sum()),
                              mates=int(((near["rel"] == "mate") & (near["duration"] >= BLIND_MIN)).sum()),
                              kill=any(abs(v - t) <= 4 for v in flashed_victims)))
    n_flash = max(thrown["flash"], len(per_flash))
    good = sum(1 for f in per_flash if f["enemies"])
    team_only = sum(1 for f in per_flash if not f["enemies"] and f["mates"])
    flashes = dict(
        thrown=thrown["flash"], enemies_blinded=int(len(enemy_b)),
        enemy_blind_time=float(enemy_b["duration"].sum()),
        avg_blind=float(enemy_b["duration"].mean()) if len(enemy_b) else None,
        enemies_per_flash=len(enemy_b) / n_flash if n_flash else None,
        effective=good, team_only=team_only, nobody=max(0, n_flash - good - team_only),
        effective_rate=good / n_flash if n_flash else None,
        flash_kills=flash_kills, flash_kills_own=flash_kills_own, flash_assists=assists,
        mates_blinded=int(len(mate_b)), mate_blind_time=float(mate_b["duration"].sum()),
        self_blinded=int(len(self_b)))

    # ---- grenade damage
    def dmg_of(weapons):
        h = hurts[(hurts["attacker"] == p) & hurts["weapon"].map(weapon_key).isin(weapons)] if len(hurts) else hurts
        if not len(h):
            return dict(enemy=0.0, team=0.0, hits=0, victims=0)
        enemy = np.array([team_at(v, t) != team_at(p, t) for v, t in zip(h["victim"], h["tick"])], dtype=bool)
        own = (h["victim"] == p).to_numpy()
        return dict(enemy=float(h.loc[enemy, "dmg"].sum()), team=float(h.loc[~enemy & ~own, "dmg"].sum()),
                    hits=int(enemy.sum()), victims=int(h.loc[enemy, "victim"].nunique()))

    def kills_of(weapons):
        if not len(deaths):
            return 0
        return int(((deaths["attacker"] == p) & deaths["weapon"].map(weapon_key).isin(weapons)
                    & (deaths["victim"] != p)).sum())

    he_d, fire_d = dmg_of(("hegrenade",)), dmg_of(FIRE_WEAPONS)
    he = dict(thrown=thrown["he"], damage=he_d["enemy"], team_damage=he_d["team"], hits=he_d["hits"],
              per_nade=he_d["enemy"] / thrown["he"] if thrown["he"] else None, kills=kills_of(("hegrenade",)))
    fire = dict(thrown=thrown["molotov"], damage=fire_d["enemy"], team_damage=fire_d["team"], hits=fire_d["hits"],
                per_nade=fire_d["enemy"] / thrown["molotov"] if thrown["molotov"] else None, kills=kills_of(FIRE_WEAPONS))

    # ---- per round and per side
    per_round = []
    for i, r in enumerate(rounds):
        side = team_at(p, r["start"] + 1)
        row = dict(round=i + 1, side={2: "T", 3: "CT"}.get(side, "?"),
                   won=None if r.get("winner") is None or side is None else r["winner"] == side, unused=0,
                   **{k: 0 for k in KINDS})
        per_round.append(row)
    for t, k in zip(g["tick"], g["kind"]):
        i = _round_of(rounds, int(t))
        if i is not None:
            per_round[i][k] += 1
    by_side = {}
    for sd in ("T", "CT"):
        rr = [r for r in per_round if r["side"] == sd]
        if rr:
            tot = sum(sum(r[k] for k in KINDS) for r in rr)
            by_side[sd] = dict(rounds=len(rr), per_round=tot / len(rr), **{k: sum(r[k] for r in rr) for k in KINDS})
    dry = sum(1 for r in per_round if not any(r[k] for k in KINDS))

    # ---- every grenade with a verdict: did it do its job?
    myh = hurts[hurts["attacker"] == p] if len(hurts) else hurts
    fire_ticks = sorted(int(t) for t in g.loc[g["kind"] == "molotov", "tick"])

    def nade_damage(t, kind):
        if not len(myh):
            return 0.0, 0.0
        if kind == "he":
            h = myh[(myh["tick"] - t).abs() <= 4]
            h = h[h["weapon"].map(weapon_key) == "hegrenade"]
        else:   # fire: from this molotov until the next one (max 8 s)
            nxt = next((x for x in fire_ticks if x > t), t + 10 ** 9)
            h = myh[(myh["tick"] >= t) & (myh["tick"] < min(nxt, t + 8 * tps))]
            h = h[h["weapon"].map(weapon_key).isin(FIRE_WEAPONS)]
        if not len(h):
            return 0.0, 0.0
        enemy = np.array([team_at(v, tt) != team_at(p, tt) for v, tt in zip(h["victim"], h["tick"])], dtype=bool)
        own = (h["victim"] == p).to_numpy()
        return float(h.loc[enemy, "dmg"].sum()), float(h.loc[~enemy & ~own, "dmg"].sum())

    spots = []
    for t, k, x, y in zip(g["tick"], g["kind"], g["x"], g["y"]):
        i = _round_of(rounds, int(t))
        note, q, v = "", "neutral", 0
        if k == "flash":
            f = next((f for f in per_flash if abs(f["tick"] - t) <= 4), None)
            if f:
                v = f["enemies"]
                q = "great" if f["enemies"] >= 2 else "good" if f["enemies"] else "bad" if f["mates"] else "none"
                note = ({"great": f'blinded {f["enemies"]} enemies', "good": "blinded 1 enemy",
                         "bad": f'blinded only teammates ({f["mates"]})', "none": "blinded nobody"}[q]
                        + (f', and {f["mates"]} teammate{"s" if f["mates"] > 1 else ""}' if f["mates"] and f["enemies"] else "")
                        + (" → kill" if f["kill"] else ""))
            else:
                q, note = "none", "blinded nobody"
        elif k in ("he", "molotov"):
            e, tm = nade_damage(int(t), k)
            v = round(e)
            good = 40 if k == "he" else 30
            q = "great" if e >= good else "good" if e > 0 else ("bad" if tm > 0 else "none")
            note = (f"{e:.0f} damage to enemies" if e else "no damage") + (f", {tm:.0f} to teammates" if tm else "")
        else:
            note = "smoke"
        spots.append(dict(tick=int(t), kind=k, x=float(x) if np.isfinite(x) else None, y=float(y) if np.isfinite(y) else None,
                          round=None if i is None else i + 1, note=note, q=q, v=v))
    review = [sp for sp in spots if sp["kind"] != "smoke"]
    spots = [sp for sp in spots if sp["x"] is not None]

    # ---- utility economy: what you threw vs what you died holding
    unused = unused_at_death(p, deaths, events, rounds)
    thrown_value = sum(PRICE.get(k, 0) * n for k, n in thrown.items())
    econ = None
    if unused is not None:
        uv = sum(u["value"] for u in unused)
        kinds = {}
        for u in unused:
            for k in u["kinds"]:
                kinds[k] = kinds.get(k, 0) + 1
        econ = dict(thrown_value=thrown_value, unused_value=uv, unused_per_round=uv / n_rounds,
                    unused_share=uv / (uv + thrown_value) if uv + thrown_value else None,
                    deaths_with_unused=sum(1 for u in unused if u["value"]), deaths=len(unused),
                    unused_kinds=kinds, by_death=unused)
        for u in unused:
            if u["round"] and 0 < u["round"] <= len(per_round):
                per_round[u["round"] - 1]["unused"] = u["value"]

    total = sum(thrown.values())
    return dict(thrown=thrown, total=total, per_round_avg=total / n_rounds,
                utility_damage=he["damage"] + fire["damage"], ud_per_round=(he["damage"] + fire["damage"]) / n_rounds,
                flash=flashes, he=he, fire=fire, per_round=per_round, by_side=by_side, dry_rounds=dry,
                spots=spots, has_positions=bool(spots), review=review, economy=econ,
                # kept for older code / progress report
                enemies_flashed=flashes["enemies_blinded"], teammates_flashed=flashes["mates_blinded"],
                flash_time=flashes["enemy_blind_time"])


def lobby_utility(view, players, fires, hurts, deaths, events, rounds, tickrate) -> list[dict]:
    """A few headline utility numbers for every player in the match (for the comparison table)."""
    out = []
    for sid in players:
        try:
            u = utility_for(view, sid, fires, hurts, deaths, events, rounds, tickrate)
        except Exception:
            continue
        f = u["flash"]
        out.append(dict(steamid=sid, thrown=u["total"], per_round=u["per_round_avg"], flashes=f["thrown"],
                        enemies_flashed=f["enemies_blinded"], flash_kills=f["flash_kills"],
                        effective_rate=f["effective_rate"], ud=u["utility_damage"], ud_per_round=u["ud_per_round"],
                        mates_flashed=f["mates_blinded"], smokes=u["thrown"]["smoke"],
                        team_damage=u["he"]["team_damage"] + u["fire"]["team_damage"],
                        unused_value=(u["economy"] or {}).get("unused_value")))
    return out


def utility_tendencies(u: dict, rounds: int) -> list[tuple[str, str]]:
    """Plain-language utility observations for Key takeaways."""
    out = []
    if not u or "flash" not in u or not rounds:
        return out
    f = u["flash"]
    pct = lambda v: f"{v * 100:.0f}%"
    if rounds >= 10 and u["per_round_avg"] < 0.6:
        out.append(("warn", f"Little utility: {u['total']} grenades in {rounds} rounds "
                            f"({u['dry_rounds']} rounds without any). Buy and use at least a flash every round."))
    if f["thrown"] >= 4 and f["effective_rate"] is not None:
        if f["effective_rate"] < 0.35:
            out.append(("warn", f"Only {f['effective']} of {f['thrown']} flashes blinded an enemy for 1 s or more: "
                                "pop them closer to the angle, or bounce them."))
        elif f["effective_rate"] >= 0.6:
            out.append(("good", f"Effective flashes: {f['effective']} of {f['thrown']} blinded an enemy "
                                f"({f['flash_kills']} kills on enemies you flashed)."))
    if f["mates_blinded"] >= 4 and f["mates_blinded"] >= f["enemies_blinded"]:
        out.append(("bad", f"Team flashes: you blinded teammates {f['mates_blinded']} times, enemies {f['enemies_blinded']} times."))
    ec = u.get("economy")
    if ec and ec["deaths"] >= 5 and ec["unused_per_round"] >= 150:
        out.append(("warn", f"You were killed with ${ec['unused_value']:,} of grenades still unthrown ({ec['deaths_with_unused']} of "
                            f"{ec['deaths']} deaths): throw them before a fight you might lose."))
    td = u["he"]["team_damage"] + u["fire"]["team_damage"]
    if td >= 40:
        out.append(("warn", f"{td:.0f} damage to teammates from your HE/fire."))
    if u["utility_damage"] / rounds >= 15:
        out.append(("good", f"Strong utility damage: {u['utility_damage']:.0f} ({u['utility_damage'] / rounds:.1f} per round)."))
    return out
