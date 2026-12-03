"""Tactics tab of the match report and the holds card on the Squad tab."""
from __future__ import annotations

from report_html import _e, card, grade, kpi, metric_bars, table

from . import playbook

COST_LABEL = {"died first": "died first", "died untraded": "died untraded", "died blind": "died blind",
              "died holding utility": "killed with grenades unthrown", "left post-plant spot": "left the post-plant spot"}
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

    from . import pro as _pro
    from .advice import advise
    adv = advise(rows, tac.get("players") or {}, tac.get("duels") or [], names, tac.get("map", ""),
                 _pro.load().get(tac.get("map", "")), list((tac.get("names") or {}).keys()))
    fix_card, worked_card = advice_cards(adv, "this match")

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
    pb_lab = {"A": "Hit A", "B": "Hit B", "mid": "Map control", "ct": "CT setup", "retake_A": "Retake A", "retake_B": "Retake B", "pro": "Pro demos"}
    pb_html = "".join(f'<li><b>{_e(pb_lab.get(k, k))}</b>: {_e(v)}</li>' for k, v in pb.items()) or "<li class=muted>No notes for this map.</li>"
    book = card("Standard approaches on this map", f'<ul class="plain">{pb_html}</ul>'
                '<p class="desc">Common pro-level patterns; learn the exact smokes for your setups.</p>', 5)
    from .progress_tab import pro_card
    fc = fights_cards(rows, tac.get("duels") or [], list((tac.get("names") or {}).keys()), tac.get("map", ""), names)
    more = (f'<details class="deeper"><summary>Best spots, standard approaches and what pros do</summary><div class="grid">'
            + spots_card + book + pro_card(tac.get("map", ""), card) + '</div></details>')
    return ('<div class="grid">' + head + fix_card + worked_card + t_card + ct_card + fc + rounds + holds + more + '</div>')


def _adv_li(x, cls, ic):
    parts = [f'<b>{_e(x["title"])}</b>']
    if x.get("ev"):
        parts.append(f'<div class="ev">Rounds: {_e(x["ev"])}</div>')
    parts += [f'<div class="why">{_e(w)}</div>' for w in x.get("why") or []]
    if x.get("who"):
        parts.append(f'<div class="who">In those rounds: {_e("; ".join(x["who"]))}</div>')
    if x.get("fix"):
        parts.append('<div class="fx">' + "".join(f"<div>{_e(f)}</div>" for f in x["fix"]) + "</div>")
    return f'<li class="st {cls} adv"><span class="ic">{ic}</span><span class="tx">{"".join(parts)}</span></li>'


def advice_cards(adv, scope, few=3):
    """'Fix next' (worst first, a few open) and 'Worked', each item with its rounds, patterns, who and a fix."""
    fx, wk = adv.get("fix") or [], adv.get("worked") or []
    body = ('<ul class="tend one">' + "".join(_adv_li(x, "warning", "!") for x in fx[:few]) + "</ul>") if fx else \
        f'<p class="muted">Nothing lost repeatedly in {scope}.</p>'
    if len(fx) > few:
        body += (f'<details><summary>{len(fx) - few} more</summary><ul class="tend one">'
                 + "".join(_adv_li(x, "warning", "!") for x in fx[few:]) + "</ul></details>")
    wbody = ('<ul class="tend one">' + "".join(_adv_li(x, "good", "✓") for x in wk[:5]) + "</ul>") if wk else \
        '<p class="muted">Nothing won repeatedly yet.</p>'
    return (card("Fix next", body + '<p class="desc">Only things that cost 2+ rounds, worst first. Fixes come from your pro '
                 'playbook where it has data for that spot.</p>', 7),
            card("Worked", wbody + '<p class="desc">Keep doing these.</p>', 5))



def squad_card(m, names, links=None):
    tac = m.get("tactics") or {}
    if not tac.get("players"):
        return ""
    return card("Site holds, retakes and post-plants", holds_table(tac, names, links)
                + '<p class="desc">Per squad member; details per round on the <b>Tactics</b> tab.</p>', 12)


# ----------------------------------------------------------------------------- fights & utility

def _watch(o):
    return (f' <span class="muted small">· watch: {_e(o["demo"])}, <code>demo_gototick {max(0, int(o["tick"]) - 320)}</code></span>'
            if o.get("demo") and o.get("tick") is not None else "")


def _learn_li(x, names):
    who = ", ".join(_e(names.get(s, s)) for s, _ in x["who"].most_common(2))
    frm = f' from {_e(" / ".join(x["frm"]))}' if x["frm"] else ""
    head = (f'<b>{x["side"]}: dying dry to {_e(x["en"])}</b>{frm} · {x["n"]} deaths'
            + (f', {x["blind"]} while blind' if x["blind"] else "") + f' <span class="muted">({who})</span>')
    tips = []
    for kind, verb in (("flash", "Flash"), ("smoke", "Smoke")):
        o = x.get(kind)
        if not o:
            continue
        what = (f'{verb} {_e(o["frm"])} → {_e(o["to"])}' if kind == "flash" else f'Smoke {_e(o["to"])} from {_e(o["frm"])}')
        stat = (f'{o["stat"] / o["n"]:.1f} blinded per throw' if kind == "flash" else f'round won {o["stat"] / o["n"] * 100:.0f}%')
        tips.append(f'{what} <span class="muted">· pros {o["n"]}×, {stat}</span>'
                    + (' <span class="pill good">you already throw it: use it before this fight</span>' if o["known"] else "")
                    + _watch(o))
    if not tips:
        tips.append('<span class="muted">Take it with a teammate\'s flash, or jiggle for info instead of swinging. '
                    'Pro demos (scripts/pro_playbook.bat) add the flash and smoke pros use here.</span>')
    return f'<li class="st warning"><span class="ic">→</span><span class="tx">{head}<br>' + "<br>".join(tips) + "</span></li>"


def fights_cards(rows, ds, members, mp, names, few=3, min_n=2) -> str:
    """Flashed-for vs dry duels, fights that work, grenades to learn next (a few at a time), what wins by buy."""
    from . import fights, pro
    if not ds:
        return card("Fights", '<p class="muted">No duel data: analyse the demo again with the current version.</p>', 12)
    st = fights.fight_stats(ds)
    lab = {"flash": "after your team flashed them", "smoke": "into your team's smoke", "dry": "dry (no flash or smoke)"}
    sup = metric_bars([(lab[k], v[1] / v[0], f'{v[1]}–{v[0] - v[1]}', grade(v[1] / v[0], .55, .45), .5, None)
                       for k, v in st["sup"].items() if v[0]])
    op = ("<p>Opening duels: " + " · ".join(f'{side} <b>{v[1]}–{v[0] - v[1]}</b>' for side, v in sorted(st["opening"].items()))
          + "</p>") if st["opening"] else ""
    c1 = card("Duels: flashed for vs dry", sup + op + '<p class="desc">Kills–deaths of your squad. Flashed for = the enemy '
              f'was blinded by your team in the {fights.FLASH_S:.0f} s before.</p>', 5)

    good = fights.good_fights(st, min_n=min_n + 1)
    grows = [[side, f'{_e(me)} → {_e(en)}', f'{f["k"]}–{f["d"]}',
              ", ".join(_e(names.get(s, s)) for s, k in f["who"].most_common(2) if k)] for (side, me, en), f in good]
    c2 = card("Fights that work", (table(["Side", "Your spot → enemy spot", "K–D", "Who"], grows, "sb", (2,)) if grows else
              '<p class="muted">No fight won often enough yet.</p>')
              + '<p class="desc">Keep taking these; build setups around them.</p>', 7)

    pb = pro.load().get(mp)
    thrown = fights.own_throws(rows, members)
    items = fights.learn_list(st, pb, thrown, min_n)
    now, later = items[:few], items[few:]
    body = ('<ul class="tend one">' + "".join(_learn_li(x, names) for x in now) + "</ul>") if now else \
        '<p class="muted">No fight lost dry repeatedly. 👍</p>'
    if later:
        body += (f'<details><summary>{len(later)} more</summary><ul class="tend one">'
                 + "".join(_learn_li(x, names) for x in later) + "</ul></details>")
    used = []
    if pb:
        pro_keys = {(k.split("|")[0], "flash", *o.split("|")) for k, d in pb.get("flash_on", {}).items() for o in d}
        pro_keys |= {(k.split("|")[0], "smoke", *o.split("|")) for k, d in pb.get("smoke_to", {}).items() for o in d}
        used = [k for k, n in thrown.most_common() if n >= 2 and k in pro_keys][:6]
    if used:
        body += ('<p><b>Pro grenades you already use:</b> ' + ", ".join(f'{k[0]} {k[1]} {_e(k[2])} → {_e(k[3])}' for k in used) + "</p>")
    c3 = card("Learn next", body + f'<p class="desc">Enemy spots your squad died to {min_n}+ times without a flash or smoke on '
              'them, with the pro grenade for that spot (thrown from where you stood, if pros do). A few at a time: '
              'once you throw one regularly it is marked and the next comes up.</p>', 12)

    bp = fights.buy_plays(rows, ds)
    brows = []
    for b in ("pistol", "eco", "force", "full"):
        for side in ("T", "CT"):
            a = bp.get(b, {}).get(side)
            if not a:
                continue
            best = (f'{_e(a["best"][0])} <span class="muted">{a["best"][1][1]}–{a["best"][1][0] - a["best"][1][1]}</span>'
                    if a["best"] else '<span class="muted">—</span>')
            cls = "pos" if a["w"] / a["n"] >= .55 else "neg" if a["w"] / a["n"] < .4 else ""
            brows.append([fights.BUY_LABEL[b], side, f'<span class="{cls}">{a["w"]}–{a["n"] - a["w"]}</span>',
                          f'{a["k"]}–{a["d"]}', best])
    c4 = card("What wins by buy", (table(["Buy", "Side", "Rounds", "Duels K–D", "Plan that won most"], brows, "sb", (2, 3))
              if brows else '<p class="muted">No buy data.</p>')
              + '<p class="desc">Pistol = first round of each half. Eco under $1.5k of gear per player, half buy under $3.8k.</p>', 12)
    return c1 + c2 + c3 + c4
