"""Match-level statistics for one player, built on analysis.View and the duel list."""
from __future__ import annotations

import math
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

from analysis import (Duel, Settings, View, accurate_speed, clean, is_gun, weapon_class, weapon_key, weapon_name)

SHOTGUNS = ("nova", "xm1014", "mag7", "sawedoff")
UTILITY_DMG = ("hegrenade", "inferno", "molotov", "incgrenade")


def _is_head(hg) -> bool:
    if hg is None or (isinstance(hg, float) and math.isnan(hg)):
        return False
    if isinstance(hg, (int, np.integer)):
        return int(hg) == 1
    return "head" in str(hg).lower()


def _rate(num, den):
    return None if not den else num / den


# ----------------------------------------------------------------------------- shots

def shot_table(view: View, fires: pd.DataFrame, hurts: pd.DataFrame, s: Settings) -> pd.DataFrame:
    """One row per gun shot by the player, with hit / head / burst position / movement."""
    p = view.player
    f = fires[(fires["steamid"] == p) & fires["weapon"].map(is_gun)].sort_values("tick").reset_index(drop=True)
    if f.empty:
        return pd.DataFrame(columns=["tick", "weapon", "burst", "bullet", "hit", "head", "dmg",
                                     "speed", "moving", "spotted"])
    f["weapon"] = f["weapon"].map(weapon_key)

    gap = s.burst_gap_s * s.tickrate
    burst, bullet, b, n, prev_t, prev_w = [], [], 0, 0, None, None
    for t, w in zip(f["tick"], f["weapon"]):
        if prev_t is None or t - prev_t > gap or w != prev_w:
            b, n = b + 1, 0
        n += 1
        burst.append(b)
        bullet.append(n)
        prev_t, prev_w = t, w
    f["burst"], f["bullet"] = burst, bullet

    # hits: enemy damage by this player with a gun
    h = hurts[(hurts["attacker"] == p)].copy()
    if "weapon" in h.columns:
        h = h[h["weapon"].map(is_gun)]
    if len(h):
        h = h[np.array([view.team_of(v, t) not in (None, view.team_of(p, t))
                        for v, t in zip(h["victim"], h["tick"])], dtype=bool)]
    h = h.sort_values("tick").reset_index(drop=True)
    ht = h["tick"].to_numpy() if len(h) else np.array([])
    used = np.zeros(len(h), dtype=bool)

    hit, head, dmg = [], [], []
    j = 0
    for t, w in zip(f["tick"], f["weapon"]):
        while j < len(ht) and ht[j] < t:
            j += 1
        k, got = j, []
        while k < len(ht) and ht[k] <= t + 1:
            if not used[k]:
                got.append(k)
                if not any(w.startswith(sg) for sg in SHOTGUNS):
                    break
            k += 1
        for g in got:
            used[g] = True
        hit.append(bool(got))
        head.append(any(_is_head(h["hitgroup"].iloc[g]) for g in got) if "hitgroup" in h.columns else False)
        dmg.append(float(sum(h["dmg"].iloc[g] for g in got)) if got else 0.0)
    f["hit"], f["head"], f["dmg"] = hit, head, dmg

    ids = [view.idx(t) for t in f["tick"]]
    f["speed"] = [float(view.speed[i]) for i in ids]
    # moving = over 34% of the gun's top speed; crouched on the ground counts as stopped
    duck = np.zeros(len(view.ticks))
    for c in ("duck_amount", "ducked"):
        if c in view.me.columns:
            duck = np.maximum(duck, pd.to_numeric(view.me[c].replace({True: 1, False: 0}), errors="coerce").fillna(0).to_numpy(float))
    z = pd.to_numeric(view.me["Z"], errors="coerce").ffill().fillna(0).to_numpy(float)
    dz = np.abs(np.diff(z, prepend=z[0]))
    f["crouched"] = [bool(duck[i] > 0.5 and dz[max(0, i - 2):i + 3].max() < 2.5) for i in ids]
    f["moving"] = [sp > accurate_speed(w, s) and not c for sp, w, c in zip(f["speed"], f["weapon"], f["crouched"])]
    # the demo's line-of-sight flag is approximate and lags: count a shot as "spotted" if an
    # enemy was in sight at any point in the last 0.5 s (also covers the killing shot)
    look = max(3, int(0.5 * s.tickrate))
    anyvis = np.zeros(len(view.ticks), dtype=bool)
    for e in view.enemies.values():
        anyvis |= e["visible"]
    csum = np.concatenate([[0], np.cumsum(anyvis)])
    f["spotted"] = [bool(csum[i + 1] - csum[max(0, i - look)]) for i in ids]
    f["class"] = f["weapon"].map(weapon_class)
    return f


def accuracy_stats(shots: pd.DataFrame) -> dict:
    if shots.empty:
        return {}
    sp = shots[shots["spotted"]]
    first = sp[sp["bullet"] == 1]
    rif = sp[sp["class"].isin(["rifle", "smg", "heavy"])]
    out = dict(
        shots=int(len(shots)), hits=int(shots["hit"].sum()),
        all_shots_acc=_rate(shots["hit"].sum(), len(shots)),
        spotted_shots=int(len(sp)),
        spotted_acc=_rate(sp["hit"].sum(), len(sp)),
        first_bullet_acc=_rate(first["hit"].sum(), len(first)),
        first_bullets=int(len(first)),
        burst_acc=_rate(rif[rif["bullet"].between(2, 3)]["hit"].sum(), len(rif[rif["bullet"].between(2, 3)])),
        spray_acc=_rate(rif[rif["bullet"] >= 4]["hit"].sum(), len(rif[rif["bullet"] >= 4])),
        spray_shots=int((rif["bullet"] >= 4).sum()),
        head_hit_share=_rate(shots["head"].sum(), shots["hit"].sum()),
        head_acc=_rate(sp["head"].sum(), len(sp)),
        moving_first_bullet_rate=_rate(first["moving"].sum(), len(first)),
        stopped_first_acc=_rate(first[~first["moving"]]["hit"].sum(), (~first["moving"]).sum()),
        moving_first_acc=_rate(first[first["moving"]]["hit"].sum(), first["moving"].sum()),
    )
    by_bullet = []
    for k in range(1, 11):
        g = rif[rif["bullet"] == k] if k < 10 else rif[rif["bullet"] >= 10]
        by_bullet.append(dict(bullet=f"{k}" if k < 10 else "10+", shots=int(len(g)),
                              acc=_rate(g["hit"].sum(), len(g))))
    out["by_bullet"] = by_bullet
    return out


# ----------------------------------------------------------------------------- rounds

def build_rounds(events: dict, ticks_min: int, ticks_max: int) -> list[dict]:
    fe = events.get("round_freeze_end", pd.DataFrame())
    re = events.get("round_end", pd.DataFrame())
    starts = sorted(int(t) for t in fe["tick"]) if len(fe) else []
    ends = re.sort_values("tick") if len(re) else pd.DataFrame(columns=["tick"])
    rounds = []
    if not starts:
        prev = ticks_min
        for r in ends.itertuples():
            rounds.append(dict(start=prev, end=int(r.tick), winner=_winner(getattr(r, "winner", None))))
            prev = int(r.tick)
        return rounds
    for i, st in enumerate(starts):
        nxt = starts[i + 1] if i + 1 < len(starts) else ticks_max + 1
        e = ends[(ends["tick"] > st) & (ends["tick"] <= nxt)]
        if len(e):
            row = e.iloc[0]
            rounds.append(dict(start=st, end=int(row["tick"]), winner=_winner(row.get("winner"))))
        else:
            rounds.append(dict(start=st, end=min(nxt, ticks_max), winner=None))
    return rounds


def _winner(w):
    if w is None or (isinstance(w, float) and math.isnan(w)):
        return None
    if isinstance(w, str):
        w = w.upper()
        return 2 if w in ("T", "TERRORIST", "2") else 3 if w in ("CT", "3") else None
    try:
        return int(w)
    except (TypeError, ValueError):
        return None


def round_stats(view: View, rounds, hurts, deaths, s: Settings) -> dict:
    p, tps = view.player, s.tickrate
    tw = int(s.trade_window_s * tps)
    deaths = deaths.sort_values("tick")
    per_round, openings, clutches, death_times = [], [], [], []
    traded_deaths = untraded_deaths = trade_kills = 0
    multikills = Counter()
    entry_attempts = entry_wins = 0

    for n, r in enumerate(rounds, 1):
        st, en = r["start"], r["end"]
        my_team = view.team_of(p, st + 1)
        if my_team not in (2, 3):
            continue
        rd = deaths[deaths["tick"].between(st, en)]
        enemy_victim = np.array([view.team_of(v, t) != my_team for v, t in zip(rd["victim"], rd["tick"])], dtype=bool)
        kills = rd[((rd["attacker"] == p) & (rd["victim"] != p)).to_numpy() & enemy_victim]
        assists = rd[rd["assister"] == p] if "assister" in rd.columns else rd.iloc[0:0]
        my_death = rd[rd["victim"] == p]
        died = len(my_death) > 0

        traded = False
        if died:
            dt_ = int(my_death["tick"].iloc[0])
            killer = my_death["attacker"].iloc[0]
            death_times.append((dt_ - st) / tps)
            avenge = deaths[(deaths["victim"] == killer) & deaths["tick"].between(dt_ + 1, dt_ + tw)]
            traded = any(view.team_of(a, t) == my_team for a, t in zip(avenge["attacker"], avenge["tick"]))
            traded_deaths += traded
            untraded_deaths += not traded
        for k in kills.itertuples():
            prior = deaths[(deaths["attacker"] == k.victim) & deaths["tick"].between(k.tick - tw, k.tick - 1)]
            if any(view.team_of(v, t) == my_team for v, t in zip(prior["victim"], prior["tick"])):
                trade_kills += 1

        dmg = hurts[(hurts["attacker"] == p) & hurts["tick"].between(st, en)]
        if len(dmg):
            dmg = dmg[np.array([view.team_of(v, t) not in (None, my_team) for v, t in zip(dmg["victim"], dmg["tick"])], dtype=bool)]
        adr_dmg = float(dmg.groupby("victim")["dmg"].sum().clip(upper=100).sum()) if len(dmg) else 0.0

        # opening duel = first kill between the teams (falls, bomb, team kills and suicides don't count)
        ok = [i for i, (a_, v_, t_) in enumerate(zip(rd["attacker"], rd["victim"], rd["tick"]))
              if a_ is not None and a_ == a_ and a_ != v_ and view.team_of(a_, t_) not in (None, view.team_of(v_, t_))]
        if ok:
            first = rd.iloc[ok[0]]
            if first["attacker"] == p or first["victim"] == p:
                won = first["attacker"] == p
                openings.append(dict(round=n, won=bool(won), tick=int(first["tick"]),
                                     t_side=my_team == 2))
                entry_attempts += 1
                entry_wins += won

        # clutch: moment the last teammate dies while I'm alive
        mates_dead_tick = None
        for d in rd.itertuples():
            if d.victim == p:
                break
            if view.team_of(d.victim, d.tick) == my_team:
                i = view.idx(d.tick)
                mates = [sid for sid in view.alive.columns if sid != p
                         and view.team_of(sid, d.tick) == my_team and view.alive[sid].iloc[i]]
                if not mates:
                    mates_dead_tick = d.tick
                    break
        if mates_dead_tick is not None:
            i = view.idx(mates_dead_tick)
            vs = sum(1 for sid in view.alive.columns
                     if view.team_of(sid, mates_dead_tick) not in (None, my_team) and view.alive[sid].iloc[i])
            if vs >= 1:
                clutches.append(dict(round=n, vs=vs, won=r["winner"] == my_team))

        nk = len(kills)
        if nk >= 2:
            multikills[nk] += 1
        kast = nk > 0 or len(assists) > 0 or not died or traded
        per_round.append(dict(round=n, side="T" if my_team == 2 else "CT", kills=nk, assists=len(assists),
                              died=died, traded=traded, damage=adr_dmg, kast=kast,
                              won=r["winner"] == my_team if r["winner"] else None))

    nr = len(per_round)
    won = sum(1 for x in per_round if x["won"] is True)
    lost = sum(1 for x in per_round if x["won"] is False)
    k = sum(x["kills"] for x in per_round)
    d = sum(x["died"] for x in per_round)
    return dict(
        rounds=nr, rounds_won=won, rounds_lost=lost, kills=k, deaths=d, assists=sum(x["assists"] for x in per_round),
        kd=_rate(k, d) if d else float(k),
        adr=_rate(sum(x["damage"] for x in per_round), nr),
        kast=_rate(sum(x["kast"] for x in per_round), nr),
        opening_attempts=entry_attempts, opening_wins=entry_wins,
        opening_win_rate=_rate(entry_wins, entry_attempts),
        traded_death_rate=_rate(traded_deaths, traded_deaths + untraded_deaths),
        trade_kills=trade_kills,
        multikills={f"{n}k": c for n, c in sorted(multikills.items())},
        clutches=clutches,
        death_time_buckets=_buckets(death_times),
        per_round=per_round,
        openings=openings,
    )


def _buckets(times):
    b = Counter()
    for t in times:
        b["0-20s" if t < 20 else "20-45s" if t < 45 else "45-75s" if t < 75 else "75s+"] += 1
    return {k: b.get(k, 0) for k in ("0-20s", "20-45s", "45-75s", "75s+")}


# ----------------------------------------------------------------------------- weapons, kills

def weapon_stats(view: View, shots: pd.DataFrame, hurts, deaths) -> list[dict]:
    p = view.player
    kills = deaths[(deaths["attacker"] == p) & (deaths["victim"] != p)].copy()
    if len(kills):
        kills = kills[np.array([view.team_of(v, t) != view.team_of(p, t)
                                for v, t in zip(kills["victim"], kills["tick"])], dtype=bool)]
    kw = kills["weapon"].map(weapon_key) if "weapon" in kills.columns and len(kills) else pd.Series(dtype=str)
    rows = []
    weapons = set(shots["weapon"]) | set(kw)
    for w in weapons:
        if not w or not is_gun(w):
            continue
        sh = shots[shots["weapon"] == w]
        wk = kills[kw == w] if len(kills) else kills
        hs = wk["headshot"].fillna(False).astype(bool).sum() if "headshot" in wk.columns and len(wk) else 0
        rows.append(dict(weapon=w, cls=weapon_class(w), kills=int(len(wk)), shots=int(len(sh)),
                         hits=int(sh["hit"].sum()) if len(sh) else 0,
                         acc=_rate(sh["hit"].sum(), len(sh)) if len(sh) else None,
                         head_hit_share=_rate(sh["head"].sum(), sh["hit"].sum()) if len(sh) else None,
                         hs_kills=_rate(hs, len(wk)), damage=float(sh["dmg"].sum()) if len(sh) else 0.0))
    rows.sort(key=lambda r: (r["kills"], r["damage"]), reverse=True)
    return rows


def best_weapon(rows):
    cand = [r for r in rows if r["shots"] >= 15 or r["kills"] >= 3] or [r for r in rows if r["kills"] > 0]
    if not cand:
        return None
    return max(cand, key=lambda r: (r["kills"], (r["acc"] or 0), r["damage"]))


def headshot_pct(view: View, deaths):
    p = view.player
    k = deaths[(deaths["attacker"] == p) & (deaths["victim"] != p)]
    if not len(k) or "headshot" not in k.columns:
        return None
    return float(k["headshot"].fillna(False).astype(bool).mean())


# ----------------------------------------------------------------------------- duels & placement

def duel_breakdown(duels: list[Duel]) -> dict:
    decided = [d for d in duels if d.outcome in ("kill", "died")]

    def wr(ds):
        w = sum(d.outcome == "kill" for d in ds)
        return dict(n=len(ds), wins=w, rate=_rate(w, len(ds)))

    dist = {"close (<500u)": [d for d in decided if d.distance < 500],
            "mid (500-1500u)": [d for d in decided if 500 <= d.distance < 1500],
            "long (1500u+)": [d for d in decided if d.distance >= 1500]}
    cls = defaultdict(list)
    for d in decided:
        cls[weapon_class(d.weapon)].append(d)
    return dict(
        overall=wr(decided),
        by_distance={k: wr(v) for k, v in dist.items()},
        peek=wr([d for d in decided if d.peeking]),
        hold=wr([d for d in decided if not d.peeking]),
        by_class={k: wr(v) for k, v in sorted(cls.items())},
    )


def placement_stats(duels: list[Duel]) -> dict:
    c = [d for d in clean(duels) if d.cp_error_deg is not None and d.distance > 150]
    if not c:
        return {}
    err = np.array([d.cp_error_deg for d in c])
    pitch = np.array([d.cp_pitch_deg for d in c])
    yaw = np.array([d.cp_yaw_deg for d in c])
    return dict(n=len(c), median_deg=float(np.median(err)), mean_deg=float(np.mean(err)),
                within_5=float((err <= 5).mean()), within_2=float((err <= 2).mean()),
                median_pitch_signed=float(np.median(pitch)), median_yaw=float(np.median(yaw)),
                too_low_share=float((pitch > 1.5).mean()), too_high_share=float((pitch < -1.5).mean()),
                points=[dict(x=round(float(d.cp_yaw_signed if d.cp_yaw_signed is not None else d.cp_yaw_deg), 2),
                             y=round(float(d.cp_pitch_deg), 2), o=d.outcome, t=int(d.seen_tick)) for d in c])


# ----------------------------------------------------------------------------- tendencies

def tendencies(m: dict) -> list[tuple[str, str]]:
    """Plain-language observations: (severity, text). severity in {bad, warn, good}."""
    out = []
    acc, cp, du, rs, hes = m["accuracy"], m["placement"], m["duels"], m["rounds"], m["reaction"]
    pct = lambda v: f"{v * 100:.0f}%"

    if hes.get("on_to_shot_ms"):
        med = hes["on_to_shot_ms"]["median"]
        fr = hes.get("freezes", 0)
        rate = hes.get("hesitation_rate") or 0
        if med > 200:
            out.append(("bad", f"Hesitation: your crosshair sits on the enemy for {med:.0f} ms (median) before you click."))
        elif med > 120:
            out.append(("warn", f"Mild hesitation: {med:.0f} ms from on-target to click (aim for < 120 ms)."))
        else:
            out.append(("star" if med <= 60 and rate < 0.1 else "good", f"Fast trigger once on target: {med:.0f} ms median"
                                + (f", but {rate * 100:.0f}% of aimed duels still had a pause > {m['settings']['hesitation_ms']:.0f} ms." if rate >= 0.2 else ".")))
        if fr:
            out.append(("bad", f"Froze {fr}x: crosshair on the enemy, never fired, died. See Duels to rewatch."))
    if cp:
        if cp["median_pitch_signed"] > 1.5:
            out.append(("warn", f"Crosshair sits low: median {cp['median_pitch_signed']:.1f}° below head height when enemies appear."))
        elif cp["median_pitch_signed"] < -1.5:
            out.append(("warn", f"Crosshair sits high: median {-cp['median_pitch_signed']:.1f}° above head height."))
        if cp["median_yaw"] > 6:
            out.append(("warn", f"Horizontal pre-aim is off ({cp['median_yaw']:.1f}° median): hug the edge the enemy comes from."))
        elif cp["median_deg"] < 4:
            out.append(("star" if cp["median_deg"] < 2.5 else "good",
                        f"Strong crosshair placement: {cp['median_deg']:.1f}° median from the head at first sight."))
    if acc:
        if acc.get("moving_first_bullet_rate") and acc["moving_first_bullet_rate"] > 0.25:
            out.append(("bad", f"{pct(acc['moving_first_bullet_rate'])} of your first bullets are fired while moving "
                               f"(over 34% of the gun's top speed): counter-strafe before the click."))
        fb, sp = acc.get("first_bullet_acc"), acc.get("spray_acc")
        if fb is not None and sp is not None and acc.get("spray_shots", 0) >= 20 and sp < fb * 0.5:
            out.append(("warn", f"Spray control drops off: first bullet {pct(fb)} vs bullet 4+ {pct(sp)}. "
                                "Burst/reset at range, practise the pattern for close fights."))
        if acc.get("head_hit_share") is not None and acc["head_hit_share"] < 0.15:
            out.append(("warn", f"Only {pct(acc['head_hit_share'])} of your hits land on the head: raise crosshair height."))
    if du:
        for k, v in du["by_distance"].items():
            if v["n"] >= 4 and v["rate"] is not None and v["rate"] < 0.35:
                out.append(("warn", f"You lose {k} duels: {v['wins']}/{v['n']} won."))
        pk, hd = du["peek"], du["hold"]
        if pk["n"] >= 4 and hd["n"] >= 4 and pk["rate"] is not None and hd["rate"] is not None:
            if pk["rate"] + 0.2 < hd["rate"]:
                out.append(("warn", f"You win far more duels holding ({pct(hd['rate'])}) than peeking ({pct(pk['rate'])}): "
                                    "let them come to you, or peek with a flash/teammate."))
    if rs:
        if rs.get("opening_attempts", 0) >= 4 and rs["opening_win_rate"] is not None and rs["opening_win_rate"] < 0.4:
            out.append(("warn", f"Opening duels: {rs['opening_wins']}/{rs['opening_attempts']} won. "
                                "Take first contact only with utility or a trade lined up."))
        if rs.get("traded_death_rate") is not None and rs["deaths"] >= 6 and rs["traded_death_rate"] < 0.3:
            out.append(("warn", f"Only {pct(rs['traded_death_rate'])} of your deaths were traded: you're dying away from teammates."))
        early = rs["death_time_buckets"].get("0-20s", 0)
        if rs["deaths"] >= 6 and early / rs["deaths"] > 0.35:
            out.append(("warn", f"{early} of {rs['deaths']} deaths happen in the first 20 s of the round."))
    from utility import utility_tendencies
    out += utility_tendencies(m.get("utility"), (rs or {}).get("rounds") or 0)
    if m.get("best_weapon"):
        b = m["best_weapon"]
        out.append(("good", f"Best weapon: {weapon_name(b['weapon'])} ({b['kills']} kills"
                            + (f", {pct(b['acc'])} accuracy" if b["acc"] is not None else "") + ")."))
    return out


# ----------------------------------------------------------------------------- everything

def efficiency_stats(view: View, shots: pd.DataFrame, hurts, deaths, duels, n_rounds: int, tps: float = 64.0) -> dict:
    """How much your bullets were worth: share that did damage, damage per bullet, bullets per kill,
    bullets before the first hit in a duel, single-hit kills, shots with no enemy in sight, damage dealt vs taken."""
    p = view.player
    out = {}
    if not shots.empty:
        n, hits = len(shots), int(shots["hit"].sum())
        dmg = float(shots["dmg"].sum())
        blind = shots[~shots["spotted"]]
        out.update(bullets=n, bullets_hit=hits, bullet_hit_rate=_rate(hits, n), gun_damage=dmg,
                   damage_per_bullet=dmg / n if n else None, damage_per_hit=dmg / hits if hits else None,
                   unspotted=int(len(blind)), unspotted_share=_rate(len(blind), n), unspotted_hits=int(blind["hit"].sum()),
                   head_hits=int(shots["head"].sum()), body_hits=hits - int(shots["head"].sum()),
                   missed_spotted=int((shots["spotted"] & ~shots["hit"]).sum()),
                   missed_unspotted=int((~shots["spotted"] & ~shots["hit"]).sum()))
    gk = deaths[(deaths["attacker"] == p) & (deaths["victim"] != p) & deaths["weapon"].map(is_gun)] if len(deaths) else deaths
    if len(gk):
        gk = gk[np.array([view.team_of(v, t) not in (None, view.team_of(p, t)) for v, t in zip(gk["victim"], gk["tick"])], dtype=bool)]
    n_k = int(len(gk))
    out["gun_kills"] = n_k
    if out.get("bullets") is not None:
        out["bullets_per_kill"] = out["bullets"] / n_k if n_k else None
        out["hits_per_kill"] = out["bullets_hit"] / n_k if n_k else None
    # kills that needed only one hit from you (e.g. one-taps, AWP bodies)
    single = single_head = 0
    mine = hurts[(hurts["attacker"] == p) & hurts["weapon"].map(is_gun)] if len(hurts) else hurts
    for k in gk.itertuples():
        hh = mine[(mine["victim"] == k.victim) & (mine["tick"] <= k.tick) & (mine["tick"] >= k.tick - 8 * tps)]
        if len(hh) == 1:
            single += 1
            single_head += bool(k.headshot)
    out.update(single_hit_kills=single, single_hit_head=single_head, single_hit_share=_rate(single, n_k))
    # spam / wallbangs / pre-fires (bullets with no enemy in sight): what they earned
    if not shots.empty:
        blind = shots[~shots["spotted"]]
        hit_t = blind.loc[blind["hit"], "tick"].to_numpy()
        # a kill counts as a spam kill when your last hit on him before it was a bullet with no enemy in sight
        spam_k = 0
        for k in gk.itertuples():
            last = mine[(mine["victim"] == k.victim) & (mine["tick"] <= k.tick) & (mine["tick"] >= k.tick - 8 * tps)]
            if len(last) and (np.abs(hit_t - int(last["tick"].max())) <= 1).any():
                spam_k += 1
        # (no "deaths caused by spam": the demo can't show whether the spam is what gave you away)
        out.update(unspotted_damage=float(blind["dmg"].sum()), unspotted_kills=spam_k)
    # bullets fired in a duel before your first hit landed
    if not shots.empty:
        st = shots["tick"].to_numpy()
        counts = [int(((st >= d.seen_tick) & (st <= d.first_damage_tick)).sum()) for d in duels
                  if d.first_damage_tick is not None and d.first_shot_tick is not None]
        counts = [c for c in counts if c >= 1]
        out["bullets_to_first_hit"] = float(np.median(counts)) if counts else None
        out["first_bullet_hit_duels"] = _rate(sum(c == 1 for c in counts), len(counts))
    # damage dealt vs taken
    if len(hurts):
        dealt = hurts[(hurts["attacker"] == p) & (hurts["victim"] != p)]
        dealt = dealt[np.array([view.team_of(v, t) != view.team_of(p, t) for v, t in zip(dealt["victim"], dealt["tick"])], dtype=bool)] \
            if len(dealt) else dealt
        taken = hurts[(hurts["victim"] == p) & (hurts["attacker"] != p)]
        d, t = float(dealt["dmg"].sum()), float(taken["dmg"].sum())
        r = max(n_rounds, 1)
        out.update(damage_dealt=d, damage_taken=t, dealt_per_round=d / r, taken_per_round=t / r,
                   damage_ratio=d / t if t else None)
    return out


def my_positions(player, ticks, deaths, rounds) -> dict:
    """World X/Y where you stood at each of your kills and deaths (for the progress report's map hotspots)."""
    me = ticks[ticks["steamid"] == player][["tick", "X", "Y"]].sort_values("tick")
    if me.empty or not len(deaths):
        return dict(kills=[], deaths=[])
    tk = me["tick"].to_numpy()
    out = dict(kills=[], deaths=[])
    for d in deaths.itertuples():
        if d.victim == player:
            key = "deaths"
        elif d.attacker == player:
            key = "kills"
        else:
            continue
        i = int(np.searchsorted(tk, d.tick, side="right")) - 1
        if i < 0:
            continue
        rnd = next((k for k, r in enumerate(rounds, 1) if r["start"] <= d.tick <= r["end"] + 128), None)
        out[key].append([round(float(me["X"].iloc[i])), round(float(me["Y"].iloc[i])), rnd])
    return out


def in_rounds(df, rounds, grace_ticks: int = 0):
    """Rows whose tick falls inside a round (freeze end → round end). No rounds known → unchanged."""
    if not rounds or df is None or not len(df) or "tick" not in df.columns:
        return df
    starts = np.array([r["start"] for r in rounds])
    ends = np.array([r["end"] for r in rounds]) + grace_ticks
    t = df["tick"].to_numpy()
    i = np.searchsorted(starts, t, side="right") - 1
    ok = (i >= 0) & (t <= ends[np.clip(i, 0, len(ends) - 1)])
    return df[ok].reset_index(drop=True)


def match_stats(view: View, duels, ticks, fires, hurts, deaths, events, s: Settings) -> dict:
    from analysis import summarize
    rounds = build_rounds(events, int(view.ticks[0]), int(view.ticks[-1]))
    shots = shot_table(view, fires, hurts, s)
    shots = in_rounds(shots, rounds)          # shooting after the round is over isn't aim
    weapons = weapon_stats(view, shots, hurts, deaths)
    m = dict(
        player=view.player, player_name=str(view.names.get(view.player, view.player)),
        settings=dict(accurate_speed=s.accurate_speed, hesitation_ms=s.hesitation_ms, tickrate=s.tickrate),
        reaction=summarize(duels, s),
        accuracy=accuracy_stats(shots),
        hs_pct=headshot_pct(view, deaths),
        placement=placement_stats(duels),
        duels=duel_breakdown(duels),
        rounds=round_stats(view, rounds, hurts, deaths, s) if rounds else {},
        weapons=weapons,
        best_weapon=best_weapon(weapons),
    )
    try:
        m["efficiency"] = efficiency_stats(view, shots, hurts, deaths, duels, len(rounds), s.tickrate)
    except Exception as e:
        print(f"  (bullet efficiency skipped: {e})")
        m["efficiency"] = {}
    from utility import utility_for, lobby_utility
    try:
        m["utility"] = utility_for(view, view.player, fires, hurts, deaths, events, rounds, s.tickrate)
    except Exception as e:  # keep the report even if the utility part trips on an odd demo
        print(f"  (utility skipped: {e})")
        m["utility"] = {}
    try:
        m["positions"] = my_positions(view.player, ticks, deaths, rounds)
    except Exception:
        m["positions"] = dict(kills=[], deaths=[])
    m["tendencies"] = tendencies(m)
    m["rounds_list"] = rounds
    from rating import ratings, scoreboard
    m["rating"] = ratings(m["rounds"].get("per_round", [])) if m["rounds"] else {}
    try:
        m["scoreboard"] = scoreboard(view, rounds, hurts, deaths, s) if rounds else []
    except Exception as e:  # never lose the report over the scoreboard
        print(f"  (scoreboard skipped: {e})")
        m["scoreboard"] = []
    try:
        m["lobby_utility"] = lobby_utility(view, [x["steamid"] for x in m["scoreboard"]], fires, hurts, deaths,
                                           events, rounds, s.tickrate) if m["scoreboard"] else []
    except Exception as e:
        print(f"  (utility comparison skipped: {e})")
        m["lobby_utility"] = []
    m["ranks"] = rank_changes((events or {}).get("ranks") or {}, m["scoreboard"], m["rounds"] or {})
    return m, shots


def rank_changes(ranks: dict, scoreboard: list, rs: dict) -> dict:
    """steamid -> {before, after, delta, kind} from the rating the game server reports for each player.
    kind: "premier" (CS Rating) or "skill" (competitive skill group 1-18). Empty when the demo has none."""
    if not ranks or not scoreboard:
        return {}
    me = next((x for x in scoreboard if x.get("me")), None)
    won, lost = rs.get("rounds_won"), rs.get("rounds_lost")
    out = {}
    for x in scoreboard:
        r = ranks.get(str(x["steamid"])) or {}
        before = r.get("rank")
        if not before:
            continue
        if won is None or me is None:
            res = None
        elif won == lost:
            res = "tie"
        else:
            res = "win" if (won > lost) == (x["team"] == me["team"]) else "loss"
        after = r.get(f"rank_if_{res}") if res else None
        kind = "premier" if r.get("rank_type") == 11 or before > 18 else "skill"
        out[str(x["steamid"])] = dict(before=before, after=after or None,
                                      delta=(after - before) if after else None, kind=kind, wins=r.get("wins"))
    return out
