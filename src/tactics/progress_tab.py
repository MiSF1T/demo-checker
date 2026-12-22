"""Progress report Tactics tab: plans, holds and post-plants per map over a period, best spots per
player and a suggested setup, plus what to try next (tactics.insights on the combined rounds)."""
from __future__ import annotations

import html

from . import playbook, rounds as tactics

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
            lab = tac.get("_m", "")
            for k, rs in (p.get("cost_rounds") or {}).items():
                a["cost_rounds"].setdefault(k, []).extend(f"{lab}R{r}" for r in rs)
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


MIN = 4          # rounds before a breakdown row is shown as a result rather than "needs more data"


def _wl_rows(groups: dict, label_order=None):
    """{label: [won bools]} -> rows for metric_bars; thin groups greyed out with how many rounds they need."""
    from report_html import grade
    out = []
    for lab in (label_order or sorted(groups, key=lambda k: -len(groups[k]))):
        v = groups.get(lab) or []
        if not v:
            continue
        w = sum(v)
        if len(v) < MIN:
            out.append((lab, 0, f"{w}–{len(v) - w} · needs {MIN - len(v)} more", "neutral", None, None))
        else:
            out.append((lab, w / len(v), f"{w / len(v) * 100:.0f}% · {w}–{len(v) - w}", grade(w / len(v), .55, .45), .5, None))
    return out


def deeper(rows, card, metric_bars, table) -> str:
    """Breakdowns that sharpen as more matches come in."""
    t = [x for x in rows if x["side"] == "T" and x["won"] is not None]
    ct = [x for x in rows if x["side"] == "CT" and x["won"] is not None]
    n = len(rows)
    level = "early read" if n < 30 else "taking shape" if n < 80 else "reliable"
    meter = (f'<p><b>{n} rounds</b> analysed on this map ({len(t)} T, {len(ct)} CT): <b>{level}</b>. '
             f'Rows with fewer than {MIN} rounds are greyed out until there is enough data.</p>')
    blocks = []

    def bars(title, groups, order=None, desc=""):
        rr = _wl_rows(groups, order)
        if rr:
            blocks.append(card(title, metric_bars(rr) + (f'<p class="desc">{desc}</p>' if desc else ""), 6))

    tb = {"rush (≤25 s)": [], "25–45 s": [], "45–60 s": [], "after 60 s": [], "no hit": []}
    for x in t:
        h = x.get("hit_s")
        k = "no hit" if h is None else "rush (≤25 s)" if h <= 25 else "25–45 s" if h <= 45 else "45–60 s" if h <= 60 else "after 60 s"
        tb[k].append(bool(x["won"]))
    bars("T: when you hit", tb, list(tb), "Round win % by the time your team reached a site.")
    st = {}
    for x in t:
        if x.get("stack") and x.get("site"):
            st.setdefault("into the stack" if x["site"] == x["stack"] else "away from the stack", []).append(bool(x["won"]))
    bars("T: CTs stacked a site", st, ["into the stack", "away from the stack"],
         "Rounds where 3+ CTs sat on one site at 0:15.")
    for side, rr in (("T", t), ("CT", ct)):
        g = {}
        for x in rr:
            if x.get("buy"):
                g.setdefault(x["buy"], []).append(bool(x["won"]))
        bars(f"{side}: by buy", g, ["full", "force", "eco"])
        g = {}
        for x in rr:
            if x.get("opening"):
                g.setdefault(f"opening kill {x['opening']}", []).append(bool(x["won"]))
        bars(f"{side}: after the opening kill", g, ["opening kill won", "opening kill lost"],
             "How often the first kill of the round turns into the round.")
    g = {}
    for x in ct:
        a = x.get("alive_at_plant") or {}
        if x["planted"] and a:
            d = a.get("CT", 0) - a.get("T", 0)
            g.setdefault("more CTs" if d > 0 else "even" if d == 0 else "fewer CTs", []).append(bool(x["won"]))
    bars("CT: retakes by numbers", g, ["more CTs", "even", "fewer CTs"], "Players alive on each side when the bomb went down.")
    g = {}
    for x in ct:
        s = x.get("setup") or {}
        if s:
            g.setdefault(" · ".join(f"{v} {k}" for k, v in s.items() if k != "other"), []).append(bool(x["won"]))
    bars("CT: your setups", g, None, "Players per site at 0:15.")
    g = {}
    for x in t:
        if x["planted"]:
            for spot in set(x.get("post_spots") or []):
                g.setdefault(spot, []).append(bool(x["won"]))
    bars("T: post-plant spots", g, None, "Callouts your team held 5 s after planting, and how those rounds ended.")

    # your own utility: throw spot -> landing spot, in T hits
    lu = {}
    for x in t:
        for side, kind, frm, to, secs, sid, blinded in (tuple(v) for v in x.get("nades") or []):
            if side != "T" or not frm or not to or kind not in ("smoke", "flash", "molotov", "he"):
                continue
            a = lu.setdefault((kind, frm, to), dict(n=0, w=0, bl=0))
            a["n"] += 1
            a["w"] += bool(x["won"])
            a["bl"] += blinded
    top = sorted(((k, a) for k, a in lu.items() if a["n"] >= 2), key=lambda kv: (-kv[1]["n"], -kv[1]["w"]))[:12]
    if top:
        rows_ = [[k[0], f"{k[1]} → {k[2]}", str(a["n"]), f'{a["w"] / a["n"] * 100:.0f}%',
                  f'{a["bl"] / a["n"]:.1f}' if k[0] == "flash" else ""] for k, a in top]
        blocks.append(card("T: your grenades that keep coming up", table(["", "Thrown from → lands at", "Times", "Round won",
                                                                           "Enemies blinded"], rows_, "sb", (2, 3, 4))
                           + '<p class="desc">Grouped by callout. Compare with the pro list when you have a pro playbook '
                             '(scripts/pro_playbook.bat).</p>', 12))
    return card("How much data", meter, 12) + "".join(blocks)


def tab(cur, saved: set[str]) -> str:
    import progress as P
    from report_html import card, kpi, grade, table, metric_bars
    from .report import holds_table

    ms = [x for x in cur if x.get("tac") and x["tac"].get("rounds")]
    if not ms:
        return ('<div class="grid">' + card("Tactics", '<p class="muted">No round analysis in this period yet. '
                'Use Tools › Analysis › Re-analyse all in the app once.</p>', 12) + "</div>")
    me = ms[-1]["player"]
    keep = None
    if saved:
        keep = {me} | {sid for x in ms for sid, n in (x["tac"].get("names") or {}).items()
                       if sid in saved or str(n).strip().lower() in saved}
    names = {}
    for x in ms:
        names.update(x["tac"].get("names") or {})
    from . import pro as _pro
    from .advice import advise
    from .report import advice_cards
    nav, panes = "", ""
    by_map = {}
    for x in ms:
        lab = x["time"].strftime("%d %b ") if hasattr(x.get("time"), "strftime") else ""
        tac = dict(x["tac"], _m=lab, rounds=[dict(r, _m=lab) for r in x["tac"]["rounds"]],
                   duels=[dict(d, _m=lab) for d in x["tac"].get("duels") or []])
        by_map.setdefault(x["map"], []).append(dict(x, tac=tac))
    for i, (mp, xs) in enumerate(sorted(by_map.items(), key=lambda kv: -len(kv[1]))):
        rows = [r for x in xs for r in x["tac"]["rounds"]]
        s = tactics.summarise(rows)
        rate = lambda a: a["w"] / a["n"] if a["n"] else None
        wl = lambda a: f'{a["w"]}–{a["n"] - a["w"]}' if a["n"] else "—"
        kp = (kpi(wl(s["t"]), "T rounds", grade(rate(s["t"]), .55, .45)) + kpi(wl(s["ct"]), "CT rounds", grade(rate(s["ct"]), .55, .45))
              + kpi(wl(s["post_plant"]), "post-plants", grade(rate(s["post_plant"]), .7, .5))
              + kpi(wl(s["retakes"]), "retakes", grade(rate(s["retakes"]), .35, .2)))
        plans = metric_bars([(k, a["w"] / a["n"], f'{a["w"]}–{a["n"] - a["w"]}', grade(a["w"] / a["n"], .55, .4), .5, None)
                             for k, a in sorted(s["t_plans"].items(), key=lambda kv: -kv[1]["n"])[:8]]) \
            if s["t_plans"] else '<p class="muted">No T rounds.</p>'
        ct_rows = [[k, str(a["hits"]), str(a["held"]), str(a["retook"]), str(a["lost"])] for k, a in sorted(s["ct_sites"].items())]
        players = _merge_players([x["tac"] for x in xs], keep)
        duels = [d for x in xs for d in x["tac"]["duels"]]
        adv = advise(rows, players, duels, names, mp, _pro.load().get(mp), keep or set(names))
        fix_card, worked_card = advice_cards(adv, "these matches")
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
        nav += (f'<button type="button" data-sub="{_e(mp)}"{" class=on" if i == 0 else ""}>{_e(label)} '
                f'<small>{len(xs)}</small></button>')
        more = (f'<details class="deeper"><summary>Squad strategy and best spots</summary><div class="grid">'
                + card("Squad strategy", plan or '<p class="muted">Needs more kills per callout to suggest spots.</p>', 12)
                + '</div></details>')
        pro_html = pro_card(mp, card)
        if pro_html:
            more += f'<details class="deeper"><summary>What pros do on {_e(label)}</summary><div class="grid">{pro_html}</div></details>'
        more += (f'<details class="deeper"><summary>Deeper breakdowns</summary><div class="grid">'
                 + deeper(rows, card, metric_bars, table) + '</div></details>')
        panes += (f'<div class="subt-pane grid" data-sub="{_e(mp)}"{"" if i == 0 else " hidden"}>'
                  + card(f"{label} · {len(xs)} matches, {len(rows)} rounds", f'<div class="kpis">{kp}</div>', 12)
                  + fix_card + worked_card
                  + card("T plans", plans, 6)
                  + card("CT: each site when hit", table(["Site", "Hits", "Held", "Retaken", "Lost"], ct_rows, "sb", (1, 2, 3, 4))
                         if ct_rows else '<p class="muted">No site hits read.</p>', 6)
                  + _fights(xs, keep, mp, names)
                  + (card("Site holds, retakes and post-plants", holds_table(dict(players=players, names=names), names)
                          + '<p class="desc">Your squad over these matches.</p>', 12) if players else "")
                  + more + "</div>")
    return f'<div class="subt"><div class="subt-nav">{nav}</div>{panes}</div>'



def _fights(xs, keep, mp, names):
    from .report import fights_cards
    rows = [r for x in xs for r in x["tac"]["rounds"]]
    ds = [d for x in xs for d in x["tac"].get("duels") or [] if not keep or d["sid"] in keep]
    members = keep or {s for x in xs for s in (x["tac"].get("names") or {})}
    return fights_cards(rows, ds, members, mp, names, few=3, min_n=3)


def pro_card(mp, card) -> str:
    """What pros do on this map, from proDemo/pro_playbook.json (scripts/pro_playbook.bat)."""
    from . import pro
    pb = pro.load().get(mp)
    if not pb:
        return ""
    return card("What pros do here", pro.summary_html(pb), 12, sub=f'{pb.get("rounds", 0)} pro rounds analysed')
