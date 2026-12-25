"""Micro · meso · macro: which layer of the game each of your deaths and lost rounds broke at.

  micro  = you vs one opponent: the duel itself (aim, counter-strafing, crosshair, isolating angles)
  meso   = you and the teammates near you: trades, spacing, dry peeks, mid-round timing, post-plants and retakes
  macro  = the whole match: economy, saving, conversions, how predictable the T side is

"Micro wins duels, meso wins rounds, macro wins matches." Works from a saved report (stats.json, duels.csv,
replay.json), so old reports get it on the next render.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from midround import Round

VERSION = 7
TRADE_S = 5.0
NEAR_U = 1200            # a teammate within this can trade you
STACK_U = 150            # closer than this = one spray / molly gets both
EXPENSIVE = 3000         # equipment worth saving
LAYERS = ("micro", "meso", "macro")
NAMES = {"micro": "Micro", "meso": "Meso", "macro": "Macro"}
TAGLINE = "micro wins duels · meso wins rounds · macro wins matches"
TAG = {"micro": "wins duels", "meso": "wins rounds", "macro": "wins matches"}
WHAT = {"micro": "you vs one opponent: aim, counter-strafing, crosshair, taking one angle at a time",
        "meso": "you and the teammates near you: trades, spacing, dry peeks, timings, post-plants and retakes",
        "macro": "the whole match: buys, saving, converting pistol rounds, how predictable your T side is"}


def _num(x):
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def _an(w: str) -> str:
    return ("an " if str(w)[:1].upper() in "AEIOU" else "a ") + str(w)


KIND = {"save": "lost a rifle as the last alive vs 3+", "antieco": "close fight against an eco", "multi": "swung into several opponents at once",
        "moving": "first shot while still moving", "duel": "lost the duel", "dry": "dry peek alone",
        "alone": "caught alone, nobody to trade", "clutch": "caught as the last alive", "stacked": "stacked on a teammate", "caught": "caught without a fight"}


def _me(replay):
    return next((i for i, p in enumerate(replay.get("players") or []) if p.get("me")), None)


def _place(grid, p):
    if not grid or not p:
        return None
    try:
        import positions
        return positions.place_at(grid, p)
    except Exception:
        return None


def _at(pl, R, tick):
    if not pl or not pl.get("x"):
        return None
    j = max(0, min(len(pl["x"]) - 1, int((tick - R["t0"]) // max(1, R.get("step") or 8))))
    alive = pl.get("l")
    ok = (not alive) or (j < len(alive) and alive[j] == "1")
    return (pl["x"][j], pl["y"][j]) if ok else None


# ----------------------------------------------------------------------------- deaths

def deaths(m: dict, duels, replay: dict | None, nav=None, grid=None) -> list[dict]:
    """Every death of yours with the layer it broke at and why."""
    if not replay:
        return []
    me = _me(replay)
    if me is None:
        return []
    tps = float(replay.get("tickrate") or 64)
    radar = replay.get("radar") or {}
    scale = float(radar.get("scale") or 5.0) * 1024.0 / float(radar.get("width") or 1024)
    won = {x.get("round"): x.get("won") for x in (m.get("rounds") or {}).get("per_round") or []}
    died_duels = [d for d in duels if getattr(d, "outcome", "") == "died"]
    out = []
    for R in replay.get("rounds") or []:
        team = {p["i"]: p.get("t") for p in R.get("players") or []}
        side = team.get(me)
        kills = sorted((k for k in R.get("kills") or [] if k.get("v") is not None), key=lambda k: k["tick"])
        dk = next((k for k in kills if k["v"] == me), None)
        if not dk:
            continue
        t = dk["tick"]
        # alive at the moment you died (you included)
        dead_before = {k["v"] for k in kills if k["tick"] < t}
        mates_alive = [p for p in R.get("players") or [] if p.get("t") == side and p["i"] != me and p["i"] not in dead_before]
        foes_alive = [p for p in R.get("players") or [] if p.get("t") not in (side, None) and p["i"] not in dead_before]
        traded = any(k.get("v") == dk.get("a") and team.get(k.get("a")) == side and 0 <= k["tick"] - t <= TRADE_S * tps
                     for k in kills)
        here = dk.get("vp") or _at(next((p for p in R["players"] if p["i"] == me), None), R, t)
        rr = Round(R, tps, scale, nav)
        dist = stack = None
        for p in mates_alive:
            q = _at(p, R, t)
            if here and q:
                d = rr.walk(me, p["i"], t - 1, t, pa=here, pb=q)      # walking distance where the map has one
                if d is not None:
                    dist = d if dist is None else min(dist, d)
                zs = (rr.z(me, t - 1), rr.z(p["i"], t))
                flat = math.dist(here, q) * scale
                if flat < STACK_U and (None in zs or abs(zs[0] - zs[1]) < 96):
                    stack = flat if stack is None else min(stack, flat)
        saw = rr.seen(me, dk["a"], t - int(1.5 * tps), t) if dk.get("a") is not None else None
        where = _place(grid, here)
        buy = next((b for b in R.get("buy") or [] if b.get("i") == me), {})
        duel = next((d for d in reversed(died_duels) if t - TRADE_S * tps <= (d.seen_tick or 0) <= t), None)
        rwon = won.get(R["n"])
        layer, kind, why = None, None, None
        # macro: an expensive gun thrown away in a round that was already gone
        if rwon is False and len(mates_alive) == 0 and len(foes_alive) >= 3 and (buy.get("eq") or 0) >= EXPENSIVE \
                and buy.get("gc") in ("rifle", "sniper", "awp"):
            layer, kind, why = "macro", "save", f"lost {_an(buy.get('gun') or 'rifle')} as the last alive vs {len(foes_alive)}: a save keeps it"
        elif duel is not None:
            peek = str(getattr(duel, "peek", "") or "")
            sup = str(getattr(duel, "peek_support", "") or "")
            others = _num(getattr(duel, "other_enemies_visible", 0)) or 0
            pf = str(getattr(duel, "peek_flags", "") or "") + " " + str(getattr(duel, "flags", "") or "")
            if peek and peek != "hold" and others >= 1:
                layer, kind, why = "micro", "multi", f"swung into {int(others) + 1} opponents at once instead of one angle"
            elif peek and peek != "hold" and sup.startswith("dry") and not traded:
                layer, kind, why = "meso", "dry", "dry peek alone: no flash, no teammate to trade"
            elif "shot moving" in pf:
                layer, kind, why = "micro", "moving", "first shot while still moving"
            else:
                layer, kind, why = "micro", "duel", "lost the duel" + (" holding" if peek == "hold" else "")
        elif not mates_alive:
            n = len(foes_alive)
            layer, kind, why = "meso", "clutch", f"caught as the last alive vs {n}" + (": play for time or info" if n >= 2 else "")
        elif not traded and (dist is None or dist > NEAR_U):
            layer, kind, why = "meso", "alone", "caught alone: no teammate close enough (on foot) to trade"
        elif not traded and stack is not None:
            layer, kind, why = "meso", "stacked", "stacked on a teammate: one spray covers both"
        elif saw:
            layer, kind, why = "micro", "duel", "lost the fight: the killer was in your view first"
        else:
            layer, kind, why = "meso", "caught", ("caught from an angle you weren't watching" if saw is False
                                                  else "caught without a fight (timing / rotation)")
        out.append(dict(round=R["n"], tick=t, layer=layer, kind=kind, why=why, traded=traded, round_won=rwon,
                        mate_dist=None if dist is None else round(dist), alive=(len(mates_alive) + 1, len(foes_alive)),
                        place=where,
                        side="CT" if side == 3 else "T"))
    return out


# ----------------------------------------------------------------------------- indicators

def _st(v, good, bad, hib=True):
    if v is None:
        return ""
    if hib:
        return "good" if v >= good else "leak" if v < bad else "ok"
    return "good" if v <= good else "leak" if v > bad else "ok"


def indicators(m: dict, duels, replay: dict | None, ds: list[dict]) -> dict:
    """{layer: [dict(label, value, text, status, n)]} from one report."""
    acc = m.get("accuracy") or {}
    du = m.get("duels") or {}
    rs = m.get("rounds") or {}
    util = m.get("utility") or {}
    tac = (m.get("tactics") or {}).get("rounds") or []
    out = {k: [] for k in LAYERS}
    pc = lambda v: "—" if v is None else f"{v * 100:.0f}%"

    def add(layer, label, v, text, status, hint=""):
        out[layer].append(dict(label=label, value=v, text=text, status=status, hint=hint))

    # micro
    o = du.get("overall") or {}
    add("micro", "Duels won", o.get("rate"), f'{pc(o.get("rate"))} of {o.get("n", 0)}', _st(o.get("rate"), .55, .45))
    fights = [d for d in duels if getattr(d, "outcome", "") in ("kill", "died")]
    multi = [d for d in fights if (_num(getattr(d, "other_enemies_visible", 0)) or 0) >= 1]
    if fights:
        share = len(multi) / len(fights)
        w = sum(d.outcome == "kill" for d in multi) / len(multi) if multi else None
        add("micro", "Fights with 2+ opponents in view", share,
            f"{pc(share)} of fights" + (f" · {pc(w)} won" if multi else ""),
            "leak" if share >= .2 and (w or 0) < .35 else "good" if share < .1 else "ok",
            "isolate one angle at a time instead of wide-swinging into several")
    mv = acc.get("moving_first_bullet_rate")
    add("micro", "First bullet while moving", mv, pc(mv), _st(mv, .25, .40, hib=False), "counter-strafe before the shot")
    cp = (m.get("placement") or {}).get("median_deg")
    add("micro", "Crosshair placement", cp, "—" if cp is None else f"{cp:.1f}° from the head", _st(cp, 2.5, 3.5, hib=False))
    tf = util.get("teammates_flashed")
    if tf is not None:
        add("micro", "Teammates flashed", tf, f"{tf}", "good" if tf <= 1 else "leak" if tf >= 4 else "ok", "flashes that blind your own side")

    # meso
    tr = rs.get("traded_death_rate")
    add("meso", "Your deaths traded", tr, pc(tr), _st(tr, .30, .15), "teammate kills your killer within 5 s")
    nd = [d for d in ds if d.get("kind") in ("caught", "alone", "stacked", "clutch")]
    nfr = len(nd) / len(ds) if ds else None
    add("meso", "Deaths caught off-guard", nfr, f"{len(nd)} of {len(ds)}" if ds else "—", _st(nfr, .30, .50, hib=False),
        "no duel, or nobody close enough to trade")
    peeks = [d for d in fights if str(getattr(d, "peek", "") or "") not in ("", "hold")]
    dry = [d for d in peeks if str(getattr(d, "peek_support", "") or "").startswith("dry")]
    if peeks:
        share = len(dry) / len(peeks)
        w = sum(d.outcome == "kill" for d in dry) / len(dry) if dry else None
        add("meso", "Dry peeks", share, f"{pc(share)} of peeks" + (f" · {pc(w)} won" if dry else ""),
            "leak" if share >= .5 and (w or 0) < .45 else "good" if share < .3 else "ok", "no flash and no teammate to trade")
    dists = [d["mate_dist"] for d in ds if d.get("mate_dist") is not None]
    if dists:
        md = sorted(dists)[len(dists) // 2]
        add("meso", "Nearest teammate when you died", md, f"{md / 39.4:.0f} m (median)",
            "leak" if md > 1500 or md < STACK_U else "good" if 300 <= md <= 1000 else "ok", "close enough to trade, not stacked")
    # macro
    lost_guns = [d for d in ds if d["layer"] == "macro"]
    add("macro", "Guns lost in lost causes", len(lost_guns), f"{len(lost_guns)}",
        "good" if not lost_guns else "leak" if len(lost_guns) >= 2 else "ok", "last alive vs 3+ with a rifle: save it")
    by_buy = {}
    for r in tac:
        by_buy.setdefault(r.get("buy") or "?", []).append(bool(r.get("won")))
    f = by_buy.get("force") or []
    if f:
        w = sum(f) / len(f)
        add("macro", "Force buys won", w, f"{sum(f)} of {len(f)}", "good" if w >= .4 else "ok" if w >= .2 else "leak",
            "a lost force often breaks the next two buys")
    per = {r.get("round"): r for r in rs.get("per_round") or []}
    conv, conv_n = 0, 0
    for p in (1, 13):
        if per.get(p, {}).get("won"):
            for q in (p + 1, p + 2):
                if q in per:
                    conv_n += 1
                    conv += bool(per[q].get("won"))
    if conv_n:
        add("macro", "Pistol wins converted", conv / conv_n, f"{conv} of {conv_n} next rounds",
            _st(conv / conv_n, .75, .5), "after winning a pistol, the next two rounds should be yours")
    order = [x for x in sorted(per.values(), key=lambda r: r.get("round") or 0)]
    after_loss = [b.get("won") for a, b in zip(order, order[1:]) if a.get("won") is False and a.get("round") not in (12,)]
    if after_loss:
        w = sum(bool(x) for x in after_loss) / len(after_loss)
        add("macro", "Rounds won after a lost round", w, f"{sum(bool(x) for x in after_loss)} of {len(after_loss)}", _st(w, .45, .30))
    return out


def layer_status(items: list[dict]) -> str:
    sts = [x["status"] for x in items if x["status"]]
    if not sts:
        return ""
    if sts.count("leak") >= 2 or (sts.count("leak") and sts.count("good") == 0):
        return "leak"
    return "good" if not sts.count("leak") and sts.count("good") >= len(sts) / 2 else "ok"


def analyse(m: dict, duels, replay: dict | None, nav=None, grid=None) -> dict:
    ds = deaths(m, duels, replay, nav, grid)
    try:
        import midround
        mr = midround.analyse(m, replay, nav, grid)
    except Exception:
        mr = dict(indicators={}, moments=[], death_notes={}, antieco=set())
    for d in ds:                                   # mid-round context on each death
        if d["tick"] in mr["antieco"] and d["layer"] != "macro":
            d.update(layer="macro", kind="antieco", why="took a close fight against an eco: their SMG / pistol wins up close")
        if d["tick"] in mr["death_notes"]:
            d["note"] = mr["death_notes"][d["tick"]]
    ind = indicators(m, duels, replay, ds)
    for k, items in mr["indicators"].items():
        ind[k].extend(items)
    by = {k: sum(1 for d in ds if d["layer"] == k) for k in LAYERS}
    lost_rounds = {d["round"] for d in ds if d["round_won"] is False}
    by_lost = {k: sum(1 for d in ds if d["layer"] == k and d["round_won"] is False) for k in LAYERS}
    return dict(version=VERSION, deaths=ds, by=by, by_lost=by_lost, n=len(ds), lost_rounds=len(lost_rounds), indicators=ind,
                moments=mr["moments"],
                status={k: layer_status(ind[k]) for k in LAYERS})


def context(folder, mapname, replay):
    """(walkable-distance nav, callout grid) for a match's map, from every report of it."""
    nav = grid = None
    if not (replay and mapname and folder):
        return nav, grid
    try:
        import nav as navmod
        root = navmod.results_root(Path(folder))
        nav = navmod.for_map(root, mapname, current=replay)
    except Exception:
        return None, None
    try:
        import plays
        grid = plays.grid_for_map(root, mapname)
    except Exception:
        pass
    return nav, grid


def for_folder(folder: Path) -> dict | None:
    """Cached per report folder (layers.json), rebuilt when the report or this module changes."""
    folder = Path(folder)
    st, rp = folder / "stats.json", folder / "replay.json"
    if not st.exists():
        return None
    cache = folder / "layers.json"
    stamp = max(st.stat().st_mtime, rp.stat().st_mtime if rp.exists() else 0)
    try:
        c = json.loads(cache.read_text(encoding="utf-8"))
        if c.get("version") == VERSION and c.get("stamp") == stamp:
            return c
    except Exception:
        pass
    try:
        from analysis import load_duels
        m = json.loads(st.read_text(encoding="utf-8"))
        replay = json.loads(rp.read_text(encoding="utf-8")) if rp.exists() else None
        duels = load_duels(folder / "duels.csv") if (folder / "duels.csv").exists() else []
        nav, grid = context(folder, (m.get("match") or {}).get("map"), replay)
        out = analyse(m, duels, replay, nav, grid)
    except Exception:
        return None
    out["stamp"] = stamp
    try:
        cache.write_text(json.dumps(out), encoding="utf-8")
    except OSError:
        pass
    return out


# ----------------------------------------------------------------------------- HTML

COL = {"micro": "#57cbde", "meso": "#b48cff", "macro": "#f28cb8"}
ST_TXT = {"good": "solid", "ok": "mixed", "leak": "leaking"}


def _e(s):
    from html import escape
    return escape(str(s))


def _bar(by: dict, n: int, big=True) -> str:
    if not n:
        return ""
    segs = "".join(f'<i style="width:{by[k] / n * 100:.2f}%;background:{COL[k]}" data-tip="{NAMES[k]}: {by[k]} of {n}"></i>'
                   for k in LAYERS if by.get(k))
    return f'<div class="ly-bar{" big" if big else ""}">{segs}</div>'


def _top(ds, k, n=2):
    from collections import Counter
    c = Counter(KIND.get(d.get("kind"), d["why"].split(":")[0]) + (" holding" if "holding" in d["why"] else "")
                for d in ds if d["layer"] == k)
    return c.most_common(n)


def headline(by: dict, n: int, ds: list[dict]) -> str:
    if not n:
        return "No deaths: nothing broke."
    k = max(LAYERS, key=lambda x: by.get(x, 0))
    top = _top(ds, k, 1)
    why = f" Most often: {top[0][0]} ({top[0][1]}×)." if top else ""
    return f"Most of your {n} deaths broke at the <b style=\"color:{COL[k]}\">{NAMES[k].lower()}</b> layer ({by[k]}).{_e(why)}"


def _col(k, items, status, extra="") -> str:
    rows = "".join(
        f'<li{" data-tip=" + chr(34) + _e(x["hint"]) + chr(34) if x.get("hint") else ""} tabindex="0"><span>{_e(x["label"])}</span>'
        f'<b>{_e(x["text"])}</b><i class="ly-dot {x["status"]}"></i></li>' for x in items)
    pill = f'<span class="ly-st {status}">{ST_TXT.get(status, "")}</span>' if status else ""
    return (f'<div class="ly-col" style="--c:{COL[k]}"><div class="ly-h"><b>{NAMES[k]}</b><span>{TAG[k]}</span>{pill}</div>'
            f'<p class="ly-what">{_e(WHAT[k])}</p><ul class="ly-ind">{rows}</ul>{extra}</div>')


def _where(d) -> str:
    bits = [d["place"]] if d.get("place") else []
    if d.get("mate_dist") is not None and d.get("kind") in ("alone", "caught", "stacked"):
        bits.append(f'nearest teammate {d["mate_dist"] / 39.4:.0f} m on foot')
    return f' <small class="ly-note">{_e(" · ".join(bits))}</small>' if bits else ""


def _note(d) -> str:
    return f'<small class="ly-note">{_e(d["note"])}</small>' if d.get("note") else ""


def match_card(a: dict | None, card_fn) -> str:
    """Match report: deaths by layer, the three layers' numbers, every death with a jump to the 2D review."""
    if not a or not a.get("n") and not any(a.get("indicators", {}).values()):
        return ""
    ds, by, n = a["deaths"], a["by"], a["n"]
    legend = "".join(f'<span><i style="background:{COL[k]}"></i>{NAMES[k]} {by.get(k, 0)}</span>' for k in LAYERS)
    top = f'<div class="ly-top"><p>{headline(by, n, ds)}</p>{_bar(by, n)}<div class="ly-leg">{legend}</div></div>'
    cols = "".join(_col(k, a["indicators"][k], a["status"].get(k, "")) for k in LAYERS)
    rows = "".join(
        f'<tr><td class="num">{d["round"]}</td><td><span class="ly-chip" style="--c:{COL[d["layer"]]}">{NAMES[d["layer"]]}</span></td>'
        f'<td>{_e(d["why"])}{_where(d)}{_note(d)}</td><td class="num">{d["alive"][0]}v{d["alive"][1]}</td>'
        f'<td>{"traded" if d["traded"] else ""}</td><td>{"won" if d["round_won"] else "lost" if d["round_won"] is False else ""}</td>'
        f'<td><button type="button" class="pill" onclick="rpJump({max(0, d["tick"] - 64 * 4)})">▶</button></td></tr>' for d in ds)
    det = (f'<details class="ly-det"><summary>Every death, by layer ({n})</summary><div class="tw"><table class="sb ly-t"><thead><tr>'
           f'<th class="num">Round</th><th>Layer</th><th>What broke</th><th class="num">Alive</th><th>Trade</th><th>Result</th><th></th>'
           f'</tr></thead><tbody>{rows}</tbody></table></div></details>') if ds else ""
    mo = a.get("moments") or []
    if mo:
        mrows = "".join(
            f'<tr><td class="num">{x["round"]}</td><td><span class="ly-chip" style="--c:{COL[x["layer"]]}">{NAMES[x["layer"]]}</span></td>'
            f'<td>{_e(x["what"])}</td><td>{"won" if x["round_won"] else "lost" if x["round_won"] is False else ""}</td>'
            f'<td><button type="button" class="pill" onclick="rpJump({max(0, x["tick"] - 64 * 3)})">▶</button></td></tr>' for x in mo)
        det += (f'<details class="ly-det"><summary>Round moments: what the team did mid-round ({len(mo)})</summary><div class="tw">'
                f'<table class="sb ly-t"><thead><tr><th class="num">Round</th><th>Layer</th><th>What happened</th><th>Result</th><th></th>'
                f'</tr></thead><tbody>{mrows}</tbody></table></div></details>')
    note = ('<p class="desc">Each death gets the layer that broke first: '
            'an expensive gun lost as the last alive vs 3+ or a close fight against an eco (macro); swinging into several opponents, shooting while moving or '
            'losing the duel, including when the killer was in your view first (micro); a dry peek, nobody close enough to trade, stacked, '
            'or caught from an angle you weren\'t watching (meso). '
            'Distances are on foot: learned from where players walked in your 2D replays of this map, so walls and floors count. '
            'Dots: green solid, amber mixed, red leaking. Hover a row for what it means.</p>')
    return card_fn("Micro · Meso · Macro", top + f'<div class="ly-cols">{cols}</div>' + det + note, 12,
                   sub=TAGLINE)


def progress_card(cur, prev, card_fn) -> str:
    """Progress report: deaths by layer this period vs before, per match, and the leaks that keep coming back."""
    def gather(ms):
        out = []
        for x in ms:
            if x["path"].name != "stats.json":
                continue
            a = for_folder(x["path"].parent)
            if a:
                out.append((x, a))
        return out
    A, B = gather(cur), gather(prev)
    if not A:
        return ""
    tot = lambda xs: {k: sum(a["by"].get(k, 0) for _, a in xs) for k in LAYERS}
    by, pb = tot(A), tot(B)
    n, pn = sum(by.values()), sum(pb.values())
    ds = [d for _, a in A for d in a["deaths"]]
    k_top = max(LAYERS, key=lambda k: by[k])

    def delta(k):
        if not pn or not n:
            return ""
        d = (by[k] / n - pb[k] / pn) * 100
        if abs(d) < 3:
            return '<small class="muted">same as before</small>'
        return f'<small class="{"down" if d > 0 else "up"}">{"▲" if d > 0 else "▼"} {abs(d):.0f} pts vs before</small>'
    shares = "".join(
        f'<div class="ly-sh" style="--c:{COL[k]}"><b>{by[k] / n * 100:.0f}%</b><span>{NAMES[k]} · {by[k]} deaths</span>{delta(k)}'
        f'<ul>{"".join(f"<li>{_e(w)} <em>{c}×</em></li>" for w, c in _top(ds, k, 3))}</ul></div>' for k in LAYERS) if n else ""
    # one stacked column per match
    cols = ""
    for x, a in A:
        m_n = a["n"] or 1
        segs = "".join(f'<i style="height:{a["by"].get(k, 0) / m_n * 100:.2f}%;background:{COL[k]}"></i>' for k in reversed(LAYERS))
        tip = f'{x["time"]:%d %b} · {x["map"]} · ' + ", ".join(f'{NAMES[k]} {a["by"].get(k, 0)}' for k in LAYERS)
        res = "w" if x["m"].get("win") == 1 else "l" if x["m"].get("win") == 0 else "d"
        cols += f'<div class="ly-mc" tabindex="0" data-tip="{_e(tip)}"><div class="ly-mcb">{segs}</div><span class="{res}"></span></div>'
    per = f'<div class="ly-sub">Each match <small>(share of your deaths; dot under = won / lost)</small></div><div class="ly-ms">{cols}</div>'
    # recurring leaks: indicators that leaked in many matches
    from collections import defaultdict
    leak = defaultdict(lambda: [0, 0, None])
    for _, a in A:
        for k in LAYERS:
            for it in a["indicators"].get(k, []):
                v = leak[(k, it["label"])]
                v[1] += 1
                v[0] += it["status"] == "leak"
                v[2] = it.get("hint")
    rec = sorted(((v[0] / v[1], v[0], v[1], k, lab, v[2]) for (k, lab), v in leak.items() if v[1] >= 2 and v[0]), reverse=True)[:6]
    rl = "".join(f'<li><span class="ly-chip" style="--c:{COL[k]}">{NAMES[k]}</span><b>{_e(lab)}</b>'
                 f'<span class="muted">leaking in {c} of {t} matches</span>{f"<small>{_e(h)}</small>" if h else ""}</li>'
                 for _, c, t, k, lab, h in rec)
    rec_html = f'<div class="ly-sub">Leaks that keep coming back</div><ul class="ly-rec">{rl}</ul>' if rl else ""
    head = (f'<div class="ly-top"><p>{headline(by, n, ds)}</p>{_bar(by, n)}</div>' if n else "")
    note = ('<p class="desc">Fix the layer that breaks most, one at a time. '
            'Each match report has the same breakdown on its Overview with every death listed.</p>')
    return card_fn("Micro · Meso · Macro", head + f'<div class="ly-shs">{shares}</div>' + per + rec_html + note, 12,
                   sub=TAGLINE)


CSS = """
.ly-top p{margin:0 0 10px;font-size:15px;color:#e8edf5}
.ly-bar{display:flex;height:12px;border-radius:999px;overflow:hidden;gap:2px;background:rgba(255,255,255,.04)} .ly-bar.big{height:16px}
.ly-bar i{display:block;height:100%}
.ly-leg{display:flex;gap:16px;font-size:12px;color:var(--text-secondary);margin-top:8px}
.ly-leg i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:6px;vertical-align:middle}
.ly-cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-top:18px}
.ly-col{background:rgba(255,255,255,.025);border:1px solid var(--border);border-top:3px solid var(--c);border-radius:10px;padding:14px 16px}
.ly-h{display:flex;align-items:baseline;gap:10px} .ly-h b{font-size:17px;color:var(--c)} .ly-h span{font-size:12px;color:var(--text-secondary)}
.ly-st{margin-left:auto;font-size:11px;padding:2px 9px;border-radius:999px;border:1px solid}
.ly-st.good{color:#5fe07a;border-color:rgba(95,224,122,.4)} .ly-st.ok{color:#f3c969;border-color:rgba(243,201,105,.4)} .ly-st.leak{color:#ff8a8a;border-color:rgba(255,138,138,.45)}
.ly-what{font-size:12px;color:var(--text-secondary);margin:6px 0 10px;line-height:1.4}
.ly-ind{list-style:none;margin:0;padding:0} .ly-ind li{display:grid;grid-template-columns:1fr auto 10px;gap:10px;align-items:center;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.04);font-size:13px;outline:none}
.ly-ind li:last-child{border-bottom:0} .ly-ind b{font-weight:600;color:#e8edf5;font-variant-numeric:tabular-nums;text-align:right}
.ly-dot{width:8px;height:8px;border-radius:50%;background:transparent} .ly-dot.good{background:#5fe07a} .ly-dot.ok{background:#f3c969} .ly-dot.leak{background:#ff6b6b}
.ly-det{margin-top:14px} .ly-note{display:block;color:#f3c969;font-size:11.5px} .ly-det summary{cursor:pointer;color:var(--accent);font-size:13px}
.ly-chip{display:inline-block;font-size:11px;font-weight:600;padding:1px 8px;border-radius:999px;color:var(--c);border:1px solid var(--c)}
.ly-shs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-top:16px}
.ly-sh{border-left:3px solid var(--c);padding:4px 0 4px 12px} .ly-sh b{font-size:28px;color:#fff;font-weight:600}
.ly-sh>span{display:block;font-size:12px;color:var(--c);font-weight:600} .ly-sh small{display:block;font-size:12px;margin-top:2px}
.ly-sh small.up{color:#5fe07a} .ly-sh small.down{color:#ff8a8a}
.ly-sh ul{list-style:none;margin:8px 0 0;padding:0;font-size:12.5px;color:#cfd8e3} .ly-sh li{padding:2px 0} .ly-sh em{font-style:normal;color:var(--text-secondary)}
.ly-sub{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--text-secondary);margin:20px 0 8px} .ly-sub small{text-transform:none;letter-spacing:0}
.ly-ms{display:flex;gap:4px;align-items:flex-end;height:74px}
.ly-mc{flex:1;max-width:26px;display:flex;flex-direction:column;align-items:center;gap:4px;outline:none}
.ly-mcb{width:100%;height:60px;display:flex;flex-direction:column;border-radius:4px;overflow:hidden;gap:1px}
.ly-mcb i{display:block;width:100%} .ly-mc span{width:6px;height:6px;border-radius:50%} .ly-mc span.w{background:#5fe07a} .ly-mc span.l{background:#ff6b6b} .ly-mc span.d{background:#9aa6b2}
.ly-mc:hover .ly-mcb,.ly-mc:focus .ly-mcb{outline:1px solid rgba(255,255,255,.4)}
.ly-rec{list-style:none;margin:0;padding:0} .ly-rec li{display:flex;flex-wrap:wrap;align-items:baseline;gap:10px;padding:7px 0;border-bottom:1px solid rgba(255,255,255,.04);font-size:13.5px}
.ly-rec b{font-weight:500;color:#e8edf5} .ly-rec small{flex-basis:100%;color:var(--text-secondary);font-size:12px;padding-left:2px}
@media(max-width:900px){.ly-cols,.ly-shs{grid-template-columns:1fr}}
"""
