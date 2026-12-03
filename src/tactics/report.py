"""Tactics tab of the match report and the holds card on the Squad tab."""
from __future__ import annotations

from report_html import _e, card, grade, kpi, metric_bars, table

from . import playbook

COST_LABEL = {"died first": "died first", "died untraded": "died untraded", "died blind": "died blind",
              "died holding utility": "died holding utility", "left post-plant spot": "left the post-plant spot"}
PHASE = {"hold": "lost holds", "retake": "lost retakes", "post": "lost post-plants"}


def holds_table(tac, names, links=None):
    """Per player: site holds, retakes, post-plants, and the habits in the ones that were lost."""
    links = links or {}
    rows = []
    for sid, p in (tac.get("players") or {}).items():
        hold = " · ".join(f'{k} {a["held"]}/{a["n"]}' for k, a in sorted(p["hold"].items())) or "—"
        fr = lambda a: f'{a["won"]}/{a["n"]}' if a["n"] else "—"
        costs = sorted(p["costs"].items(), key=lambda kv: -kv[1])[:3]
        rr = lambda k: (f' <span class="muted small">(R{", R".join(map(str, p["cost_rounds"][k]))})</span>'
                        if p.get("cost_rounds", {}).get(k) else "")
        habit = "; ".join(f'{COST_LABEL.get(k.split(":")[1], k.split(":")[1])} in {v} {PHASE[k.split(":")[0]]}{rr(k)}'
                          for k, v in costs) or '<span class="muted">—</span>'
        name = _e(names.get(sid, tac.get("names", {}).get(sid, sid)))
        rows.append([f'<b>{name}</b>' + (f' <a class="small" href="{_e(links[sid])}">report</a>' if links.get(sid) else ""),
                     hold, fr(p["retake"]), fr(p["post"]), habit])
    return table(["Player", "Site holds (held / hit while there)", "Retakes won", "Post-plants won",
                  "What cost the lost ones"], rows, "sb", (2, 3))


def match_tab(m, replay):
    tac = m.get("tactics")
    if not tac or not tac.get("rounds"):
        return ('<div class="grid">' + card("Tactics", '<p class="muted">No round analysis in this report: analyse the demo '
                'again with the current version.</p>', 12) + '</div>')
    s, rows, ins = tac["summary"], tac["rounds"], tac.get("insights") or {}
    names = dict(tac.get("names") or {}, **{str(x["steamid"]): x["name"] for x in m.get("scoreboard") or []})
    wl = lambda a: f'{a["w"]}–{a["n"] - a["w"]}'
    rate = lambda a: a["w"] / a["n"] if a["n"] else None
    kp = (kpi(wl(s["t"]), "T rounds", grade(rate(s["t"]), .55, .45)) + kpi(wl(s["ct"]), "CT rounds", grade(rate(s["ct"]), .55, .45))
          + kpi(wl(s["post_plant"]) if s["post_plant"]["n"] else "—", "post-plants", grade(rate(s["post_plant"]), .7, .5))
          + kpi(wl(s["retakes"]) if s["retakes"]["n"] else "—", "retakes", grade(rate(s["retakes"]), .35, .2)))
    head = card("Rounds by plan", f'<div class="kpis">{kp}</div>', 12)

    plan_bars = metric_bars([(k, a["w"] / a["n"], f'{a["w"]}–{a["n"] - a["w"]}', grade(a["w"] / a["n"], .55, .4), .5,
                              f"{k}: won {a['w']} of {a['n']}") for k, a in sorted(s["t_plans"].items(), key=lambda kv: -kv[1]["n"])]) \
        if s["t_plans"] else '<p class="muted">No T rounds.</p>'
    t_card = card("T side: what you tried", plan_bars + '<p class="desc">Rush = on site within 25 s; execute = 3+ '
                  'grenades on the site just before; contact = no utility, walking in; default hit = later, little utility; '
                  'late hit = after 60 s; '
                  'no hit = never reached a site.</p>', 6)
    ct_rows = [[k, str(a["hits"]), str(a["held"]), str(a["retook"]), f'<span class="{"neg" if a["lost"] else ""}">{a["lost"]}</span>']
               for k, a in sorted(s["ct_sites"].items())]
    ct_card = card("CT side: each site when it was hit", (table(["Site", "Hits", "Held", "Retaken", "Lost"], ct_rows, "sb", (1, 2, 3, 4))
                   if ct_rows else '<p class="muted">No site hits read on CT.</p>') + (
                   f'<p class="desc">Sites from the map\'s callouts. Stacks seen against you on T: '
                   + ", ".join(f'{k} ×{v}' for k, v in s["stacks"].items() if v) + '</p>' if any(s["stacks"].values()) else ""), 6)

    li = lambda items, cls, ic: "".join(f'<li class="st {cls}"><span class="ic">{ic}</span><span class="tx">{_e(x)}</span></li>'
                                        for x in items)
    none = '<li class="muted">Nothing clear this match.</li>'
    worked = card("Worked", f'<ul class="tend one">{li(ins.get("worked", []), "good", "✓") or none}</ul>', 6)
    failed = card("Didn't work", f'<ul class="tend one">{li(ins.get("failed", []), "critical", "!") or none}</ul>', 6)
    ideas = card("Could have tried", f'<ul class="tend">{li(ins.get("ideas", []), "warning", "→") or none}</ul>', 12)

    def plan(x):
        if x["side"] == "T":
            if x["style"] == "no hit":
                return "no hit"
            return (f'{x["style"]} {x["site"] or ""} at {x["hit_s"] // 60}:{x["hit_s"] % 60:02d}'
                    + (f' · {x["util"]} nades' if x["util"] else ""))
        st = x.get("setup") or {}
        return " · ".join(f'{v} {k}' for k, v in st.items() if k != "other") + (f' · {st.get("other", 0)} elsewhere' if st else "")
    seen = lambda x: (f'enemy {x["style"]} {x["site"] or ""}'.strip() if x["side"] == "CT" and x["style"] != "no hit" else
                      (f'stack {x["stack"]}' if x.get("stack") else "—"))
    rrows = [[(f'<button type="button" class="rw" onclick="rpJump({x["hit_tick"] or x["start"]})">▶ 2D</button>' if replay else ""),
              str(x["round"]), x["side"], _e(x["buy"] or "—"), _e(plan(x)), _e(seen(x)),
              {"won": '<span class="pos">won</span>', "lost": '<span class="neg">lost</span>'}.get(x["opening"], "—"),
              f'<span class="{"pos" if x["won"] else "neg"}">{_e(x["result"])}</span>'] for x in rows]
    rounds = card("Round by round", table(["", "R", "Side", "Buy", "Your plan / CT setup (players per site)", "Enemy",
                                           "Opening", "Result"], rrows, "sb"), 12)

    sq = m.get("squad") or {}
    holds = card("Site holds, retakes and post-plants", holds_table(tac, names, sq.get("reports"))
                 + '<p class="desc">Hold = on the site when the enemy hit it; held = no plant there. Retake / post-plant = '
                   'alive when the bomb went down. The last column lists what happened to that player in the lost ones.</p>', 12)

    spots = tac.get("spots") or {}
    srows = []
    for sid, sides in spots.items():
        for side in ("CT", "T"):
            best = [x for x in sides.get(side, []) if x[1] + x[2] >= 2][:3]
            if best:
                srows.append([f'<b>{_e(names.get(sid, sid))}</b>', side, " · ".join(
                    f'{_e(pl)} <span class="muted">{k}–{d}</span>' for pl, k, d in best)])
    setup = tac.get("ct_setup") or []
    setup_html = ("<p><b>Suggested CT setup from this match:</b> " + ", ".join(f'{_e(n)} → {_e(pl)} ({k}–{d})' for n, pl, k, d in setup)
                  + "</p>") if setup else ""
    spots_card = card("Best spots", (table(["Player", "Side", "Callouts with the best kills–deaths"], srows, "sb") if srows
                      else '<p class="muted">Not enough kills per callout yet.</p>') + setup_html
                      + '<p class="desc">One match is a small sample; the progress report combines this over many matches.</p>', 7)
    pb = playbook.for_map(tac.get("map", ""))
    pb_lab = {"A": "Hit A", "B": "Hit B", "mid": "Map control", "ct": "CT setup", "retake_A": "Retake A", "retake_B": "Retake B"}
    pb_html = "".join(f'<li><b>{_e(pb_lab.get(k, k))}</b>: {_e(v)}</li>' for k, v in pb.items()) or "<li class=muted>No notes for this map.</li>"
    book = card("Standard approaches on this map", f'<ul class="plain">{pb_html}</ul>'
                '<p class="desc">Common pro-level patterns; learn the exact smokes for your setups.</p>', 5)
    from .progress_tab import pro_card
    return ('<div class="grid">' + head + t_card + ct_card + worked + failed + ideas + rounds + holds + spots_card + book
            + pro_card(tac.get("map", ""), card) + '</div>')



def squad_card(m, names, links=None):
    tac = m.get("tactics") or {}
    if not tac.get("players"):
        return ""
    return card("Site holds, retakes and post-plants", holds_table(tac, names, links)
                + '<p class="desc">Per squad member; details per round on the <b>Tactics</b> tab.</p>', 12)
