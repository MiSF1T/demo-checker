#!/usr/bin/env python3
"""Progress report over a period: what improved, what got worse, what keeps recurring.

  python progress.py                 # choose a period from a menu
  python progress.py --days 14       # last 14 days vs the 14 days before
  python progress.py --from 2026-11-01 --to 2026-11-30
  python progress.py --all

Reads the stats.json files that check_demo.py wrote to results/, for the player saved in
checker_settings.json. Writes results/_progress/<period>.html and opens it.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import re
import webbrowser
from pathlib import Path

RESULTS = Path("results")

# key, label, group, higher_is_better, kind(pct|ms|deg|num), weight key, "steady" band
METRICS = [
    ("cs_rating", "Premier CS Rating (end of period)", "Results", True, "num0", None, 50),
    ("rating3", "HLTV Rating 3.0 (approx.)", "Results", True, "num", "rounds", 0.05),
    ("swing", "Round Swing per round", "Results", True, "swing", "rounds", 0.5),
    ("rating2", "HLTV Rating 2.0 (approx.)", "Results", True, "num", "rounds", 0.05),
    ("win", "Match win rate", "Results", True, "pct", None, 0.05),
    ("kd", "K/D", "Results", True, "num", "rounds", 0.08),
    ("adr", "ADR", "Results", True, "num0", "rounds", 4),
    ("kast", "KAST", "Results", True, "pct", "rounds", 0.03),
    ("hs_pct", "HS% (kills)", "Results", True, "pct", "kills", 0.04),
    ("opening", "Opening duels won", "Results", True, "pct", "openings", 0.05),
    ("traded", "Deaths traded", "Results", True, "pct", "deaths", 0.05),
    ("spotted_acc", "Spotted accuracy", "Aim", True, "pct", "spotted_shots", 0.02),
    ("first_acc", "First-bullet accuracy", "Aim", True, "pct", "first_bullets", 0.03),
    ("spray_acc", "Spray accuracy (4+)", "Aim", True, "pct", "spray_shots", 0.03),
    ("head_acc", "Head accuracy", "Aim", True, "pct", "spotted_shots", 0.02),
    ("moving", "First bullets while moving", "Aim", False, "pct", "first_bullets", 0.04),
    ("cp_deg", "Crosshair distance to head", "Aim", False, "deg", "cp_n", 0.3),
    ("seen_shot", "Seen → first shot", "Reaction", False, "ms", "duels", 20),
    ("on_shot", "On target → shot (hesitation)", "Reaction", False, "ms", "duels", 15),
    ("ttd", "Time to damage", "Reaction", False, "ms", "duels", 25),
    ("ttk", "Time to kill", "Reaction", False, "ms", "duels", 30),
    ("hes_rate", "Duels with a hesitation", "Reaction", False, "pct", "duels", 0.04),
    ("freezes", "Freezes per match", "Reaction", False, "num", None, 0.25),
    ("dmg_first", "Duels where you hit first", "Reaction", True, "pct", "duels", 0.04),
    ("duel_wr", "Duels won", "Duels", True, "pct", "decided", 0.04),
    ("close_wr", "Close duels won (under 13 m)", "Duels", True, "pct", "close_n", 0.08),
    ("mid_wr", "Mid-range duels won (13–38 m)", "Duels", True, "pct", "mid_n", 0.06),
    ("far_wr", "Long-range duels won (over 38 m)", "Duels", True, "pct", "far_n", 0.1),
    ("dmg_ratio", "Damage ratio (dealt ÷ taken)", "Duels", True, "num", "rounds", 0.08),
    ("bullet_eff", "Bullets that did damage", "Aim", True, "pct", "shots", 0.02),
    ("dmg_bullet", "Damage per bullet", "Aim", True, "num", "shots", 0.4),
    ("util_pr", "Grenades per round", "Utility", True, "num", "rounds", 0.15),
    ("ud_pr", "Utility damage per round", "Utility", True, "num", "rounds", 1.5),
    ("flash_eff", "Flashes that blinded an enemy", "Utility", True, "pct", "flashes", 0.05),
    ("team_flash", "Teammates flashed per match", "Utility", False, "num", None, 0.5),
    ("flash_great", "Flashes that blinded 2+ enemies", "Utility", True, "pct", "flashes", 0.04),
    ("nade_fail", "Grenades that did nothing (flash/HE/fire)", "Utility", False, "pct", "nades", 0.05),
    ("unused_pr", "Grenades unthrown at death ($ per round)", "Utility", False, "num0", "rounds", 15),
    ("sq_traded", "Squad deaths traded", "Squad", True, "pct", "sq_deaths", 0.05),
    ("sq_alone", "Squad deaths, no mate within 23 m", "Squad", False, "pct", "sq_deaths", 0.05),
    ("sq_open_traded", "Squad opening deaths traded", "Squad", True, "pct", "sq_open", 0.08),
    ("sq_supported", "Squad fights with a mate's flash", "Squad", True, "pct", "sq_fights", 0.04),
    ("sq_sup_wr", "Fights won after a mate's flash", "Squad", True, "pct", "sq_sup", 0.08),
    ("sq_dry_wr", "Dry fights won (no flash)", "Squad", True, "pct", "sq_dry", 0.05),
    ("me_alone", "Your deaths, no mate within 23 m", "Squad", False, "pct", "deaths", 0.05),
]
TREND_GROUPS = [
    ("Ratings & results", "how the matches went", ["cs_rating", "rating3", "rating2", "kd", "adr", "kast"]),
    ("Aim", "where the crosshair is and what hits", ["cp_deg", "spotted_acc", "first_acc", "head_acc", "moving"]),
    ("Reaction", "how fast you shoot once the opponent is there", ["on_shot", "seen_shot", "ttd"]),
    ("Duels", "who wins the fight", ["duel_wr", "close_wr", "mid_wr", "far_wr", "opening", "traded"]),
    ("Utility", "grenades", ["flash_eff", "util_pr", "ud_pr", "unused_pr"]),
    ("Squad", "playing with your friends", ["sq_traded", "sq_alone", "sq_supported"]),
]
TRENDS = [k for _, _, ks in TREND_GROUPS for k in ks]

# recurring problems, detected from the "Key takeaways" each match produced
PATTERNS = [
    ("Hesitation before clicking", r"^Hesitation|Mild hesitation|still had a pause"),
    ("Freezes (aimed, never fired)", r"^Froze"),
    ("Shooting while moving", r"while moving"),
    ("Spray control drop-off", r"Spray control"),
    ("Crosshair too low / high", r"Crosshair sits (low|high)"),
    ("Horizontal pre-aim off", r"Horizontal pre-aim"),
    ("Losing duels at a distance", r"^You lose"),
    ("Peeking badly", r"holding .* than peeking"),
    ("Losing opening duels", r"^Opening duels"),
    ("Untraded deaths", r"deaths were traded"),
    ("Dying early in rounds", r"first 20 s"),
    ("Few headshot hits", r"land on the head"),
]


# ----------------------------------------------------------------------------- loading

def _parse_time(stats: dict, path: Path):
    t = (stats.get("match") or {}).get("time")
    if t:
        return dt.datetime.fromisoformat(t)
    m = re.match(r"(\d{4}-\d{2}-\d{2})_(\d{4})", path.parent.name)
    if m:
        return dt.datetime.strptime(m.group(1) + m.group(2), "%Y-%m-%d%H%M")
    return dt.datetime.fromtimestamp(path.stat().st_mtime)


def _map(stats, path):
    mp = (stats.get("match") or {}).get("map")
    if mp:
        return mp
    m = re.match(r"\d{4}-\d{2}-\d{2}_\d{4}_(.+)", path.parent.name)
    return m.group(1) if m else "?"


def _share(items, pred):
    return sum(1 for x in items if pred(x)) / len(items) if items else None


def _sides(per_round) -> dict:
    """Rounds won on each side: t_w, t_n, ct_w, ct_n."""
    out = dict(t_w=0, t_n=0, ct_w=0, ct_n=0)
    for x in per_round:
        k = {"T": "t", "CT": "ct"}.get(x.get("side"))
        if k and x.get("won") is not None:
            out[k + "_n"] += 1
            out[k + "_w"] += bool(x["won"])
    return out


def flatten(s: dict) -> dict:
    """One match's stats.json -> flat metrics + sample sizes."""
    r, a, rs, cp, du, rx = (s.get("reaction", {}), s.get("accuracy", {}), s.get("rounds", {}),
                            s.get("placement", {}), s.get("duels", {}), s.get("reaction", {}))
    med = lambda st: st.get("median") if st else None
    won, lost = rs.get("rounds_won"), rs.get("rounds_lost")
    if won is None and rs.get("per_round"):
        won = sum(1 for x in rs["per_round"] if x.get("won") is True)
        lost = sum(1 for x in rs["per_round"] if x.get("won") is False)
    close = (du.get("by_distance") or {}).get("close (<500u)", {})
    mid = (du.get("by_distance") or {}).get("mid (500-1500u)", {})
    far = (du.get("by_distance") or {}).get("long (1500u+)", {})
    deaths = rs.get("deaths") or 0
    rt = s.get("rating") or {}
    if not rt and rs.get("per_round"):
        from rating import ratings
        rt = ratings(rs["per_round"])
    r3 = (s.get("rating3") or {}).get("me") or {}
    rk = (s.get("ranks") or {}).get(str(s.get("player"))) or {}
    prem = rk.get("kind") == "premier"
    cs_rating = (rk.get("after") or rk.get("before")) if prem else None
    ef, ut = s.get("efficiency") or {}, s.get("utility") or {}
    return dict(
        rating3=r3.get("rating3"), swing=r3.get("swing_pct"), cs_rating=cs_rating,
        cs_delta=rk.get("delta") if prem else None, cs_before=rk.get("before") if prem else None,
        cs_pred=rk.get("after") if prem else None,
        rating2=rt.get("rating2"),
        win=None if won is None or won == lost else float(won > lost),
        kd=rs.get("kd"), adr=rs.get("adr"), kast=rs.get("kast"), hs_pct=s.get("hs_pct"),
        opening=rs.get("opening_win_rate"), traded=rs.get("traded_death_rate"),
        spotted_acc=a.get("spotted_acc"), first_acc=a.get("first_bullet_acc"), spray_acc=a.get("spray_acc"),
        head_acc=a.get("head_acc"), moving=a.get("moving_first_bullet_rate"),
        cp_deg=cp.get("median_deg") if cp else None,
        seen_shot=med(r.get("seen_to_shot_ms")), on_shot=med(r.get("on_to_shot_ms")),
        ttd=med(r.get("seen_to_damage_ms")), ttk=med(r.get("seen_to_kill_ms")),
        hes_rate=rx.get("hesitation_rate"), freezes=rx.get("freezes"), dmg_first=rx.get("first_to_damage_rate"),
        duel_wr=(du.get("overall") or {}).get("rate"), close_wr=close.get("rate"), mid_wr=mid.get("rate"), far_wr=far.get("rate"),
        dmg_ratio=ef.get("damage_ratio"), bullet_eff=ef.get("bullet_hit_rate"), dmg_bullet=ef.get("damage_per_bullet"),
        util_pr=ut.get("per_round_avg"), ud_pr=ut.get("ud_per_round"),
        flash_eff=(ut.get("flash") or {}).get("effective_rate"), team_flash=(ut.get("flash") or {}).get("mates_blinded"),
        flash_great=_share([x for x in ut.get("review") or [] if x["kind"] == "flash"], lambda x: x["q"] == "great"),
        nade_fail=_share(ut.get("review") or [], lambda x: x["q"] in ("none", "bad")),
        unused_pr=(ut.get("economy") or {}).get("unused_per_round"),
        rounds_won=won, rounds_lost=lost, **_sides(rs.get("per_round") or []), **_squad_flat(s.get("squad") or {}, s.get("player")),
        # weights
        w_shots=ef.get("bullets") or 0, w_nades=len(ut.get("review") or []), w_flashes=(ut.get("flash") or {}).get("thrown") or 0,
        w_rounds=rs.get("rounds") or 0, w_kills=rs.get("kills") or 0, w_openings=rs.get("opening_attempts") or 0,
        w_deaths=deaths, w_spotted_shots=a.get("spotted_shots") or 0, w_first_bullets=a.get("first_bullets") or 0,
        w_spray_shots=a.get("spray_shots") or 0, w_cp_n=(cp or {}).get("n") or 0, w_duels=r.get("duels_clean") or 0,
        w_decided=(du.get("overall") or {}).get("n") or 0, w_close_n=close.get("n") or 0, w_mid_n=mid.get("n") or 0, w_far_n=far.get("n") or 0,
        tendencies=s.get("tendencies", []),
    )


def _squad_flat(q: dict, player) -> dict:
    """Squad numbers of one match (None when you played solo or the report predates the squad tab)."""
    keys = ("sq_traded", "sq_alone", "sq_open_traded", "sq_supported", "sq_sup_wr", "sq_dry_wr", "me_alone")
    if not q or q.get("size", 1) < 2 or "spacing" not in q:
        return {k: None for k in keys}
    f, sp, d = q["fights"], q["spacing"], q.get("deaths") or 0
    n_f = sum(x["n"] for x in f.values())
    me = next((x for x in q.get("player_stats") or [] if x["sid"] == str(player)), None)
    mine = [e for e in q.get("events") or [] if e["who"] == str(player) and e["spacing"] != "last alive"]
    me_far = sum(1 for e in mine if e["spacing"] in ("far", "alone"))
    dm = d - sp.get("last alive", {}).get("n", 0)          # deaths while a teammate was still alive
    return dict(sq_traded=q.get("traded_rate"), sq_alone=(sp["far"]["n"] + sp["alone"]["n"]) / dm if dm else None,
                sq_open_traded=q["open_d_traded"] / q["open_d"] if q.get("open_d") else None,
                sq_supported=f["supported"]["n"] / n_f if n_f else None, sq_sup_wr=f["supported"]["rate"],
                sq_dry_wr=f["dry"]["rate"], me_alone=me_far / len(mine) if mine else None,
                w_sq_deaths=dm, w_sq_open=q.get("open_d") or 0, w_sq_fights=n_f, w_sq_sup=f["supported"]["n"],
                w_sq_dry=f["dry"]["n"], sq_size=q.get("size"))


def _util_summary(u: dict) -> dict:
    """The parts of a match's utility kept for the per-map view: grenades by type and side, spots."""
    if "flash" not in u:
        return {}
    return dict(thrown=u.get("thrown") or {}, by_side=u.get("by_side") or {},
                spots=[(sp["kind"], sp["x"], sp["y"]) for sp in u.get("spots") or []],
                flash=dict(thrown=u["flash"].get("thrown", 0), effective=u["flash"].get("effective", 0),
                           enemies=u["flash"].get("enemies_blinded", 0), kills=u["flash"].get("flash_kills", 0)),
                ud=u.get("utility_damage") or 0)


def load_matches(player: str | None):
    found = list(RESULTS.glob("*/stats.json")) + list(RESULTS.glob("*_stats.json"))
    out, seen = [], set()
    saved = _saved_squad()
    for f in found:
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if player and str(s.get("player")) != str(player) and player.lower() not in str(s.get("player_name", "")).lower():
            continue
        when = _parse_time(s, f)
        key = (str(s.get("player")), when.isoformat(timespec="minutes"), _map(s, f))
        if key in seen:              # same match checked twice (old + new layout)
            continue
        seen.add(key)
        q = _squad_for(s, saved)
        m = flatten(s)
        m.update(_squad_flat(q or {}, s.get("player")))
        out.append(dict(time=when, map=_map(s, f), path=f, player=str(s.get("player")),
                        name=s.get("player_name", ""), m=m, lobby=lobby_rows(s, saved),
                        pos=s.get("positions") or {}, util=_util_summary(s.get("utility") or {}), squad=q,
                        tac=s.get("tactics")))
    out.sort(key=lambda x: x["time"])
    _chain_cs_rating(out)
    return out


def _far(u):
    from units import far
    return far(u)


def _squad_for(s: dict, saved: set[str]):
    """The match's squad record, cut down to your saved friends when you have a squad list."""
    q = s.get("squad") or {}
    if not saved:
        return q if q.get("size", 1) >= 2 else None
    import squad as sqm
    me = str(s.get("player"))
    mine = next((x for x in s.get("scoreboard") or [] if str(x.get("steamid")) == me), None)
    members = {me} | {str(x["steamid"]) for x in s.get("scoreboard") or []
                      if mine and x.get("team") == mine.get("team")
                      and (str(x["steamid"]) in saved or str(x.get("name", "")).strip().lower() in saved)}
    return sqm.restrict(q, members)


def _chain_cs_rating(matches):
    """CS Rating after each match. The demo holds the rating going in; the next match's starting
    rating is the true result of the previous one. The last match uses the server's prediction
    for the actual result, if it looks sane."""
    prem = [x for x in matches if x["m"].get("cs_before")]
    for a, b in zip(prem, prem[1:]):
        a["m"]["cs_rating"] = b["m"]["cs_before"]
        a["m"]["cs_delta"] = b["m"]["cs_before"] - a["m"]["cs_before"]
    if prem:
        m = prem[-1]["m"]
        pred = m.get("cs_pred")
        ok = pred and abs(pred - m["cs_before"]) <= 800
        m["cs_rating"] = pred if ok else m["cs_before"]
        m["cs_delta"] = (pred - m["cs_before"]) if ok else None


# ----------------------------------------------------------------------------- aggregation

LATEST = {"cs_rating"}          # a level, not a per-match score: the period's value is where it ended


def aggregate(matches, key, wkey):
    if key in LATEST:
        xs = [x for x in matches if x["m"].get(key) is not None]
        return (max(xs, key=lambda x: x["time"])["m"][key], len(xs)) if xs else (None, 0)
    vals = [(x["m"][key], x["m"].get(f"w_{wkey}", 1) if wkey else 1) for x in matches
            if x["m"].get(key) is not None and not (isinstance(x["m"][key], float) and math.isnan(x["m"][key]))]
    vals = [(v, w) for v, w in vals if w]
    if not vals:
        return None, 0
    tw = sum(w for _, w in vals)
    return sum(v * w for v, w in vals) / tw, tw


def compare(cur, prev):
    rows = []
    for key, label, group, hib, kind, wkey, band in METRICS:
        c, cn = aggregate(cur, key, wkey)
        p, pn = aggregate(prev, key, wkey)
        status = "new"
        if c is not None and p is not None:
            d = c - p
            if abs(d) <= band:
                status = "steady"
            else:
                status = "better" if (d > 0) == hib else "worse"
        rows.append(dict(key=key, label=label, group=group, kind=kind, cur=c, prev=p, status=status,
                         thin=(wkey is not None and cn < 8 and kind != "num")))
    return rows


def recurring(matches):
    out = []
    n = len(matches)
    for label, rx in PATTERNS:
        hits = sum(1 for x in matches if any(sev in ("bad", "warn") and re.search(rx, t)
                                             for sev, t in x["m"]["tendencies"]))
        if hits:
            out.append((label, hits, n))
    return sorted(out, key=lambda r: -r[1])


# ----------------------------------------------------------------------------- formatting

def fmt(v, kind):
    if v is None:
        return "—"
    return {"pct": f"{v * 100:.0f}%", "ms": f"{v:.0f} ms", "deg": f"{v:.1f}°", "num0": f"{v:.0f}",
            "swing": f"{v:+.2f}%"}.get(kind, f"{v:.2f}")


def fdelta(c, p, kind):
    if c is None or p is None:
        return ""
    d = c - p
    s = "+" if d > 0 else "−" if d < 0 else "±"
    a = abs(d)
    return s + {"pct": f"{a * 100:.0f} pts", "ms": f"{a:.0f} ms", "deg": f"{a:.1f}°", "num0": f"{a:.0f}",
                "swing": f"{a:.2f} pts"}.get(kind, f"{a:.2f}")


_e = lambda v: html.escape(str(v))
STATUS = {"better": ("good", "▲", "Improved"), "worse": ("critical", "▼", "Worse"),
          "steady": ("neutral", "=", "Steady"), "new": ("neutral", "·", "No earlier data")}


# Reference line drawn in each trend chart: (value, label). Rating 1.00 is HLTV's average;
# the others are rough matchmaking guide values (same as the match report's colours).
BASELINES = {
    "rating3": (1.0, "1.00 = average"), "rating2": (1.0, "1.00 = average"), "kd": (1.0, "1.00 = even"),
    "adr": (80, "80 = solid"), "spotted_acc": (0.26, "26% typical"), "first_acc": (0.30, "30% typical"),
    "moving": (0.15, "15% guide"), "cp_deg": (5.0, "5° guide"), "on_shot": (120, "120 ms = decisive"),
    "ttd": (400, "400 ms guide"), "duel_wr": (0.5, "50% = even"), "opening": (0.5, "50% = even"),
    "flash_eff": (0.5, "50% guide"), "ud_pr": (8, "8 per round guide"), "unused_pr": (150, "$150 guide"),
    "sq_traded": (0.40, "Level 10 target 40%"), "sq_alone": (0.30, "Level 10 target 30%"),
    "sq_supported": (0.25, "Level 10 target 25%"), "sq_sup_wr": (0.58, "Level 10 target 58%"), "sq_dry_wr": (0.5, "50% = even"),
}


def _div_color(good: bool, strength: float) -> str:
    """Diverging colour: green above/better, red below/worse; stronger = further from the baseline."""
    t = max(0.18, min(1.0, strength))
    if good:
        c0, c1 = (46, 74, 62), (44, 196, 98)
    else:
        c0, c1 = (84, 52, 54), (226, 72, 72)
    return "#%02x%02x%02x" % tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))


def sparkline(matches, key, kind, hib, base_override=None):
    """Per-match trend: bars from a dotted baseline (green = better side, red = worse side, darker = closer
    to the baseline), a 3-match rolling average line, values on the Y axis and dates on the X axis."""
    pts = [(x["time"], x["m"].get(key), x["map"]) for x in matches if x["m"].get(key) is not None]
    if len(pts) < 2:
        return '<div class="spark-empty">needs 2+ matches</div>'
    vs = [v for _, v, _ in pts]
    base, blab = base_override or BASELINES.get(key, (sum(vs) / len(vs), "your average"))
    W, H, L, R, T, B = 340, 150, 40, 8, 10, 22
    lo, hi = min(vs + [base]), max(vs + [base])
    pad = (hi - lo) * 0.12 or {"pct": 0.05, "ms": 20, "deg": 0.5}.get(kind, 0.1)
    lo, hi = lo - pad, hi + pad
    if kind in ("pct", "ms", "deg", "num0") or key in ("adr", "kd", "rating3", "rating2"):
        lo = max(0.0, lo)
    y = lambda v: T + (hi - v) / (hi - lo) * (H - T - B)
    n = len(pts)
    slot = (W - L - R) / n
    bw = max(3.0, min(12.0, slot * 0.5))
    xs = [L + slot * (i + 0.5) for i in range(n)]
    span = max(abs(v - base) for v in vs) or 1
    bars = ""
    for x, (t, v, mp) in zip(xs, pts):
        good = (v >= base) == hib
        col = _div_color(good, abs(v - base) / span)
        y0, y1 = sorted((y(base), y(v)))
        h = max(1.5, y1 - y0)
        tip = f"{t:%d %b} · {mp} · {fmt(v, kind)}"
        tipy = y0 if v >= base else y0 + h - 2.5          # bright cap at the value end, faded body toward the baseline
        bars += (f'<rect x="{x - bw / 2:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="2" fill="{col}" fill-opacity=".38"/>'
                 f'<rect x="{x - bw / 2:.1f}" y="{tipy:.1f}" width="{bw:.1f}" height="{min(2.5, h):.1f}" rx="1.2" fill="{col}"/>'
                 f'<rect class="hit" x="{x - slot / 2:.1f}" y="{T}" width="{slot:.1f}" height="{H - T - B}" '
                 f'data-tip="{_e(tip)}" tabindex="0"/>')
    # rolling average (3 matches)
    avg = [sum(vs[max(0, i - 2):i + 1]) / len(vs[max(0, i - 2):i + 1]) for i in range(n)]
    line = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y(v):.1f}" for i, (x, v) in enumerate(zip(xs, avg)))
    # y axis: baseline + top + bottom
    ticks = sorted({round(lo, 6), round(base, 6), round(hi, 6)})
    yax = "".join(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                  f'<text x="{L - 5}" y="{y(v) + 3.5:.1f}" class="yl">{_e(fmt(v, kind))}</text>' for v in ticks if v != round(base, 6) and abs(y(v) - y(base)) > 12)
    yb = y(base)
    basel = (f'<line x1="{L}" x2="{W - R}" y1="{yb:.1f}" y2="{yb:.1f}" class="bl"/>'
             f'<text x="{L - 5}" y="{yb + 3.5:.1f}" class="yl b">{_e(fmt(base, kind))}</text>')
    d0, d1 = pts[0][0], pts[-1][0]
    xax = (f'<text x="{xs[0]:.1f}" y="{H - 6}" class="xl" text-anchor="start">{d0:%d %b}</text>'
           f'<text x="{xs[-1]:.1f}" y="{H - 6}" class="xl" text-anchor="end">{d1:%d %b}</text>')
    better = "higher is better" if hib else "lower is better"
    return (f'<svg viewBox="0 0 {W} {H}" class="spark" role="img" aria-label="{_e(key)} per match, {better}">'
            f'{yax}{basel}{bars}<path d="{line}" class="avg"/>{xax}</svg>'
            f'<div class="spark-k"><span><i class="bl-k"></i>{_e(blab)}</span><span><i class="av-k"></i>3-match average</span>'
            f'<span>{better}</span></div>')


def chip(status):
    cls, ic, lab = STATUS[status]
    return f'<span class="pill {cls}">{ic} {lab}</span>'


# ----------------------------------------------------------------------------- lobby



def _saved_squad() -> set[str]:
    try:
        from check_demo import load_settings
        return {str(v).strip().lower() for v in load_settings().get("squad", [])}
    except Exception:
        return set()


def lobby_rows(s: dict, saved: set[str] | None = None) -> list[dict]:
    """Every player of one match from its scoreboard (+ Rating 3.0≈ when stored), marked
    me / mate (queued with you) / random (teammate you didn't queue with) / opp.
    Your saved squad list decides; without one, the squad stored in the report (the guess)."""
    sb = s.get("scoreboard") or []
    q = s.get("squad")
    saved = saved or set()
    members = None if saved else ({str(x) for x in q.get("members") or []} if isinstance(q, dict) and q.get("members") else None)
    r3p = (s.get("rating3") or {}).get("players") or {}
    rs = s.get("rounds") or {}
    mine = next((x for x in sb if x.get("me")), None)
    if not mine:
        return []
    won, lost = rs.get("rounds_won"), rs.get("rounds_lost")
    out = []
    for x in sb:
        r3 = r3p.get(str(x["steamid"])) or {}
        sid = str(x["steamid"])
        if x.get("me"):
            rel = "me"
        elif x.get("team") != mine.get("team"):
            rel = "opp"
        elif saved:
            rel = "mate" if sid in saved or str(x.get("name", "")).strip().lower() in saved else "random"
        elif members is not None:
            rel = "mate" if sid in members else "random"
        else:
            rel = "random"
        out.append(dict(sid=str(x["steamid"]), name=x.get("name", ""), rel=rel, rounds=rs.get("rounds") or 0,
                        kills=x.get("kills", 0), deaths=x.get("deaths", 0), assists=x.get("assists", 0),
                        adr=x.get("adr"), kast=x.get("kast"), impact=x.get("impact"), rating2=x.get("rating2"),
                        rating3=r3.get("rating3"), swing=r3.get("swing_pct"), sub=r3.get("sub") or {},
                        cs_rating=((s.get("ranks") or {}).get(sid) or {}).get("after")
                        or ((s.get("ranks") or {}).get(sid) or {}).get("before"),
                        result=None if won is None or won == lost else (1 if won > lost else 0)))
    return out


def lobby_table(matches):
    """Per player across matches: you and the teammates you queue with."""
    acc = {}
    for x in matches:
        for r in x.get("lobby") or []:
            if r["rel"] in ("opp", "random"):
                continue
            a = acc.setdefault(r["sid"], dict(sid=r["sid"], me=r["rel"] == "me", n=0, w=0, l=0, rounds=0, kills=0, deaths=0,
                                              assists=0, sums={}, wts={}, sub={}, subw=0, name=r["name"], last=x["time"],
                                              queued=0))
            a["queued"] += r["rel"] == "mate"
            if r.get("cs_rating") and x["time"] >= a.get("cs_time", x["time"]):
                a["cs_rating"], a["cs_time"] = r["cs_rating"], x["time"]
            if x["time"] >= a["last"]:
                a["name"], a["last"] = r["name"], x["time"]
            a["n"] += 1
            a["w"] += r["result"] == 1
            a["l"] += r["result"] == 0
            n = r["rounds"] or 1
            a["rounds"] += n
            for k in ("kills", "deaths", "assists"):
                a[k] += r[k] or 0
            for k in ("adr", "kast", "impact", "rating2", "rating3", "swing"):
                if r.get(k) is not None:
                    a["sums"][k] = a["sums"].get(k, 0) + r[k] * n
                    a["wts"][k] = a["wts"].get(k, 0) + n
            if r["sub"]:
                for k, v in r["sub"].items():
                    a["sub"][k] = a["sub"].get(k, 0) + v * n
                a["subw"] += n
    out = []
    for a in acc.values():
        avg = {k: a["sums"][k] / a["wts"][k] for k in a["sums"]}
        out.append(dict(sid=a["sid"], name=a["name"], me=a["me"], n=a["n"], w=a["w"], l=a["l"], queued=a["queued"],
                        cs_rating=a.get("cs_rating"),
                        win=a["w"] / (a["w"] + a["l"]) if a["w"] + a["l"] else None,
                        kd=a["kills"] / a["deaths"] if a["deaths"] else None, kills=a["kills"], deaths=a["deaths"],
                        sub={k: v / a["subw"] for k, v in a["sub"].items()} if a["subw"] else {}, **avg))
    return out


def _r3c(v):
    """Matches tab rating colour: white under 1.00, green from 1.00, gold from 1.30 (as on the scoreboard)."""
    return "" if v is None or v < 1.0 else "r-gold" if v >= 1.30 else "r-good"


def _rc(v):
    return "good" if v is not None and v >= 1.15 else "critical" if v is not None and v < 0.85 else "neutral"


def squad_aggregate(matches) -> dict | None:
    """Sum the per-match squad analyses into one squad record of the same shape (for squad_tendencies)."""
    ms = [x for x in matches if x.get("squad")]
    if not ms:
        return None
    sp = {k: dict(n=0, traded=0) for k in ("stacked", "trade range", "far", "alone", "last alive")}
    fights = {k: dict(w=0, l=0) for k in ("supported", "self", "dry")}
    tot = dict(deaths=0, traded=0, open_k=0, open_d=0, open_d_traded=0, near_untraded=0)
    pairs = {"pairs_trade": {}, "pairs_flash": {}, "pairs_team_flash": {}}
    pkeys = {"pairs_trade": ("by", "of"), "pairs_flash": ("by", "to"), "pairs_team_flash": ("by", "on")}
    mem, names = {}, {}
    for x in ms:
        q = x["squad"]
        for k in sp:
            for f in ("n", "traded"):
                sp[k][f] += q["spacing"].get(k, {}).get(f, 0)
        for k in fights:
            for f in ("w", "l"):
                fights[k][f] += q["fights"].get(k, {}).get(f, 0)
        for k in tot:
            tot[k] += q.get(k) or 0
        for pk, (a, b) in pkeys.items():
            for r in q.get(pk) or []:
                pairs[pk][(r[a], r[b])] = pairs[pk].get((r[a], r[b]), 0) + r["n"]
        for r in q.get("player_stats") or []:
            names[r["sid"]] = r["name"]
            a = mem.setdefault(r["sid"], dict(sid=r["sid"], matches=0, dist_w=0.0, dist_n=0))
            a["matches"] += 1
            for k, v in r.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in ("median_dist", "traded_rate"):
                    a[k] = a.get(k, 0) + v
            if r.get("median_dist") is not None and r["deaths"]:
                a["dist_w"] += r["median_dist"] * r["deaths"]
                a["dist_n"] += r["deaths"]
    for k in fights.values():
        k["n"] = k["w"] + k["l"]
        k["rate"] = k["w"] / k["n"] if k["n"] else None
    players = []
    for a in mem.values():
        a["name"] = names[a["sid"]]
        a["median_dist"] = a.pop("dist_w") / a["dist_n"] if a["dist_n"] else None
        a.pop("dist_n")
        a["traded_rate"] = a["traded"] / a["deaths"] if a.get("deaths") else None
        players.append(a)
    out = dict(spacing=sp, fights=fights, player_stats=players, names=names, matches=len(ms),
               traded_rate=tot["traded"] / tot["deaths"] if tot["deaths"] else None, **tot)
    for pk, (a, b) in pkeys.items():
        out[pk] = [{a: k[0], b: k[1], "n": n} for k, n in sorted(pairs[pk].items(), key=lambda kv: -kv[1])]
    import squad as sqm
    out["tendencies"] = sqm.squad_tendencies(out, names)
    return out


def squad_together(cur, player, bench: str | None = None) -> str:
    """Squad tab, playing together: trading, spacing, flash support over the period."""
    from report_html import card, stack_bar, table, metric_bars, grade
    q = squad_aggregate(cur)
    if not q:
        return card("Playing together", '<p class="muted">No squad data in this period yet. Re-analyse your demos '
                    '(Tools › Analysis › Re-analyse all) so the reports get the Squad tab, or list your friends under '
                    'Settings › Your squad.</p>', 12)
    names = q["names"]
    nm = lambda s: _e(names.get(s, "random teammate" if s == "random" else s))
    pc = lambda v: "—" if v is None else f"{v * 100:.0f}%"
    me = str(player)

    # win rate by how many friends you queued with
    by_size = {}
    for x in cur:
        n = (x.get("squad") or {}).get("size", 1)
        lab = "Solo" if n <= 1 else "Duo" if n == 2 else f"{n}-stack"
        w = x["m"].get("win")
        if w is None:
            continue
        b = by_size.setdefault(lab, [0, 0])
        b[0] += w
        b[1] += 1
    order = ["Solo", "Duo", "3-stack", "4-stack", "5-stack"]
    size_bars = metric_bars([(lab, by_size[lab][0] / by_size[lab][1],
                              f'{by_size[lab][0] / by_size[lab][1] * 100:.0f}% · {int(by_size[lab][0])}–{by_size[lab][1] - int(by_size[lab][0])}',
                              grade(by_size[lab][0] / by_size[lab][1], .55, .45), .5, None) for lab in order if lab in by_size])

    goods = [x for s, x in q["tendencies"] if s == "good"]
    bads = [(s, x) for s, x in q["tendencies"] if s != "good"]
    li = lambda items, cls, ic: "".join(f'<li class="st {cls}"><span class="ic">{ic}</span><span class="tx">{_e(x)}</span></li>'
                                        for x in items)
    right = card("What goes right together", f'<ul class="tend">{li(goods, "good", "✓") or "<li class=muted>Nothing stands out yet.</li>"}</ul>', 6,
                 sub=f'{q["matches"]} matches with your squad')
    wrong = card("What goes wrong together", '<ul class="tend">' + ("".join(
        f'<li class="st {"critical" if s == "bad" else "warning"}"><span class="ic">{"!" if s == "bad" else "▲"}</span>'
        f'<span class="tx">{_e(x)}</span></li>' for s, x in bads) or "<li class=muted>Nothing stands out yet.</li>") + '</ul>', 6)

    sp = q["spacing"]
    from report_html import SPACE_LABELS
    parts = [(lab, sp[k]["n"], c) for k, lab, rng, c in SPACE_LABELS]
    rows = [[lab, rng, str(sp[k]["n"]), pc(sp[k]["traded"] / sp[k]["n"] if sp[k]["n"] else None)] for k, lab, rng, _ in SPACE_LABELS]
    spacing = card("Spacing and trading", stack_bar(parts, "", str)
                   + table(["Nearest teammate", "Distance · rifle run", "Squad deaths", "Traded"], rows, "sb", (2, 3))
                   + f'<p class="desc">{q["traded"]} of {q["deaths"]} squad deaths traded ({pc(q["traded_rate"])}); opening deaths '
                     f'traded {q["open_d_traded"]} of {q["open_d"]}.</p>', 6)
    f = q["fights"]
    sup = card("Utility-supported peeks", metric_bars([
        ("After a teammate's flash", f["supported"]["rate"], f'{pc(f["supported"]["rate"])} · {f["supported"]["w"]}–{f["supported"]["l"]}',
         grade(f["supported"]["rate"], .55, .45), .5, "A team flash went off within 2.5 s and 30 m before the fight"),
        ("After own flash", f["self"]["rate"], f'{pc(f["self"]["rate"])} · {f["self"]["w"]}–{f["self"]["l"]}',
         grade(f["self"]["rate"], .55, .45), .5, None),
        ("Dry (no flash)", f["dry"]["rate"], f'{pc(f["dry"]["rate"])} · {f["dry"]["w"]}–{f["dry"]["l"]}',
         grade(f["dry"]["rate"], .55, .45), .5, None)])
               + '<p class="desc">Fight = a kill or death of a squad member; won = got the kill. The tick marks 50%.</p>', 6)

    trade_by = {(r["by"], r["of"]): r["n"] for r in q["pairs_trade"]}
    flash_by = {(r["by"], r["to"]): r["n"] for r in q["pairs_flash"]}
    mrows = []
    for x in sorted(q["player_stats"], key=lambda r: (r["sid"] != me, -r["matches"])):
        sid = x["sid"]
        al = x["alone"] / x["deaths"] if x.get("deaths") else None
        mrows.append([("<b>you</b>" if sid == me else nm(sid)), str(x["matches"]),
                      f'{pc(x["traded_rate"])} <span class="muted">({x["traded"]}/{x["deaths"]})</span>',
                      f'<span class="{"neg" if al is not None and al > .5 else ""}">{pc(al)}</span>',
                      "—" if x["median_dist"] is None else _far(x["median_dist"]),
                      str(x.get("trade_kills", 0)),
                      "—" if sid == me else str(trade_by.get((sid, me), 0)),
                      "—" if sid == me else str(trade_by.get((me, sid), 0)),
                      "—" if sid == me else f'{flash_by.get((sid, me), 0)} / {flash_by.get((me, sid), 0)}',
                      f'<span class="{"neg" if x.get("team_flashes", 0) >= 3 else ""}">{x.get("team_flashes", 0)}</span>',
                      f'{x.get("sup_w", 0)}–{x.get("sup_l", 0)}'])
    members = card("Each squad member, playing with you", table(
        ["Player", "Matches", "Deaths traded", "Died alone", "Mate distance", "Trade kills", "Traded you", "You traded",
         "Flash help (to you / from you)", "Team flashes", "Supported W–L"], mrows, "sb", tuple(range(1, 11)))
        + '<p class="desc">Died alone = no living teammate within 23 m (~4 s run with a rifle). Mate distance = average of the per-match median '
          'distance to the nearest teammate at death. Flash help = enemies flashed by one and killed by the other.</p>', 12)

    ms = [x for x in cur if x.get("squad")]
    sparks = ""
    for k, lab, hib in (("sq_traded", "Squad deaths traded", True), ("sq_alone", "Squad deaths, no mate within 23 m", False),
                        ("sq_supported", "Fights with a mate's flash", True), ("sq_sup_wr", "Fights won after a mate's flash", True)):
        ov = None
        if bench:
            import squad_progress as SP
            tk = {"sq_traded": "traded", "sq_alone": "spread", "sq_supported": "supported", "sq_sup_wr": "sup_wr"}[k]
            tv = SP.target(bench, tk)
            ov = (tv, f'{SP.BENCHMARKS[bench]["short"]} target {tv * 100:.0f}%')
        sparks += card(lab, sparkline(ms, k, "pct", hib, ov), 3, cls="tcard")
    return (card("Win rate by squad size", size_bars + '<p class="desc">Your match win rate when you queued solo, as a duo, '
                 'and so on. The tick marks 50%.</p>', 12)
            + right + wrong + spacing + sup + members + sparks)


def sens_check_html(sn, mouse, now_set, rows_h, flicks) -> str:
    """Coach › Sensitivity check. Conservative: no number below 40 flicks or for a mild lean, and a value you
    already played that went the wrong way is never suggested again (half the step instead)."""
    import mouse as mh
    p0 = lambda v: "—" if v is None else f"{v * 100:.0f}%"
    if not sn:
        return '<p class="muted">No flick data yet: re-analyse your demos to measure overshoots and undershoots.</p>'
    if sn["verdict"] is None:
        return f'<p class="muted">{sn["n"]} measured flicks at this setting; needs 15+ for a first read.</p>'
    v, n = sn["verdict"], sn["n"]
    sens_now = (now_set or {}).get("sens") or mouse.get("game_sens")
    dpi_now = (now_set or {}).get("dpi") or mouse.get("mouse_dpi")
    early = n < flicks.SUGGEST_N
    head = {"high": ("warning", "Probably too high"), "low": ("warning", "Probably too low"),
            "lean_high": ("neutral", "Slight lean: overshooting"), "lean_low": ("neutral", "Slight lean: stopping short"),
            "fits": ("good", "Fits you")}[v]
    side = f'{p0(sn["over"])} overshot vs {p0(sn["under"])} short'
    if v == "fits":
        msg = f"Overshoots and undershoots are balanced ({side}): no reason to change it."
    elif v.startswith("lean"):
        msg = (f"You {'overshoot' if v == 'lean_high' else 'stop short'} a bit more often ({side}), but not by enough to change "
               "the setting: a few flicks either way flip it, and tension under pressure or tiredness late at night also make you "
               f"{'overshoot' if v == 'lean_high' else 'stop short'}. Keep it and check again"
               + (f" at {flicks.SUGGEST_N} flicks." if early else " after another week."))
    else:
        msg = (f"You {'overshoot' if v == 'high' else 'stop short'} far more often ({side})."
               + (f" Still only {n} flicks: check again at {flicks.SUGGEST_N} before changing anything." if early else ""))
    try_ = ""
    sg = flicks.suggest(sn, sens_now, dpi_now)
    if sg and sg.get("new_sens"):
        new, lower = sg["new_sens"], v == "high"
        # a setting you already played in that direction: what happened there
        tried = [r for r in rows_h if r["n"] >= 3 and r["setting"].get("dpi") == dpi_now
                 and (r["setting"]["sens"] < sens_now if lower else r["setting"]["sens"] > sens_now)
                 and (r["setting"]["sens"] >= new - 1e-9 if lower else r["setting"]["sens"] <= new + 1e-9)]
        tried.sort(key=lambda r: abs(r["setting"]["sens"] - sens_now))
        note = ""
        if tried:
            r = tried[0]
            worse = (r["under"] or 0) > (r["over"] or 0) if lower else (r["over"] or 0) > (r["under"] or 0)
            cur_r = next((x for x in rows_h if mh.key(x["setting"]) == mh.key(now_set or {})), None)
            if cur_r and r.get("cp") is not None and cur_r.get("cp") is not None and r["cp"] > cur_r["cp"] + 0.2:
                worse = True
            if worse:
                half = round((sens_now + r["setting"]["sens"]) / 2, 2)
                note = (f' You played {r["setting"]["sens"]:g} ({r["first"]:%d %b} – {r["last"]:%d %b}, {r["n"]} matches): '
                        f'{p0(r["over"])} overshot vs {p0(r["under"])} short'
                        + (f', crosshair {r["cp"]:.2f}°' if r.get("cp") is not None else "")
                        + (f' vs {cur_r["cp"]:.2f}° now' if cur_r and cur_r.get("cp") is not None else "")
                        + f', so it went too far {"the other way" if (r["under"] or 0) != (r["over"] or 0) else ""}.')
                if abs(half - sens_now) < 0.005:
                    sg = dict(sg, new_sens=None)
                    note += " There's no smaller step worth trying: stay where you are."
                else:
                    new = half
                    note += f" Go halfway instead."
        if sg.get("new_sens"):
            pct = abs(new / sens_now - 1) * 100
            try_ = (f'<div class="co-try">Try <b>{new:g}</b> in game ({"−" if lower else "+"}{pct:.0f}%): eDPI {sg["edpi"]:.0f} → '
                    f'{new * dpi_now:.0f}, {sg["cm"]:.1f} → {flicks.cm360(new, dpi_now):.1f} cm/360. Give it a week, then compare it '
                    f'in "Sensitivity settings compared".{_e(note)}</div>')
        else:
            try_ = f'<div class="co-try">{_e(note.strip())}</div>'
    elif sg:
        try_ = f'<div class="co-try">Now: {sg["sens"]:g} at {sg["dpi"]:.0f} DPI · eDPI {sg["edpi"]:.0f} · {sg["cm"]:.1f} cm/360.</div>'
    elif v in ("high", "low") and not early:
        try_ = '<p class="desc">Add your mouse DPI and in-game sensitivity under Settings › Mouse to get a value to try.</p>'
    return (f'<div class="co-h"><span class="pill {head[0]}">{head[1]}</span></div><p>{_e(msg)}</p>{try_}'
            f'<div class="co-st"><div><b>{p0(sn["over"])}</b><span>overshoot</span></div>'
            f'<div><b>{p0(sn["under"])}</b><span>undershoot</span></div>'
            f'<div><b>{p0(sn["clean"])}</b><span>clean</span></div></div>'
            f'<p class="desc">{n} flicks of 5°+ onto an enemy who wasn\'t moving much on your screen'
            + (f', at {_e(mh.label(now_set))}' if now_set else "") + '. A value is suggested only for a clear gap over '
            f'{flicks.SUGGEST_N}+ flicks, never one you already played that went the wrong way.</p>')


def sens_card(everything, h) -> str:
    """Every sensitivity / DPI you've used (Settings › Mouse › history), side by side over all your matches."""
    import mouse
    from report_html import card
    rows = mouse.compare(sorted(everything, key=lambda x: x["time"]), h)
    if len(rows) < 2:
        return ""
    cur_k = mouse.key(h[-1]) if h else None
    pc = lambda v: "—" if v is None else f"{v * 100:.0f}%"
    ms = lambda v: "—" if v is None else f"{v:.0f} ms"
    spec = [("Matches", lambda r: f'{r["n"]}', None, None),
            ("W–D–L", lambda r: f'{r["w"]}–{r["d"]}–{r["l"]}' if r["d"] else f'{r["w"]}–{r["l"]}', None, None),
            ("Premier change", lambda r: "—" if r["premier"] is None else f'{r["premier"]:+,}', "premier", True),
            ("Rating 2.0≈", lambda r: "—" if r["rating"] is None else f'{r["rating"]:.2f}', "rating", True),
            ("ADR", lambda r: "—" if r["adr"] is None else f'{r["adr"]:.0f}', "adr", True),
            ("Crosshair placement", lambda r: "—" if r["cp"] is None else f'{r["cp"]:.2f}°', "cp", False),
            ("Seen → on target", lambda r: ms(r["s2on"]), "s2on", False),
            ("Time to damage", lambda r: ms(r["ttd"]), "ttd", False),
            ("Time to kill", lambda r: ms(r["ttk"]), "ttk", False),
            ("First-bullet accuracy", lambda r: pc(r["first_acc"]), "first_acc", True),
            ("Head accuracy", lambda r: pc(r["head"]), "head", True),
            ("First bullets while moving", lambda r: pc(r["moving"]), "moving", False),
            ("Flicks overshot", lambda r: pc(r["over"]) + (f' <small>of {r["flicks"]}</small>' if r["flicks"] else ""), None, None),
            ("Flicks stopped short", lambda r: pc(r["under"]), None, None)]
    ok = [r["n"] >= 3 for r in rows]
    head = "".join(f'<th class="num">{mouse.label(r["setting"])}{" <span class=pill>now</span>" if mouse.key(r["setting"]) == cur_k else ""}'
                   f'<small>{r["first"]:%d %b} – {r["last"]:%d %b}</small></th>' for r in rows)
    body = ""
    for lab, f, k, hib in spec:
        best = None
        if k:
            vals = [(r[k], i) for i, r in enumerate(rows) if ok[i] and r[k] is not None]
            if len(vals) >= 2:
                top = (max if hib else min)(v for v, _ in vals)
                tied = [i for v, i in vals if abs(v - top) < 1e-9]
                best = tied[0] if len(tied) == 1 else None          # no gold for a tie
        body += f'<tr><td>{_e(lab)}</td>' + "".join(
            f'<td class="num{" best" if i == best else ""}">{f(r)}</td>' for i, r in enumerate(rows)) + "</tr>"
    note = ('All your analysed matches, grouped by the setting in use when each was played (Settings › Mouse › Setting history). '
            'Gold = best in the row among settings with 3+ matches. Few matches per setting means noise, and other things change '
            'over time too (form, tiredness, teammates): treat a difference as real only when it\'s large and lasts. '
            'Flicks: mostly overshot = probably too high, mostly short = too low; only demos analysed recently have them.')
    table = (f'<div class="tw"><table class="cmp sens-t"><thead><tr><th></th>{head}</tr></thead><tbody>{body}</tbody></table></div>'
             f'<p class="desc">{note}</p>')
    return card("Sensitivity settings compared", table, 12, sub="every setting you've used, all matches")


def _coach_tab(cur, everything=None):
    """Coach: aim style that fits, sensitivity hint, what is clearly holding you back (needs many duels)."""
    from report_html import card
    try:
        import coach
        import flicks
        import mouse as mh
        from analysis import load_duels
        try:
            from check_demo import load_settings
            hist = mh.history(load_settings())
        except Exception:
            hist = []
        now_set = hist[-1] if hist else None
        duels, stats, sens_duels, other_n = [], [], [], 0
        for x in cur:
            if x["path"].name != "stats.json":
                continue
            dd = load_duels(x["path"].parent / "duels.csv")
            if now_set is None or mh.key(mh.at(hist, x["time"])) == mh.key(now_set):
                sens_duels += dd
            else:
                other_n += 1
            duels += dd
            try:
                stats.append(json.loads(x["path"].read_text(encoding="utf-8")))
            except Exception:
                pass
        p = coach.profile(duels, stats)
        try:
            from check_demo import load_settings
            mouse = load_settings()
        except Exception:
            mouse = {}
        if p["n_dec"] < 30:
            return ('<div class="grid">' + card("Coach", '<p class="muted">Needs more matches in this period '
                    f'(30+ decided duels, have {p["n_dec"]}).</p>', 12) + "</div>")
        sty = coach.aim_style(p)
        if sty:
            ev = "".join(f"<li>{_e(x)}</li>" for x in sty["evidence"])
            close = ' <span class="pill">close call</span>' if sty["margin"] < .1 else ""
            style_c = card("Aim style that fits you", f'<div class="co-h">{_e(sty["title"])}{close}</div>'
                           f'<p>{_e(sty["how"])}</p><ul class="plain co-ev">{ev}</ul>'
                           f'<p class="desc">Picked from your own numbers, not the best style in general: play to your '
                           f'strengths, practise your weaknesses. Less suited: {_e(", ".join(sty["work_on"]))}.</p>', 6)
        else:
            style_c = card("Aim style that fits you", '<p class="muted">Needs 60+ decided duels.</p>', 6)
        sn = flicks.sensitivity(sens_duels)
        only = (f'<p class="desc">Only matches at your current setting ({_e(mh.label(now_set))}); '
                f'{other_n} match{"es" if other_n != 1 else ""} at an earlier setting left out.</p>') if other_n else ""
        rows_h = []
        if hist:
            try:
                rows_h = mh.compare(sorted(everything or cur, key=lambda x: x["time"]), hist)
            except Exception:
                rows_h = []
        sens = sens_check_html(sn, mouse, now_set, rows_h, flicks)
        sens_c = card("Sensitivity check", sens + only, 6, sub="from overshoots and undershoots in fights")
        sens_hist = sens_card(everything or cur, hist) if hist else ""
        fs = coach.findings(p)
        if fs:
            items = "".join(f'<li><b>{_e(f["title"])}</b><div class="muted">{_e(f["evidence"])}</div>'
                            f'<p>{_e(f["guide"])}</p><div class="co-d">Practice: {_e(f["drill"])}</div></li>' for f in fs)
            fix = f'<ul class="plain co-list">{items}</ul><p class="desc">{_e(coach.ROUTINE)}</p>'
        else:
            fix = '<p class="muted">Nothing stands out clearly over this period.</p>'
        st_ = "".join(f"<li>{_e(x)}</li>" for x in coach.strengths(p)) or "<li class='muted'>None clear yet.</li>"
        try:
            import pressure
            import pandas as _pd
            from report_html import pressure_card
            cs = []
            for x in cur:
                d = x["path"].parent
                if x["path"].name != "stats.json" or not (d / "replay.json").exists():
                    continue
                mm = json.loads(x["path"].read_text(encoding="utf-8"))
                if (mm.get("analysis_version") or 0) < 5:
                    continue
                cs.append(pressure.counts(mm, load_duels(d / "duels.csv"), _pd.read_csv(d / "shots.csv"),
                                          json.loads((d / "replay.json").read_text(encoding="utf-8"))))
            pr_c = pressure_card(pressure.merge(cs), f"{len(cs)} matches: sprays and duels when it mattered most, vs normal")
        except Exception:
            pr_c = ""
        return ('<div class="grid">' + style_c + sens_c + sens_hist + pr_c
                + card("What's holding you back", fix, 8, sub="only shown when the gap is clear over many duels")
                + card("Strengths", f'<ul class="plain co-ev">{st_}</ul>', 4) + "</div>")
    except Exception as e:
        return '<div class="grid">' + card("Coach", f'<p class="muted">Coach tab failed: {_e(e)}</p>', 12) + "</div>"


def _tactics_tab(cur):
    try:
        import tactics
    except ImportError:
        return None
    try:
        return tactics.progress_tab(cur, _saved_squad())
    except Exception as e:
        from report_html import card
        return '<div class="grid">' + card("Tactics", f'<p class="muted">Tactics tab failed: {_e(e)}</p>', 12) + "</div>"


OFFLINE = False          # --offline: only cached Steam profiles, no lookups
_AVATARS: dict = {}


def _avatar(sid) -> str | None:
    """Steam avatar (data URI) for a squad mate, cached for a week in cache/profile_<id>.json."""
    sid = str(sid or "")
    if not sid.isdigit():
        return None
    if sid not in _AVATARS:
        try:
            from steam_profile import get_profile
            _AVATARS[sid] = get_profile(sid, offline=OFFLINE).get("avatar")
        except Exception:
            _AVATARS[sid] = None
    return _AVATARS[sid]


def _leader(name, label, value, sid=None) -> str:
    """Who-leads tile: Steam avatar (initials if none), the stat first, then who."""
    name = str(name)
    av = _avatar(sid)
    pic = f'<img src="{av}" alt="">' if av else _e(name[:2].upper())
    return (f'<div class="ld"><div class="ld-av">{pic}</div><div class="ld-t">'
            f'<div class="ld-s">{_e(label)} <b>{_e(value)}</b></div><div class="ld-n">{_e(name)}</div></div></div>')


def _squad_tab(cur):
    import squad_progress
    try:
        return squad_progress.squad_tab_switchable(cur, next((x["player"] for x in cur), ""))
    except Exception as e:                     # never lose the whole progress report over this tab
        from report_html import card
        return '<div class="grid">' + card("Squad", f'<p class="muted">Squad tab failed: {_e(e)}</p>', 12) + "</div>"


def buddies_card(cur) -> str:
    """Aim, shooting and utility: you vs each squad mate, averaged over the matches you played together."""
    import buddies
    from report_html import compare_table
    rows = [(json.loads(x["path"].read_text(encoding="utf-8")), x["path"].parent) for x in cur
            if x["path"].name == "stats.json" and x["path"].exists()]
    me, others, together = buddies.period([r for r, _ in rows], [f for _, f in rows])
    keep = {sid: p for sid, p in others.items() if together[sid] >= 2}
    if not keep:
        return ""
    cols = [("me", me)] + sorted(keep.items(), key=lambda kv: -together[kv[0]])
    n_row = ('<tr class="grp-n"><th></th>' + "".join(
        f'<th class="num muted">{"" if sid == "me" else str(together[sid]) + " together"}</th>' for sid, _ in cols) + '</tr>')
    return compare_table(cols, "You vs your squad: aim, shooting, utility", "averaged over the matches you played together",
                         'Each squad mate\'s numbers are averaged over the matches you both played (count under the name); '
                         'yours over every match with at least one of them. Gold = best in the row. Needs 2+ matches together; '
                         'matches analysed before this version need a re-analyse (or full squad reports).', n_row)


LB_PRIOR_N, LB_MIN_N = 10, 5        # leaderboard caps: shrink towards 1.00 by up to 10 matches; rank from up to 5


def lobby_sections(cur) -> str:
    """Leaderboard + you vs your squad (cards only; the Squad tab wraps them)."""
    from report_html import card
    table = lobby_table(cur)
    me = next((p for p in table if p["me"]), None)
    squad = [p for p in table if not p["me"] and p["queued"]]
    if not me:
        return card("Leaderboard", '<p class="muted">No scoreboard data in these reports. '
                    'Use Tools › Analysis › Re-analyse all in the app once so older reports get it.</p>', 12)
    if not squad:
        return card("Leaderboard", '<p class="muted">No matches with your squad in this period. Add the friends you queue '
                    'with under <b>Settings › Your squad</b>; only they appear here.</p>', 12)
    key = "rating3" if all(p.get("rating3") is not None for p in [me] + squad) else "rating2"
    rlab = "3.0≈" if key == "rating3" else "2.0≈"
    # rank on rating shrunk towards average (1.00) by sample size, so 3 lucky matches don't top 60 solid ones
    def games(p):
        return (p["w"] + p["l"]) if p["me"] else p["n"]

    # both scale with the period (your matches in it): a 3-day report has ~10 matches, all time ~100
    mine = max(1, games(me))
    prior_n = max(2, min(LB_PRIOR_N, round(mine * .15)))
    min_n = max(2, min(LB_MIN_N, math.ceil(mine * .1)))

    def ranked(p):
        v = p.get(key)
        return None if v is None else (games(p) * v + prior_n * 1.0) / (games(p) + prior_n)

    board = sorted([me] + squad, key=lambda p: (games(p) < min_n, -(ranked(p) or 0)))
    top = max((p.get(key) or 0) for p in board) or 1
    medal = {0: "🥇", 1: "🥈", 2: "🥉"}

    def f(v, kind="num"):
        if v is None:
            return "—"
        return {"pct": f"{v * 100:.0f}%", "num0": f"{v:.0f}", "swing": f"{v:+.2f}%"}.get(kind, f"{v:.2f}")

    from report_html import rank_badge
    has_cs = any(p.get("cs_rating") for p in board)
    rows = ""
    for i, p in enumerate(board):
        v = p.get(key)
        w = 0 if v is None else max(0, v) / max(top, 1.5) * 100
        together = "—" if p["me"] else f'{p["n"]}'
        wl = f'{p["w"]}–{p["l"]}' if not p["me"] else f'{p["w"]}–{p["l"]}'
        few = games(p) < min_n
        adj = ranked(p)
        rank = "–" if few else medal.get(i, i + 1)
        tip = (f'Ranked on {f(adj)}: Rating {rlab} adjusted for {games(p)} match{"es" if games(p) != 1 else ""}'
               if adj is not None else "")
        rows += (f'<tr class="{"me" if p["me"] else ""}{" few" if few else ""}" title="{_e(tip)}"><td class="n">{rank}</td>'
                 f'<td>{_e(p["name"])}{" <small class=muted>· too few matches to rank</small>" if few else ""}</td>'
                 f'<td class="n">{together}</td><td class="n">{wl}</td><td class="n">{f(p["win"], "pct")}</td>'
                 f'<td class="n">{f(p["kd"])}</td><td class="n">{f(p.get("adr"), "num0")}</td><td class="n">{f(p.get("kast"), "pct")}</td>'
                 f'<td class="n">{f(p.get("swing"), "swing")}</td>'
                 + (f'<td class="n">{f(p.get("rating2"))}</td>' if key == "rating3" else "")
                 + f'<td class="rt"><div class="rbar"><div class="rbar-f {_rc(v)}" style="width:{w:.0f}%"></div>'
                 f'<b>{f(v)}</b></div></td>'
                 + (f'<td class="n">{rank_badge(dict(before=p["cs_rating"], kind="premier"), False) if p.get("cs_rating") else "—"}</td>'
                    if has_cs else "") + '</tr>')
    head = ('<th class="n">#</th><th>Player</th><th class="n">Matches with you</th><th class="n">W–L</th><th class="n">Win %</th>'
            '<th class="n">K/D</th><th class="n">ADR</th><th class="n">KAST</th><th class="n">Swing</th>'
            + ('<th class="n">2.0≈</th>' if key == "rating3" else "") + f'<th>Rating {rlab}</th>'
            + ('<th class="n">CS Rating</th>' if has_cs else ""))
    board_html = (f'<div class="tbl-wrap"><table class="sb lb"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
                  f'<p class="desc" style="margin-top:10px">You and the friends in your squad list (Settings › Your squad). '
                  f'Their numbers are from the matches they played with you; W–L is your team\'s result in those matches. '
                  f'Ranked by Rating {rlab} weighted by matches played: each player\'s average is pulled towards 1.00 as if '
                  f'they had {prior_n} extra average matches, so a few lucky games don\'t outrank a long record. '
                  f'Players with fewer than {min_n} matches are listed but not ranked. Both scale with the period '
                  f'(you played {mine} here). Hover a row for the ranking value.</p>')

    # you vs squad average, metric by metric
    def avg(k):
        vals = [(p.get(k), p["n"]) for p in squad if p.get(k) is not None]
        return sum(v * n for v, n in vals) / sum(n for _, n in vals) if vals else None

    metrics = [(key, f"Rating {rlab}", "num", 2.0, True), ("kd", "K/D", "num", 2.0, True), ("adr", "ADR", "num0", 140, True),
               ("kast", "KAST", "pct", 1.0, True), ("swing", "Round Swing", "swing", None, True),
               ("impact", "Impact (2.0)", "num", 2.0, True), ("win", "Win %", "pct", 1.0, True)]
    comp = ""
    for k, lab, kind, mx, hib in metrics:
        mv, sv = me.get(k), avg(k)
        if mv is None and sv is None:
            continue
        if mx is None:                         # swing: centre at 0
            span = max(abs(mv or 0), abs(sv or 0), 1.0) * 1.2
            bar = lambda v: 0 if v is None else 50 + max(-50, min(50, v / span * 50))
        else:
            bar = lambda v, mx=mx: 0 if v is None else max(0, min(100, v / mx * 100))
        better = None if mv is None or sv is None or abs(mv - sv) < 1e-9 else ((mv > sv) == hib)
        tag = ("" if better is None else '<span class="pill good">ahead</span>' if better and abs(mv - sv) > 1e-9
               else '<span class="pill critical">behind</span>' if not better else "")
        comp += (f'<div class="cmp"><div class="cmp-h"><span>{lab}</span>{tag}</div>'
                 f'<div class="cmp-r"><i>You</i><div class="cmp-t"><div class="cmp-f me" style="width:{bar(mv):.0f}%"></div></div><b>{f(mv, kind)}</b></div>'
                 f'<div class="cmp-r"><i>Squad</i><div class="cmp-t"><div class="cmp-f sq" style="width:{bar(sv):.0f}%"></div></div><b>{f(sv, kind)}</b></div></div>')

    # six Rating 3.0 sub-ratings: you vs squad
    subs = [("kills", "Kills"), ("damage", "Damage"), ("multi", "Multi-kills"), ("swing", "Round Swing"),
            ("survival", "Survival"), ("kast", "KAST")]
    sub_html = ""
    if me.get("sub") and any(p.get("sub") for p in squad):
        for k, lab in subs:
            mv = me["sub"].get(k)
            vals = [(p["sub"][k], p["n"]) for p in squad if p.get("sub") and k in p["sub"]]
            sv = sum(v * n for v, n in vals) / sum(n for _, n in vals) if vals else None
            sub_html += (f'<div class="cmp"><div class="cmp-h"><span>{lab}</span></div>'
                         f'<div class="cmp-r"><i>You</i><div class="cmp-t"><div class="cmp-f me" style="width:{min(100, (mv or 0) / 2 * 100):.0f}%"></div></div><b>{f(mv)}</b></div>'
                         f'<div class="cmp-r"><i>Squad</i><div class="cmp-t"><div class="cmp-f sq" style="width:{min(100, (sv or 0) / 2 * 100):.0f}%"></div></div><b>{f(sv)}</b></div></div>')

    # win rate with each teammate, and who leads each stat
    wr = "".join(
        f'<div class="hb" tabindex="0" data-tip="{_e(p["name"])}: {p["w"]}–{p["l"]} together"><div class="hb-l">{_e(p["name"])}</div>'
        f'<div class="hb-t"><div class="hb-f {"good" if (p["win"] or 0) >= .55 else "bad" if (p["win"] or 0) < .45 else ""}" '
        f'style="width:{(p["win"] or 0) * 100:.0f}%"></div></div><div class="hb-v">{f(p["win"], "pct")} · {p["n"]}</div></div>'
        for p in sorted(squad, key=lambda p: (-(p["win"] or 0), -p["n"])))
    leaders = ""
    for k, lab, kind in [(key, f"Rating {rlab}", "num"), ("adr", "ADR", "num0"), ("kast", "KAST", "pct"),
                         ("swing", "Round Swing", "swing"), ("kd", "K/D", "num")]:
        cand = [p for p in [me] + squad if p.get(k) is not None and games(p) >= min_n]
        if cand:
            b = max(cand, key=lambda p: p[k])
            leaders += _leader("you" if b["me"] else b["name"], lab, f(b[k], kind), b.get("sid"))
    most = max(squad, key=lambda p: p["n"])
    leaders += _leader(most["name"], "Most played with", most["n"], most.get("sid"))

    return (card("Leaderboard", board_html, 12, sub=f"you and {len(squad)} friend{'s' if len(squad) != 1 else ''} from your squad")
            + card("You vs your squad", f'<div class="cmps">{comp}</div>', 6, sub="squad = teammates above, weighted by rounds")
            + (card("Rating 3.0≈ sub-ratings", f'<div class="cmps">{sub_html}</div>', 6, sub="1.00 = average")
               if sub_html else card("Who leads", f'<div class="lead">{leaders}</div>', 6))
            + card("Win rate together", f'<div class="hbars">{wr}</div>', 6, sub="your team's result · matches together")
            + (card("Who leads", f'<div class="lead">{leaders}</div>', 6) if sub_html else ""))



# ----------------------------------------------------------------------------- maps

def _map_label(m):
    return m.replace("de_", "").capitalize() if m and m != "?" else "Unknown map"


def maps_tab(cur):
    """Per map: win rate, results, utility use, and where you kill and die (heatmaps on the radar)."""
    from report_html import card, stat
    by = {}
    for x in cur:
        by.setdefault(x["map"], []).append(x)
    if not by:
        return '<div class="grid">' + card("Maps", '<p class="muted">No matches in this period.</p>', 12) + '</div>'

    def wavg(xs, k):
        v = [(x["m"].get(k), x["m"].get("w_rounds") or 1) for x in xs if x["m"].get(k) is not None]
        return sum(a * w for a, w in v) / sum(w for _, w in v) if v else None

    f = lambda v, kind="num": "—" if v is None else {"pct": f"{v * 100:.0f}%", "num0": f"{v:.0f}",
                                                       "num1": f"{v:.1f}"}.get(kind, f"{v:.2f}")
    use3 = all(x["m"].get("rating3") is not None for x in cur)
    rk = "rating3" if use3 else "rating2"
    stats, rows = {}, []
    draws = any(x["m"]["win"] is None and x["m"].get("rounds_won") is not None for x in cur)
    for mp, xs in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        w = sum(1 for x in xs if x["m"]["win"] == 1)
        l = sum(1 for x in xs if x["m"]["win"] == 0)
        t = len(xs) - w - l
        rw = sum(x["m"].get("rounds_won") or 0 for x in xs)
        rl = sum(x["m"].get("rounds_lost") or 0 for x in xs)
        st = dict(n=len(xs), w=w, l=l, t=t, win=w / (w + l) if w + l else None, rwin=rw / (rw + rl) if rw + rl else None,
                  rating=wavg(xs, rk), kd=wavg(xs, "kd"), adr=wavg(xs, "adr"), util=wavg(xs, "util_pr"), ud=wavg(xs, "ud_pr"))
        fl = [x["util"].get("flash") for x in xs if x.get("util")]
        ft = sum(a["thrown"] for a in fl)
        st["flash_eff"] = sum(a["effective"] for a in fl) / ft if ft else None
        stats[mp] = st
        wc = "good" if (st["win"] or 0) >= .55 else "critical" if st["win"] is not None and st["win"] < .45 else "warning"
        rows.append(f'<tr><td>{_e(_map_label(mp))}</td><td class="n">{st["n"]}</td>'
                    f'<td class="n">{f"{w}–{t}–{l}" if draws else f"{w}–{l}"}</td>'
                    f'<td class="rt"><div class="rbar"><div class="rbar-f {wc}" style="width:{(st["win"] or 0) * 100:.0f}%"></div>'
                    f'<b>{f(st["win"], "pct")}</b></div></td><td class="n">{f(st["rwin"], "pct")}</td>'
                    f'<td class="n b">{f(st["rating"])}</td><td class="n">{f(st["kd"])}</td><td class="n">{f(st["adr"], "num0")}</td>'
                    f'<td class="n">{f(st["util"], "num1")}</td><td class="n">{f(st["ud"], "num1")}</td>'
                    f'<td class="n">{f(st["flash_eff"], "pct")}</td></tr>')
    table_html = ('<div class="tbl-wrap"><table class="sb"><thead><tr><th>Map</th><th class="n">Matches</th><th class="n">' + ("W–D–L" if draws else "W–L") + '</th>'
                  '<th>Win %</th><th class="n">Rounds won</th><th class="n">Rating ' + ("3.0≈" if use3 else "2.0≈") + '</th>'
                  '<th class="n">K/D</th><th class="n">ADR</th><th class="n">Grenades / round</th><th class="n">Utility dmg / round</th>'
                  '<th class="n">Flashes that worked</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')

    # per-map detail: hotspots + utility mix
    try:
        from radar import get_radar
    except Exception:
        get_radar = None
    data, panels, opts = {}, [], []
    for i, (mp, xs) in enumerate(sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))):
        kills = [p[:2] for x in xs for p in (x.get("pos") or {}).get("kills", [])]
        deaths = [p[:2] for x in xs for p in (x.get("pos") or {}).get("deaths", [])]
        util = [list(sp) for x in xs for sp in (x.get("util") or {}).get("spots", [])]
        rad = None
        if get_radar and mp != "?" and (kills or deaths or util):
            try:
                r = get_radar(mp, allow_download=True)
                if r:
                    rad = {k: r[k] for k in ("img", "pos_x", "pos_y", "scale", "width", "height")}
            except Exception:
                rad = None
        data[mp] = dict(radar=rad, kills=kills, deaths=deaths, util=util)
        tot = {k: sum((x.get("util") or {}).get("thrown", {}).get(k, 0) for x in xs) for k in ("flash", "smoke", "he", "molotov")}
        rounds = sum(x["m"].get("w_rounds") or 0 for x in xs) or 1
        side = {}
        for x in xs:
            for sd, b in ((x.get("util") or {}).get("by_side") or {}).items():
                a = side.setdefault(sd, dict(rounds=0, n=0))
                a["rounds"] += b.get("rounds", 0)
                a["n"] += sum(b.get(k, 0) for k in ("flash", "smoke", "he", "molotov"))
        mix = "".join(f'<div class="hb" tabindex="0" data-tip="{lab}: {tot[k]} thrown ({tot[k] / rounds:.2f} per round)">'
                      f'<div class="hb-l">{lab}</div><div class="hb-t"><div class="hb-f ug-{k}" style="width:{min(100, tot[k] / rounds * 100):.0f}%"></div></div>'
                      f'<div class="hb-v">{tot[k] / rounds:.2f}</div></div>'
                      for k, lab in (("flash", "Flashes"), ("smoke", "Smokes"), ("he", "HE grenades"), ("molotov", "Molotovs")))
        st = stats[mp]
        side_txt = " · ".join(f'{sd} {a["n"] / a["rounds"]:.1f}/round' for sd, a in sorted(side.items()) if a["rounds"])
        has_pos = bool(kills or deaths or util)
        panels.append(
            f'<div class="map-panel" data-map="{_e(mp)}" {"" if i == 0 else "hidden"}><div class="map-grid">'
            f'<div><div class="seg-btns" role="group" aria-label="Layer">'
            f'<button type="button" class="on" data-layer="kills">Kills ({len(kills)})</button>'
            f'<button type="button" data-layer="deaths">Deaths ({len(deaths)})</button>'
            f'<button type="button" data-layer="util">Utility ({len(util)})</button></div>'
            + (f'<canvas class="heat" width="1024" height="1024" role="img" aria-label="Hotspots on {_e(_map_label(mp))}"></canvas>'
               if has_pos else '<p class="muted">No positions stored for these matches yet: use Tools › Analysis › Re-analyse all in the app once so older '
                               'reports include where you killed, died and threw grenades.</p>')
            + '<p class="desc">Where you stood at each kill / death, and where your grenades went off. Brighter = more often.</p></div>'
            f'<div><div class="stats">'
            + stat("Win %", f(st["win"], "pct"), f'{st["w"]}–{st["l"]}{"–" + str(st["t"]) if st["t"] else ""} in {st["n"]} matches')
            + stat("Rounds won", f(st["rwin"], "pct"), "all rounds on this map")
            + stat("Rating", f(st["rating"]), "3.0≈" if use3 else "2.0≈")
            + stat("K/D · ADR", f'{f(st["kd"])} · {f(st["adr"], "num0")}', "")
            + '</div><h3 style="margin-top:16px">Utility on this map · grenades per round</h3><div class="hbars">' + mix + '</div>'
            + f'<p class="desc">{_e(side_txt) or "—"} · flashes that blinded an enemy: {f(st["flash_eff"], "pct")} · '
              f'utility damage {f(st["ud"], "num1")} per round</p></div></div></div>')
        opts.append(f'<button type="button" class="{"on" if i == 0 else ""}" data-map="{_e(mp)}">{_e(_map_label(mp))} '
                    f'<small>{len(xs)}</small></button>')

    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    script = """<script id="maps-data" type="application/json">""" + blob + """</script><script>
(() => {
const D = JSON.parse(document.getElementById('maps-data').textContent);
const css = n => getComputedStyle(document.querySelector('.viz-root')).getPropertyValue(n).trim();
const UC = {flash: '#f5e27a', smoke: '#aebfd0', he: css('--critical'), molotov: css('--series-2')};
const imgs = {};
function tf(md, cv) {
  if (md.radar) { const k = md.radar.width / 1024;
    return [md.radar.width, md.radar.height, (x, y) => [(x - md.radar.pos_x) / md.radar.scale * k, (md.radar.pos_y - y) / md.radar.scale * k]]; }
  const pts = [...md.kills, ...md.deaths, ...md.util.map(u => [u[1], u[2]])];
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const span = Math.max(x1 - x0, y1 - y0, 500) * 1.15, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  return [1024, 1024, (x, y) => [(x - cx) / span * 1024 + 512, (cy - y) / span * 1024 + 512]];
}
function draw(panel) {
  const mp = panel.dataset.map, md = D[mp], cv = panel.querySelector('canvas.heat'); if (!cv || !md) return;
  const layer = panel.querySelector('.seg-btns .on').dataset.layer;
  const [w, h, P] = tf(md, cv); cv.width = w; cv.height = h; const c = cv.getContext('2d'), K = w / 1024;
  c.fillStyle = '#0c1624'; c.fillRect(0, 0, w, h);
  const go = () => {
    if (md.radar && imgs[mp]) { c.globalAlpha = 0.75; c.drawImage(imgs[mp], 0, 0, w, h); c.globalAlpha = 1; }
    const pts = layer === 'util' ? md.util.map(u => [u[1], u[2], u[0]]) : (layer === 'kills' ? md.kills : md.deaths);
    const col = layer === 'kills' ? [53, 173, 189] : [231, 102, 36];
    c.globalCompositeOperation = 'lighter';
    pts.forEach(p => { const [x, y] = P(p[0], p[1]), r = 46 * K;
      const g = c.createRadialGradient(x, y, 0, x, y, r);
      const rgb = layer === 'util' ? (p[2] === 'flash' ? [245, 226, 122] : p[2] === 'smoke' ? [174, 191, 208] : p[2] === 'he' ? [220, 60, 61] : [231, 102, 36]) : col;
      g.addColorStop(0, `rgba(${rgb},0.55)`); g.addColorStop(1, `rgba(${rgb},0)`);
      c.fillStyle = g; c.beginPath(); c.arc(x, y, r, 0, 7); c.fill(); });
    c.globalCompositeOperation = 'source-over';
    pts.forEach(p => { const [x, y] = P(p[0], p[1]);
      c.beginPath(); c.arc(x, y, 4.5 * K, 0, 7); c.fillStyle = layer === 'util' ? (UC[p[2]] || '#fff') : `rgb(${col})`;
      c.strokeStyle = '#0c1624'; c.lineWidth = 1.5 * K; c.fill(); c.stroke(); });
  };
  if (md.radar && !imgs[mp]) { const im = new Image(); im.onload = () => { imgs[mp] = im; draw(panel); }; im.src = md.radar.img; }
  go();
}
document.querySelectorAll('.map-panel').forEach(p => {
  p.querySelectorAll('.seg-btns button').forEach(b => b.onclick = () => {
    p.querySelectorAll('.seg-btns button').forEach(x => x.classList.toggle('on', x === b)); draw(p); });
});
const pick = document.querySelectorAll('.map-pick button');
pick.forEach(b => b.onclick = () => { pick.forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.map-panel').forEach(p => { p.hidden = p.dataset.map !== b.dataset.map; if (!p.hidden) draw(p); }); });
const first = document.querySelector('.map-panel:not([hidden])'); if (first) draw(first);
document.querySelectorAll('nav.tabs [role=tab]').forEach(t => t.addEventListener('click', () => {
  if (t.dataset.tab === 'maps') { const p = document.querySelector('.map-panel:not([hidden])'); if (p) draw(p); } }));
})();
</script>"""
    return ('<div class="grid">' + card("Maps in this period", table_html, 12, sub="win rate, results and utility per map")
            + card("Map detail", f'<div class="map-pick">{"".join(opts)}</div>' + "".join(panels), 12,
                   sub="pick a map · hotspots of your kills, deaths and grenades")
            + '</div>' + script)


def render(title, period_txt, prev_txt, cur, prev, profile, player_name, everything=None):
    from report_html import BARS_CSS, CSS, JS, card, gauge, stat, SHARED_CSS, CMP_CSS
    from premier import CSS as PREMIER_CSS
    from sides import CSS as SIDES_CSS
    from layers import CSS as LAYERS_CSS
    from plays import CSS as PLAYS_CSS
    from pro_compare import CSS as PRO_CSS, tab as pro_tab
    from pro_positions import CSS as PP_CSS
    rows = compare(cur, prev)
    by = {r["key"]: r for r in rows}
    better = [r for r in rows if r["status"] == "better"]
    worse = [r for r in rows if r["status"] == "worse"]
    rec = recurring(cur)
    meta = {k: (label, kind, hib) for k, label, _, hib, kind, *_ in METRICS}

    def delta_line(k):
        r = by[k]
        if r["prev"] is None:
            return '<div class="mini">no earlier matches to compare</div>'
        return f'<div class="mini">before {fmt(r["prev"], r["kind"])} · {fdelta(r["cur"], r["prev"], r["kind"])}</div>' + chip(r["status"])

    # ---------- overview
    rkey = "rating3" if by["rating3"]["cur"] is not None else "rating2"
    rt, hs, mv = by[rkey], by["on_shot"], by["moving"]
    g_rating = gauge(rt["cur"], 0.4, 1.8, [(0.4, 0.85, "critical", "Below average"), (0.85, 1.15, "neutral", "Average"),
                                            (1.15, 1.8, "good", "Above average")],
                     fmt(rt["cur"], "num"), "avg Rating 3.0≈" if rkey == "rating3" else "avg Rating 2.0≈",
                     ticks=(0.4, 0.85, 1.15, 1.8), size=260, gold=rt["cur"] is not None and rt["cur"] >= 1.30)
    if rkey == "rating3" and by["rating2"]["cur"] is not None:
        g_rating += f'<div class="mini">Rating 2.0≈ {fmt(by["rating2"]["cur"], "num")} · Swing {fmt(by["swing"]["cur"], "swing")}</div>'
    g_hes = gauge(hs["cur"], 0, 400, [(0, 120, "good", "Decisive"), (120, 200, "warning", "Hesitant"),
                                      (200, 400, "critical", "Severe hesitation")],
                  fmt(hs["cur"], "ms"), "on target → shot", ticks=(0, 120, 200, 400), size=250,
                  gold=hs["cur"] is not None and hs["cur"] <= 60)
    g_mv = gauge(mv["cur"], 0, 1, [(0, .15, "good", "Stopped before shooting"), (.15, .3, "warning", "Sometimes moving"),
                                   (.3, 1, "critical", "Often moving")],
                 fmt(mv["cur"], "pct"), "shot while moving", ticks=(0, .15, .3, 1), size=250,
                 tick_fmt=lambda v: f"{v * 100:.0f}%", gold=mv["cur"] is not None and mv["cur"] <= .05)

    focus = [lab for lab, h, n in rec if h / n >= 0.5][:3]
    focus += [r["label"] for r in worse if r["label"] not in focus][: max(0, 3 - len(focus))]
    focus_html = ("<ol class='focus'>" + "".join(f"<li><span>{i}</span>{_e(f)}</li>" for i, f in enumerate(focus, 1)) + "</ol>") \
        if focus else '<p class="muted">Nothing stands out. Keep the routine.</p>'

    def lst(items, cls, ic):
        if not items:
            return '<p class="muted">None.</p>'
        return "<ul class='tend one'>" + "".join(
            f'<li class="st {cls}"><span class="ic" aria-hidden="true">{ic}</span><span class="tl">{_e(r["group"])}</span>'
            f'<span class="tx"><b>{_e(r["label"])}</b> {fmt(r["prev"], r["kind"])} → {fmt(r["cur"], r["kind"])}</span></li>'
            for r in items) + "</ul>"

    urows = [r for r in rows if r["group"] == "Utility" and (r["cur"] is not None or r["prev"] is not None)]
    util_html = ('<div class="tbl-wrap"><table><thead><tr><th>Utility</th><th class="n">Before</th><th class="n">Now</th>'
                 '<th class="n">Change</th><th></th></tr></thead><tbody>' + "".join(
                     f'<tr><td>{_e(r["label"])}</td><td class="n">{fmt(r["prev"], r["kind"])}</td>'
                     f'<td class="n b">{fmt(r["cur"], r["kind"])}</td>'
                     f'<td class="n">{fdelta(r["cur"], r["prev"], r["kind"]) if r["cur"] is not None and r["prev"] is not None else "—"}</td>'
                     f'<td>{chip(r["status"])}</td></tr>' for r in urows)
                 + '</tbody></table></div><p class="desc">Matches checked before the utility update have no utility data; '
                   'use Tools › Analysis › Re-analyse all in the app once to include them.</p>') if urows else \
        '<p class="muted">No utility data yet: use Tools › Analysis › Re-analyse all in the app so your reports include it.</p>'
    rec_html = ('<div class="hbars">' + "".join(
        f'<div class="hb" tabindex="0" data-tip="{_e(lab)}: flagged in {h} of {n} matches"><div class="hb-l">{_e(lab)}</div>'
        f'<div class="hb-t"><div class="hb-f {"bad" if h / n >= .5 else "alt"}" style="width:{h / n * 100:.0f}%"></div></div>'
        f'<div class="hb-v">{h} of {n}</div></div>' for lab, h, n in rec) + "</div>") \
        if rec else '<p class="muted">No recurring problems flagged.</p>'

    from premier import card as premier_card
    from sides import card as sides_card

    def plays_tab(c):
        try:
            import plays
            return plays.progress_tab(c, card) or '<p class="muted">Not enough matches with a 2D replay in this period.</p>'
        except Exception as e:
            return f'<p class="muted">Suggested plays unavailable: {_e(str(e))}</p>'

    def layers_card(c, p, card_fn):
        try:
            import layers
            return layers.progress_card(c, p, card_fn)
        except Exception:
            return ""
    overview = ('<div class="grid">'
                + (premier_card(cur) or "")
                + (sides_card(cur, prev, card) or "")
                + layers_card(cur, prev, card)
                + card("Rating", g_rating + delta_line(rkey), 4, cls="center")
                + card("Trigger discipline", g_hes + delta_line("on_shot"), 4, cls="center")
                + card("Counter-strafing", g_mv + delta_line("moving"), 4, cls="center")
                + card("Focus next", focus_html, 4, sub="recurring first, then biggest drops")
                + card("Recurring problems", rec_html, 8, sub="how many matches flagged each problem")
                + card("Utility progress", util_html, 12, sub="this period vs the one before")
                + card("Improved", lst(better, "good", "▲"), 6)
                + card("Got worse", lst(worse, "critical", "▼"), 6)
                + '</div>')

    # ---------- trends
    trend_cards = ""
    from report_html import sec
    for gname, gsub, keys in TREND_GROUPS:
        cards_ = ""
        for k in keys:
            if k not in by or not any(x["m"].get(k) is not None for x in cur):
                continue
            lab, kind, hib = meta[k]
            r = by[k]
            cards_ += (f'<section class="card s4 tcard"><header><h2>{_e(lab)}</h2></header><div class="cb">'
                       f'<div class="tnow"><b>{fmt(r["cur"], kind)}</b>{chip(r["status"])}'
                       f'<span class="muted small">{("before " + fmt(r["prev"], kind)) if r["prev"] is not None else ""}</span></div>'
                       f'{sparkline(cur, k, kind, hib)}</div></section>')
        if cards_:
            trend_cards += sec(gname, gsub) + cards_
    trends = (f'<div class="grid">{trend_cards}</div><p class="foot">One bar per match, drawn from the dotted reference line: '
              f'green = on the good side of it, red = on the bad side, brighter = further away. The gold line is the '
              f'average of the last 3 matches. Hover a bar for the date, map and value.</p>')

    # ---------- all metrics
    star = ' <span class="muted" title="small sample">*</span>'
    groups = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r)
    mcards = ""
    for g, rs in groups.items():
        body = "".join(
            f'<tr><td>{_e(r["label"])}{star if r["thin"] else ""}</td><td class="n">{fmt(r["prev"], r["kind"])}</td>'
            f'<td class="n b">{fmt(r["cur"], r["kind"])}</td><td class="n">{fdelta(r["cur"], r["prev"], r["kind"])}</td>'
            f'<td>{chip(r["status"])}</td></tr>' for r in rs)
        mcards += card(g, f'<table><thead><tr><th>Metric</th><th class="n">Before</th><th class="n">This period</th>'
                          f'<th class="n">Change</th><th></th></tr></thead><tbody>{body}</tbody></table>', 6)
    metrics = (f'<div class="grid">{mcards}</div><p class="foot">Period values are weighted averages across matches (by shots, duels or rounds '
               'as fits the metric); timings average each match\'s median. "Steady" = within normal match-to-match noise. '
               '* = small sample this period.</p>')

    # ---------- matches
    def res(x):
        w = x["m"]["win"]
        return '<span class="pill good">W</span>' if w == 1 else '<span class="pill critical">L</span>' if w == 0 else '<span class="pill neutral">T</span>'
    mrows = "".join(
        f'<tr><td>{x["time"]:%d %b %H:%M}</td><td>{_e(x["map"])}</td><td>{res(x)}</td>'
        f'<td class="n b {_r3c(x["m"]["rating3"])}">{fmt(x["m"]["rating3"], "num")}</td><td class="n">{fmt(x["m"]["rating2"], "num")}</td>'
        f'<td class="n">{fmt(x["m"]["kd"], "num")}</td>'
        f'<td class="n">{fmt(x["m"]["adr"], "num0")}</td><td class="n">{fmt(x["m"]["spotted_acc"], "pct")}</td>'
        f'<td class="n">{fmt(x["m"]["on_shot"], "ms")}</td><td class="n">{x["m"]["freezes"] if x["m"]["freezes"] is not None else "—"}</td>'
        f'<td>{"<a href=" + chr(34) + _e(Path("..") / x["path"].parent.name / "report.html") + chr(34) + ">open report →</a>" if x["path"].name == "stats.json" else ""}</td></tr>'
        for x in reversed(cur))
    matches_tab = ('<div class="grid">' + card("Matches in this period", f'<table><thead><tr><th>Played</th><th>Map</th><th>Result</th>'
                   f'<th class="n">3.0≈</th><th class="n">2.0≈</th><th class="n">K/D</th><th class="n">ADR</th><th class="n">Spotted acc</th>'
                   f'<th class="n">Hesitation</th><th class="n">Freezes</th><th></th></tr></thead><tbody>{mrows}</tbody></table>', 12)
                   + '</div>')

    tabs = [("overview", "Overview", overview), ("trends", "Trends", trends), ("metrics", "All metrics", metrics),
            ("maps", "Maps", maps_tab(cur)), ("squad", "Squad", _squad_tab(cur)), ("tactics", "Tactics", _tactics_tab(cur)), ("coach", "Coach", _coach_tab(cur, everything or cur + prev)), ("plays", "Suggested plays", plays_tab(cur)),
            ("pro", "Pro", pro_tab(cur, card)),
            ("matches", "Matches", matches_tab)]
    tabs = [x for x in tabs if x[2] is not None]
    nav = "".join(f'<button role="tab" type="button" data-tab="{k}" aria-selected="{"true" if i == 0 else "false"}">{lab}</button>'
                  for i, (k, lab, _) in enumerate(tabs))
    panels = "".join(f'<div class="panel" role="tabpanel" id="tab-{k}" {"" if i == 0 else "hidden"}>{b}</div>'
                     for i, (k, _, b) in enumerate(tabs))

    prof = profile or {}
    display = prof.get("name") or player_name
    avatar = (f'<img src="{prof["avatar"]}" alt="">' if prof.get("avatar")
              else f'<span class="initials">{_e(display[:2].upper())}</span>')
    level = f'<span class="lvl" title="Steam level">{_e(prof["level"])}</span>' if prof.get("level") is not None else ""
    loc = f'<span class="loc">{_e(prof["location"])}</span>' if prof.get("location") else ""
    w = sum(1 for x in cur if x["m"]["win"] == 1)
    l = sum(1 for x in cur if x["m"]["win"] == 0)
    d_ = sum(1 for x in cur if x["m"]["win"] is None and x["m"].get("rounds_won") is not None)

    prem = [x for x in cur if x["m"].get("cs_rating")]
    premier_hero = ""
    if prem:
        from report_html import rank_badge
        last = prem[-1]["m"]["cs_rating"]                    # after the latest match in the period
        ch = last - (prem[0]["m"].get("cs_before") or last)    # vs going into the first one
        premier_hero = (f'<span title="After your {prem[-1]["time"]:%d %b %H:%M} match"><b>'
                        f'{rank_badge(dict(before=last, kind="premier"), False)}</b>CS Rating '
                        f'<i class="{"up" if ch > 0 else "down" if ch < 0 else ""}" style="font-style:normal">{ch:+,}</i></span>')
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#0a1220">
<title>{_e(display)} · progress · {_e(title)}</title><style>{CSS}{EXTRA_CSS}{SHARED_CSS}{BARS_CSS}{CMP_CSS}{PREMIER_CSS}{SIDES_CSS}{LAYERS_CSS}{PLAYS_CSS}{PRO_CSS}{PP_CSS}</style></head>
<body><div class="viz-root"><div class="stars" aria-hidden="true"></div><div class="wrap">
<header class="hero"><div class="av">{avatar}</div>
<div class="who"><h1>{_e(display)} {level}</h1>{loc}
<div class="meta">Progress report · {_e(period_txt)}<br>compared with {_e(prev_txt)} ({len(prev)} matches)</div></div>
<div class="hero-r"><div class="hero-k">
{premier_hero}<span><b>{len(cur)}</b>matches</span><span><b>{f"{w}–{d_}–{l}" if d_ else f"{w}–{l}"}</b>{"won–drawn–lost" if d_ else "won–lost"}</span>
<span><b class="up">{len(better)}</b>improved</span><span><b class="down">{len(worse)}</b>worse</span></div></div>
</header>
<nav class="tabs" role="tablist">{nav}</nav>
{panels}
</div><div id="tip" role="tooltip"></div></div>
<script>{JS}</script></body></html>"""


EXTRA_CSS = r"""
.co-h{font-size:18px;font-weight:600;color:#fff;margin:0 0 8px}
.co-ev li{margin:4px 0;color:var(--text-secondary)} .co-list li{margin-bottom:16px} .co-list p{margin:6px 0 4px}
.co-d{font-size:12.5px;color:#7fd1c7}
.co-try{background:rgba(127,209,199,.08);border-left:3px solid #7fd1c7;border-radius:6px;padding:10px 12px;margin:10px 0}
.co-st{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:12px 0}
.co-st div{background:rgba(255,255,255,.04);border-radius:10px;padding:12px 14px}
.co-st b{display:block;font-size:24px;color:#fff;font-weight:600} .co-st span{font-size:12px;color:var(--text-secondary)}
.lead{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;text-align:left}
.ld{display:flex;gap:12px;align-items:center;background:var(--panel-2);padding:10px 12px;min-width:0}
.ld-av{width:42px;height:42px;flex:none;display:grid;place-items:center;background:linear-gradient(135deg,#f2c14e,#b8862c);color:#1a1206;font-weight:800;font-size:15px}
.ld-t{min-width:0} .ld-av img{width:100%;height:100%;object-fit:cover;display:block}
.ld-s{display:flex;align-items:baseline;gap:8px;font-size:14px;font-weight:600;color:#e6eef4}
.ld-s b{color:var(--gold);font-weight:700;font-size:21px;line-height:1.1;font-variant-numeric:tabular-nums}
.ld-n{font-size:13px;color:var(--text-secondary);margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
@media(max-width:700px){.lead{grid-template-columns:1fr}}
.mini{margin-top:4px;text-align:center} .center .pill{margin-top:6px}
ol.focus{list-style:none;margin:0;padding:0;display:grid;gap:10px}
ol.focus li{display:flex;gap:12px;align-items:center;background:var(--panel-2);padding:10px 12px;border-radius:4px;color:#fff;font-size:14px}
ol.focus span{flex:none;width:26px;height:26px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:13px;
background:linear-gradient(135deg,#f3d27a,#b8862c);color:#1a1205}
ul.tend.one{grid-template-columns:1fr} .st b{color:#fff;font-weight:500}
.hb-f.bad{background:var(--critical)} .hb{grid-template-columns:200px 1fr 70px}
.tcard .cb{padding:12px 16px 14px} .tnow{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px}
.tnow b{font-size:26px;font-weight:600;color:#fff} .tnow .pill{margin:0}
.spark{width:100%;height:auto;display:block;overflow:visible}
.spark .grid{stroke:rgba(255,255,255,.07)} .spark .bl{stroke:#c8d2dc;stroke-width:1.4;stroke-dasharray:4 4}
.spark .yl{fill:var(--text-secondary);font-size:10.5px;text-anchor:end} .spark .yl.b{fill:#e8eef3;font-weight:600}
.spark .xl{fill:var(--text-secondary);font-size:10.5px} .spark .hit{fill:transparent;outline:none}
.spark .hit:hover,.spark .hit:focus{fill:rgba(255,255,255,.06)}
.spark .avg{fill:none;stroke:#f3d27a;stroke-width:1.8;stroke-linejoin:round;opacity:.9;pointer-events:none}
.good-t{color:#5fe07a}.warning-t{color:#ffcd52}.critical-t{color:#ff8a8a}.neutral-t{color:#fff}
.kpis.four{grid-template-columns:repeat(4,1fr);gap:8px} .kpis.four .kpi-v{font-size:24px} .kpis.four .kpi-l{font-size:12px}
.bm-bar{display:flex;align-items:center;gap:8px;margin:0 0 14px;flex-wrap:wrap} .bm-bar span{color:var(--text-secondary);font-size:13px;margin-right:4px}
.bm-b{font:inherit;font-size:13px;padding:6px 14px;border-radius:999px;border:1px solid var(--border);background:rgba(255,255,255,.04);color:var(--text-secondary);cursor:pointer}
.bm-b[aria-pressed=true]{background:linear-gradient(90deg,#1f9fb0,#2a6fd6);color:#fff;border-color:transparent}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:12px} .two h4{margin:0 0 6px;font-size:13px;color:var(--text-secondary);font-weight:500}
.two ul.tend{grid-template-columns:1fr}
.sec{grid-column:1/-1;margin:18px 0 0;font-size:20px;font-weight:600;color:#fff}
.spark-k{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:11px;color:var(--text-secondary);margin-top:2px}
.spark-k span{display:inline-flex;align-items:center;gap:5px}
.spark-k .bl-k{width:14px;border-top:1.5px dashed #c8d2dc} .spark-k .av-k{width:14px;border-top:2px solid #f3d27a}
.spark-empty{color:var(--text-secondary);font-size:12px;padding:30px 0}
td.b{color:#fff;font-weight:500} .hero-k b.up{color:#5fe07a} .hero-k b.down{color:#ff8a8a}
@media(max-width:1200px){.tcard{grid-column:span 6}}
.cmps{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px 22px}
.cmp-h{display:flex;justify-content:space-between;align-items:center;color:#fff;font-size:13px;margin-bottom:6px}
.cmp-h .pill{margin:0;font-size:10.5px;padding:1px 7px}
.cmp-r{display:grid;grid-template-columns:46px 1fr 58px;align-items:center;gap:8px;margin:3px 0;font-size:12px}
.cmp-r i{font-style:normal;color:var(--text-secondary)} .cmp-r b{color:#fff;font-weight:500;text-align:right}
.cmp-t{height:8px;background:rgba(255,255,255,.06);border-radius:4px;overflow:hidden}
.cmp-f{height:100%;border-radius:4px} .cmp-f.me{background:linear-gradient(90deg,#f3d27a,#b8862c)} .cmp-f.sq{background:var(--series-1)}
.hb-f.good{background:var(--good)} td.r-good{color:var(--good)} td.r-gold{color:var(--gold)} td.r-gold::after{content:" ★";font-size:.75em}
table.lb td:first-child{width:40px} table.lb tr.few td{opacity:.6} table.lb tr.few td small{opacity:1}
.tbl-wrap{overflow-x:auto}
.map-pick{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px}
.map-pick button,.seg-btns button{font:inherit;font-size:13.5px;padding:6px 12px;border-radius:6px;border:1px solid var(--border);
background:var(--panel-2);color:var(--text-secondary);cursor:pointer} .map-pick button small{opacity:.7;margin-left:4px}
.map-pick button.on,.seg-btns button.on{background:var(--series-1);border-color:var(--series-1);color:#06141a;font-weight:600}
.seg-btns{display:flex;gap:6px;margin-bottom:10px}
.map-grid{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:24px} @media(max-width:1000px){.map-grid{grid-template-columns:1fr}}
canvas.heat{width:100%;height:auto;border-radius:8px;border:1px solid var(--border);display:block;max-width:640px}
.hb-f.ug-flash{background:#f5e27a} .hb-f.ug-smoke{background:#aebfd0} .hb-f.ug-he{background:var(--critical)} .hb-f.ug-molotov{background:var(--series-2)}
.rbar-f.warning{background:var(--warning)}
"""


# ----------------------------------------------------------------------------- main

PAGE_VERSION = 1                       # bump when the progress page changes; saved reports rebuild at app start


def _version():
    from report_html import RENDER_VERSION
    return [RENDER_VERSION, PAGE_VERSION]


def build(path: Path, player, a, b, label, offline=False, matches=None, made=None) -> bool:
    """Write a progress report for [a, b) and a sidecar with its period, so it can be rebuilt later."""
    global OFFLINE
    OFFLINE = offline
    matches = matches if matches is not None else load_matches(player)
    cur = [x for x in matches if a <= x["time"] < b]
    if not cur:
        return False
    span = b - a
    prev = [] if label == "all time" else [x for x in matches if a - span <= x["time"] < a]
    prev_txt = "everything before" if label == "all time" else f"the previous {span.days or 1} days"
    profile = {}
    try:
        from check_demo import steam_api_key
        from steam_profile import get_profile
        profile = get_profile(cur[-1]["player"], api_key=steam_api_key(), offline=offline)
    except Exception:
        pass
    page = render(label, f"{label} ({cur[0]['time']:%d %b} – {cur[-1]['time']:%d %b %Y})", prev_txt,
                  cur, prev, profile, cur[-1]["name"], everything=matches)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(page, encoding="utf-8")
    tmp.replace(path)
    path.with_suffix(".json").write_text(json.dumps(dict(version=_version(), player=str(player), label=label, a=a.isoformat(),
                                                         b=b.isoformat(), made=made or dt.datetime.now().timestamp())),
                                         encoding="utf-8")
    return True


def _legacy_period(p: Path):
    """Period of a report saved before sidecars: from its file name and when it was written."""
    m = re.match(r"progress_(\d{4}-\d{2}-\d{2})_(.+)$", p.stem)
    if not m:
        return None
    made = dt.datetime.fromtimestamp(p.stat().st_mtime)
    slug = m.group(2)
    if slug == "all-time":
        return dt.datetime(2000, 1, 1), made + dt.timedelta(minutes=1), "all time"
    x = re.fullmatch(r"last-(day|week|month|(\d+)-days)", slug)
    if x:
        days = {"day": 1, "week": 7, "month": 30}.get(x.group(1)) or int(x.group(2))
        return made - dt.timedelta(days=days), made + dt.timedelta(minutes=1), {1: "last day", 7: "last week", 30: "last month"}.get(days, f"last {days} days")
    x = re.fullmatch(r"(\d{2})-([a-z]{3})-(\d{4})-(\d{2})-([a-z]{3})-(\d{4})", slug)
    if x:
        a = dt.datetime.strptime(f"{x.group(1)} {x.group(2)} {x.group(3)}", "%d %b %Y")
        b = dt.datetime.strptime(f"{x.group(4)} {x.group(5)} {x.group(6)}", "%d %b %Y") + dt.timedelta(days=1)
        return a, b, f"{a:%d %b %Y} – {(b - dt.timedelta(days=1)):%d %b %Y}"
    return None


def stale_reports(results: Path | None = None) -> list[Path]:
    d = (results or RESULTS) / "_progress"
    out = []
    for p in sorted(d.glob("progress_*.html")) if d.exists() else []:
        try:
            meta = json.loads(p.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = None
        if not meta or meta.get("version") != _version():
            out.append(p)
    return out


def rebuild(p: Path, player=None) -> bool:
    """Rebuild one saved progress report for the same period (offline)."""
    try:
        meta = json.loads(p.with_suffix(".json").read_text(encoding="utf-8"))
        a, b, label = dt.datetime.fromisoformat(meta["a"]), dt.datetime.fromisoformat(meta["b"]), meta["label"]
        player, made = meta.get("player") or player, meta.get("made")
    except (OSError, ValueError, KeyError):
        lp = _legacy_period(p)
        if not lp:
            return False
        a, b, label = lp
        made = p.stat().st_mtime
    if not player:
        from check_demo import load_settings
        player = load_settings().get("player")
    if label == "all time":
        ms = load_matches(player)
        a = min((x["time"] for x in ms), default=a)
        return build(p, player, a, b, label, offline=True, matches=ms, made=made)
    return build(p, player, a, b, label, offline=True, made=made)


def choose_period(args, matches):
    now = dt.datetime.now()
    if args.all:
        return matches[0]["time"], now + dt.timedelta(minutes=1), "all time"
    if args.date_from:
        a = dt.datetime.fromisoformat(args.date_from)
        b = dt.datetime.fromisoformat(args.date_to) + dt.timedelta(days=1) if args.date_to else now + dt.timedelta(minutes=1)
        return a, b, f"{a:%d %b %Y} – {(b - dt.timedelta(days=1)):%d %b %Y}"
    days = args.days
    if days is None:
        opts = [(7, "last 7 days"), (14, "last 2 weeks"), (30, "last month"), (90, "last 3 months"), (None, "all time")]
        print("\nProgress report period:")
        for i, (d, lab) in enumerate(opts, 1):
            n = sum(1 for x in matches if d is None or x["time"] >= now - dt.timedelta(days=d))
            print(f"  {i}. {lab:<15} ({n} matches)")
        print("  6. custom dates")
        ans = input("Choose (Enter = 1): ").strip() or "1"
        if ans == "6":
            a = dt.datetime.fromisoformat(input("From (YYYY-MM-DD): ").strip())
            b_in = input("To (YYYY-MM-DD, Enter = today): ").strip()
            b = dt.datetime.fromisoformat(b_in) + dt.timedelta(days=1) if b_in else now + dt.timedelta(minutes=1)
            return a, b, f"{a:%d %b %Y} – {(b - dt.timedelta(days=1)):%d %b %Y}"
        d, lab = opts[max(0, min(len(opts) - 1, int(ans) - 1))]
        if d is None:
            return matches[0]["time"], now + dt.timedelta(minutes=1), "all time"
        days = d
    name = {1: "last day", 7: "last week", 30: "last month"}.get(days, f"last {days} days")
    return now - dt.timedelta(days=days), now + dt.timedelta(minutes=1), name


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int)
    ap.add_argument("--from", dest="date_from", help="YYYY-MM-DD")
    ap.add_argument("--to", dest="date_to", help="YYYY-MM-DD (inclusive)")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--player", help="SteamID64 or name (default: saved player)")
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()

    from check_demo import load_settings, save_settings, steam_api_key
    cfg = load_settings()
    player = args.player or cfg.get("player")
    if not player:
        player = input("Your SteamID64 or in-game name (saved for next time): ").strip()
        cfg["player"] = player
        save_settings(cfg)

    try:
        from match_time import fix_dates
        n = fix_dates(verbose=False)
        if n:
            print(f"(corrected the match date of {n} report(s))")
    except Exception as e:
        print(f"(could not check match dates: {e})")
    matches = load_matches(player)
    if not matches:
        print(f"No analysed matches for '{player}' in {RESULTS.resolve()}. Analyse some demos first (app or scripts/check.bat).")
        return
    a, b, label = choose_period(args, matches)
    cur = [x for x in matches if a <= x["time"] < b]
    span = b - a
    prev = [x for x in matches if a - span <= x["time"] < a]
    prev_txt = "everything before" if label == "all time" else f"the previous {span.days or 1} days"
    if label == "all time":
        prev = []
    if not cur:
        print(f"No matches in {label}. Latest analysed match: {matches[-1]['time']:%d %b %Y}.")
        return

    out = RESULTS / "_progress"
    path = out / f"progress_{dt.date.today():%Y-%m-%d}_{re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')}.html"
    build(path, player, a, b, label, offline=args.offline, matches=matches)

    rows = compare(cur, prev)
    print(f"\n{len(cur)} matches in {label}, compared with {len(prev)} before.")
    for st, lab in (("better", "improved"), ("worse", "worse")):
        items = [r for r in rows if r["status"] == st]
        if items:
            print(f"  {lab}: " + ", ".join(f'{r["label"]} ({fmt(r["prev"], r["kind"])} -> {fmt(r["cur"], r["kind"])})' for r in items))
    print(f"\nreport: {path.resolve()}")
    if not args.no_open:
        webbrowser.open(path.resolve().as_uri())


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
