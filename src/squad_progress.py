"""Squad tab of the progress report: you + the friends you queue with, over a period.

What goes right and wrong per map, where each player keeps dying (by callout), how the squad compares
with a benchmark team, the recurring problems, and what to work on together.

Benchmarks (switchable in the report; FACEIT Level 10 is the default)
---------------------------------------------------------------------
  * ADR / K/D: published averages from metabot.gg "CS2 stats by level" (2026):
      FACEIT Level 10, all regions: ADR 86.7, K/D 1.25, HS 52.9%
      Premier 20,000-24,999:       ADR 83.8, K/D 1.08, HS 46.1%
  * Teamplay (trades within 5 s, spacing, flash support, team flashes, KAST, win rate): our own
    definitions, so no public average exists. The values are coaching rules of thumb for an organised
    squad at that level and are marked "estimate" in the report. Edit BENCHMARKS below to change them.
"""
from __future__ import annotations

import html
import re

_e = lambda s: html.escape(str(s), quote=True)

# key, label, higher is better, kind
MEASURES = [
    ("traded", "Squad deaths traded (5 s)", True, "pct"),
    ("open_traded", "Opening deaths traded", True, "pct"),
    ("spread", "Deaths with no mate within 23 m (~4 s run)", False, "pct"),
    ("supported", "Fights after a mate's flash", True, "pct"),
    ("sup_wr", "Fights won after a mate's flash", True, "pct"),
    ("tf_pm", "Team flashes per player per match", False, "num"),
    ("adr", "ADR (squad average)", True, "num0"),
    ("kd", "K/D (squad average)", True, "num"),
    ("kast", "KAST (squad average)", True, "pct"),
    ("win", "Win rate as a squad", True, "pct"),
]
MEASURE = {k: (lab, hib, kind) for k, lab, hib, kind in MEASURES}
METABOT = "metabot.gg average"
BENCHMARKS = {
    "faceit10": dict(label="FACEIT Level 10", short="Level 10", values=dict(
        traded=0.40, open_traded=0.40, spread=0.30, supported=0.25, sup_wr=0.58, tf_pm=0.6,
        adr=86.7, kd=1.25, kast=0.74, win=0.55), sourced={"adr", "kd"}),
    "premier20": dict(label="Premier 20,000–24,999", short="Premier 20k–25k", values=dict(
        traded=0.30, open_traded=0.30, spread=0.40, supported=0.15, sup_wr=0.52, tf_pm=0.9,
        adr=83.8, kd=1.08, kast=0.70, win=0.52), sourced={"adr", "kd"}),
}
DEFAULT_BENCH = "faceit10"



def _spot_verdict(kills: int, deaths: int, untraded: int) -> str:
    """Label a callout by the fights there, not just by untraded deaths (a spot you win most fights at isn't a problem)."""
    alone = deaths and untraded / deaths >= .6
    if deaths >= 6 and deaths >= 2 * kills and alone:
        return '<span class="pill critical">losing this spot</span>'
    if kills <= deaths and alone and untraded >= 3:
        return '<span class="pill warning">dies alone here</span>'
    if kills >= 1.25 * deaths and kills >= 3:
        return '<span class="pill good">strong spot</span>'
    return ""

def target(bench: str, key: str):
    return BENCHMARKS[bench]["values"][key]


ADVICE = {
    "traded": "Play in pairs: the second player stays 8–23 m (1.5–4 s) behind the first contact and swings on the first shot "
              "they hear, instead of waiting for info.",
    "open_traded": "Give every entry a trader. On T, decide the entry + trade pair before the execute; on CT, "
                   "don't take solo duels at the start of the round without someone ready to swing.",
    "spread": "Fewer solo lurks and far rotations. If nobody can reach you within ~4 s, make the play "
              "information-only (peek, call, fall back) rather than taking the duel.",
    "supported": "Buy and plan one flash per execute or retake. Pop-flash for the entry player instead of "
                 "peeking dry: entries after a team flash win more often.",
    "sup_wr": "Flashes are thrown but not converting: peek within about 0.5 s of the pop, and practise the exact "
              "lineups for your most played sites.",
    "tf_pm": "Call every flash (\"flashing A main\") and throw them over teammates' heads, not into their faces.",
    "adr": "Damage is low: trade utility (HE + molotov on stacked spots) and take more duels in pairs to get "
           "damage in before dying.",
    "kd": "Too many even trades lost: focus on crosshair height and counter-strafing (see each player's Aim tab).",
    "kast": "Many rounds with no impact: in lost rounds, aim for at least an assist, a trade or survival.",
    "win": "Look at the per-map cards below: drop or practise the maps with the weakest win rate together.",
}

PROBLEMS = [
    ("Untraded deaths in trade range", r"^Teammate close enough but no trade"),
    ("Spread too thin", r"^Spread too thin"),
    ("Opening deaths left untraded", r"^Opening deaths left"),
    ("Mostly dry fights (no flash)", r"^Mostly dry"),
    ("Caught together (two deaths at once)", r"^Caught together"),
    ("Flashing each other", r"Call your flashes"),
    ("A player keeps dying alone", r"often dies alone"),
    ("Deaths rarely traded", r"^Deaths rarely traded"),
]


def _fmt(v, kind):
    if v is None:
        return "—"
    return {"pct": f"{v * 100:.0f}%", "num0": f"{v:.0f}", "num": f"{v:.2f}"}[kind]


def squad_values(q: dict, friends: list[dict], me: dict | None, matches: list) -> dict:
    """Current values for MEASURES from an aggregated squad record + the lobby table rows."""
    sp, f = q["spacing"], q["fights"]
    dm = q["deaths"] - sp.get("last alive", {}).get("n", 0)
    n_f = sum(x["n"] for x in f.values())
    members = [p for p in ([me] if me else []) + friends]
    tf = sum(p.get("team_flashes", 0) for p in q["player_stats"])
    member_matches = sum(p.get("matches", 0) for p in q["player_stats"]) or 1

    def avg(k):
        vals = [(p.get(k), p.get("n", 1)) for p in members if p.get(k) is not None]
        return sum(v * n for v, n in vals) / sum(n for _, n in vals) if vals else None

    wins = [x["m"].get("win") for x in matches if x.get("squad") and x["m"].get("win") is not None]
    return dict(traded=q.get("traded_rate"), open_traded=q["open_d_traded"] / q["open_d"] if q.get("open_d") else None,
                spread=(sp["far"]["n"] + sp["alone"]["n"]) / dm if dm else None,
                supported=f["supported"]["n"] / n_f if n_f else None, sup_wr=f["supported"].get("rate"),
                tf_pm=tf / member_matches, adr=avg("adr"), kd=avg("kd"), kast=avg("kast"),
                win=sum(wins) / len(wins) if wins else None)


def _status(v, target, hib):
    if v is None:
        return "neutral", "no data"
    ok = v >= target if hib else v <= target
    close = abs(v - target) <= abs(target) * 0.1
    return ("good", "on target") if ok else ("warning", "close") if close else ("critical", "off target")


def places(matches, members: set[str]) -> dict:
    """(map, sid, callout) -> {deaths, untraded, kills} across matches."""
    out: dict = {}
    for x in matches:
        q = x.get("squad") or {}
        for e in q.get("events") or []:
            if e.get("place") and e["who"] in members and e.get("kind", "death") == "death":
                a = out.setdefault((x["map"], e["who"], e["place"]), dict(deaths=0, untraded=0, kills=0, last_alive=0))
                a["deaths"] += 1
                a["untraded"] += not e["traded"] and e.get("spacing") != "last alive"
                a["last_alive"] += e.get("spacing") == "last alive"
        for k in q.get("kill_spots") or []:
            if k.get("place") and k["who"] in members:
                a = out.setdefault((x["map"], k["who"], k["place"]), dict(deaths=0, untraded=0, kills=0, last_alive=0))
                a["kills"] += 1
    return out


def recurring_problems(matches) -> list[tuple[str, int, int]]:
    ms = [x for x in matches if x.get("squad")]
    out = []
    for label, rx in PROBLEMS:
        hits = sum(1 for x in ms if any(sev in ("bad", "warn") and re.search(rx, t)
                                        for sev, t in (x["squad"].get("tendencies") or [])))
        if hits:
            out.append((label, hits, len(ms)))
    return sorted(out, key=lambda r: -r[1])


def squad_tab(cur, player, bench: str = DEFAULT_BENCH) -> str:
    import progress as P
    from report_html import card, table, kpi, metric_bars

    ms = [x for x in cur if x.get("squad")]
    if not ms:
        return ('<div class="grid">' + card("Squad analysis", '<p class="muted">No matches with your squad in this period. Add '
                'your friends under <b>Settings › Your squad</b> (the app suggests players who are often on your team).</p>', 12)
                + "</div>")
    q = P.squad_aggregate(cur)
    names = q["names"]
    nm = lambda s: _e(names.get(s, s))
    table_rows = P.lobby_table(cur)
    me = next((p for p in table_rows if p["me"]), None)
    friends = [p for p in table_rows if not p["me"] and p.get("queued")]
    vals = squad_values(q, friends, me, cur)

    # ---- targets
    B = BENCHMARKS[bench]
    rows, gaps = [], []
    for key, label, hib, kind in MEASURES:
        v, tg = vals.get(key), target(bench, key)
        cls, st = _status(v, tg, hib)
        if cls == "critical":
            gaps.append((key, label, v, tg, kind))
        src = METABOT if key in B["sourced"] else "estimate"
        rows.append([_e(label), f'<b class="{cls}-t">{_fmt(v, kind)}</b>', f'{"≥" if hib else "≤"} {_fmt(tg, kind)}',
                     f'<span class="pill {cls}">{st}</span>', f'<span class="muted small">{_e(src)}</span>'])
    targets = card(f"Squad vs a {B['label']} team",
                   table(["", "Your squad", f"{B['short']} target", "", "Source"], rows, "sb", (1, 2))
                   + f'<p class="desc">ADR and K/D are the published {_e(B["label"])} averages (metabot.gg); the teamplay '
                     f'targets are coaching rules of thumb, since nobody publishes these exact measures. '
                     f'{len(ms)} squad matches in this period.</p>', 7)

    # ---- suggestions
    sugg = [f'<li class="st warning"><span class="ic">▲</span><span class="tx"><b>{_e(label)}</b> is {_fmt(v, kind)} '
            f'(target {_fmt(t, kind)}). {_e(ADVICE[key])}</span></li>' for key, label, v, t, kind in gaps]
    pl = places(cur, set(q["names"]))
    hot = sorted([(k, a) for k, a in pl.items() if a["untraded"] >= 3], key=lambda kv: -kv[1]["untraded"])[:3]
    for (mp, sid, place), a in hot:
        sugg.append(f'<li class="st warning"><span class="ic">▲</span><span class="tx"><b>{nm(sid)}</b> keeps dying '
                    f'untraded at <b>{_e(place)}</b> on {_e(P._map_label(mp))} '
                    f'({a["untraded"]} of {a["deaths"]}). Pair someone with them there or use utility before taking '
                    'that spot.</span></li>')
    if not sugg:
        sugg = ['<li class="st good"><span class="ic">✓</span><span class="tx">On or near every target. Keep the '
                'pairs that work (see "Who trades whom" in each match).</span></li>']
    suggestions = card("What to work on together", f'<ul class="tend">{"".join(sugg)}</ul>', 5)

    # ---- recurring problems
    rec = recurring_problems(cur)
    rec_html = metric_bars([(lab, n / tot, f"{n} of {tot}", "critical" if n / tot >= .5 else "warning", None,
                             f"{lab}: flagged in {n} of {tot} squad matches") for lab, n, tot in rec]) if rec else \
        '<p class="muted">No recurring squad problems.</p>'
    problems = card("Problems that keep coming back", rec_html
                    + '<p class="desc">How many of your squad matches flagged each problem in the Squad tab.</p>', 12)

    # ---- per map
    maps = {}
    for x in ms:
        maps.setdefault(x["map"], []).append(x)
    map_cards = ""
    for mp, xs in sorted(maps.items(), key=lambda kv: -len(kv[1])):
        mq = P.squad_aggregate(xs)
        v = squad_values(mq, [], None, xs)
        tend = mq["tendencies"]
        goods = [t for s, t in tend if s == "good"][:3]
        bads = [t for s, t in tend if s != "good"][:3]
        w = sum(1 for x in xs if x["m"].get("win") == 1)
        l = sum(1 for x in xs if x["m"].get("win") == 0)
        li = lambda items, cls, ic: "".join(f'<li class="st {cls}"><span class="ic">{ic}</span><span class="tx">{_e(t)}</span></li>'
                                            for t in items)
        stats = (f'<div class="kpis four">{kpi(f"{w}–{l}", "W–L", "good" if w > l else "critical" if l > w else "neutral")}'
                 f'{kpi(_fmt(v["traded"], "pct"), "deaths traded", _status(v["traded"], target(bench, "traded"), True)[0])}'
                 f'{kpi(_fmt(v["spread"], "pct"), "died far from mates", _status(v["spread"], target(bench, "spread"), False)[0])}'
                 f'{kpi(_fmt(v["supported"], "pct"), "fights after a flash", _status(v["supported"], target(bench, "supported"), True)[0])}</div>')
        label = P._map_label(mp)
        map_cards += card(f"{label}", stats + '<div class="two"><div><h4>Going right</h4><ul class="tend">'
                          + (li(goods, "good", "✓") or '<li class="muted">Nothing stands out.</li>') + '</ul></div>'
                          '<div><h4>Going wrong</h4><ul class="tend">'
                          + (li(bads, "critical", "!") or '<li class="muted">Nothing stands out.</li>') + '</ul></div></div>',
                          6, sub=f"{len(xs)} squad match{'es' if len(xs) != 1 else ''}")

    # ---- struggling positions
    prow = []
    for (mp, sid, place), a in sorted(pl.items(), key=lambda kv: (-kv[1]["untraded"], -kv[1]["deaths"])):
        if a["deaths"] < 2:
            continue
        verdict = _spot_verdict(a["kills"], a["deaths"], a["untraded"])
        prow.append([f'<b>{nm(sid)}</b>', _e(P._map_label(mp)), _e(place),
                     str(a["kills"]), str(a["deaths"]), f'{a["untraded"]}', verdict])
        if len(prow) >= 16:
            break
    positions = card("Where each player wins and loses fights", (table(["Player", "Map", "Callout", "Kills there", "Deaths there",
                                                             "Untraded", ""], prow, "sb", (3, 4, 5)) if prow else
                                                       '<p class="muted">Needs reports made with this version (callout names '
                                                       'are new): run Tools › Analysis › Re-analyse all in the app.</p>')
                     + '<p class="desc">Callouts where a squad member died 2+ times, most untraded deaths first. '
                       'Untraded excludes being the last one alive. <b>strong spot</b>: clearly more kills than deaths · '
                       '<b>dies alone here</b>: as many deaths as kills or more, and most of them untraded · '
                       '<b>losing this spot</b>: twice as many deaths as kills (6+), mostly untraded.</p>', 12)

    return ('<div class="grid">' + targets + suggestions + problems
            + '<h2 class="sec">Per map</h2>' + map_cards
            + '<h2 class="sec">Positions</h2>' + positions
            + '<h2 class="sec">Playing together</h2>' + P.squad_together(cur, player, bench)
            + "</div>")


def squad_tab_switchable(cur, player) -> str:
    """Leaderboard, then both benchmark versions of the analysis with a switch (FACEIT 10 first, choice remembered)."""
    import progress as P
    try:
        cmp = P.buddies_card(cur)
    except Exception:
        cmp = ""
    board = '<div class="grid">' + P.lobby_sections(cur) + cmp + '<h2 class="sec">Playing together</h2></div>'
    if not [x for x in cur if x.get("squad")]:
        return board + squad_tab(cur, player)
    order = [DEFAULT_BENCH] + [b for b in BENCHMARKS if b != DEFAULT_BENCH]
    btns = "".join(f'<button type="button" class="bm-b" data-bm="{b}" aria-pressed="{"true" if b == DEFAULT_BENCH else "false"}">'
                   f'{_e(BENCHMARKS[b]["label"])}</button>' for b in order)
    views = "".join(f'<div class="bm-v" data-bm="{b}" {"" if b == DEFAULT_BENCH else "hidden"}>{squad_tab(cur, player, b)}</div>'
                    for b in order)
    js = """<script>(()=>{const bs=document.querySelectorAll('.bm-b'),vs=document.querySelectorAll('.bm-v');
const pick=k=>{bs.forEach(b=>b.setAttribute('aria-pressed',b.dataset.bm===k));vs.forEach(v=>v.hidden=v.dataset.bm!==k);
try{localStorage.setItem('dc-bench',k)}catch(e){}};bs.forEach(b=>b.onclick=()=>pick(b.dataset.bm));
let s=null;try{s=localStorage.getItem('dc-bench')}catch(e){}if(s&&[...bs].some(b=>b.dataset.bm===s))pick(s);})();</script>"""
    return board + f'<div class="bm-bar"><span>Compare with</span>{btns}</div>{views}{js}'
