"""Progress report Tactics tab: plans, holds and post-plants per map over a period, best spots per
player and a suggested setup, plus what to try next (tactics.insights on the combined rounds)."""
from __future__ import annotations

import html

import tactics

_e = lambda s: html.escape(str(s), quote=True)


def _merge_players(tacs, keep):
    out = {}
    for tac in tacs:
        for sid, p in (tac.get("players") or {}).items():
            if keep and sid not in keep:
                continue
            a = out.setdefault(sid, tactics._blank())
            for site, h in p["hold"].items():
                b = a["hold"].setdefault(site, dict(n=0, held=0))
                b["n"] += h["n"]
                b["held"] += h["held"]
            for k in ("retake", "post"):
                a[k]["n"] += p[k]["n"]
                a[k]["won"] += p[k]["won"]
            for k, v in p["costs"].items():
                a["costs"][k] = a["costs"].get(k, 0) + v
    return out


def _merge_spots(tacs, keep):
    acc = {}
    for tac in tacs:
        for sid, sides in (tac.get("spots") or {}).items():
            if keep and sid not in keep:
                continue
            for side, lst in sides.items():
                for pl, k, d in lst:
                    a = acc.setdefault(sid, {}).setdefault(side, {}).setdefault(pl, [0, 0])
                    a[0] += k
                    a[1] += d
    return {sid: {side: sorted(((pl, k, d) for pl, (k, d) in s.items()), key=lambda x: (-(x[1] - x[2]), -x[1]))
                  for side, s in sides.items()} for sid, sides in acc.items()}


def tab(cur, saved: set[str]) -> str:
    import progress as P
    from report_html import card, kpi, grade, table, holds_table, metric_bars
    import playbook

    ms = [x for x in cur if x.get("tac") and x["tac"].get("rounds")]
    if not ms:
        return ('<div class="grid">' + card("Tactics", '<p class="muted">No round analysis in this period yet. '
                'Use Re-analyse everything (app Settings) once.</p>', 12) + "</div>")
    me = ms[-1]["player"]
    keep = None
    if saved:
        keep = {me} | {sid for x in ms for sid, n in (x["tac"].get("names") or {}).items()
                       if sid in saved or str(n).strip().lower() in saved}
    names = {}
    for x in ms:
        names.update(x["tac"].get("names") or {})
    out = ""
    by_map = {}
    for x in ms:
        by_map.setdefault(x["map"], []).append(x)
    for mp, xs in sorted(by_map.items(), key=lambda kv: -len(kv[1])):
        rows = [r for x in xs for r in x["tac"]["rounds"]]
        s = tactics.summarise(rows)
        ins = tactics.insights(dict(summary=s, rounds=rows), mp)
        rate = lambda a: a["w"] / a["n"] if a["n"] else None
        wl = lambda a: f'{a["w"]}–{a["n"] - a["w"]}' if a["n"] else "—"
        kp = (kpi(wl(s["t"]), "T rounds", grade(rate(s["t"]), .55, .45)) + kpi(wl(s["ct"]), "CT rounds", grade(rate(s["ct"]), .55, .45))
              + kpi(wl(s["post_plant"]), "post-plants", grade(rate(s["post_plant"]), .7, .5))
              + kpi(wl(s["retakes"]), "retakes", grade(rate(s["retakes"]), .35, .2)))
        plans = metric_bars([(k, a["w"] / a["n"], f'{a["w"]}–{a["n"] - a["w"]}', grade(a["w"] / a["n"], .55, .4), .5, None)
                             for k, a in sorted(s["t_plans"].items(), key=lambda kv: -kv[1]["n"])[:8]]) \
            if s["t_plans"] else '<p class="muted">No T rounds.</p>'
        ct_rows = [[k, str(a["hits"]), str(a["held"]), str(a["retook"]), str(a["lost"])] for k, a in sorted(s["ct_sites"].items())]
        li = lambda items, cls, ic: "".join(f'<li class="st {cls}"><span class="ic">{ic}</span><span class="tx">{_e(t)}</span></li>'
                                            for t in items)
        players = _merge_players([x["tac"] for x in xs], keep)
        spots = _merge_spots([x["tac"] for x in xs], keep)
        setup = tactics.suggest_setup(spots, names)
        t_best = []
        for sid, sides in spots.items():
            best = [x for x in sides.get("T", []) if x[1] + x[2] >= 3 and x[1] > x[2]][:2]
            if best:
                t_best.append(f'{_e(names.get(sid, sid))}: ' + ", ".join(f'{_e(pl)} ({k}–{d})' for pl, k, d in best))
        pb = playbook.for_map(mp)
        plan = ""
        if setup:
            plan += "<p><b>CT setup from your results:</b> " + ", ".join(f'{_e(n)} → {_e(pl)} ({k}–{d})' for n, pl, k, d in setup) + "</p>"
        if t_best:
            plan += "<p><b>T: where each player wins duels:</b> " + "; ".join(t_best) + "</p>"
        good_t = [k for k, a in s["t_plans"].items() if a["n"] >= 2 and a["w"] / a["n"] >= .6]
        if good_t:
            plan += "<p><b>T plans that work:</b> " + ", ".join(_e(k) for k in good_t) + ". Build the half around them and mix in the ideas below.</p>"
        if pb.get("ct"):
            plan += f'<p class="desc">Standard CT setup here: {_e(pb["ct"])}</p>'
        label = P._map_label(mp)
        out += (f'<h2 class="sec">{_e(label)} <span class="muted" style="font-size:14px">· {len(xs)} matches, {len(rows)} rounds</span></h2>'
                + card("Results by situation", f'<div class="kpis">{kp}</div>', 12)
                + card("T plans", plans, 6)
                + card("CT: each site when hit", table(["Site", "Hits", "Held", "Retaken", "Lost"], ct_rows, "sb", (1, 2, 3, 4))
                       if ct_rows else '<p class="muted">No site hits read.</p>', 6)
                + card("Worked / didn't", '<ul class="tend one">' + (li(ins["worked"], "good", "✓") + li(ins["failed"], "critical", "!")
                       or '<li class="muted">Nothing clear yet.</li>') + '</ul>', 6)
                + card("Try next", '<ul class="tend one">' + (li(ins["ideas"], "warning", "→") or '<li class="muted">Nothing clear yet.</li>')
                       + '</ul>', 6)
                + card("Squad strategy", plan or '<p class="muted">Needs more kills per callout to suggest spots.</p>', 12)
                + (card("Site holds, retakes and post-plants", holds_table(dict(players=players, names=names), names)
                        + '<p class="desc">Your squad over these matches.</p>', 12) if players else ""))
    return '<div class="grid">' + out + "</div>"
