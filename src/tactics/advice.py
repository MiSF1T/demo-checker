"""Specific advice: what to fix next and what worked, each with the rounds behind it, who it was and a pro-backed fix.

Items are dicts: title, ev (round list), why (patterns found), who (squad habits in those rounds), fix (lines),
n (rounds involved, for ordering). Rows may carry `_m` (match label) when several matches are combined.
"""
from __future__ import annotations

from collections import Counter

from . import playbook

BUY = {"eco": "eco", "force": "half buy", "full": "full buy", "pistol": "pistol"}
PISTOL = {1, 13}


def lab(x):
    return f'{x.get("_m", "")}R{x["round"]}'


def mmss(s):
    return "—" if s is None else f"{int(s) // 60}:{int(s) % 60:02d}"


def buy(x):
    return "pistol" if x["round"] in PISTOL else BUY.get(x.get("buy") or "", "")


def rlist(xs, desc, cap=6):
    out = [f'{lab(x)} ({d})' if (d := desc(x)) else lab(x) for x in xs[:cap]]
    return ", ".join(out) + (f" +{len(xs) - cap} more" if len(xs) > cap else "")


def _pct(w, n):
    return f"{w / n * 100:.0f}%" if n else "—"


def _keys(xs):
    return {lab(x) for x in xs}


def _duels_in(duels, xs):
    ks = _keys(xs)
    return [d for d in duels if f'{d.get("_m", "")}R{d["r"]}' in ks]


def _who(players, names, phase, xs):
    """'Rook: died first 2×, untraded 1×' for the squad in these rounds."""
    ks, out = _keys(xs), []
    for sid, p in players.items():
        c = Counter()
        for k, rs in (p.get("cost_rounds") or {}).items():
            ph, what = k.split(":", 1)
            if ph == phase:
                c[what] += sum(1 for r in rs if (r if isinstance(r, str) else f"R{r}") in ks)
        c = +c
        if c:
            out.append((sum(c.values()), f'{names.get(sid, sid)}: ' + ", ".join(f"{w.replace('died ', '')} {n}×" for w, n in c.most_common(3))))
    return [s for _, s in sorted(out, reverse=True)[:3]]


def _best(table, key, n_min=2):
    """Most used option in a pro table entry {'from|to': [n, stat, demo, tick]}."""
    opts = [(k, v) for k, v in (table.get(key) or {}).items() if v[0] >= n_min]
    return max(opts, key=lambda kv: kv[1][0]) if opts else None


def _watch(v):
    return f" (watch: {v[2]}, demo_gototick {max(0, int(v[3]) - 320)})" if len(v) > 3 and v[2] else ""


def _pro_for_spot(pro, side, spot):
    """Pro smoke onto / flash blinding this spot, thrown by `side`."""
    out = []
    s = _best(pro.get("smoke_to", {}), f"{side}|{spot}")
    if s:
        f, _ = s[0].split("|")
        out.append(f"Pros smoke {spot} from {f} ({s[1][0]}×, round won {_pct(s[1][1], s[1][0])}){_watch(s[1])}.")
    fl = _best(pro.get("flash_on", {}), f"{side}|{spot}")
    if fl:
        f, to = fl[0].split("|")
        out.append(f"Pro flash for {spot}: {f} → {to} ({fl[1][0]}×, {fl[1][1] / fl[1][0]:.1f} blinded){_watch(fl[1])}.")
    return out


def advise(rows, players, duels, names, mapname, pro=None, members=None) -> dict:
    pro = pro or {}
    members = set(members or players or [])
    duels = [d for d in duels or [] if not members or d["sid"] in members]
    pb = playbook.for_map(mapname)
    t = [x for x in rows if x["side"] == "T" and x["won"] is not None]
    ct = [x for x in rows if x["side"] == "CT" and x["won"] is not None]
    fix, worked = [], []

    # ---- CT: a site that keeps falling
    for k in ("A", "B"):
        hits = [x for x in ct if x.get("site") == k and x["style"] != "no hit"]
        lost = [x for x in hits if x["result"] in ("lost the site", "lost before a plant")]
        if len(lost) < 2 or len(lost) / len(hits) < .5:
            continue
        why = []
        few = [x for x in lost if (x.get("setup") or {}).get(k, 9) <= 1]
        if len(few) >= max(2, (len(lost) + 1) // 2):
            why.append(f"You had 0–1 players on {k} at 0:15 in {len(few)} of {len(lost)}.")
        fast = [x for x in lost if x.get("hit_s") is not None and x["hit_s"] <= 25]
        if len(fast) >= 2:
            why.append(f"{len(fast)} were rushes before 0:25.")
        op = sum(1 for x in lost if x.get("opening") == "lost")
        if op >= 2:
            why.append(f"You lost the opening duel in {op} of {len(lost)}.")
        dd = [d for d in _duels_in(duels, lost) if d["res"] == "d" and d.get("en")]
        spots = Counter(d["en"] for d in dd)
        fx = []
        if spots and spots.most_common(1)[0][1] >= 2:
            top = spots.most_common(2)
            dry = sum(1 for d in dd if d["en"] == top[0][0] and not d["sup"])
            why.append("Your deaths came from " + ", ".join(f"{s} ({n})" for s, n in top)
                       + (f"; {dry} of those at {top[0][0]} with no utility on them." if dry else "."))
            fx += _pro_for_spot(pro, "CT", top[0][0])
        if few and pro.get("ct_setups"):
            best = max(pro["ct_setups"].items(), key=lambda kv: kv[1][0])
            fx.append(f"Pros' most common setup here: {best[0]} (CT won {_pct(best[1][1], best[1][0])}).")
        if not fx and pb.get("ct"):
            fx.append(f"Standard setup: {pb['ct']}")
        fix.append(dict(title=f"CT: {k} fell {len(lost)} of {len(hits)} times it was hit",
                        ev=rlist(lost, lambda x: f'{buy(x)} · {x["style"]} {mmss(x.get("hit_s"))} · '
                                                 f'{(x.get("setup") or {}).get(k, "?")} on {k}'),
                        why=why, who=_who(players, names, "hold", lost), fix=fx, n=len(lost)))

    # ---- CT: losing to rushes
    rushed = [x for x in ct if x["style"] == "rush" and not x["won"]]
    if len(rushed) >= 2:
        dd = [d for d in _duels_in(duels, rushed) if d["res"] == "d" and d.get("en")]
        spots = Counter(d["en"] for d in dd)
        fx = []
        if spots:
            s0 = spots.most_common(1)[0][0]
            early = [(k, v) for k, v in (pro.get("ct_early") or {}).items() if k.split("|")[2] == s0 and v[0] >= 2]
            if early:
                k, v = max(early, key=lambda kv: kv[1][0])
                kind, f, to = k.split("|")
                fx.append(f"Pros throw early: {kind} {f} → {to} ({v[0]}×).")
            fx += _pro_for_spot(pro, "CT", s0)
        fix.append(dict(title=f"CT: lost {len(rushed)} rounds to rushes",
                        ev=rlist(rushed, lambda x: f'{x.get("site") or "?"} at {mmss(x.get("hit_s"))} · '
                                                   f'{(x.get("setup") or {}).get(x.get("site"), "?")} there'),
                        why=["They came through " + ", ".join(f"{s} ({n})" for s, n in spots.most_common(2)) + "."] if spots else [],
                        who=_who(players, names, "hold", rushed), fix=fx, n=len(rushed)))

    # ---- T: a plan that keeps failing
    plans = {}
    for x in t:
        if x["style"] != "no hit":
            plans.setdefault((x["style"], x.get("site")), []).append(x)
    for (style, site), xs in plans.items():
        lost = [x for x in xs if not x["won"]]
        if len(xs) < 2 or len(lost) / len(xs) < .66:
            continue
        why, fx = [], []
        dry = [x for x in lost if not x.get("util")]
        if len(dry) >= 2:
            why.append(f"No grenades on the site before the hit in {len(dry)} of {len(lost)}.")
        op = [d for d in _duels_in(duels, lost) if d["first"] and d["res"] == "d"]
        if op:
            pair = Counter((d.get("me"), d.get("en")) for d in op).most_common(1)[0]
            who_ = Counter(names.get(d["sid"], d["sid"]) for d in op).most_common(1)[0]
            why.append(f"Opening death {pair[0][0] or '?'} → {pair[0][1] or '?'} ×{pair[1]}; {who_[0]} died first {who_[1]}×.")
            if pair[0][1]:
                fx += _pro_for_spot(pro, "T", pair[0][1])
        nades = sorted(((k, v) for k, v in (pro.get("exec_nades") or {}).items()
                        if k.startswith(f"{site}|") and v[0] >= 3), key=lambda kv: (-kv[1][1] / kv[1][0], -kv[1][0]))[:2]
        for k, v in nades:
            _, kind, f, to = k.split("|")
            fx.append(f"Pro {site} hits: {kind} {f} → {to} ({v[0]}×, won {_pct(v[1], v[0])}).")
        alt = sorted(((k, v) for k, v in (pro.get("plans") or {}).items() if v[0] >= 4), key=lambda kv: -kv[1][1] / kv[1][0])[:1]
        if alt:
            fx.append(f"Best pro plan here: {alt[0][0]} (won {_pct(alt[0][1][1], alt[0][1][0])} of {alt[0][1][0]}).")
        fix.append(dict(title=f"T: {style} {site or ''} lost {len(lost)} of {len(xs)}".strip(),
                        ev=rlist(lost, lambda x: f'{buy(x)} · {mmss(x.get("hit_s"))} · {x.get("util", 0)} nades'),
                        why=why, who=[], fix=fx, n=len(lost)))

    # ---- T: hitting into a stack
    for k in ("A", "B"):
        into = [x for x in t if x.get("stack") == k and x.get("site") == k]
        lost = [x for x in into if not x["won"]]
        if len(lost) < 2:
            continue
        other = "B" if k == "A" else "A"
        away = [x for x in t if x.get("stack") == k and x.get("site") == other]
        prev = sum(1 for x in into if any(y.get("_m", "") == x.get("_m", "") and y["round"] == x["round"] - 1
                                         and y["side"] == "T" and y.get("site") == k for y in t))
        why = [f"{prev} of these came right after you hit {k} the round before: CTs adjusted."] if prev else []
        if away:
            why.append(f"When you went {other} instead you won {sum(x['won'] for x in away)} of {len(away)}.")
        fx = [f"After a round on {k}, fake {k} with a smoke and one player, then hit {other}"
              + (f": {pb[other]}" if pb.get(other) else ".")]
        fix.append(dict(title=f"T: hit into a 3-man {k} stack and lost {len(lost)} of {len(into)}",
                        ev=rlist(lost, lambda x: f'{buy(x)} · {x["style"]}'), why=why, who=[], fix=fx, n=len(lost)))

    # ---- retakes
    rt = [x for x in ct if x["planted"]]
    lost = [x for x in rt if not x["won"]]
    if len(rt) >= 3 and len(lost) / len(rt) > .65:
        nums = lambda x: (x.get("alive_at_plant") or {})
        down = [x for x in lost if nums(x).get("CT", 0) < nums(x).get("T", 0)]
        rest = [x for x in lost if x not in down]
        why, fx = [], []
        if down:
            r = (pro.get("retakes") or {}).get("fewer CTs")
            why.append(f"{len(down)} started with fewer CTs alive"
                       + (f"; pros win those {r[1]} of {r[0]}: save the guns." if r else ": save the guns."))
        if rest:
            why.append(f"{len(rest)} were even or with more CTs: those are the ones to win.")
            fx.append("Retake together: wait for the last player, one smoke on the site, flash, go in within a second "
                      "of each other.")
        fix.append(dict(title=f"CT: retakes won {len(rt) - len(lost)} of {len(rt)}",
                        ev=rlist(lost, lambda x: f'{x.get("plant_site") or "?"} · {nums(x).get("CT", "?")}v{nums(x).get("T", "?")}'),
                        why=why, who=_who(players, names, "retake", rest or lost), fix=fx, n=len(rest) or len(lost) // 2))

    # ---- post-plants
    pp = [x for x in t if x["planted"]]
    lost = [x for x in pp if not x["won"]]
    if len(pp) >= 2 and len(lost) / len(pp) >= .5:
        fx, why = [], []
        site = Counter(x.get("plant_site") for x in lost).most_common(1)[0][0]
        held = Counter(s for x in lost for s in x.get("post_spots") or [])
        if held:
            why.append("You held " + ", ".join(f"{s} ({n})" for s, n in held.most_common(3)) + " after planting.")
        ps = sorted(((k.split("|")[1], v) for k, v in (pro.get("post_spots") or {}).items() if k.startswith(f"{site}|")),
                    key=lambda kv: -kv[1])[:3]
        if ps:
            fx.append(f"Pros after planting {site} hold " + ", ".join(f"{s} ({n}×)" for s, n in ps) + ".")
        fix.append(dict(title=f"T: post-plants won {len(pp) - len(lost)} of {len(pp)}",
                        ev=rlist(lost, lambda x: f'{x.get("plant_site") or "?"} · {(x.get("alive_at_plant") or {}).get("T", "?")}'
                                                 f'v{(x.get("alive_at_plant") or {}).get("CT", "?")}'),
                        why=why, who=_who(players, names, "post", lost), fix=fx, n=len(lost)))

    # ---- buys that never convert
    for side, rr in (("T", t), ("CT", ct)):
        for b in ("force", "eco"):
            xs = [x for x in rr if x.get("buy") == b and x["round"] not in PISTOL]
            if len(xs) >= 3 and not any(x["won"] for x in xs):
                fx = ["Full-save instead and buy together next round."] if b == "force" else \
                    ["Stack one spot together for a pick and the weapons, rather than spreading out."]
                fix.append(dict(title=f"{side}: {BUY[b]}s lost all {len(xs)}", ev=rlist(xs, lambda x: x["style"] if side == "T" else ""),
                                why=[], who=[], fix=fx, n=len(xs) - 1))

    # ---- worked
    for (style, site), xs in sorted(plans.items(), key=lambda kv: -len(kv[1])):
        w = [x for x in xs if x["won"]]
        if len(xs) >= 2 and len(w) / len(xs) >= .6:
            worked.append(dict(title=f"T: {style} {site or ''} won {len(w)} of {len(xs)}".strip(),
                               ev=rlist(w, lambda x: buy(x)), why=[], who=[], fix=[], n=len(w)))
    for k in ("A", "B"):
        hits = [x for x in ct if x.get("site") == k and x["style"] != "no hit"]
        ok = [x for x in hits if x["result"] in ("held the hit", "retook")]
        if len(hits) >= 2 and len(ok) / len(hits) >= .6:
            best = sorted(((p["hold"].get(k, {}).get("held", 0), names.get(sid, sid)) for sid, p in players.items()
                           if p["hold"].get(k, {}).get("n")), reverse=True)[:1]
            worked.append(dict(title=f"CT: {k} held or retaken {len(ok)} of {len(hits)}", ev=rlist(ok, lambda x: x["result"]),
                               why=[f"{best[0][1]} held it {best[0][0]}×."] if best and best[0][0] else [], who=[], fix=[],
                               n=len(ok)))
    pw = [x for x in pp if x["won"]]
    if len(pp) >= 2 and len(pw) / len(pp) >= .7:
        worked.append(dict(title=f"T: post-plants won {len(pw)} of {len(pp)}", ev=rlist(pw, lambda x: x.get("plant_site") or ""),
                           why=[], who=[], fix=[], n=len(pw)))
    fix.sort(key=lambda x: -x["n"])
    worked.sort(key=lambda x: -x["n"])
    return dict(fix=fix, worked=worked)
