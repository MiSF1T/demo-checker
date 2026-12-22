"""Suggested plays: what the opponents did again and again, and how you could have used it.

From the 2D replay (all 10 players' positions over time, kills, grenades, buys) and the Tactics round list:
  - their T side: which site, when, after a won or lost round, on eco / force / full buys
  - their CT side: who stands where at the start of the round, stacks, early pushes
  - each opponent: the spot they keep playing, early aggression, their AWP spot
  - repeated grenades (same grenade, same place, same time) and their economy habits
Every finding comes with the rounds it's based on (2D review jumps) and a suggested counter.
Match report: this match's opponents. Progress report: per map, across all your opponents there.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

CT, T = 3, 2
SETUP_S = 20
EARLY_S = 20
OPENING_S = 12
ROUND_S = 115


def clock(s: float) -> str:
    """In-game clock at s seconds after freeze end (1:55 counting down)."""
    left = max(0, ROUND_S - s)
    return f"{int(left // 60)}:{int(left % 60):02d}"


def when(s: float) -> str:
    return f"{clock(s)} ({s:.0f} s in)"


def _me(replay):
    return next((i for i, p in enumerate(replay.get("players") or []) if p.get("me")), None)


# ----------------------------------------------------------------------------- callouts for replay positions

def _pairs_from_nades(m, replay):
    """Grenade landing spots labelled with the place the Tactics list names for them."""
    tps = float(replay.get("tickrate") or 64)
    tac = {r.get("round"): r for r in ((m.get("tactics") or {}).get("rounds") or [])}
    norm = lambda k: {"incgrenade": "molotov", "inferno": "molotov", "hegrenade": "he", "smokegrenade": "smoke",
                      "flashbang": "flash"}.get(str(k).lower(), str(k).lower())
    out = []
    for R in replay.get("rounds") or []:
        tr = tac.get(R.get("n"))
        if not tr:
            continue
        start = tr.get("start") or R.get("freeze_end") or R["t0"]
        rn = [n for n in R.get("nades") or [] if n.get("p")]
        for x in tr.get("nades") or []:
            if len(x) < 5 or not x[3]:
                continue
            side, kind, to, s = x[0], norm(x[1]), x[3], float(x[4] or 0)
            tm = CT if side == "CT" else T
            cand = [n for n in rn if norm(n.get("k")) == kind and n.get("tm") == tm and abs(n["t"] - (start + s * tps)) <= 2 * tps]
            if cand:
                n = min(cand, key=lambda n: abs(n["t"] - (start + s * tps)))
                out.append((n["p"][0], n["p"][1], to))
    return out


def grid_for_map(results: Path, mapname: str, extra: list | None = None) -> dict:
    """Callout grid for a map from every report of it (fight spots + grenade landings), cached in cache/grids/."""
    import positions as P
    cache = Path("cache") / "grids" / f"{mapname}.json"
    folders = [f for f in results.glob("*") if f.is_dir() and (f / "stats.json").exists() and (f / "replay.json").exists()
               and f.name.endswith(mapname)] if results and results.exists() else []
    key = f"{len(folders)}:{max((f.stat().st_mtime for f in folders), default=0):.0f}"
    try:
        c = json.loads(cache.read_text(encoding="utf-8"))
        if c.get("key") == key and c.get("g"):
            g = c
            return P.merge_grids(g, P.place_grid(extra or []))
    except Exception:
        pass
    pairs = list(extra or [])
    for f in folders[-40:]:
        try:
            m = json.loads((f / "stats.json").read_text(encoding="utf-8"))
            rp = json.loads((f / "replay.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        pairs += P.pairs_from_report(m, rp) + _pairs_from_nades(m, rp)
    g = P.place_grid(pairs)
    g["key"] = key
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(g), encoding="utf-8")
    except OSError:
        pass
    return g


# ----------------------------------------------------------------------------- one match: what the opponents did

def profile(m: dict, replay: dict | None, grid: dict | None) -> dict | None:
    """Per round and per opponent facts from one report."""
    import positions as P
    if not replay:
        return None
    me = _me(replay)
    if me is None:
        return None
    tps = float(replay.get("tickrate") or 64)
    radar = replay.get("radar") or {}
    scale = float(radar.get("scale") or 5.0) * 1024.0 / float(radar.get("width") or 1024)
    names = {i: (p.get("name") or "?") for i, p in enumerate(replay.get("players") or [])}
    tac = {r.get("round"): r for r in ((m.get("tactics") or {}).get("rounds") or [])}
    won = {x.get("round"): x.get("won") for x in (m.get("rounds") or {}).get("per_round") or []}
    rounds = []
    for R in replay.get("rounds") or []:
        team = {p["i"]: p.get("t") for p in R.get("players") or []}
        my = team.get(me)
        if my not in (CT, T):
            continue
        en = T if my == CT else CT
        fe = R.get("freeze_end") or R["t0"]
        kills = sorted((k for k in R.get("kills") or [] if k.get("v") is not None), key=lambda k: k["tick"])
        dead = {k["v"]: k["tick"] for k in kills}

        def pos(i, tick):
            p = next((q for q in R["players"] if q["i"] == i), None)
            if not p or (i in dead and dead[i] <= tick):
                return None
            j = max(0, min(len(p["x"]) - 1, int((tick - R["t0"]) // max(1, R.get("step") or 8))))
            return (p["x"][j], p["y"][j])
        tr = tac.get(R["n"]) or {}
        buy = {b["i"]: b for b in R.get("buy") or []}
        en_eq = [buy[i].get("eq") or 0 for i, t in team.items() if t == en and i in buy]
        avg = sum(en_eq) / len(en_eq) if en_eq else None
        en_buy = None if avg is None else "eco" if avg < 2000 else "force" if avg < 3800 else "full"
        if R["n"] in (1, 13):
            en_buy = "pistol"
        # where each opponent stood SETUP_S into the round (CT) or 30 s in (T: after the default)
        at = fe + (SETUP_S if en == CT else 30) * tps
        spots = {}
        for i, t in team.items():
            if t == en:
                p = pos(i, at)
                if p:
                    spots[i] = P.place_at(grid, p) or "?"
        # first contact of each opponent and early aggression
        first = {}
        for k in kills:
            for who, other in (("a", "ap"), ("v", "vp")):
                i = k.get(who)
                if i is not None and team.get(i) == en and i not in first and team.get(k.get("a")) != team.get(k["v"]):
                    p = k.get("ap") if who == "a" else k.get("vp")
                    first[i] = dict(s=(k["tick"] - fe) / tps, place=P.place_at(grid, p) if p else None,
                                    won=who == "a", tick=k["tick"], w=k.get("w"))
        awp = [dict(i=k["a"], place=P.place_at(grid, k.get("ap")) if k.get("ap") else None, tick=k["tick"])
               for k in kills if team.get(k.get("a")) == en and str(k.get("w") or "").endswith("awp")]
        # their grenades: kind, landing place, time
        nades = []
        tn = tr.get("nades") or []
        for x in tn:
            if len(x) >= 5 and x[0] == ("CT" if en == CT else "T") and x[3]:
                nades.append(dict(kind=x[1], to=x[3], s=float(x[4] or 0), sid=x[5] if len(x) > 5 else None))
        rounds.append(dict(
            n=R["n"], en_side="CT" if en == CT else "T", won=won.get(R["n"]), tick=fe,
            style=tr.get("style") if en == T else None, site=tr.get("site") if en == T else None,
            hit_s=tr.get("hit_s") if en == T else None, stack=tr.get("stack") if en == CT else None,
            setup=tr.get("setup") if en == CT else None, planted=tr.get("planted"),
            en_buy=en_buy, spots={names[i]: s for i, s in spots.items()},
            first={names[i]: f for i, f in first.items()}, awp=[dict(a, name=names[a["i"]]) for a in awp], nades=nades,
            saved=_saved(R, team, en, kills, dead, won.get(R["n"])),
        ))
    return dict(map=(m.get("match") or {}).get("map") or "", rounds=rounds, tps=tps)


def _saved(R, team, en, kills, dead, rwon):
    """Opponents alive when they lost the round (they saved)."""
    if rwon is not True:
        return 0
    return sum(1 for i, t in team.items() if t == en and i not in dead)


# ----------------------------------------------------------------------------- findings + suggestions

def _med(v):
    v = sorted(x for x in v if x is not None)
    return v[len(v) // 2] if v else None


def findings(profs: list[dict], per_player=True, min_rep=3) -> list[dict]:
    """[{side, who, title, detail, suggest, rounds: [(n, tick)], matches, strength}] most useful first.
    With several matches (different opponents) a habit must hold as a share of rounds, not a raw count."""
    multi = len(profs) > 1
    for mi, p in enumerate(profs):
        for r in p["rounds"]:
            r["mi"] = mi
    rs = [r for p in profs for r in p["rounds"]]
    side_n = Counter(r["en_side"] for r in rs)
    out = []
    pc = lambda a, b: f"{a / b * 100:.0f}%" if b else "—"

    def add(side, who, title, detail, suggest, ev, strength, ticks=None):
        ev = list(ev)
        tk = ticks or [r["tick"] for r in ev]
        out.append(dict(side=side, who=who, title=title, detail=detail, suggest=suggest,
                        rounds=[(r["n"], t) for r, t in zip(ev, tk)][:12], matches=len({r.get("mi") for r in ev}),
                        of_matches=len(profs), strength=strength))

    # ---- their T side
    tr = [r for r in rs if r["en_side"] == "T" and r.get("site")]
    if len(tr) >= 4:
        c = Counter(r["site"] for r in tr)
        site, n = c.most_common(1)[0]
        if n / len(tr) >= .6:
            ts = _med([r["hit_s"] for r in tr if r["site"] == site])
            add("Their T side", "team", f"They hit {site} in {pc(n, len(tr)) if multi else f'{n} of {len(tr)}'} rounds",
                f"Usual hit time {when(ts)}." if ts else "",
                f"Play {site} with an extra player (3 on {site}), have its utility up before {clock(max(0, ts - 6)) if ts else 'the hit'}, "
                f"and keep the other site to one anchor who can hold off a fake.",
                [r for r in tr if r["site"] == site], n / len(tr))
        rush = [r for r in tr if r.get("style") == "rush" or (r.get("hit_s") or 99) <= 25]
        if len(rush) >= min_rep and (not multi or len(rush) / len(tr) >= .25):
            sites = Counter(r["site"] for r in rush)
            s2, k2 = sites.most_common(1)[0]
            eco = sum(1 for r in rush if r.get("en_buy") in ("eco", "force", "pistol"))
            add("Their T side", "team", f"They rush early in {pc(len(rush), len(tr))} of T rounds, mostly {s2} (hit before {clock(25)})"
                if multi else f"They rush {s2} early ({k2}× before {clock(25)})",
                f"{eco} of {len(rush)} rushes were on eco / force buys." if eco else "",
                f"On their {'eco and force ' if eco >= len(rush) / 2 else ''}rounds, stack {s2} close to its entrance with a molly ready "
                f"at {clock(8)} and don't peek: let the rush walk into a crossfire.", rush, k2 / len(tr))
        seq = sorted(tr, key=lambda r: r["n"])
        rep = [(a, b) for a, b in zip(seq, seq[1:]) if b["n"] == a["n"] + 1 and a.get("won") is False]  # they won a (we lost)
        if len(rep) >= min_rep:
            same = [b for a, b in rep if a["site"] == b["site"]]
            if len(same) / len(rep) >= .7:
                add("Their T side", "team", f"After winning a round they hit the same site again ({len(same)} of {len(rep)})", "",
                    "After a site falls, stack it next round: they come back to what worked.", same, len(same) / len(rep))
            elif len(same) / len(rep) <= .3:
                add("Their T side", "team", f"After winning a round they switch site ({len(rep) - len(same)} of {len(rep)})", "",
                    "After a site falls, expect the other one next: shift a player towards it.", [b for a, b in rep if a["site"] != b["site"]],
                    1 - len(same) / len(rep))
    # ---- their CT side
    cr = [r for r in rs if r["en_side"] == "CT"]
    if len(cr) >= 4:
        st = [r for r in cr if r.get("stack")]
        s3 = Counter(r["stack"] for r in st).most_common(1)[0] if st else (None, 0)
        if s3[1] >= min_rep and s3[1] / len(cr) >= .4:
            other = "B" if s3[0] == "A" else "A"
            add("Their CT side", "team", f"They stack {s3[0]} ({pc(s3[1], len(cr))} of rounds: 3+ there at {clock(SETUP_S)})", "",
                f"Default towards {s3[0]} to show it, then hit {other}: it's held by one or two. "
                f"Fake {s3[0]} with a smoke and a molly at ~{clock(30)} before rotating through mid.", [r for r in st if r["stack"] == s3[0]],
                s3[1] / len(cr))
    # ---- each opponent: a spot they keep playing, early pushes, AWP
    if per_player:
        for side in ("CT", "T"):
            by = defaultdict(list)
            for r in rs:
                if r["en_side"] != side:
                    continue
                for name, spot in r["spots"].items():
                    if spot and spot != "?":
                        by[name].append((spot, r))
            for name, xs in by.items():
                if len(xs) < 4:
                    continue
                spot, n = Counter(s for s, _ in xs).most_common(1)[0]
                if n >= min_rep and n / len(xs) >= .6:
                    ev = [r for s_, r in xs if s_ == spot]
                    sug = (f"Pre-aim {spot} or clear it with utility first (molly / flash) when you hit that side; or hit away from it."
                           if side == "CT" else f"Hold a crossfire on {spot} at {clock(28)} or deny it with a molly: they keep walking there.")
                    add(f"Their {side} side", name, f"{name} plays {spot} ({n} of {len(xs)} rounds)",
                        f"Where they stood {SETUP_S if side == 'CT' else 30} s in.", sug, ev, n / len(xs) * .9,
                        ticks=[r["tick"] + (SETUP_S if side == "CT" else 30) * 64 for r in ev])
        early = defaultdict(list)
        for r in rs:
            for name, f in r["first"].items():
                if f["s"] <= EARLY_S and f.get("place"):
                    early[(name, r["en_side"], f["place"])].append((f, r))
        for (name, side, place), xs in early.items():
            if len(xs) >= min_rep:
                ts = _med([f["s"] for f, _ in xs])
                w = sum(1 for f, _ in xs if f["won"])
                add(f"Their {side} side", name, f"{name} pushes {place} early ({len(xs)}×, around {clock(ts)})",
                    f"They won {w} of those {len(xs)} first fights.",
                    f"Expect them at {place} by {clock(ts)}: hold it from distance with a teammate ready to trade, "
                    f"or throw a molly / HE there at {clock(ts + 4)} instead of peeking.", [r for _, r in xs], len(xs) / 6,
                    ticks=[f["tick"] for f, _ in xs])
        aw = defaultdict(list)
        for r in rs:
            for a in r["awp"]:
                if a.get("place"):
                    aw[(a["name"], r["en_side"], a["place"])].append(r)
        for (name, side, place), ev in aw.items():
            if len(ev) >= 2:
                add(f"Their {side} side", name, f"{name}'s AWP kills from {place} ({len(ev)}×)", "",
                    f"Smoke {place} or flash it before crossing; don't dry-peek the AWP angle.", ev, len(ev) / 5)
    # ---- their grenades: same grenade, same place, about the same time
    g = defaultdict(list)
    opening = defaultdict(lambda: defaultdict(set))
    for r in rs:
        for n in r["nades"]:
            if n["s"] <= OPENING_S:                   # round-start utility: one line per side, not one per grenade
                opening[r["en_side"]][(n["kind"], n["to"])].add((r.get("mi"), r["n"]))
            else:
                g[(r["en_side"], n["to"])].append((n, r))
    for side, d in opening.items():
        rep = sorted(((len(v), k) for k, v in d.items() if len(v) >= max(min_rep, 3) and (not multi or len(v) / max(1, side_n[side]) >= .3)),
                     reverse=True)[:4]
        if rep:
            txt = ", ".join(f"{k[0]} {k[1]} ({pc(c, side_n[side]) if multi else str(c) + '×'})" for c, k in rep)
            where = sorted({k[1] for _, k in rep})
            keys = set().union(*(d[k] for _, k in rep))
            ev = [r for r in rs if r["en_side"] == side and (r.get("mi"), r["n"]) in keys]
            add(f"Their {side} side", "team", f"{'Common' if multi else 'Same'} round-start utility{'' if multi else ' every round'}: {txt}",
                f"All thrown in the first {OPENING_S} s.",
                f"Nobody of yours in {', '.join(where)} at the start ({clock(0)}–{clock(OPENING_S + 3)}); once it's thrown, "
                "it's gone for that round: that's your window to take the space.", ev, .35)
    for (side, to), xs in g.items():
        rounds_with = {(r.get("mi"), r["n"]) for _, r in xs}
        share = len(rounds_with) / max(1, side_n[side])
        if len(rounds_with) < max(min_rep, 3) or (multi and share < .3):
            continue
        ts = _med([n["s"] for n, _ in xs])
        kinds = Counter(n["kind"] for n, _ in xs)
        kt = ", ".join(f"{k} {c}×" for k, c in kinds.most_common())
        main = kinds.most_common(1)[0][0]
        sug = {"smoke": f"The {to} sightline goes at {clock(ts)}: be set before it, or use the smoke as cover to reposition.",
               "molotov": f"{to} burns at {clock(ts)}: don't be there then, and read it as the start of their push or hold.",
               "flash": f"Expect a flash into {to} at {clock(ts)}: turn away or step back, then swing as it fades.",
               "he": f"Don't stack in {to} at {clock(ts)}."}.get(main, "")
        ev = sorted({(r.get("mi"), r["n"]): (r, n) for n, r in xs}.values(), key=lambda x: (x[0].get("mi"), x[0]["n"]))
        add(f"Their {side} side", "team",
            f"Utility into {to} at ~{clock(ts)} in {pc(len(rounds_with), side_n[side]) + ' of rounds' if multi else str(len(rounds_with)) + ' rounds'}",
            kt, sug, [r for r, _ in ev], share * 1.2 if multi else len(rounds_with) / 12,
            ticks=[r["tick"] + int(n["s"] * 64) for r, n in ev])
    # ---- economy
    after = [r for r in rs if r.get("en_buy") in ("force", "eco")]
    forces = [r for r in rs if r.get("en_buy") == "force"]
    if len(forces) >= 3 and (not multi or len(forces) / len(rs) >= .12):
        wf = sum(1 for r in forces if r.get("won") is False)
        add("Their economy", "team", f"They force-buy often ({pc(len(forces), len(rs)) + ' of rounds' if multi else str(len(forces)) + ' rounds'})",
            f"They won {wf} of those ({pc(wf, len(forces))}).",
            "When they can't afford rifles, play long range and together: no close angles against SMGs and pistols.",
            forces, len(forces) / 8)
    saves = [r for r in rs if r["saved"] >= 2]
    if len(saves) >= min_rep and (not multi or len(saves) / len(rs) >= .12):
        add("Their economy", "team", f"They save when the round is gone ({len(saves)} rounds with 2+ alive at the end)", "",
            "After a plant or a big advantage, hunt the saving players with 2 together: their guns are next round's buy.",
            saves, len(saves) / 8)
    out.sort(key=lambda x: -x["strength"])
    keep, seen = [], Counter()                    # at most 7 per side, strongest first
    for f in out:
        if seen[f["side"]] < 7:
            keep.append(f)
            seen[f["side"]] += 1
    return keep


# ----------------------------------------------------------------------------- HTML

def _e(s):
    from html import escape
    return escape(str(s))


def _cards(fs, jumps=True) -> str:
    if not fs:
        return '<p class="muted">Nothing repeated often enough to call a habit.</p>'
    out = ""
    for f in fs:
        btn = " ".join(f'<button type="button" class="pill" onclick="rpJump({max(0, t - 64 * 2)})">R{n} ▶</button>' for n, t in f["rounds"]) \
            if jumps else f'Seen in {f["matches"]} of {f["of_matches"]} matches'
        det = f'<p class="sp-d">{_e(f["detail"])}</p>' if f.get("detail") else ""
        out += (f'<li class="sp-f"><div class="sp-t"><span class="sp-who">{_e(f["who"]) if f["who"] != "team" else "Team"}</span>'
                f'<b>{_e(f["title"])}</b></div>{det}'
                f'<p class="sp-s">→ {_e(f["suggest"])}</p><div class="sp-r">{btn}</div></li>')
    return f'<ul class="sp-l">{out}</ul>'


def _group(fs, card_fn, jumps=True) -> str:
    order = ["Their T side", "Their CT side", "Their economy"]
    html = ""
    for side in order:
        xs = [f for f in fs if f["side"] == side]
        if xs:
            sub = {"Their T side": "when you were CT: what to expect and where to stand",
                   "Their CT side": "when you were T: where they hold and how to break it",
                   "Their economy": "how they buy and save"}[side]
            html += card_fn(side, _cards(xs, jumps), 12, sub=sub)
    return html


def match_tab(meta: dict, m: dict, replay: dict | None, card_fn) -> str | None:
    try:
        results = Path(meta.get("folder") or ".").parent
        mp = (m.get("match") or {}).get("map") or meta.get("map") or ""
        grid = grid_for_map(results, mp, extra=None)
        import positions as P
        grid = P.merge_grids(grid, P.place_grid(P.pairs_from_report(m, replay or {}) + _pairs_from_nades(m, replay or {})))
        pr = profile(m, replay, grid)
    except Exception:
        return None
    if not pr or not pr["rounds"]:
        return None
    fs = findings([pr], per_player=True, min_rep=3)
    intro = ('<p class="desc sp-intro">What this match\'s opponents did again and again, with the rounds it\'s based on (▶ opens the round '
             'in the 2D review) and how you could have used it. Times are the in-game round clock. Spots are the in-game callouts '
             'where they stood; a habit needs 3+ rounds. Use it as a read for the next match against similar players: lobbies at '
             'your rating repeat a lot.</p>')
    return '<div class="grid">' + card_fn("This match's opponents", intro, 12) + _group(fs, card_fn) + '</div>'


def progress_tab(cur, card_fn) -> str | None:
    """Per map, across all your opponents there this period."""
    by = defaultdict(list)
    for x in cur:
        if x["path"].name == "stats.json":
            by[x["map"]].append(x)
    if not by:
        return None
    sections, tabs = "", ""
    for mp, xs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        grid = grid_for_map(Path(xs[0]["path"].parent.parent), mp)
        profs = []
        for x in xs:
            try:
                m = json.loads(x["path"].read_text(encoding="utf-8"))
                rp = json.loads((x["path"].parent / "replay.json").read_text(encoding="utf-8"))
            except Exception:
                continue
            p = profile(m, rp, grid)
            if p:
                profs.append(p)
        if not profs:
            continue
        # across different opponents: team habits need to show up in several matches; skip per-player habits
        fs = findings(profs, per_player=False, min_rep=max(3, len(profs)))
        name = mp.replace("de_", "").title()
        tabs += f'<button type="button" class="sp-tab{" on" if not sections else ""}" data-sp="{_e(mp)}">{_e(name)} <small>{len(profs)}</small></button>'
        intro = (f'<p class="desc">{len(profs)} match{"es" if len(profs) != 1 else ""} on {name} this period, different opponents each time: '
                 'these are habits of the lobbies you play in, not of one team, so a habit has to show up in a good share of rounds. '
                 'Open a match report\'s Suggested plays tab for that match\'s opponents, player by player, with jumps to each round.</p>')
        title = f"{name}: your opponents' habits"
        sections += (f'<div class="sp-map" data-sp="{_e(mp)}"><div class="grid">{card_fn(title, intro, 12)}'
                     f'{_group(fs, card_fn, jumps=False)}</div></div>')
    if not sections:
        return None
    js = ("<script>document.querySelectorAll('.sp-tab').forEach(b=>b.onclick=()=>{document.querySelectorAll('.sp-tab').forEach(x=>"
          "x.classList.toggle('on',x===b));document.querySelectorAll('.sp-map').forEach(s=>s.hidden=s.dataset.sp!==b.dataset.sp);});"
          "const f=document.querySelector('.sp-tab');if(f)f.click();</script>")
    return f'<div class="sp-tabs">{tabs}</div>{sections}{js}'


CSS = """
.sp-intro{margin:0}
.sp-l{list-style:none;margin:0;padding:0}
.sp-f{padding:12px 0;border-bottom:1px solid rgba(255,255,255,.05)} .sp-f:last-child{border-bottom:0}
.sp-t{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap} .sp-t b{color:#fff;font-size:15px;font-weight:600}
.sp-who{font-size:11px;font-weight:600;padding:1px 8px;border-radius:999px;border:1px solid var(--border);color:var(--text-secondary)}
.sp-d{margin:4px 0 0;color:var(--text-secondary);font-size:13px}
.sp-s{margin:6px 0 0;color:#cfe8ee;font-size:14px;line-height:1.45}
.sp-r{margin-top:8px;display:flex;flex-wrap:wrap;gap:6px;font-size:12px;color:var(--text-secondary)}
.sp-tabs{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 14px}
.sp-tab{all:unset;cursor:pointer;padding:7px 14px;border-radius:999px;border:1px solid var(--border);color:#e8edf5;font-size:13px}
.sp-tab small{color:var(--text-secondary);margin-left:4px} .sp-tab.on{border-color:var(--accent);background:rgba(87,203,222,.1)}
"""
