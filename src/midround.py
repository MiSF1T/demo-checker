"""Mid-round meso and macro from the 2D replay: what the team did between the first contact and the end.

Ten checks, all from replay.json (positions of all 10 players over time, kills, grenades, bomb, buys):
  meso   1 man-advantage rounds thrown      2 retakes together or one by one   3 post-plant crossfires
         4 trades taken when close          5 spacing through the round        6 entry timing on T
  macro  7 anti-eco discipline              8 mixed team buys / broken buys     9 CT rotations
        10 T-side predictability (repeated plays)
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

CT, T = 3, 2
PISTOLS = {"glock", "hkp2000", "usp_silencer", "p250", "elite", "fiveseven", "tec9", "cz75a", "deagle", "revolver"}
CLOSE_GUNS = PISTOLS | {"mac10", "mp9", "mp7", "mp5sd", "ump45", "p90", "bizon", "nova", "xm1014", "mag7", "sawedoff"}
TRADE_U, ALONE_U, STACK_U = 800, 1500, 150   # walking distance (nav.py) where the map has one
LOW_HP = 30                                    # at or under this, dying isn't 'giving the lead back'
REACH_U = 700                                  # killer this close on foot: you could swing on him in ~2 s
REACH_OLD_U = 1000                             # same, for replays without view data (before analysis v8)
SITE_U = 1100


def _place(grid, p):
    if not p:
        return None
    try:
        import positions
        return positions.place_at(grid, p)
    except Exception:
        return None


def _me(replay):
    return next((i for i, p in enumerate(replay.get("players") or []) if p.get("me")), None)


class Round:
    """Helpers over one replay round."""

    def __init__(self, R, tps, scale, nav=None):
        self.R, self.tps, self.scale, self.nav = R, tps, scale, nav
        self.pl = {p["i"]: p for p in R.get("players") or []}
        self.team = {p["i"]: p.get("t") for p in R.get("players") or []}
        self.kills = sorted((k for k in R.get("kills") or [] if k.get("v") is not None), key=lambda k: k["tick"])
        self.death = {k["v"]: k["tick"] for k in self.kills}
        self.fe = R.get("freeze_end") or R["t0"]
        self.end = R.get("end") or R["t1"]

    def pos(self, i, tick):
        p = self.pl.get(i)
        if not p or not p.get("x") or (i in self.death and tick >= self.death[i]):
            return None
        j = max(0, min(len(p["x"]) - 1, int((tick - self.R["t0"]) // max(1, self.R.get("step") or 8))))
        return (p["x"][j], p["y"][j])

    def _j(self, i, tick):
        p = self.pl.get(i)
        if not p or not p.get("x"):
            return None, None
        return p, max(0, min(len(p["x"]) - 1, int((tick - self.R["t0"]) // max(1, self.R.get("step") or 8))))

    def z(self, i, tick):
        """Height in units (None on replays made before heights were saved)."""
        p, j = self._j(i, tick)
        return p["h"][min(j, len(p["h"]) - 1)] if p and p.get("h") else None

    def band(self, i, tick):
        p, j = self._j(i, tick)
        if not p:
            return None
        if p.get("h"):
            return None
        return (-100 if p["z"][min(j, len(p["z"]) - 1)] == "1" else 0) if p.get("z") else None

    def hp(self, i, tick):
        """Health at a tick (2D replay 'hp'), None when the replay has none."""
        h = (self.R.get("hp") or {}).get(str(i)) or (self.R.get("hp") or {}).get(i)
        if not h:
            return None
        v = 100
        for t, x in h:
            if t > tick:
                break
            v = x
        return v

    def seen(self, me, j_enemy, t0, t1):
        """Was that enemy in your view at any sample in [t0, t1]? None if the replay has no view data."""
        p = self.pl.get(me)
        if not p or not p.get("sp"):
            return None
        st = max(1, self.R.get("step") or 8)
        a, b = max(0, int((t0 - self.R["t0"]) // st)), min(len(p["sp"]) - 1, int((t1 - self.R["t0"]) // st))
        return any(p["sp"][k] >> j_enemy & 1 for k in range(a, b + 1))

    def in_view(self, me, tick):
        p, j = self._j(me, tick)
        if not p or not p.get("sp"):
            return None
        m = p["sp"][min(j, len(p["sp"]) - 1)]
        return [k for k in range(32) if m >> k & 1]

    def walk(self, a, b, ta, tb=None, pa=None, pb=None):
        """Walking distance (units) between players a and b (or given points), falling back to a straight line."""
        tb = ta if tb is None else tb
        pa = pa or self.pos(a, ta) or (self.pos(a, ta - 1) if a is not None else None)
        pb = pb or self.pos(b, tb) or (self.pos(b, tb - 1) if b is not None else None)
        if not pa or not pb:
            return None
        za = self.z(a, ta) if a is not None else None
        zb = self.z(b, tb) if b is not None else None
        if self.nav is not None:
            d = self.nav.dist(pa, pb, za, zb, self.band(a, ta) if a is not None else None,
                              self.band(b, tb) if b is not None else None)
            if d is not None:
                return d
            if self.nav.snap(pa, za) is not None and self.nav.snap(pb, zb) is not None:
                return None                              # both on the map, no walkable path within the cap
        d = self.dist(pa, pb)
        if d is not None and za is not None and zb is not None:
            d = math.hypot(d, (za - zb) * 2)               # other floor: count height double
        return d

    def alive(self, side, tick):
        return [i for i, t in self.team.items() if t == side and not (i in self.death and self.death[i] <= tick)]

    def dist(self, a, b):
        return math.dist(a, b) * self.scale if a and b else None

    def s(self, tick):
        return (tick - self.fe) / self.tps


def _rounds(replay, nav=None):
    tps = float(replay.get("tickrate") or 64)
    radar = replay.get("radar") or {}
    scale = float(radar.get("scale") or 5.0) * 1024.0 / float(radar.get("width") or 1024)
    return [Round(R, tps, scale, nav) for R in replay.get("rounds") or []], tps, scale


def site_centres(rounds) -> dict:
    acc = defaultdict(list)
    for r in rounds:
        b = (r.R.get("bomb") or {}).get("plant") or {}
        if b.get("p") and b.get("site"):
            acc[str(b["site"]).upper()[-1]].append(b["p"])
    return {k: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)) for k, v in acc.items()}


def area(p, centres, scale):
    if not p or not centres:
        return "?"
    k, d = min(((k, math.dist(p, c) * scale) for k, c in centres.items()), key=lambda t: t[1])
    return k if d <= SITE_U else "Mid"


def analyse(m: dict, replay: dict | None, nav=None, grid=None) -> dict:
    """{indicators: {layer: [...]}, moments: [...], death_notes: {tick: note}, antieco_deaths: set(tick)}"""
    out = dict(indicators={"meso": [], "macro": []}, moments=[], death_notes={}, antieco=set())
    if not replay:
        return out
    me = _me(replay)
    if me is None:
        return out
    rounds, tps, scale = _rounds(replay, nav)
    place = (lambda p: None) if grid is None else (lambda p: _place(grid, p))
    names = [str(p.get("name") or "") for p in replay.get("players") or []]
    won = {x.get("round"): x.get("won") for x in (m.get("rounds") or {}).get("per_round") or []}
    cent = site_centres(rounds)
    tac = {x.get("round"): x for x in ((m.get("tactics") or {}).get("rounds") or [])}
    pc = lambda v: "—" if v is None else f"{v * 100:.0f}%"

    def add(layer, label, v, text, status, hint=""):
        out["indicators"][layer].append(dict(label=label, value=v, text=text, status=status, hint=hint))

    def moment(r, layer, what, tick, kind):
        out["moments"].append(dict(round=r.R["n"], layer=layer, what=what, tick=int(tick), kind=kind, round_won=won.get(r.R["n"])))

    adv_n = adv_lost = 0
    retakes = []          # (together?, flash_first?, won)
    posts = []            # (crossfire?, stacked?, won)
    trade_ops = trade_taken = 0
    alone_t = stack_t = samp_t = 0
    entries = entries_sup = 0
    anti_n = anti_w = anti_close = 0
    mixed_n = mixed_w = 0
    broken = 0
    rot_times, fakes = [], 0
    t_plays = []          # (pattern, site, won)
    prev_lost_force = None

    for idx, r in enumerate(rounds):
        my = r.team.get(me)
        if my not in (CT, T):
            continue
        en = T if my == CT else CT
        rw = won.get(r.R["n"])
        live = [k for k in r.kills if k["tick"] <= r.end]

        # 1 man advantage thrown
        best, gave = 0, None
        for k in live:
            a, b = len(r.alive(my, k["tick"])), len(r.alive(en, k["tick"]))
            if a - b >= 1 and a >= 2 and a - b > best:
                best = a - b
                at = (a, b)
        if best:
            adv_n += 1
            if rw is False:
                adv_lost += 1
                # did your death hand it back? you died while ahead
                d = r.death.get(me)
                credit = ""
                if d is not None:
                    a, b = len(r.alive(my, d - 1)), len(r.alive(en, d - 1))
                    mine = sum(1 for k in live if k.get("a") == me and k["tick"] < d)
                    hp = r.hp(me, d - 1)
                    if a > b and mine < 2 and (hp is None or hp > LOW_HP):
                        gave = d
                        out["death_notes"][d] = f"died at {a}v{b}: round thrown from ahead"
                    elif a > b:                            # you built the lead, or had nothing left: not on you
                        credit = (f" after your {mine} kills" if mine >= 2 else "") + (
                            f" (you were on {hp} HP)" if hp is not None and hp <= LOW_HP else "")
                moment(r, "meso", f"lost from {at[0]}v{at[1]} up" + (" · your death gave it back" if gave else credit),
                       gave or r.end - 5 * tps, "adv")

        bomb = r.R.get("bomb") or {}
        pl = bomb.get("plant")
        # 2 retakes (you on CT, bomb down)
        if pl and my == CT:
            ct_d = [k["tick"] for k in live if k["tick"] >= pl["t"] and r.team.get(k["v"]) == CT]
            ct_contact = sorted(ct_d + [k["tick"] for k in live if k["tick"] >= pl["t"] and r.team.get(k.get("a")) == CT])
            if ct_contact:
                staggered = len(ct_d) >= 2 and any(b - a >= 3 * tps for a, b in zip(ct_d, ct_d[1:]))
                flash = any(n.get("tm") == CT and n.get("k") == "flash" and pl["t"] <= n["t"] <= ct_contact[0] for n in r.R.get("nades") or [])
                retakes.append((not staggered, flash, rw))
                if staggered and rw is False:
                    moment(r, "meso", "retake one by one: CTs died 3+ s apart", ct_d[0], "retake")
        # 3 post-plant setup (you on T)
        if pl and my == T and pl.get("p"):
            tt = pl["t"] + 5 * tps
            ts = [r.pos(i, tt) for i in r.alive(T, tt)]
            ts = [p for p in ts if p]
            if len(ts) >= 2:
                ang = [math.degrees(math.atan2(p[1] - pl["p"][1], p[0] - pl["p"][0])) for p in ts]
                spread = max(abs((a - b + 180) % 360 - 180) for a in ang for b in ang)
                stacked = max(r.dist(a, b) for a in ts for b in ts) < 300
                cross = spread >= 60 and not stacked
                posts.append((cross, stacked, rw))
                if rw is False and not cross:
                    moment(r, "meso", "post-plant without a crossfire" + (" (stacked together)" if stacked else ""), tt, "post")

        # 4 trades when close: a teammate dies near you (walking distance), you could see or reach the killer,
        #   you weren't busy with another opponent, and nobody kills the killer
        for k in live:
            v, a_ = k["v"], k.get("a")
            if v == me or r.team.get(v) != my or a_ is None or r.team.get(a_) != en:
                continue
            t = k["tick"]
            mp = r.pos(me, t)
            if not mp:
                continue
            dv = r.walk(me, v, t, t, pb=k.get("vp"))
            da = r.walk(me, a_, t, t, pb=k.get("ap"))
            saw = r.seen(me, a_, t - tps // 2, t + 2 * tps)
            view = r.in_view(me, t)
            if view is not None and any(j != a_ and r.team.get(j) == en for j in view):
                continue                                  # another opponent in your view: you had your own fight
            if saw is None:                               # older replay: no view data, distances only
                ok = dv is not None and dv <= TRADE_U and da is not None and da <= REACH_OLD_U
            else:
                ok = dv is not None and dv <= TRADE_U and (saw or (da is not None and da <= REACH_U))
            if not ok:
                continue
            avenged = [x for x in live if x["v"] == a_ and 0 <= x["tick"] - t <= 5 * tps]
            if avenged and avenged[0].get("a") != me:
                continue                                  # a teammate traded it: not yours to take
            trade_ops += 1
            if avenged:
                trade_taken += 1
            else:
                dl = r.walk(me, v, t + 2 * tps, t, pb=k.get("vp"))
                closer = dl is not None and dl < dv - 100
                away = dl is not None and dl > dv + 150
                what = "backed off" if away else "swung but didn't get the kill" if closer else "held"
                mate = names[v] if v < len(names) else "teammate"
                wp, yp = place(k.get("vp")), place(mp)
                kill = ("killer in your view" if saw else
                        f"killer {da / 39.4:.0f} m walk from you" if da is not None else "")
                moment(r, "meso", f"untraded: {mate} died" + (f" at {wp}" if wp else "")
                       + f", {dv / 39.4:.0f} m walk from you" + (f" ({yp})" if yp and yp != wp else "")
                       + (f"; {kill}" if kill else "") + f"; you {what}", t, "trade")

        # 5 spacing through the round (every second you were alive)
        t, stop = r.fe + 3 * tps, min(r.end, r.death.get(me, r.end))
        while t < stop:
            mp = r.pos(me, t)
            mates = [i for i in r.alive(my, t) if i != me]
            ds = [r.dist(mp, r.pos(i, t)) for i in mates]
            ds = [d for d in ds if d is not None]
            if mp and ds:
                samp_t += 1
                if my == T and min(ds) > ALONE_U:      # straight line already over: walking is longer
                    alone_t += 1
                zm = r.z(me, t)
                if any(d < STACK_U and (zm is None or r.z(i, t) is None or abs(zm - r.z(i, t)) < 96)
                       for i, d in ((i, r.dist(mp, r.pos(i, t))) for i in mates) if d is not None):
                    stack_t += 1
            t += tps

        # 6 entry timing on T: second T within 2 s of the first contact
        if my == T and live:
            first = live[0]
            spot = first.get("vp") if r.team.get(first["v"]) == T else first.get("ap")
            if spot:
                entries += 1
                near = [i for i in r.alive(T, first["tick"] + 2 * tps)
                        if r.dist(r.pos(i, first["tick"] + 2 * tps), spot) is not None and r.dist(r.pos(i, first["tick"] + 2 * tps), spot) < 800]
                entrant = first["v"] if r.team.get(first["v"]) == T else first.get("a")
                sup = len([i for i in near if i != entrant]) >= 1
                entries_sup += sup
                if not sup and entrant == me:
                    moment(r, "meso", "your entry had no second player within 2 s", first["tick"], "entry")

        # 7 anti-eco / 8 buys
        buy = {b["i"]: b for b in r.R.get("buy") or []}
        eq = lambda side: [buy[i].get("eq") or 0 for i, t2 in r.team.items() if t2 == side and i in buy]
        mine_eq, their = eq(my), eq(en)
        pistol_round = r.R["n"] in (1, 13)
        if their and mine_eq and not pistol_round:
            avg_en, avg_my = sum(their) / len(their), sum(mine_eq) / len(mine_eq)
            if avg_en < 2500 and avg_my >= 3500:
                anti_n += 1
                anti_w += bool(rw)
                d = next((k for k in live if k["v"] == me), None)
                if d and str(d.get("w") or "").replace("weapon_", "") in CLOSE_GUNS and r.dist(d.get("ap"), d.get("vp")) is not None \
                        and r.dist(d.get("ap"), d.get("vp")) < 800:
                    anti_close += 1
                    out["antieco"].add(d["tick"])
            rich = [e for e in mine_eq if e >= 3500]
            poor = [e for e in mine_eq if e < 1500]
            if rich and len(poor) >= 2:
                mixed_n += 1
                mixed_w += bool(rw)
                mine = (buy.get(me) or {}).get("eq") or 0
                moment(r, "macro", f"mixed buy: {len(rich)} bought, {len(poor)} saved"
                       + (" (you bought)" if mine >= 3500 else " (you saved)" if mine < 1500 else ""), r.fe, "buy")
            # a lost force followed by an eco = broken buy
            if prev_lost_force is not None and avg_my < 2000:
                broken += 1
                moment(rounds[prev_lost_force], "macro", "lost force buy: broke the next round's buy", rounds[prev_lost_force].fe, "broken")
            prev_lost_force = idx if (1500 <= avg_my < 3500 and rw is False) else None

        # 9 CT rotations: bomb went to the other site
        if my == CT and pl and pl.get("site") and cent:
            setup = r.pos(me, r.fe + 20 * tps)
            home = area(setup, cent, scale)
            site = str(pl["site"]).upper()[-1]
            if home in ("A", "B") and home != site and site in cent:
                c = cent[site]
                contact = next((k["tick"] for k in live if r.dist(k.get("vp"), c) is not None and r.dist(k.get("vp"), c) < 1500
                                and k["tick"] >= r.fe + 5 * tps), pl["t"])
                arrive = None
                t = contact
                while t < min(r.end, r.death.get(me, r.end)):
                    if r.dist(r.pos(me, t), c) is not None and r.dist(r.pos(me, t), c) < SITE_U:
                        arrive = t
                        break
                    t += tps // 2
                if arrive:
                    rot_times.append((arrive - contact) / tps)
            # rotated off your site, then the bomb came there
            if home in ("A", "B") and home == site:
                before = r.pos(me, pl["t"] - 2 * tps)
                if before and r.dist(before, cent.get(home)) is not None and r.dist(before, cent[home]) > 1800:
                    fakes += 1
                    moment(r, "macro", f"left {home} before the plant: the bomb came there", pl["t"], "fake")

        # 10 T plays: the round's style and site from the tactics list (default hit A, execute B, rush B…)
        if my == T:
            tr = tac.get(r.R["n"]) or {}
            if tr.get("style") and tr.get("style") != "no hit":
                t_plays.append((f'{tr["style"]} {tr.get("site") or ""}'.strip(), tr.get("site"), rw, r))

    # ---------- indicators
    if adv_n:
        add("meso", "Man-advantage rounds won", 1 - adv_lost / adv_n, f"{adv_n - adv_lost} of {adv_n}",
            "good" if adv_lost / adv_n <= .25 else "leak" if adv_lost / adv_n >= .4 else "ok",
            "ahead in players (5v4, 4v3…) and still lost: slow down and trade, don't give fights back")
    if retakes:
        tog = sum(1 for x in retakes if x[0])
        fl = sum(1 for x in retakes if x[1])
        rw_ = sum(1 for x in retakes if x[2])
        add("meso", "Retakes swung together", tog / len(retakes), f"{tog} of {len(retakes)} · flash first {fl} · won {rw_}",
            "good" if tog / len(retakes) >= .6 else "leak" if tog / len(retakes) < .35 else "ok",
            "hold a couple of seconds so flashes and swings land at the same time")
    if posts:
        cr = sum(1 for x in posts if x[0])
        st = sum(1 for x in posts if x[1])
        pw_ = sum(1 for x in posts if x[2])
        add("meso", "Post-plants in a crossfire", cr / len(posts), f"{cr} of {len(posts)}" + (f" · {st} stacked" if st else "") + f" · won {pw_}",
            "good" if cr / len(posts) >= .6 else "leak" if cr / len(posts) < .35 else "ok",
            "spread around the bomb so the retakers can't take you one at a time")
    if trade_ops:
        add("meso", "Trades taken when close", trade_taken / trade_ops, f"{trade_taken} of {trade_ops}",
            "good" if trade_taken / trade_ops >= .4 else "leak" if trade_taken / trade_ops < .2 else "ok",
            "a teammate died within 20 m walk of you, the killer was in your view or close on foot, you weren't in your own fight, and nobody else traded: kill the killer within 5 s")
    if samp_t:
        add("meso", "Time alone on T", alone_t / samp_t, pc(alone_t / samp_t) + " of the round",
            "good" if alone_t / samp_t <= .25 else "leak" if alone_t / samp_t >= .45 else "ok",
            "more than 38 m from every teammate: nobody can trade you")
        add("meso", "Time stacked on a teammate", stack_t / samp_t, pc(stack_t / samp_t),
            "good" if stack_t / samp_t <= .1 else "leak" if stack_t / samp_t >= .25 else "ok", "under 4 m: one spray or molly gets both")
    if entries:
        add("meso", "T entries with a second player", entries_sup / entries, f"{entries_sup} of {entries}",
            "good" if entries_sup / entries >= .6 else "leak" if entries_sup / entries < .35 else "ok",
            "the next player is there within 2 s of the first contact to trade")
    if anti_n:
        add("macro", "Anti-eco rounds won", anti_w / anti_n, f"{anti_w} of {anti_n}" + (f" · {anti_close} died close to an eco gun" if anti_close else ""),
            "good" if anti_w / anti_n >= .85 and not anti_close else "leak" if anti_w / anti_n < .7 or anti_close >= 2 else "ok",
            "they can't buy: play long range and use utility, don't take close fights against pistols and SMGs")
    if mixed_n or broken:
        add("macro", "Mixed team buys", mixed_n, f"{mixed_n} (won {mixed_w})" + (f" · {broken} broken by a lost force" if broken else ""),
            "good" if not mixed_n and not broken else "leak" if mixed_n + broken >= 3 else "ok",
            "buy together and save together: a half-bought team loses both")
    if rot_times or fakes:
        rt = sorted(rot_times)[len(rot_times) // 2] if rot_times else None
        add("macro", "CT rotations", rt, (f"{rt:.0f} s to the other site (median)" if rt is not None else "—")
            + (f" · {fakes} left a site the bomb came to" if fakes else ""),
            "leak" if fakes >= 2 or (rt or 0) > 15 else "good" if (rt is not None and rt <= 10 and not fakes) else "ok",
            "rotate on information, not on the first sound: a fake pulls you off the real hit")
    if len(t_plays) >= 4:
        c = Counter(p for p, _, _, _ in t_plays)
        top, n = c.most_common(1)[0]
        reps = [x for x in t_plays if x[0] == top]
        late = reps[2:]
        w = sum(bool(x[2]) for x in reps)
        bad = len(late) >= 2 and sum(bool(x[2]) for x in late) / len(late) < .35
        add("macro", "T-side plays repeated", n / len(t_plays), f"{top} in {n} of {len(t_plays)} hits · won {w}",
            "leak" if bad else "good" if n / len(t_plays) <= .5 else "ok",
            "show the same default, then hit somewhere else: the CTs adapt to a play repeated round after round")
        if bad:
            for x in late:
                if x[2] is False:
                    moment(x[3], "macro", f"same play again ({top}): the CTs were ready", x[3].fe + 20 * tps, "repeat")
    out["moments"].sort(key=lambda x: (x["round"], x["tick"]))
    return out
