"""Render one match as a tabbed, full-width dashboard (theme taken from a space-style Steam profile)."""
from __future__ import annotations

import html
import json
import math
import statistics
from pathlib import Path

from analysis import weapon_name
from report_replay import REPLAY_CSS, replay_section
from units import far, metres

OUTCOME = {"kill": "you got the kill", "died": "you died", "traded_damage": "both took damage", "none": "no damage"}
WCLASS = {"rifle": "Rifles", "smg": "SMGs", "pistol": "Pistols", "sniper": "Snipers", "shotgun": "Shotguns",
          "heavy": "Machine guns", "lmg": "Machine guns", "other": "Other"}
STATUS = {"bad": ("Problem", "critical", "!"), "warn": ("Watch", "warning", "▲"), "good": ("Strength", "good", "✓"),
          "star": ("Standout", "gold", "★")}
SEV_ORDER = {"bad": 0, "warn": 1, "star": 2, "good": 3}


# ----------------------------------------------------------------------------- small helpers

def _e(v) -> str:
    return html.escape(str(v))


def pct(v, digits=0):
    return "—" if v is None else f"{v * 100:.{digits}f}%"


def ms(st, key="median"):
    return "—" if not st else f"{st[key]:.0f} ms"


def num(v, fmt="{:.2f}"):
    return "—" if v is None else fmt.format(v)


def table(headers, rows, cls="", num_cols=()):
    th = "".join(f'<th class="{"n" if i in num_cols else ""}">{_e(h)}</th>' for i, h in enumerate(headers))
    tr = "".join("<tr>" + "".join(f'<td class="{"n" if i in num_cols else ""}">{c}</td>' for i, c in enumerate(r)) + "</tr>"
                 for r in rows)
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


def card(title, body, span=4, sub="", cls=""):
    s = f'<small>{_e(sub)}</small>' if sub else ""
    return (f'<section class="card s{span} {cls}"><header><h2>{_e(title)}</h2>{s}</header>'
            f'<div class="cb">{body}</div></section>')


def stat(label, value, sub="", hint="", cls=""):
    t = f' title="{_e(hint)}"' if hint else ""
    return (f'<div class="stat {cls}"{t}><div class="sl">{_e(label)}</div><div class="sv">{_e(value)}</div>'
            f'<div class="ss">{_e(sub)}</div></div>')


def spread_stat(label, st, sub, top):
    """Median, plus where the middle half of duels fall (25th–75th percentile) on a shared 0–top ms scale."""
    if not st:
        return stat(label, "—", sub)
    lo, hi, med = st.get("p25"), st.get("p75"), st["median"]
    rng = ""
    if lo is not None and hi is not None:
        x = lambda v: min(100.0, max(0.0, v / top * 100))
        rng = (f'<div class="sp" title="Middle half of duels: {lo:.0f}–{hi:.0f} ms. Narrow = consistent.">'
               f'<i style="left:{x(lo):.1f}%;width:{max(1.5, x(hi) - x(lo)):.1f}%"></i><b style="left:{x(med):.1f}%"></b></div>'
               f'<div class="sp-t">most {lo:.0f}–{hi:.0f} ms</div>')
    return (f'<div class="stat"><div class="sl">{_e(label)}</div><div class="sv">{med:.0f} ms</div>{rng}'
            f'<div class="ss">{_e(sub)} · {st["n"]} duels</div></div>')


# ----------------------------------------------------------------------------- SVG visuals

START, SWEEP = 150.0, 240.0          # arc starts bottom-left, runs clockwise over the top


def _polar(cx, cy, r, t):
    a = math.radians(START + SWEEP * t)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def _arc(cx, cy, r, t0, t1):
    x0, y0 = _polar(cx, cy, r, t0)
    x1, y1 = _polar(cx, cy, r, t1)
    large = 1 if SWEEP * (t1 - t0) > 180 else 0
    return f"M{x0:.2f},{y0:.2f} A{r},{r} 0 {large} 1 {x1:.2f},{y1:.2f}"


_gid = iter(range(1, 10 ** 9))


def gauge(value, lo, hi, zones, value_txt, caption, ticks=(), size=240, unit="", tick_fmt=None, gold=False):
    """Minimal arc gauge. zones = [(from, to, status-class, label)]; the fill takes the colour of
    the zone the value falls in, the thin outer band hints where each zone lies."""
    cx, cy, r, sw = 100, 96, 74, 12
    norm = lambda v: max(0.0, min(1.0, (v - lo) / (hi - lo)))
    track = (f'<path d="{_arc(cx, cy, r, 0, 1)}" class="g-track" stroke-width="{sw}"/>'
             f'<path d="{_arc(cx, cy, r + sw / 2 + 2.5, 0, 1)}" class="g-frame"/>'
             f'<path d="{_arc(cx, cy, r - sw / 2 - 2.5, 0, 1)}" class="g-frame"/>')
    band = "".join(f'<path d="{_arc(cx, cy, r + 13, norm(a) + .006, norm(b) - .006)}" class="g-band {c}"><title>{_e(lab)}</title></path>'
                   for a, b, c, lab in zones)
    cur = None
    if value is not None:
        cur = next(((c, lab) for a, b, c, lab in zones if a <= value <= b), None) or \
            ((zones[-1][2], zones[-1][3]) if value > zones[-1][1] else (zones[0][2], zones[0][3]))
    fill = ""
    if value is not None and norm(value) > 0.003:
        gid = f"gg{next(_gid)}"
        (sx, sy), (ex, ey) = _polar(cx, cy, r, 0), _polar(cx, cy, r, norm(value))
        fill = (f'<defs><linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}">'
                f'<stop offset="0" class="g-s0"/><stop offset="1" class="g-s1"/></linearGradient></defs>'
                f'<path d="{_arc(cx, cy, r, 0, norm(value))}" class="g-fill" style="stroke:url(#{gid})" stroke-width="{sw}"/>'
                f'<path d="{_arc(cx, cy, r + sw / 2 - 1, 0, norm(value))}" class="g-edge"/>')
        (n0x, n0y), (n1x, n1y) = _polar(cx, cy, r - sw / 2 - 5, norm(value)), _polar(cx, cy, r + sw / 2 + 5, norm(value))
        fill += f'<line x1="{n0x:.2f}" y1="{n0y:.2f}" x2="{n1x:.2f}" y2="{n1y:.2f}" class="g-needle"/>'
    marks = ""
    for a, b, c, lab in zones[1:]:
        x0, y0 = _polar(cx, cy, r - sw / 2 - 2, norm(a))
        x1, y1 = _polar(cx, cy, r + sw / 2 + 2, norm(a))
        marks += f'<line x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" class="g-mark"/>'
    labels = ""
    for tv in ticks:
        t = norm(tv)
        lab = tick_fmt(tv) if tick_fmt else f"{tv}{unit}"
        if t <= .001 or t >= .999:
            x, y = _polar(cx, cy, r, t)
            labels += f'<text x="{x:.1f}" y="{y + 20:.1f}" class="g-tick">{_e(lab)}</text>'
        else:
            x, y = _polar(cx, cy, r + 26, t)
            labels += f'<text x="{x:.1f}" y="{y:.1f}" class="g-tick">{_e(lab)}</text>'
    centre = (f'<text x="{cx}" y="{cy + 6}" class="g-num">{_e(value_txt)}</text>'
              f'<text x="{cx}" y="{cy + 28}" class="g-sub">{_e(caption)}</text>')
    pill = f'<div class="pill {cur[0]}">{_e(cur[1])}</div>' if cur else ""
    if gold and cur:
        pill = f'<div class="pill gold">★ Outstanding</div>'
    tone = "gold" if gold and cur else cur[0] if cur else "neutral"
    return (f'<div class="gauge {tone}" style="max-width:{size}px"><svg viewBox="0 -8 200 176" role="img" '
            f'aria-label="{_e(caption)}: {_e(value_txt)}{", " + _e(cur[1]) if cur else ""}">'
            f'{band}{track}{fill}{marks}{labels}{centre}</svg>{pill}</div>')


def star(v, thr, higher=True) -> bool:
    """Outstanding (gold) rather than just good. Used sparingly: well beyond the 'good' guide value."""
    return v is not None and (v >= thr if higher else v <= thr)


def grade(v, good, ok, higher=True):
    """Status class against rough matchmaking guide values (green good, amber average, red needs work)."""
    if v is None:
        return "neutral"
    if not higher:
        return "good" if v <= good else "warning" if v <= ok else "critical"
    return "good" if v >= good else "warning" if v >= ok else "critical"


GUIDE_NOTE = ('<p class="desc guide"><span><i class="lg good"></i>good</span><span><i class="lg warning"></i>average</span>'
              '<span><i class="lg critical"></i>needs work</span><span>· rough guide values for matchmaking, not hard rules</span></p>')


def ring(frac, label, sub="", size=104, hint="", cls="neutral"):
    r, sw = 38, 9
    c = 2 * math.pi * r
    f = 0 if frac is None else max(0.0, min(1.0, frac))
    t = f' title="{_e(hint)}"' if hint else ""
    return (f'<div class="ring"{t}><svg viewBox="0 0 100 100" width="{size}" height="{size}" role="img" aria-label="{_e(label)} {pct(frac)}">'
            f'<circle cx="50" cy="50" r="{r}" class="r-track {cls}" stroke-width="{sw}"/>'
            f'<circle cx="50" cy="50" r="{r + sw / 2 + 2}" class="r-frame {cls}"/><circle cx="50" cy="50" r="{r - sw / 2 - 2}" class="r-frame {cls}"/>'
            f'<circle cx="50" cy="50" r="{r}" class="r-val {cls}" stroke-width="{sw}" stroke-dasharray="{f * c:.1f} {c:.1f}" '
            f'transform="rotate(-90 50 50)"/>'
            f'<circle cx="50" cy="50" r="{r + sw / 2 - 1}" class="r-edge {cls}" stroke-dasharray="{f * 2 * math.pi * (r + sw / 2 - 1):.1f} 999" '
            f'transform="rotate(-90 50 50)"/>'
            f'<line x1="50" y1="{50 - r - sw / 2:.1f}" x2="50" y2="{50 - r + sw / 2:.1f}" class="r-zero {cls}"/>'
            f'<text x="50" y="55" class="r-txt">{pct(frac)}</text></svg>'
            f'<div class="r-lab">{_e(label)}</div><div class="r-sub">{_e(sub)}</div></div>')


def hbars(rows, max_v=1.0, fmt_fn=pct):
    """rows: (label, value, right_text, extra_class)"""
    out = []
    for lab, v, txt, cls in rows:
        w = 0 if v is None else max(0.0, min(1.0, v / max_v)) * 100
        out.append(f'<div class="hb" tabindex="0" data-tip="{_e(lab)}: {_e(txt)}"><div class="hb-l">{_e(lab)}</div>'
                   f'<div class="hb-t"><div class="hb-f {cls}" style="width:{w:.1f}%"></div></div>'
                   f'<div class="hb-v">{_e(txt)}</div></div>')
    return '<div class="hbars">' + "".join(out) + "</div>"


def metric_bars(rows, max_v=1.0):
    """rows: (label, value, right_text, status_class, guide_value or None, tooltip).
    Bars take the status colour; a thin tick marks the guide value."""
    out = []
    for lab, v, txt, cls, ref, tip in rows:
        w = 0 if v is None else max(0.0, min(1.0, v / max_v)) * 100
        mark = (f'<i class="mb-ref" style="left:{min(100, ref / max_v * 100):.1f}%" title="guide: {pct(ref)}"></i>'
                if ref is not None else "")
        out.append(f'<div class="hb mb" tabindex="0" data-tip="{_e(tip or (lab + ": " + txt))}"><div class="hb-l">{_e(lab)}</div>'
                   f'<div class="hb-t"><div class="hb-f {cls}" style="width:{w:.1f}%"></div>{mark}</div>'
                   f'<div class="hb-v">{_e(txt)}</div></div>')
    return '<div class="hbars">' + "".join(out) + "</div>"


def kpi(value_txt, label, cls="neutral", status="", sub=""):
    """Big number with a status pill: the dial-free way to show one headline value."""
    pill = f'<span class="pill {cls}">{_e(status)}</span>' if status else ""
    return (f'<div class="kpi"><div class="kpi-v {cls}">{_e(value_txt)}</div><div class="kpi-l">{_e(label)}</div>'
            f'{pill}<div class="kpi-s">{_e(sub)}</div></div>')


def stack_bar(parts, total_label="", fmt=str):
    """parts: (label, count, css class). One horizontal 100% bar with a legend."""
    tot = sum(c for _, c, _ in parts) or 1
    segs = "".join(f'<div class="sbar-s {c}" style="flex:{n} 0 0" tabindex="0" data-tip="{_e(l)}: {fmt(n)} ({n / tot * 100:.0f}%)">'
                   f'{fmt(n) if n / tot > .08 else ""}</div>' for l, n, c in parts if n)
    leg = "".join(f'<span><i class="lg {c}"></i>{_e(l)} {fmt(n)}</span>' for l, n, c in parts)
    return (f'<div class="sbar">{segs or "<div class=sbar-s>—</div>"}</div>'
            f'<div class="legend">{leg}{("<span>" + _e(total_label) + "</span>") if total_label else ""}</div>')


def utility_strip(per_round):
    """One column per round with a square per grenade (flash / HE / smoke / fire)."""
    if not per_round:
        return '<p class="muted">No round data.</p>'
    cells, prev = [], None
    for r in per_round:
        if prev and r["side"] != prev:
            cells.append('<div class="rs-half" aria-hidden="true"></div>')
        prev = r["side"]
        res = "w" if r["won"] else "l" if r["won"] is False else "u"
        sq = "".join(f'<i class="ug {k}"></i>' * r[k] for k in ("flash", "smoke", "he", "molotov"))
        n = sum(r[k] for k in ("flash", "smoke", "he", "molotov"))
        tip = (f'Round {r["round"]} ({r["side"]}, {"won" if r["won"] else "lost" if r["won"] is False else "?"}): '
               + (", ".join(f'{r[k]} {lab}' for k, lab in (("flash", "flash"), ("smoke", "smoke"), ("he", "HE"),
                                                          ("molotov", "molotov")) if r[k]) or "no utility"))
        if r.get("unused"):
            tip += f' · killed with ${r["unused"]} of grenades unthrown'
        cells.append(f'<div class="rs us {res}{" dry" if not n else ""}" tabindex="0" data-tip="{_e(tip)}">'
                     f'<div class="rs-n">{r["round"]}</div><div class="ugs">{sq or "–"}</div>'
                     + (f'<div class="uu">${r["unused"]}</div>' if r.get("unused") else "") + '</div>')
    return ('<div class="rstrip">' + "".join(cells) + '</div><div class="legend">'
            '<span><i class="ug flash"></i>flash</span><span><i class="ug smoke"></i>smoke</span>'
            '<span><i class="ug he"></i>HE</span><span><i class="ug molotov"></i>molotov / incendiary</span>'
            '<span><i class="lg rw"></i>round won</span><span><i class="lg rl"></i>round lost</span>'
            '<span class="uu-l">$ = grenades unthrown when you were killed</span><span>gap = side switch</span></div>')


def columns(items, height=170, max_v=None, fmt_fn=pct, axis_fmt=lambda g: f"{g * 100:.0f}%", note=""):
    """items: (x label, value, tooltip, extra_class)"""
    data = [v for _, v, _, _ in items if v is not None]
    if not data:
        return '<p class="muted">Not enough data.</p>'
    top = max_v or max(data) * 1.1 or 1
    step = _nice_step(top)
    grid = "".join(f'<div class="gl" style="bottom:{g / top * 100:.1f}%"><span>{_e(axis_fmt(g))}</span></div>'
                   for g in [i * step for i in range(int(top / step) + 1)])
    bars = "".join(
        f'<div class="col" tabindex="0" data-tip="{_e(tip)}"><div class="bar {cls}" style="height:{(v or 0) / top * 100:.1f}%"></div>'
        f'<div class="xl">{_e(x)}</div></div>' for x, v, tip, cls in items)
    return (f'<div class="chart"><div class="plot" style="height:{height}px">{grid}{bars}</div>'
            + (f'<div class="axis-note">{_e(note)}</div>' if note else "") + "</div>")


def _nice_step(top):
    raw = top / 4
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    for m in (1, 2, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


TIMELINE_KEYS = (("On target", "seen_to_on_ms"), ("First shot", "seen_to_shot_ms"),
                 ("First damage", "seen_to_damage_ms"), ("Kill", "seen_to_kill_ms"))


def won_duels(duels) -> list:
    """Clean duels you won where every step happened in order. Medians over one set of duels stay in order
    (separate medians over different duels don't: fast one-tap kills vs long fights you only damaged)."""
    from analysis import clean
    out = []
    for d in clean(duels):
        v = [getattr(d, k, None) for _, k in TIMELINE_KEYS]
        if d.outcome == "kill" and all(x is not None and x == x and x >= 0 for x in v) and v == sorted(v):
            out.append(d)
    return out


def reaction_pipeline(duels):
    """Segmented timeline of a typical won duel: seen -> on target -> first shot -> first damage -> kill."""
    won = won_duels(duels)
    if len(won) < 3:
        return f'<p class="muted">Not enough duels you won with every step recorded ({len(won)}) to draw a timeline.</p>'
    pts = [("Enemy seen", 0)] + [(lab, float(statistics.median([getattr(d, k) for d in won]))) for lab, k in TIMELINE_KEYS]
    end = max(v for _, v in pts) or 1                 # the bar is the whole duel: ends at the kill
    segs, prev = "", 0
    names = ["aim", "trigger", "hit", "finish"]
    for i, (lab, v) in enumerate(pts[1:]):
        w = max(0, v - prev) / end * 100
        segs += (f'<div class="seg s{i}" style="width:{w:.2f}%" tabindex="0" '
                 f'data-tip="{_e(pts[i][0])} → {_e(lab)}: {v - prev:.0f} ms"><span>{v - prev:.0f}</span></div>')
        prev = v
    marks = "".join(f'<div class="pm{" up" if i % 2 else ""}{" first" if i == 0 else ""}{" last" if i == len(pts) - 1 else ""}" '
                    f'style="left:{v / end * 100:.2f}%"><i></i><b>{_e(lab)}</b><em>{v:.0f} ms</em></div>'
                    for i, (lab, v) in enumerate(pts))
    legend = "".join(f'<span><i class="lg s{i}"></i>{n}</span>' for i, n in enumerate(
        ["seen → on target", "on target → shot (hesitation)", "shot → damage", "damage → kill"][:len(pts) - 1]))
    return f'<div class="pipe"><div class="pipe-marks up-row">{marks}</div><div class="pipe-bar">{segs}</div><div class="pipe-marks">{marks}</div></div><div class="legend">{legend}</div>'


def crosshair_target(cp):
    pts = (cp or {}).get("points") or []
    S, C, scale = 300, 150, 12.0          # 12 px per degree, outer ring 10°
    rings = "".join(f'<circle cx="{C}" cy="{C}" r="{d * scale}" class="t-ring"/><text x="{C + d * scale + 3}" y="{C - 3}" class="t-lab">{d}°</text>'
                    for d in (2, 5, 10))
    dots = ""
    for p in pts:
        x = max(-12, min(12, p["x"]))
        y = max(-12, min(12, p["y"]))
        cls = {"kill": "k", "died": "d"}.get(p["o"], "n")
        dots += (f'<circle cx="{C - x * scale:.1f}" cy="{C + y * scale:.1f}" r="5" class="t-dot {cls}" tabindex="0" '
                 f'data-tip="{_e(p["o"])} · {abs(p["x"]):.1f}° {"left" if p["x"] > 0 else "right"}, '
                 f'{abs(p["y"]):.1f}° {"low" if p["y"] > 0 else "high"} · tick {p["t"]}"/>')
    return (f'<div class="target"><svg viewBox="0 0 {S} {S}" role="img" aria-label="Crosshair position relative to the enemy head at first sight">'
            f'<line x1="0" y1="{C}" x2="{S}" y2="{C}" class="t-axis"/><line x1="{C}" y1="0" x2="{C}" y2="{S}" class="t-axis"/>'
            f'{rings}<circle cx="{C}" cy="{C}" r="7" class="t-head"/>{dots}'
            f'<text x="{C}" y="14" class="t-dir">crosshair too high</text><text x="{C}" y="{S - 6}" class="t-dir">too low</text></svg>'
            f'<div class="legend"><span><i class="lg dot head"></i>enemy head</span><span><i class="lg dot k"></i>you won</span>'
            f'<span><i class="lg dot d"></i>you died</span><span><i class="lg dot n"></i>no kill</span></div></div>')


def round_strip(per_round):
    if not per_round:
        return '<p class="muted">No round data.</p>'
    cells = []
    prev_side = None
    for r in per_round:
        if prev_side and r["side"] != prev_side:
            cells.append('<div class="rs-half" aria-hidden="true"></div>')
        prev_side = r["side"]
        res = "w" if r["won"] else "l" if r["won"] is False else "u"
        kills = "●" * min(r["kills"], 5)
        tip = (f'Round {r["round"]} ({r["side"]}): {"won" if r["won"] else "lost" if r["won"] is False else "?"} · '
               f'{r["kills"]}K {r["assists"]}A · {r["damage"]:.0f} dmg · {"died" + (" (traded)" if r["traded"] else "") if r["died"] else "survived"}')
        cells.append(f'<div class="rs {res}{" star" if r["kills"] >= 3 else ""}" tabindex="0" data-tip="{_e(tip)}"><div class="rs-n">{r["round"]}</div>'
                     f'<div class="rs-k">{kills or "&nbsp;"}</div><div class="rs-d">{"✕" if r["died"] else "&nbsp;"}</div></div>')
    return ('<div class="rstrip">' + "".join(cells) + '</div><div class="legend"><span><i class="lg rw"></i>round won</span>'
            '<span><i class="lg rl"></i>round lost</span><span>● your kills</span><span>✕ you died</span>'
            '<span>gap = side switch</span></div>')


# ----------------------------------------------------------------------------- sections

def _rcls(v):
    return "good" if v >= 1.15 else "critical" if v < 0.85 else "neutral"


SUB_LABELS = [("kills", "Kills", "25%"), ("damage", "Damage", "15%"), ("multi", "Multi-kills", "4%"),
              ("swing", "Round Swing", "33%"), ("survival", "Survival", "15%"), ("kast", "KAST", "8%")]


PREMIER_TIERS = [(30000, "gold"), (25000, "red"), (20000, "pink"), (15000, "purple"), (10000, "blue"),
                 (5000, "lblue"), (0, "grey")]
SKILL_GROUPS = ["", "Silver I", "Silver II", "Silver III", "Silver IV", "Silver Elite", "Silver Elite Master", "Gold Nova I",
                "Gold Nova II", "Gold Nova III", "Gold Nova Master", "Master Guardian I", "Master Guardian II",
                "Master Guardian Elite", "Distinguished Master Guardian", "Legendary Eagle", "Legendary Eagle Master",
                "Supreme Master First Class", "The Global Elite"]


def rank_badge(r: dict | None, show_delta=True) -> str:
    """Premier CS Rating in its tier colour (or the competitive skill group), with the change this match."""
    if not r or not r.get("before"):
        return '<span class="muted">—</span>'
    if r.get("kind") == "premier":
        v = r.get("after") or r["before"]
        tier = next(c for lo, c in PREMIER_TIERS if v >= lo)
        txt = f'<span class="cs-r {tier}">{v:,}</span>'
    else:
        v = r.get("after") or r["before"]
        txt = f'<span class="cs-sg">{_e(SKILL_GROUPS[v] if 0 < v < len(SKILL_GROUPS) else v)}</span>'
    d = r.get("delta")
    if show_delta and d:
        txt += f' <span class="{"pos" if d > 0 else "neg"} small">{d:+,}</span>'
    return txt


def scoreboard_html(m, main=False):
    sb = m.get("scoreboard") or []
    if not sb:
        return '<p class="muted">No scoreboard data.</p>'
    r3p = (m.get("rating3") or {}).get("players") or {}
    has3 = any(str(x["steamid"]) in r3p for x in sb)
    key = (lambda x: (r3p.get(str(x["steamid"])) or {}).get("rating3", x["rating2"])) if has3 else (lambda x: x["rating2"])
    my_team = next((x["team"] for x in sb if x["me"]), None)
    ranks = m.get("ranks") or {}
    mvp = max(sb, key=key)["steamid"] if sb else None
    top = max(key(x) for x in sb) or 1
    reps = {**(((m.get("squad") or {}).get("reports")) or {}), **(m.get("player_reports") or {})} if main else {}

    def rep_cell(x):
        if not main:
            return ""
        sid = str(x["steamid"])
        if x["me"]:
            return '<td></td>'
        if sid in reps:
            return f'<td class="sb-ic"><a class="sb-rep" href="{_e(reps[sid])}" title="Open {_e(x["name"])}\'s report" aria-label="Open report">{SB_ICO["open"]}</a></td>'
        try:
            from player_report import report_path
            url = report_path(m, sid)
        except Exception:
            return '<td></td>'
        return (f'<td class="sb-ic"><button class="sb-gen" type="button" data-sid="{_e(sid)}" data-url="{_e(url)}" data-name="{_e(x["name"])}" '
                f'aria-label="Make report" disabled title="Open this page from the app to make player reports">{SB_ICO["make"]}</button></td>')

    out = ""
    for team, label in ((my_team, "Your team"), (5 - my_team if my_team in (2, 3) else None, "Opponents")):
        rows = sorted([x for x in sb if x["team"] == team], key=lambda x: -key(x))
        if not rows:
            continue
        body = ""
        for x in rows:
            v = key(x)
            w = max(0, v) / max(top, 1.5) * 100
            r3 = r3p.get(str(x["steamid"])) or {}
            extra = (f'<td class="n">{r3["swing_pct"]:+.1f}%</td><td class="n">{x["rating2"]:.2f}</td>' if has3 else "")
            kdr = x["kills"] / x["deaths"] if x["deaths"] else float(x["kills"])
            diff = x["kills"] - x["deaths"]
            mark = ' <span class="gold" title="Highest rating in the match">★ MVP</span>' if x["steamid"] == mvp else ""
            body += (f'<tr class="{"me" if x["me"] else ""}"><td>{_e(x["name"])}{mark}</td><td class="n">{x["kills"]}</td>'
                     f'<td class="n">{x["deaths"]}</td><td class="n">{x["assists"]}</td>'
                     f'<td class="n {"pos" if diff > 0 else "neg" if diff < 0 else ""}">{diff:+d}</td>'
                     f'<td class="n kdr {grade(kdr, 1.15, .9)}">{kdr:.2f}</td><td class="n">{x["adr"]:.0f}</td>'
                     f'<td class="n">{x["kast"] * 100:.0f}%</td><td class="n">{x["impact"]:.2f}</td>{extra}'
                     + f'<td class="rt"><div class="rbar"><div class="rbar-f {"gold" if v >= 1.30 else _rcls(v)}" style="width:{w:.0f}%"></div>'
                     f'<b>{v:.2f}</b></div></td>'
                     + (f'<td class="n">{rank_badge(ranks.get(str(x["steamid"])))}</td>' if ranks else "") + rep_cell(x) + '</tr>')
        side = "T" if team == 2 else "CT"
        head3 = '<th class="n">Swing</th><th class="n">2.0≈</th><th>Rating 3.0≈</th>' if has3 else "<th>Rating 2.0≈</th>"
        out += (f'<h3>{label} <span class="muted small">ended on {side}</span></h3>'
                f'<table class="sb"><thead><tr><th>Player</th><th class="n">K</th><th class="n">D</th><th class="n">A</th>'
                f'<th class="n">+/−</th><th class="n">K/D</th>'
                f'<th class="n">ADR</th><th class="n">KAST</th><th class="n">Impact</th>{head3}'
                + ('<th class="n">CS Rating</th>' if ranks else "") + ('<th class="sb-ic" title="Player report"></th>' if main else "") + '</tr></thead>'
                f'<tbody>{body}</tbody></table>')
    note = ('Rating 3.0≈ is our estimate of HLTV Rating 3.0 (HLTV\'s published weights, calibrated on pro matches); '
            'Swing is the average change in round-win chance a player caused per round. Rating 2.0≈ is the community '
            'approximation of the old rating. Green ≥ 1.15, red &lt; 0.85.' if has3 else
            'Rating 2.0≈ is the community reverse-engineered approximation of HLTV Rating 2.0 (HLTV doesn\'t publish its '
            'formula). Green ≥ 1.15, red &lt; 0.85.')
    if main:
        note += (' The report icon at the end of a row builds the full report for that player from this match\'s demo (about a minute, shown in the '
                 'app\'s console); it opens from here afterwards and isn\'t counted in your progress reports.')
    return out + f'<p class="desc" style="margin-top:12px">{note}</p>' + (SB_JS if main else "")


SB_ICO = {'make': '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 1.75H4.5a1 1 0 0 0-1 1v10.5a1 1 0 0 0 1 1h7a1 1 0 0 0 1-1V5.25z"/><path d="M9 1.75v3.5h3.5M8 7.5v4M6 9.5h4"/></svg>', 'open': '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 1.75H4.5a1 1 0 0 0-1 1v10.5a1 1 0 0 0 1 1h7a1 1 0 0 0 1-1V5.25z"/><path d="M9 1.75v3.5h3.5M6 8.5h4M6 11h4"/></svg>', 'busy': '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2a6 6 0 1 0 6 6" class="sb-spin"/></svg>', 'retry': '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M13.5 8a5.5 5.5 0 1 1-1.6-3.9M13.5 2.5v2.75h-2.75"/></svg>'}


SB_JS = """<style>
.sb td.sb-ic,.sb th.sb-ic{width:28px;padding-left:4px;padding-right:4px;text-align:center}
.sb-gen,.sb-rep{display:inline-grid;place-items:center;width:26px;height:24px;padding:0;border-radius:6px;border:1px solid #2b3a4d;
background:#142131;color:#9fb6cc;cursor:pointer;vertical-align:middle}
.sb-rep{color:#57cbde;border-color:#2a5563}
.sb-gen:hover:not(:disabled),.sb-rep:hover{border-color:#57cbde;color:#fff}
.sb-gen:disabled{opacity:.4;cursor:default}.sb-gen.busy{opacity:1;cursor:progress;border-color:#c9a227;color:#e8cf7a}
.sb-gen.err{border-color:#d9534f;color:#f19c99}
.sb-spin{transform-origin:8px 8px;animation:sbspin .9s linear infinite}@keyframes sbspin{to{transform:rotate(360deg)}}
</style><script>(function(){
const I=__ICO__, A=window.DC_APP, bs=[...document.querySelectorAll('.sb-gen')];
if(!A)return;
const folder=decodeURIComponent(location.pathname.split('/').slice(-2)[0]);
bs.forEach(b=>{
  if(!A.demo){b.title="The demo for this match is gone, so new player reports can't be made";return;}
  b.disabled=false;b.title='Make '+b.dataset.name+'\\'s report from this demo';
  b.onclick=async()=>{
    b.disabled=true;b.classList.remove('err');b.classList.add('busy');b.innerHTML=I.busy;b.title='Starting…';
    let r;try{r=await fetch('/api/run',{method:'POST',headers:{'X-Token':A.token,'Content-Type':'application/json'},
      body:JSON.stringify({action:'player_report',folder:folder,player:b.dataset.sid})});r=await r.json();}catch(e){r={ok:false,error:e.message};}
    if(!r.ok){b.classList.remove('busy');b.classList.add('err');b.disabled=false;b.innerHTML=I.retry;b.title=(r.error||'Failed')+' (click to retry)';return;}
    b.title='Running in the app; this takes about a minute';
    const t0=Date.now();
    const poll=async()=>{
      try{const x=await fetch(b.dataset.url,{cache:'no-store'});
        if(x.ok){const a=document.createElement('a');a.className='sb-rep';a.href=b.dataset.url;a.innerHTML=I.open;a.title='Open '+b.dataset.name+'\\'s report';b.replaceWith(a);return;}}catch(e){}
      if(Date.now()-t0>15*60e3){b.classList.remove('busy');b.classList.add('err');b.disabled=false;b.innerHTML=I.retry;
        b.title='No report yet: check the app console (click to retry)';return;}
      setTimeout(poll,3000);};
    setTimeout(poll,4000);};
});})();</script>""".replace("__ICO__", json.dumps(SB_ICO))


def rating3_cards(m):
    """Overview card: the six Rating 3.0≈ sub-ratings."""
    r3m = m.get("rating3") or {}
    me = r3m.get("me")
    if not me:
        return ""
    bars = hbars([(f"{lab} · {w}", me["sub"].get(k), f'{me["sub"].get(k, 0):.2f}', _rcls(me["sub"].get(k, 1)))
                  for k, lab, w in SUB_LABELS], max_v=2.0)
    cal = (f'calibrated on {r3m.get("player_maps")} pro player-maps' if r3m.get("calibrated")
           else "not calibrated yet (default parameters)")
    return card("Rating 3.0≈ breakdown", bars + f'<p class="desc">1.00 = average. Percentages are HLTV\'s weights. '
                f'Round Swing {me["swing_pct"]:+.2f}% per round. Estimate {_e(cal)}.</p>', 7, sub="six sub-ratings")


def utility_overview(m, span=5):
    """Short utility summary for the Overview tab."""
    ut = m.get("utility") or {}
    if "flash" not in ut:
        return card("Utility", '<p class="muted">Re-run this demo for the utility summary.</p>', span)
    f, ec = ut["flash"], ut.get("economy") or {}
    body = (stack_bar([("blinded an enemy", f["effective"], "good"), ("only teammates", f["team_only"], "critical"),
                       ("blinded nobody", f["nobody"], "neutral")], f'{f["thrown"]} flashes') if f["thrown"] else
            '<p class="muted">No flashes thrown.</p>')
    body += ('<div class="stats" style="margin-top:12px">'
             + stat("Grenades / round", f'{ut["per_round_avg"]:.1f}', f'{ut["total"]} thrown')
             + stat("Utility damage", f'{ut["utility_damage"]:.0f}', f'{ut["ud_per_round"]:.1f} per round')
             + stat("Kills on flashed", f["flash_kills"], f'{f["enemies_blinded"]} enemies flashed')
             + (stat("Unthrown at death", f'${ec["unused_value"]:,}', f'{ec["deaths_with_unused"]} of {ec["deaths"]} deaths')
                if ec else stat("Team flashes", f["mates_blinded"], "teammates blinded 1 s+"))
             + '</div><p class="desc"><a href="#utility" onclick="showTab(\'utility\');return false">Full breakdown and map on the Utility tab →</a></p>')
    return card("Utility", body, span, sub="what your grenades did")


def clutch_standout(cl) -> bool:
    """3+ clutches won, or any 1v3 or harder won."""
    won = [c for c in cl or [] if c.get("won")]
    return len(won) >= 3 or any(c["vs"] >= 3 for c in won)


def clutch_list(cl) -> str:
    """Every clutch as a pill (round, 1vN, won/lost); 1v3+ wins in gold."""
    if not cl:
        return '<p class="muted cl-none">No clutches (last alive against 1+).</p>'
    won = sum(c["won"] for c in cl)
    head = (f'<div class="cl-h"><b class="{"gold" if clutch_standout(cl) else "good" if won else ""}">{won}/{len(cl)}</b>'
            f'<span>clutches won{" ★" if clutch_standout(cl) else ""}</span></div>')
    pills = "".join(
        f'<span class="pill {"gold" if c["won"] and c["vs"] >= 3 else "good" if c["won"] else "neutral"}" '
        f'title="Round {c["round"]}: last alive against {c["vs"]}">R{c["round"]} · 1v{c["vs"]} {"won" if c["won"] else "lost"}</span>'
        for c in sorted(cl, key=lambda c: (not c["won"], -c["vs"], c["round"])))
    return head + f'<div class="cl-pills">{pills}</div>'


def highlights(m, replay=None):
    """One row of headline numbers on the Overview."""
    rx, ut, ef = m["reaction"], m.get("utility") or {}, m.get("efficiency") or {}
    ttk, ttd = (rx.get("seen_to_kill_ms") or {}).get("median"), (rx.get("seen_to_damage_ms") or {}).get("median")
    f = ut.get("flash") or {}
    items = [
        kpi(ms(rx.get("seen_to_kill_ms")), "time to kill",
            "gold" if star(ttk, 250, False) else grade(ttk, 500, 750, higher=False), "", "enemy seen → dead (median)"),
        kpi(ms(rx.get("seen_to_damage_ms")), "time to damage",
            "gold" if star(ttd, 180, False) else grade(ttd, 350, 500, higher=False), "", "enemy seen → first hit"),
        kpi(str(f.get("enemies_blinded", ut.get("enemies_flashed", "—"))), "enemies flashed",
            "gold" if star(f.get("enemies_blinded"), 15) else grade(f.get("effective_rate"), .55, .35) if f else "neutral",
            "", "blinded 1 s or more"),
        kpi(str(f.get("flash_kills", "—")), "kills on flashed enemies",
            "gold" if star(f.get("flash_kills"), 5) else "good" if f.get("flash_kills") else "neutral", "", "by you or a teammate"),
        kpi(f'{ut.get("utility_damage", 0):.0f}', "utility damage",
            "gold" if star(ut.get("ud_per_round"), 20) else grade(ut.get("ud_per_round"), 12, 6), "", "HE + fire"),
        kpi(pct(ef.get("bullet_hit_rate")), "bullets that did damage",
            "gold" if star(ef.get("bullet_hit_rate"), .33) else grade(ef.get("bullet_hit_rate"), .25, .17), "",
            f'{ef.get("bullets_hit", "—")} of {ef.get("bullets", "—")}'),
    ]
    cl = (m.get("rounds") or {}).get("clutches") or []
    star_cl = ""
    if clutch_standout(cl):
        won = sorted((c for c in cl if c["won"]), key=lambda c: -c["vs"])
        star_cl = (f'<div class="cl-star">★ {len(won)} clutch' + ("es" if len(won) > 1 else "") + " won: "
                   + ", ".join(f'1v{c["vs"]} in round {c["round"]}' for c in won) + "</div>")
    try:
        import openings as _op
        _o = _op.openings(m, replay)
    except Exception:
        _o = None
    if _o and _o["n"] >= 4 and (_o["win"] or 0) >= .75:
        star_cl += (f'<div class="cl-star">★ Opening duels: {_o["w"]} of {_o["n"]} won'
                    + (f' ({_o["share"] * 100:.0f}% of your team\'s)' if _o["share"] else "") + "</div>")
    return card("Highlights", star_cl + '<div class="kpis six">' + "".join(items) + '</div>', 12)


def utility_section(m, replay):
    """The Utility tab: headline numbers, flash outcomes, grenade damage, utility per round, where it
    landed (on the radar) and how your utility compares with everyone in the lobby."""
    ut = m.get("utility") or {}
    rs = m.get("rounds") or {}
    n_r = rs.get("rounds") or len(ut.get("per_round", [])) or 1
    if "flash" not in ut:                      # report data from an older version
        th = ut.get("thrown", {})
        return ('<div class="grid">' + card("Utility", '<div class="stats">'
                + stat("Flashes", th.get("flash", 0), f'{ut.get("enemies_flashed", "—")} enemies blinded ≥ 1 s')
                + stat("HE grenades", th.get("he", 0), f'{ut.get("utility_damage", 0):.0f} utility damage')
                + stat("Smokes", th.get("smoke", 0)) + stat("Molotovs", th.get("molotov", 0))
                + '</div><p class="desc">Re-run this demo for the full utility breakdown.</p>', 12) + '</div>')
    f, he, fire, th = ut["flash"], ut["he"], ut["fire"], ut["thrown"]
    eff_cls = grade(f["effective_rate"], .55, .35)
    ud_cls = grade(ut["ud_per_round"], 12, 6)
    use_cls = grade(ut["per_round_avg"], 1.6, 1.0)
    tf_cls = "good" if f["mates_blinded"] <= 1 else "warning" if f["mates_blinded"] <= 3 else "critical"
    head = ('<div class="kpis">'
            + kpi(f'{ut["total"]}', "grenades thrown", use_cls, f'{ut["per_round_avg"]:.1f} per round',
                  f'{ut["dry_rounds"]} round{"s" if ut["dry_rounds"] != 1 else ""} without utility')
            + kpi(f'{ut["utility_damage"]:.0f}', "utility damage", ud_cls, f'{ut["ud_per_round"]:.1f} per round',
                  "HE + fire damage to enemies")
            + kpi(str(f["enemies_blinded"]), "enemies flashed", eff_cls,
                  f'{pct(f["effective_rate"])} of flashes worked' if f["effective_rate"] is not None else "no flashes",
                  f'blinded 1 s+, avg {f["avg_blind"]:.1f} s' if f["avg_blind"] else "blinded 1 s or more")
            + kpi(str(f["flash_kills"]), "kills on flashed enemies", "good" if f["flash_kills"] else "neutral", "",
                  f'{f["flash_kills_own"]} by you, {f["flash_kills"] - f["flash_kills_own"]} by teammates'
                  + (f' · {f["flash_assists"]} flash assists' if f.get("flash_assists") is not None else ""))
            + kpi(str(f["mates_blinded"]), "teammates flashed", tf_cls, "", f'{f["mate_blind_time"]:.1f} s of blindness'
                  + (f' · self {f["self_blinded"]}×' if f["self_blinded"] else ""))
            + '</div>' + GUIDE_NOTE)

    flash_body = ((stack_bar([("blinded an enemy", f["effective"], "good"),
                              ("only teammates", f["team_only"], "critical"),
                              ("blinded nobody", f["nobody"], "neutral")], f'{f["thrown"]} flashes')
                   + '<div class="stats" style="margin-top:12px">'
                   + stat("Enemies per flash", num(f["enemies_per_flash"]), "blinded 1 s or more")
                   + stat("Enemy blind time", f'{f["enemy_blind_time"]:.1f} s', "total, all flashes")
                   + stat("Avg blind", f'{f["avg_blind"]:.1f} s' if f["avg_blind"] else "—", "per enemy blinded")
                   + '</div>') if f["thrown"] else '<p class="muted">No flashes thrown.</p>')

    if he["thrown"] or fire["thrown"]:
        rws = [("Thrown", he["thrown"], fire["thrown"]),
               ("Damage to enemies", f'{he["damage"]:.0f}', f'{fire["damage"]:.0f}'),
               ("Per grenade", num(he["per_nade"], "{:.0f}"), num(fire["per_nade"], "{:.0f}")),
               ("Enemy hits", he["hits"], fire["hits"]),
               ("Kills", he["kills"], fire["kills"]),
               ("Damage to teammates", f'{he["team_damage"]:.0f}', f'{fire["team_damage"]:.0f}')]
        nade_body = table(["", "HE grenade", "Molotov / incendiary"], [[a, b, c] for a, b, c in rws], num_cols=(1, 2))
    else:
        nade_body = '<p class="muted">No HE grenades or molotovs thrown.</p>'

    side_rows = []
    for sd in ("T", "CT"):
        b = ut["by_side"].get(sd)
        if b:
            side_rows.append([sd, b["rounds"], f'{b["per_round"]:.1f}', b["flash"], b["smoke"], b["he"], b["molotov"]])
    side_tbl = (table(["Side", "Rounds", "Per round", "Flash", "Smoke", "HE", "Molotov"], side_rows, num_cols=(1, 2, 3, 4, 5, 6))
                if side_rows else '<p class="muted">No side data.</p>')

    # where it landed, coloured by whether it worked
    if ut.get("has_positions") and replay and replay.get("radar"):
        map_body = ('<p class="desc">Where each of your grenades went off, judged by what it did. Hover for details; '
                    'click to open that moment in the 2D review.</p><div class="seg-btns" id="ut-filter" role="group" '
                    'aria-label="Grenade type"><button type="button" class="on" data-k="all">All</button>'
                    '<button type="button" data-k="flash">Flashes</button><button type="button" data-k="he">HE</button>'
                    '<button type="button" data-k="molotov">Fire</button><button type="button" data-k="smoke">Smokes</button></div>'
                    '<div class="rp"><canvas id="ut-canvas" width="1024" height="1024" role="img" aria-label="Map of where '
                    'your grenades went off"></canvas><div class="legend">'
                    '<span><i class="vq great"></i>worked well (2+ blinded, or HE 40+ / fire 30+ damage)</span>'
                    '<span><i class="vq good"></i>worked (1 blinded, some damage)</span>'
                    '<span><i class="vq none"></i>did nothing</span><span><i class="vq bad"></i>hurt your team only</span>'
                    '<span><i class="vq smoke"></i>smoke (cloud)</span><span>icon = grenade type · ring colour = verdict · '
                    'number = enemies blinded / damage</span></div>'
                    '<div id="ut-tip" class="desc"></div></div>')
    else:
        map_body = '<p class="muted">Grenade positions need the detonation events in the demo and the 2D review.</p>'

    # best and worst grenades, to rewatch
    rv = ut.get("review") or []
    lab = {"flash": "Flash", "he": "HE", "molotov": "Fire"}
    qcls = {"great": "good", "good": "good", "none": "neutral", "bad": "critical"}

    def rv_rows(items):
        return [[(f'<button type="button" class="rw" onclick="rpJump({x["tick"]})">▶ 2D</button>' if replay else ""),
                 x["round"] or "—", lab.get(x["kind"], x["kind"]),
                 f'<span class="pill {qcls.get(x["q"], "neutral")}">{_e(x["note"])}</span>'] for x in items]
    best = sorted([x for x in rv if x["q"] in ("great", "good")], key=lambda x: (-x["v"], x["tick"]))[:6]
    worst = sorted([x for x in rv if x["q"] in ("bad", "none")], key=lambda x: (x["q"] != "bad", x["tick"]))[:8]
    review_body = ('<div class="two-col"><div><h3>Worked best</h3>'
                   + (table(["", "Round", "Type", "Result"], rv_rows(best)) if best else '<p class="muted">None this match.</p>')
                   + '</div><div><h3>Didn\'t work</h3>'
                   + (table(["", "Round", "Type", "Result"], rv_rows(worst)) if worst else '<p class="muted">Every grenade did something.</p>')
                   + '</div></div><p class="desc">Rewatch these side by side to build a feel for which lineups and timings pay off.</p>')

    # utility economy
    ec = ut.get("economy")
    if ec:
        kinds = ", ".join(f'{n} {k if n == 1 else k + "s"}' for k, n in sorted(ec["unused_kinds"].items(), key=lambda kv: -kv[1]))
        econ_body = ('<div class="kpis">'
                     + kpi(f'${ec["thrown_value"]:,}', "utility used", "neutral", "", "value of the grenades you threw")
                     + kpi(f'${ec["unused_value"]:,}', "unthrown at death", grade(ec["unused_per_round"], 150, 250, higher=False),
                           f'${ec["unused_per_round"]:.0f} per round',
                           f'value of grenades still in your inventory when you were killed: {ec["deaths_with_unused"]} of {ec["deaths"]} deaths')
                     + '</div>'
                     + (stack_bar([("thrown", ec["thrown_value"], "good"), ("unthrown when killed", ec["unused_value"], "critical")],
                                  f'{pct(ec["unused_share"])} of your utility money was wasted', fmt=lambda v: f"${v:,}")
                        if ec["thrown_value"] + ec["unused_value"] else "")
                     + f'<p class="desc">{("Grenades you died with: " + kinds + ". ") if kinds else ""}'
                       'Throw them before a fight you might lose, or hand the round over with them used. '
                       'Prices: flash $200, smoke/HE $300, molotov $400, incendiary $500.</p>')
    else:
        econ_body = '<p class="muted">Needs the inventory data from the demo (re-run this demo with the latest version).</p>'

    # lobby comparison
    names = {str(x["steamid"]): (x["name"], x["team"], x["me"]) for x in m.get("scoreboard") or []}
    lob = [x for x in m.get("lobby_utility") or [] if str(x["steamid"]) in names]
    my_team = next((t for _, t, me in names.values() if me), None)
    lob.sort(key=lambda x: (names[str(x["steamid"])][1] != my_team, -x["ud"] - 20 * x["enemies_flashed"]))
    lrows = []
    for x in lob:
        nm, tm, me = names[str(x["steamid"])]
        lrows.append(f'<tr class="{"me" if me else ""}{" opp" if tm != my_team else ""}"><td>{_e(nm)}</td>'
                     f'<td class="n">{x["thrown"]}</td><td class="n">{x["per_round"]:.1f}</td><td class="n">{x["flashes"]}</td>'
                     f'<td class="n">{x["enemies_flashed"]}</td><td class="n">{pct(x["effective_rate"])}</td>'
                     f'<td class="n">{x["flash_kills"]}</td><td class="n">{x["mates_flashed"]}</td>'
                     f'<td class="n">{x["ud"]:.0f}</td><td class="n">{x["team_damage"]:.0f}</td>'
                     f'<td class="n">{"—" if x.get("unused_value") is None else "$" + format(x["unused_value"], ",")}</td></tr>')
    lobby_tbl = ('<div class="tbl-wrap"><table class="sb"><thead><tr><th>Player</th><th class="n">Grenades</th>'
                 '<th class="n">Per round</th><th class="n">Flashes</th><th class="n">Enemies flashed</th>'
                 '<th class="n">Flashes that worked</th><th class="n">Kills on flashed</th><th class="n">Team flashes</th>'
                 '<th class="n">Utility dmg</th><th class="n">Team dmg</th><th class="n" title="Value of grenades still unthrown when killed">Unthrown at death</th></tr></thead><tbody>' + "".join(lrows)
                 + '</tbody></table></div><p class="desc">Your team first, then the opponents (dimmed). '
                   '"Flashes that worked" = blinded at least one enemy for 1 s or more.</p>') if lrows else \
        '<p class="muted">No lobby data in this report.</p>'

    return ('<div class="grid">'
            + card("Utility at a glance", head, 12)
            + card("Flashbangs · what each one did", flash_body, 6)
            + card("Grenade damage", nade_body, 6, sub="HE and fire")
            + card("Utility per round", utility_strip(ut["per_round"]), 12, sub="each square is one grenade · hover a round")
            + card("Where your utility landed", map_body, 7, cls="solo")
            + card("Utility economy", econ_body, 5, sub="grenade money thrown vs unthrown at death")
            + card("Grenades to rewatch", review_body, 7, sub="▶ 2D opens the moment in the 2D review")
            + card("Utility by side", side_tbl, 5)
            + card("Utility in this lobby", lobby_tbl, 12, sub="everyone's grenades this match")
            + '</div>')


SPACE_LABELS = [("stacked", "Close", "under 8 m · <1.5 s run", "series"),
                ("trade range", "Trade range", "8–23 m · 1.5–4 s run", "good"),
                ("far", "Far", "23–38 m · 4–7 s run", "warning"), ("alone", "Alone", "over 38 m · >7 s run", "critical"),
                ("last alive", "Last alive", "no teammate left", "neutral")]


def squad_section(m, replay, folder=None):
    """The Squad tab: how you and the teammates you queued with play together."""
    q = m.get("squad")
    if not q:
        return ('<div class="grid">' + card("Squad", '<p class="muted">Squad analysis not available for this report '
                '(re-analyse the demo with the current version).</p>', 12) + '</div>')
    if q.get("skipped"):
        return ('<div class="grid">' + card("Squad", '<p class="muted">Squad analysis is turned off (app: <b>Settings › '
                'Analysis</b>). Turn it on and analyse this demo again to see how you played with your friends.</p>', 12)
                + '</div>')
    names = {str(x["steamid"]): x["name"] for x in m.get("scoreboard") or []}
    nm = lambda s: _e(names.get(s, "random teammate" if s == "random" else s))
    links = q.get("reports") or {}
    viewer = q.get("viewer") or q.get("owner")
    if q.get("size", 1) < 2:
        if q.get("source") == "valve":
            msg = 'Valve\'s match data says you queued solo in this match.'
        elif q.get("history") == 0:
            msg = ('This is the first match you analysed, so the tool can\'t tell your friends from randoms yet (CS2 doesn\'t '
                   'record who queued together). If you played with friends: open the app, <b>Settings › Your squad</b>, '
                   'click <b>+ Add to squad</b> next to them, then analyse this demo again.')
        else:
            msg = ('No squad mates found: it looks like you queued solo. CS2 doesn\'t record parties, so teammates '
                   'count as squad once they were on your team in another match you checked.')
        return ('<div class="grid">' + card("Squad", f'<p>{msg} Friends listed under <b>Settings › Your squad</b> in the app '
                'always count.</p>', 12) + '</div>')
    how = q.get("how") or {}
    chips = ""
    for sid in q["members"]:
        link = links.get(sid)
        is_me = sid == viewer
        btn = (f'<a class="btn sm" href="{_e(link)}">Open report →</a>' if link else
               '<span class="pill neutral">this report</span>' if is_me else "")
        why = "tracked player" if sid == q.get("owner") else how.get(sid, "")
        chips += (f'<div class="sq-m{" me" if is_me else ""}"><b>{nm(sid)}</b><small>{_e(why)}</small>{btn}</div>')
    back = ""
    if q.get("owner_name") and links.get(q.get("owner")):
        back = (f'<p class="desc">This is {nm(viewer)}\'s report, built from {_e(q["owner_name"])}\'s demo. '
                f'<a href="{_e(links[q["owner"]])}">← back to {_e(q["owner_name"])}\'s report</a></p>')
    head = card("Your squad this match", f'<div class="sq-list">{chips}</div>{back}'
                + ('<p class="desc">Squad = the teammates you queued with, not the randoms: taken from Valve\'s match data '
                   '(party list), plus your squad list in Settings.</p>' if q.get("source") == "valve" else
                   '<p class="desc">Squad = the friends in your squad list (Settings), not the randoms. CS2 doesn\'t record '
                   'who queued together, so with an empty list it is guessed from teammates who were with you in other '
                   'checked matches.</p>'), 12)

    try:
        head += compare_card(m, viewer, folder)
    except Exception:
        pass
    tend = "".join(f'<li class="st {STATUS[s][1]}"><span class="ic" aria-hidden="true">{STATUS[s][2]}</span>'
                   f'<span class="tl">{STATUS[s][0]}</span><span class="tx">{_e(x)}</span></li>'
                   for s, x in sorted(q.get("tendencies") or [], key=lambda x: SEV_ORDER.get(x[0], 3))) \
        or '<li class="muted">Not enough squad fights for clear patterns.</li>'
    f = q.get("fights") or {}
    sup, dry, own = f.get("supported", {}), f.get("dry", {}), f.get("self", {})
    od = q.get("open_d") or 0
    kp = (kpi(pct(q.get("traded_rate")), "Squad deaths traded", grade(q.get("traded_rate"), .35, .22),
              {"good": "good", "warning": "average", "critical": "low"}.get(grade(q.get("traded_rate"), .35, .22), ""),
              f'{q.get("traded", 0)} of {q.get("deaths", 0)} within 5 s')
          + kpi(pct(q["open_d_traded"] / od) if od else "—", "Opening deaths traded",
                grade(q["open_d_traded"] / od, .4, .25) if od else "neutral", "", f'{q.get("open_d_traded", 0)} of {od}')
          + kpi(pct(sup.get("rate")), "Fights won after a mate\'s flash", "series", "",
                f'{sup.get("n", 0)} fight{"" if sup.get("n") == 1 else "s"} · dry fights won {pct(dry.get("rate"))}'))
    good_bad = card("At a glance", f'<div class="kpis">{kp}</div>', 12) + card("Good and bad as a squad", f'<ul class="tend">{tend}</ul>', 12)

    sp = q.get("spacing") or {}
    parts = [(lab, (sp.get(k) or {}).get("n", 0), c) for k, lab, rng, c in SPACE_LABELS]
    rows = [[lab, rng, str((sp.get(k) or {}).get("n", 0)),
             pct((sp[k]["traded"] / sp[k]["n"]) if (sp.get(k) or {}).get("n") else None)] for k, lab, rng, _ in SPACE_LABELS]
    spacing = card("Spacing when a squad member died",
                   stack_bar(parts, "", str) + table(["Nearest teammate", "Distance · rifle run", "Deaths", "Traded"], rows, "sb", (2, 3))
                   + '<p class="desc">Distance from the player who died to the nearest living teammate, and how long a rifle takes to run it. '
                     '8–23 m (about half a site, 1.5–4 s) is close enough to trade without both being caught by one spray '
                     'or molotov. "Last alive" = '
                     'the rest of the team was already dead, so spacing doesn\'t apply.</p>', 12)
    fights = card("Fights with and without flash support", metric_bars([
        ("After a teammate\'s flash", sup.get("rate"), f'{pct(sup.get("rate"))} · {sup.get("w", 0)}–{sup.get("l", 0)}',
         grade(sup.get("rate"), .55, .45), None, "A team flash went off within 2.5 s and 30 m before the kill/death"),
        ("After own flash", own.get("rate"), f'{pct(own.get("rate"))} · {own.get("w", 0)}–{own.get("l", 0)}',
         grade(own.get("rate"), .55, .45), None, "Only the player's own flash went off nearby just before"),
        ("Dry (no flash)", dry.get("rate"), f'{pct(dry.get("rate"))} · {dry.get("w", 0)}–{dry.get("l", 0)}',
         grade(dry.get("rate"), .55, .45), None, "No team flash nearby in the 2.5 s before"),
    ]) + '<p class="desc">Every kill or death of a squad member is a fight; won = got the kill. Wins–losses after each bar.</p>', 6)

    mrows = []
    for x in q.get("player_stats") or []:
        n_sup = x["sup_w"] + x["sup_l"]
        mrows.append([f'<b>{nm(x["sid"])}</b>' + (f' <a href="{_e(links[x["sid"]])}" class="small">report</a>' if links.get(x["sid"]) else ""),
                      f'{x["kills"]}/{x["deaths"]}', f'{x["traded"]} <span class="muted">({pct(x["traded_rate"])})</span>',
                      str(x["trade_kills"]), f'<span class="{"neg" if x["deaths"] and x["alone"] / x["deaths"] > .5 else ""}">{x["alone"]}</span>',
                      "—" if x["median_dist"] is None else far(x["median_dist"]), f'{x["open_k"]}/{x["open_d"]}',
                      str(x["flash_help"]), f'<span class="{"neg" if x["team_flashes"] >= 2 else ""}">{x["team_flashes"]}</span>',
                      f'{x["sup_w"]}–{x["sup_l"]}' if n_sup else "—"])
    members = card("Squad members", table(["Player", "K/D", "Deaths traded", "Trade kills", "Died alone", "Mate distance",
                                           "Opening K/D", "Flash assists", "Team flashes", "Supported W–L"], mrows, "sb",
                                          tuple(range(1, 10)))
                   + '<p class="desc">Mate distance = median distance to the nearest living teammate at death. Flash assists = '
                     'enemies this player flashed that a squad mate then killed. Team flashes = squad mates blinded ≥ 1 s.</p>', 12)

    def plist(items, a, b, verb, lead=0):
        def jumps(x):
            evs = x.get("events") or []
            if not replay or not evs:
                return ""
            return '<span class="jumps">' + "".join(
                f'<button type="button" class="rw" onclick="rpJump({e["tick"] - lead})" '
                f'title="Watch in the 2D review">▶ R{e.get("round") or "?"}</button>' for e in evs) + '</span>'
        li = "".join(f'<li><b>{nm(x[a])}</b> {verb} <b>{nm(x[b])}</b><span class="muted"> × {x["n"]}</span>{jumps(x)}</li>'
                     for x in items[:8])
        return f'<ul class="plain">{li}</ul>' if li else '<p class="muted">None this match.</p>'
    pairs = (card("Who trades whom", plist(q.get("pairs_trade") or [], "by", "of", "traded"), 4)
             + card("Who flashes for whom", plist(q.get("pairs_flash") or [], "by", "to", "set up a kill for"), 4)
             + card("Team flashes in the squad", plist(q.get("pairs_team_flash") or [], "by", "on", "flashed"), 4))

    ev = q.get("events") or []
    sup_lab = {"mate": "mate\'s flash", "self": "own flash", "dry": "dry"}
    erows = [[(f'<button type="button" class="rw" onclick="rpJump({x["tick"]})">▶ 2D</button>' if replay else ""),
              str(x.get("round") or "—"), nm(x["who"]) + (' <span class="pill neutral">opening</span>' if x.get("opening") else "")
              + (f' <span class="pill warning" title="Died within 3 s of {nm(x["caught_with"])}, same enemy or grenade">'
                 f'caught with {nm(x["caught_with"])}</span>' if x.get("caught_with") else ""),
              _e(x["spacing"]) + ("" if x.get("dist") is None else f' <span class="muted">({far(x["dist"])})</span>'),
              (f'<span class="pos">by {nm(x["trader"]) if x["trader"] in names else "random"}</span>' if x["traded"]
               else '<span class="neg">no</span>'), _e(sup_lab.get(x.get("support"), "dry")), _e(x.get("place") or "—")]
             for x in ev]
    log = card("Every squad death", '<details><summary>Show all {} deaths</summary>'.format(len(ev))
               + table(["", "Round", "Who died", "Nearest mate", "Traded", "Before the fight", "Where"], erows, "sb")
               + '</details>', 12)
    where = ""
    if any(x.get("place") for x in ev):
        rows = []
        for sid in q["members"]:
            dd = [x for x in ev if x["who"] == sid and x.get("place")]
            if not dd:
                continue
            by = {}
            for x in dd:
                b = by.setdefault(x["place"], [0, 0])
                b[0] += 1
                b[1] += x["traded"]
            top = sorted(by.items(), key=lambda kv: -kv[1][0])[:4]
            rows.append([f'<b>{nm(sid)}</b>', " · ".join(
                f'{_e(pl)} <span class="muted">×{n}</span>' + (f' <span class="neg small">{n - tr} untraded</span>' if n - tr else "")
                for pl, (n, tr) in top)])
        where = card("Where each squad member died", table(["Player", "Most deaths at (callout)"], rows, "sb")
                     + '<p class="desc">Callouts come from the map\'s own place names. Repeated untraded deaths at one '
                       'spot are the first thing to fix together.</p>', 12)
    holds = ""                                   # site holds live on the Tactics tab
    try:
        matrix = team_matrix_card(team_matrix(m))
    except Exception:
        matrix = ""
    # flash support: headline in At a glance, detail on the Tactics tab
    del fights
    return '<div class="grid">' + head + good_bad + matrix + spacing + members + holds + where + pairs + log + '</div>'



# Bump when the report page changes (layout, wording, thresholds, colours): reports re-render from saved data.
RENDER_VERSION = 43
ICON_DOWNLOAD = True        # buy-panel icons: may download into cache/icons (check_demo --offline turns this off)


def _fresh(m: dict) -> dict:
    """Takeaways are worked out here, not at analysis time, so changing them needs no re-analysis."""
    m = dict(m)
    try:
        from stats import tendencies
        m["tendencies"] = tendencies(m)
    except Exception:
        pass
    q = m.get("squad")
    if q and q.get("members") and "spacing" in q and "fights" in q:
        try:
            import squad as _sq
            names = {str(x["steamid"]): str(x["name"]) for x in m.get("scoreboard") or []}
            m["squad"] = dict(q, tendencies=_sq.squad_tendencies(q, names))
        except Exception:
            pass
    return m


def tilt_check(m: dict, duels) -> dict | None:
    """Do setbacks change your next fights? Three stages, each with your numbers and whether it shows.
    1 doubt: after losing a duel, do you hesitate / lose more?  2 ego-peek: after a lost round, do you
    take more peeks and lose them?  3 spiral: in losing streaks, do you die earlier and untraded?"""
    rl = m.get("rounds_list") or []
    pr = {x["round"]: x for x in (m.get("rounds") or {}).get("per_round") or []}
    if not rl or not pr or not duels:
        return None
    tps = 64

    def rnd(tick):
        return next((i + 1 for i, r in enumerate(rl) if r["start"] <= tick <= r["end"]), None)
    dec = sorted((d for d in duels if d.outcome in ("kill", "died") and "non_gun" not in d.flags), key=lambda d: d.seen_tick)
    rate = lambda xs: (sum(xs) / len(xs)) if xs else None

    # 1 doubt
    after = {True: [], False: []}
    for a, b in zip(dec, dec[1:]):
        after[a.outcome == "kill"].append(b)
    hes = lambda ds: rate(["hesitation" in d.flags for d in ds if d.on_to_shot_ms is not None])
    win = lambda ds: rate([d.outcome == "kill" for d in ds])
    L, W = after[False], after[True]
    d1 = dict(n=len(L), hes_l=hes(L), hes_w=hes(W), win_l=win(L), win_w=win(W))
    d1["on"] = len(L) >= 4 and ((d1["hes_l"] or 0) - (d1["hes_w"] or 0) >= .15 or (d1["win_w"] or 0) - (d1["win_l"] or 0) >= .15)

    # 2 ego-peek: fights in the round after a lost / won round
    by = {False: [], True: []}
    for d in dec:
        n = rnd(d.seen_tick)
        prev = pr.get(n - 1, {}).get("won") if n else None
        if prev is not None:
            by[prev].append(d)
    pk = lambda ds: [d for d in ds if d.peeking]
    PL, PW = pk(by[False]), pk(by[True])
    d2 = dict(n=len(by[False]), share_l=rate([d.peeking for d in by[False]]), share_w=rate([d.peeking for d in by[True]]),
              pwin_l=win(PL), pwin_w=win(PW), npl=len(PL),
              forced=sum(1 for d in PL if d.other_enemies_visible > 0 or "multi_enemy" in d.flags))
    d2["on"] = (len(PL) >= 4 and (d2["share_l"] or 0) - (d2["share_w"] or 0) >= .1
                and ((d2["pwin_l"] if d2["pwin_l"] is not None else 1) < .45 or d2["forced"] >= 2))

    # 3 spiral: losing streaks of 3+
    order = sorted(pr)
    streaks, cur = [], []
    for n in order:
        if pr[n].get("won") is False:
            cur.append(n)
        else:
            if len(cur) >= 3:
                streaks.append(cur)
            cur = []
    if len(cur) >= 3:
        streaks.append(cur)
    inside = {n for s in streaks for n in s}
    early = {rnd(d.seen_tick) for d in dec if d.outcome == "died" and rnd(d.seen_tick)
             and (d.seen_tick - rl[rnd(d.seen_tick) - 1]["start"]) / tps <= 20}

    def deaths(ns):
        died = [n for n in ns if pr[n].get("died")]
        return dict(r=len(ns), died=len(died), untraded=rate([not pr[n].get("traded") for n in died]),
                    early=rate([n in early for n in died]))
    s_in, s_out = deaths(sorted(inside)), deaths([n for n in order if n not in inside])
    longest = max(streaks, key=len) if streaks else []
    d3 = dict(streaks=len(streaks), longest=longest, s_in=s_in, s_out=s_out)
    d3["on"] = bool(streaks) and s_in["died"] >= 3 and (
        (s_in["untraded"] or 0) - (s_out["untraded"] or 0) >= .15 or (s_in["early"] or 0) - (s_out["early"] or 0) >= .15)
    return dict(doubt=d1, ego=d2, spiral=d3)


def tilt_card(tc: dict) -> str:
    if not tc:
        return ""
    p0 = lambda v: "—" if v is None else f"{v * 100:.0f}%"
    d1, d2, d3 = tc["doubt"], tc["ego"], tc["spiral"]
    l3 = d3["longest"]
    tiles = [
        ("1. Doubt", "lose confidence → “I need this duel”", "warning", d1["on"],
         f'After losing a duel ({d1["n"]} times) you hesitate in <b>{p0(d1["hes_l"])}</b> of the next (vs {p0(d1["hes_w"])} after a win) '
         f'and win <b>{p0(d1["win_l"])}</b> (vs {p0(d1["win_w"])}).' if d1["n"] else "Not enough duels."),
        ("2. Ego-peek", "tunnel vision on low-% forced fights", "critical", d2["on"],
         f'After a lost round <b>{p0(d2["share_l"])}</b> of your fights are peeks (vs {p0(d2["share_w"])} after a win); '
         f'you win <b>{p0(d2["pwin_l"])}</b> of those {d2["npl"]} peeks'
         + (f', {d2["forced"]} into more than one enemy' if d2["forced"] else "") + "." if d2["npl"] else "No peeks after a lost round."),
        ("3. Spiral", "tactical errors compound → team cracks", "critical", d3["on"],
         (f'{d3["streaks"]} losing streak{"s" if d3["streaks"] != 1 else ""} of 3+ (longest R{l3[0]}–R{l3[-1]}). '
          f'In them <b>{p0(d3["s_in"]["untraded"])}</b> of your deaths go untraded and <b>{p0(d3["s_in"]["early"])}</b> come in the '
          f'first 20 s (vs {p0(d3["s_out"]["untraded"])} and {p0(d3["s_out"]["early"])} otherwise).') if l3 else
         "No losing streak of 3+ rounds."),
    ]
    shown = sum(1 for x in tiles if x[3])
    body = "".join(
        f'<div class="tc-t{" on " + cls if on else ""}"><div class="tc-h">{h}</div><div class="tc-s">{_e(s)}</div>'
        f'<p>{txt}</p><div class="tc-v">{"shows in this match" if on else "not showing"}</div></div>'
        for h, s, cls, on, txt in tiles)
    fix = ("<p class=\"tc-fix\">Reset after a setback: take the next fight for a trade or behind utility, not to win it back alone.</p>"
           if shown else "")
    return (f'<section class="card s12 tilt"><div class="cb"><div class="tc-k">Tilt check</div><h2>Chasing results to feel confident</h2>'
            f'<p class="desc">Do setbacks change your next fights? Compares what you do after losing with what you do after winning.</p>'
            f'<div class="tc-g">{body}</div>{fix}</div></section>')


PEEK_INFO = {
    "short strafe": "a step out and back: clears one held angle at a time",
    "wide swing": "full-speed swing past the angle: beats tight holds and AWPs",
    "crouch peek": "out, stop, crouch and shoot: off the usual head level",
    "donk slide": "spraying while crouch-moving: close range, SMG/rifle spray",
    "crab walk": "crouch-walking into the angle: slow but quiet and low",
    "jiggle": "info peek: shoulder out and straight back, no shot",
    "jump peek": "in the air when the opponent appears: info or a bait for the AWP",
    "hold": "you weren't moving: the opponent came to you",
}
PEEK_CHECKS = {
    "shot moving": ("Shot before stopping", "First bullet above 34% of the gun's top speed and not crouched. "
                    "Counter-strafe (or crouch) before the click."),
    "wide into 2+": ("Wide swing into 2+ enemies", "Swinging wide shows you to everyone at once. "
                     "Slice the angles one by one with short strafes."),
    "short into AWP": ("Short peek into an AWP", "An AWPer holding a tight angle wins short peeks. "
                       "Swing wide past the AWP, jiggle for the shot, or flash it."),
    "jump shooting": ("Shooting in the air", "Jump peeks are for info: no rifle is accurate in the air. "
                      "Jump to look, then take the fight on the ground."),
    "dry solo": ("Dry peek, no trade", "Teammates alive but none close enough to trade, no flash or HE, "
                 "and the opponent was watching your angle. Peek with someone right behind, or pop utility first."),
}


def peek_card(duels, replay) -> str:
    import peeks
    if not any(getattr(d, "peek", "") for d in duels):
        return ""
    sm = peeks.summary(duels)
    if not sm["types"]:
        return ""
    p0 = lambda v: "—" if v is None else f"{v * 100:.0f}%"
    rows = []
    for k, v in sm["types"].items():
        rows.append([f'<b>{_e(k.capitalize())}</b>' + (' <span class="pill">info</span>' if k in peeks.INFO else ""),
                     f'<span class="muted">{_e(PEEK_INFO[k])}</span>', str(v["n"]),
                     f'<span class="{grade(v["won"], .55, .45) if v["n"] >= 3 else ""}">{p0(v["won"])}</span>',
                     p0(v["stopped"]), p0(v["supported"])])
    tbl = table(["Peek", "", "Fights", "Won", "Stopped first", "Trade or utility"], rows, num_cols=(2, 3, 4, 5))
    sup = sm.get("support") or {}
    sup_lab = {"dry solo": "Dry, teammates far", "duo": "Teammate in trade range", "utility": "Behind a flash / HE",
               "last alive": "Last alive (1vX)"}
    sup_rows = [(sup_lab[k], v["won"], f'{p0(v["won"])} of {v["n"]}', grade(v["won"], .55, .45)) for k, v in sup.items()]
    og = sm.get("off_guard") or {}
    og_txt = (f'<p class="desc">Caught off guard (the opponent\'s crosshair over 40° away from you): <b>{og["n"]}</b> peeks, '
              f'won {p0(og["won"])}. Dry peeks on a timing like these aren\'t flagged.</p>' if og.get("n") else "")
    by = {d.seen_tick: d for d in duels}
    checks = ""
    for f, v in sorted(sm["checks"].items(), key=lambda kv: -kv[1]["n"]):
        h, why = PEEK_CHECKS[f]
        jumps = ('<span class="jumps">' + "".join(
            f'<button type="button" class="rw" onclick="rpJump({t})" title="Watch in the 2D review">▶ '
            f'{"✓" if won else "✗"} {_e((by[t].enemy_name or "")[:10])}</button>' for t, won in v["ticks"]) + "</span>") if replay else ""
        checks += (f'<li><b>{_e(h)}</b> <span class="muted">× {v["n"]}, won {p0(v["won"])}</span>'
                   f'<div class="muted pk-why">{_e(why)}</div>{jumps}</li>')
    checks = f'<ul class="plain pk-list">{checks}</ul>' if checks else '<p class="muted">No peek mistakes flagged.</p>'
    return (card("Your peeks", tbl + '<p class="desc">Kill peeks: short strafe, wide swing, crouch peek, Donk slide, crab walk. '
                 'Info peeks: jiggle, jump. Stopped first = first bullet under 34% of the gun\'s top speed, or crouched.</p>', 8,
                 sub=f'{sm["n_peeks"]} fights you peeked into, by how you peeked')
            + card("Peek support", (hbars(sup_rows) if sup_rows else '<p class="muted">No peeks.</p>') + og_txt, 4,
                   sub="won %, by what backed the peek")
            + card("Peeks to fix", checks, 12, sub="when the peek didn't suit the situation · lost fights first · ▶ opens it in the 2D review"))


def spam_note(ef: dict) -> str:
    """Bullets with no enemy in sight: what they earned. Whether spam got you killed can't be told from the demo."""
    base = (f'{ef["unspotted"]} bullets ({pct(ef["unspotted_share"])}) were fired with no enemy in sight '
            f'(pre-fires, wallbangs, spam through smokes)')
    if ef.get("unspotted_damage") is None:          # analysed before spam payoff was measured
        return f'<p class="desc">{base}; {ef["unspotted_hits"]} of them still did damage.</p>'
    dmg, k = ef["unspotted_damage"], ef["unspotted_kills"]
    pill = '<span class="pill good">Paid off</span> ' if k or dmg >= 100 else ""
    return (f'<p class="desc">{pill}{base}: <b>{ef["unspotted_hits"]}</b> hit for <b>{dmg:.0f}</b> damage and '
            f'<b>{k}</b> kill{"s" if k != 1 else ""}.</p>')


def sec(title, sub=""):
    """A heading across the grid that groups the cards under it."""
    return (f'<div class="sec s12"><h2>{_e(title)}</h2>' + (f'<span>{_e(sub)}</span>' if sub else "") + '</div>')


def _round_of(replay, tick):
    """Round number a tick falls in (from the 2D replay), None if outside every round."""
    for R in (replay or {}).get("rounds") or []:
        if R.get("t0", 0) <= tick <= (R.get("t1") or R.get("end") or 0):
            return R.get("n")
    return None


def _jumps(ticks, replay, label="▶"):
    """Buttons into the 2D review, named by round (R7; R7·2 for a second moment in the same round)."""
    if not replay or not ticks:
        return ""
    seen, out = {}, []
    for i, t in enumerate(ticks):
        n = _round_of(replay, t)
        k = seen[n] = seen.get(n, 0) + 1
        name = (f"R{n}" + (f"·{k}" if k > 1 else "")) if n is not None else str(i + 1)
        tip = f"Round {n} in the 2D review" if n is not None else "Watch in the 2D review"
        out.append(f'<button type="button" class="rw" onclick="rpJump({t})" title="{tip}">{label} {name}</button>')
    return '<span class="jumps">' + "".join(out) + "</span>"


def lobby_html(m) -> str:
    """Both teams' average Premier CS Rating, with how much stronger one side was."""
    import match_coach
    lb = match_coach.lobby(m)
    if not lb:
        return ""
    def badge(v):
        return rank_badge(dict(kind="premier", before=v), show_delta=False)
    gap = lb["gap"]
    if abs(gap) < 500:
        txt = "an even lobby"
    else:
        txt = f'their team {abs(gap):,} {"higher" if gap > 0 else "lower"}' + (" (much stronger)" if lb["tough"] else " (much weaker)" if lb["easy"] else "")
    return (f'<div class="lobby" title="Average Premier CS Rating before the match, of the players with one">'
            f'<span class="muted">Lobby</span> your team {badge(lb["us"])} <span class="muted">vs</span> theirs {badge(lb["them"])}'
            f' <span class="muted">· {txt}</span></div>')


def coach_card(m, duels, replay, base) -> str:
    import match_coach
    c = match_coach.coach(m, duels, replay, base)
    fx = "".join(f'<li class="co-fix"><div class="co-t"><span class="co-n">{i + 1}</span><b>{_e(f["title"])}</b></div>'
                 f'<div class="muted">{_e(f["evidence"])}</div><p>{_e(f["advice"])}</p>{_jumps(f.get("ticks"), replay)}</li>'
                 for i, f in enumerate(c["fixes"])) or '<li class="muted">Nothing stood out as costly this match.</li>'
    gd = "".join(f'<li><b>{_e(g["title"])}</b> <span class="muted">{_e(g["evidence"])}</span></li>' for g in c["good"])
    more = ("<details><summary>More from this match ({})</summary><ul class=\"plain co-more\">{}</ul></details>".format(
        len(c["more"]), "".join(f'<li><b>{_e(f["title"])}</b> <span class="muted">{_e(f["evidence"])}</span></li>' for f in c["more"]))
        if c["more"] else "")
    tend = "".join(
        f'<li class="st {STATUS[s][1]}"><span class="ic" aria-hidden="true">{STATUS[s][2]}</span>'
        f'<span class="tl">{STATUS[s][0]}</span><span class="tx">{_e(tx)}</span></li>'
        for s, tx in sorted(m.get("tendencies") or [], key=lambda x: SEV_ORDER.get(x[0], 3)))
    obs = (f'<details><summary>All observations ({len(m.get("tendencies") or [])})</summary><ul class="tend">{tend}</ul></details>'
           if tend else "")
    base_txt = (f'Compared with your previous {c["base_n"]} matches.' if c["base_n"] else
                'Your usual appears once 3+ earlier matches are in your reports.')
    lb = c.get("lobby")
    lobby_note = ""
    if lb and lb["tough"]:
        lobby_note = (f'<p class="co-lobby">Much stronger lobby: their team averaged {lb["gap"]:,} CS Rating higher than yours. '
                      f'Aim and duel numbers usually drop against better players, so those points count as context here, not a slump.</p>')
    elif lb and lb["easy"]:
        lobby_note = (f'<p class="co-lobby">Much weaker lobby: their team averaged {-lb["gap"]:,} CS Rating lower than yours, '
                      f'so strong numbers here are worth less than usual.</p>')
    return card("Coach: this match",
                f'{lobby_note}<div class="co-grid"><div><h3>Fix next</h3><ol class="plain co-fixes">{fx}</ol></div>'
                f'<div><h3>Keep doing</h3><ul class="plain co-good">{gd or "<li class=muted>—</li>"}</ul>{more}{obs}</div></div>'
                f'<p class="desc">{base_txt} Only points with enough events and a clear gap show up · ▶ opens the moment in the 2D review.</p>',
                12, sub="the few things that decided your game")


def died_card(m, duels, replay) -> str:
    """How your deaths happened: in a fight, without one, first of your team, traded."""
    import match_coach
    rs = m.get("rounds") or {}
    nf, nd, nf_ticks = match_coach.no_fight(m, duels)
    if not nd:
        return card("How you died", '<p class="muted">No deaths.</p>', 6)
    fc = match_coach.facing(replay, nf_ticks) if replay else None
    fd, rounds, _ = match_coach.first_deaths(replay)
    rows = [("In a duel", (nd - nf) / nd, f'{nd - nf} of {nd}', "series", None, "You saw the opponent and fought"),
            ("Without a fight", nf / nd, f'{nf} of {nd}', "critical" if nf / nd >= .4 else "warning", None,
             "Killed with no duel in the 5 s before: you never got a shot at the opponent")]
    if fc is not None and nf:
        rows.append(("… looking towards the opponent", fc / nd, f'{fc} of {nd}', "warning", None,
                     "Facing within 45° of the killer: caught in an exposed spot, not flanked"))
    rows.append(("Traded by a teammate", rs.get("traded_death_rate"), pct(rs.get("traded_death_rate")),
                 grade(rs.get("traded_death_rate"), .35, .22), None, "A teammate killed your killer within 5 s"))
    if rounds:
        rows.append(("First of your team to die", fd / rounds, f'{fd} of {rounds} rounds', "warning" if fd / rounds >= .3 else "series",
                     .2, "An even share is 1 in 5 rounds"))
    return card("How you died", metric_bars(rows, max_v=1) + _jumps(nf_ticks[:10], replay)
                + '<p class="desc">▶ jumps to deaths without a fight.</p>' if replay else metric_bars(rows, max_v=1), 6)


def flicks_card(duels) -> str:
    fl = [d for d in duels if getattr(d, "flick", "") in ("clean", "over", "under")]
    if not fl:
        return card("Flicks", '<p class="muted">No flick of 5°+ onto a still enemy this match '
                    '(or analysed before flicks were measured).</p>', 6, sub="overshoot vs undershoot")
    n = len(fl)
    c = {k: sum(d.flick == k for d in fl) for k in ("clean", "over", "under")}
    return card("Flicks", stack_bar([("clean", c["clean"], "good"), ("overshot", c["over"], "warning"),
                                     ("stopped short", c["under"], "series")], f'{n} flicks of 5°+')
                + '<p class="desc">One match has only a few: the sensitivity check in the progress report (Coach tab) '
                  'adds them up over 15+ flicks. Mostly overshoots = sensitivity probably high; mostly short = low.</p>',
                6, sub="overshoot vs undershoot")


def compare_card(m, viewer, folder) -> str:
    """You vs your squad mates, same match: aim, shooting, utility. Best in each row in gold."""
    import buddies
    others = buddies.for_report(m, folder)
    if not others:
        return ""
    me_name = next((x["name"] for x in m.get("scoreboard") or [] if x.get("me")), "You")
    me = buddies.compact(m, m.get("player"), me_name, (m.get("rating3") or {}).get("players"))
    cols = [(str(viewer), me)] + [(sid, p) for sid, p in others.items() if sid != str(viewer)]
    return compare_table(cols, "You vs your squad", "same match, side by side",
                         'Same match, same numbers as each player\'s own report would show. Gold = best of the squad '
                         'in that row. Squad mates are the friends in <b>Settings › Your squad</b>; full reports for them are '
                         'optional (<b>Settings › Analysis</b>).')


def compare_table(cols, title, sub, note, extra_head="") -> str:
    import buddies
    head = "".join(f'<th class="num">{"You" if i == 0 else _e(p["name"])}</th>' for i, (_, p) in enumerate(cols))
    body = ""
    for group, rows in buddies.ROWS:
        body += f'<tr class="grp"><td colspan="{len(cols) + 1}">{_e(group)}</td></tr>'
        for lab, key, fmt, hi in rows:
            vals = [buddies.value(p, key) for _, p in cols]
            nums = [v for v, _ in vals if v is not None]
            best = (max(nums) if hi else min(nums)) if len(nums) > 1 else None
            cells = ""
            for v, txt in vals:
                if txt is None:
                    txt = "—" if v is None else (pct(v) if fmt == "%" else fmt.format(v))
                cls = "best" if best is not None and v == best else ""
                cells += f'<td class="num {cls}">{txt}</td>'
            body += f'<tr><td>{_e(lab)}</td>{cells}</tr>'
    return card(title, f'<div class="tw"><table class="cmp"><thead><tr><th></th>{head}</tr>{extra_head}</thead>'
                f'<tbody>{body}</tbody></table></div><p class="desc">{note}</p>', 12, sub=sub)


BAD_LABEL = {"freeze": ("critical", "never fired"), "slow_click": ("warning", "slow click"), "moving": ("warning", "shot moving"),
             "far": ("warning", "crosshair far off"), "slow_aim": ("warning", "slow to target"), "hit_first": ("neutral", "opponent hit first"),
             "two": ("neutral", "2+ enemies"), "wide into 2+": ("warning", "wide into 2+"),
             "short into AWP": ("warning", "short into AWP"), "jump shooting": ("warning", "shot in the air"),
             "dry solo": ("neutral", "dry peek")}


def bad_duels(duels, n=15):
    """Duels worth rewatching: lost, or won badly. Each with what went wrong."""
    out = []
    for d in duels:
        why = []
        if "FREEZE" in d.flags or (d.outcome == "died" and d.on_target_tick is not None and d.first_shot_tick is None):
            why.append(("freeze", ""))
        elif d.on_to_shot_ms is not None and d.on_to_shot_ms >= 150:
            why.append(("slow_click", f" {d.on_to_shot_ms:.0f} ms"))
        if "shot moving" in (d.peek_flags or []):
            why.append(("moving", ""))
        if (d.cp_error_deg or 0) >= 10:
            why.append(("far", f" {d.cp_error_deg:.0f}°"))
        elif d.seen_to_on_ms is not None and d.seen_to_on_ms >= 300:
            why.append(("slow_aim", f" {d.seen_to_on_ms:.0f} ms"))
        if d.first_to_damage is False:
            why.append(("hit_first", ""))
        if (d.other_enemies_visible or 0) > 0:
            why.append(("two", ""))
        for f in d.peek_flags or []:
            if f in BAD_LABEL and f != "shot moving":
                why.append((f, ""))
        if d.outcome == "died" or (why and d.outcome != "kill"):
            out.append((d, why, (d.outcome == "died") * 2 + len(why)))
    return sorted(out, key=lambda x: (-x[2], x[0].seen_tick))[:n]


def pressure_card(c, sub, per_match=False) -> str:
    """Normal vs outnumbered / clutch / late & close: duels, peeks, spray length, accuracy."""
    import pressure
    if not c:
        return ""
    rows_ = pressure.rows(c)
    norm = rows_[0]
    cols = [("Duels won", "won", "duels", True), ("Peeks won", "peek_won", "peeks", True),
            ("Sprays 8+ bullets", "long", "sprays", False), ("Bullets hit", "hit", "sprays", True),
            ("First bullet hit", "fb", "sprays", True), ("First bullet moving", "mov", "sprays", False)]
    head = "".join(f'<th class="num">{_e(h)}</th>' for h, *_ in cols)
    body = ""
    for r in rows_:
        if not r["duels"] and not r["sprays"]:
            continue
        cells = ""
        for _, k, nk, hi in cols:
            v, base = r[k], norm[k]
            cls = ""
            if r["key"] != "normal" and v is not None and base is not None and r[nk] >= 5:
                gap = (v - base) if hi else (base - v)
                cls = "good" if gap >= .08 else "bad" if gap <= -.08 else ""
            n_ = r[nk]
            cells += (f'<td class="num {cls}">{pct(v)}<small> {n_:.0f}</small></td>' if v is not None
                      else '<td class="num muted">—</td>')
        body += f'<tr class="{"base" if r["key"] == "normal" else "any" if r["key"] == "any" else ""}"><td>{_e(r["label"])}</td>{cells}</tr>'
    nts = pressure.notes(c, min_n=5 if per_match else 8)
    nt = ('<ul class="plain pr-notes">' + "".join(f"<li>{_e(x)}</li>" for x in nts) + "</ul>") if nts else \
         '<p class="muted">No clear difference between pressure and normal situations' + (" this match." if per_match else ".") + '</p>'
    return card("Under pressure", f'<div class="tw"><table class="cmp pr"><thead><tr><th></th>{head}</tr></thead><tbody>{body}</tbody></table></div>'
                + nt + '<p class="desc">Situation when the spray or duel started: <b>outnumbered</b> = your team had fewer alive · '
                  '<b>clutch</b> = you were last alive · <b>late &amp; close</b> = round 18+ within 2 rounds, or match point. '
                  'Small numbers = how many sprays or duels. Green/red = 8+ points better/worse than normal. '
                  'Sprays at no visible opponent (spam) are left out.</p>', 12, sub=sub)


def opening_card(m, replay) -> str:
    """Opening duels in one box: how often you take them, win them, get traded, and what the round did after."""
    import openings
    o = openings.openings(m, replay)
    if not o:
        return ""
    f = lambda ab: f"{ab[0]}/{ab[1]}" if ab[1] else "—"
    pr = lambda ab: pct(ab[0] / ab[1]) if ab[1] else "—"
    tw, tn = o["team"]
    def g(ab, good, bad, gold=None, min_n=3):
        """gold / good / critical for a (count, total) pair, only with enough events."""
        if ab[1] < min_n:
            return ""
        r = ab[0] / ab[1]
        return "gold" if gold is not None and r >= gold else "good" if r >= good else "critical" if r <= bad else ""
    won_cls = g((o["w"], o["n"]), .55, .4, gold=.75, min_n=4)
    share_cls = ("gold" if (o["share"] or 0) >= .3 and (o["win"] or 0) >= .55 and o["n"] >= 5
                 else "good" if (o["share"] or 0) >= .25 and (o["win"] or 0) >= .5 else "")
    stats_ = (stat("Taken by you", f'{o["n"]} of {o["rounds"]}', f'{pct(o["share"])} of your team\'s opening duels (even share 20%)',
                   cls=share_cls)
              + stat("Won", f'{o["w"]}/{o["n"]}' if o["n"] else "—", " · ".join(
                  [pct(o["win"])] + [f'{s} {f(v)}' for s, v in o["by_side"].items() if v[1]]), cls=won_cls)
              + stat("Round won after your opening kill", pr(o["after_win"]), f(o["after_win"]),
                     cls=g(o["after_win"], .7, .4, gold=.9))
              + stat("Round won after your opening death", pr(o["after_loss"]), f(o["after_loss"]),
                     cls=g(o["after_loss"], .4, .15, gold=.6))
              + stat("Your opening deaths traded", f(o["traded"]), pr(o["traded"]) + " · a teammate got your killer within 5 s",
                     cls=g(o["traded"], .5, .15, min_n=2))
              + stat("Team opening duels won", f'{tw}/{tn}', pct(tw / tn) if tn else "—", cls=g((tw, tn), .55, .4, gold=.7, min_n=8)))
    pills = "".join(
        f'<button type="button" class="pill {"good" if x["won"] else "neutral" if x["traded"] else "bad"}" '
        + (f'onclick="rpJump({x["tick"]})" ' if replay else "")
        + f'title="Round {x["round"]} ({x["side"]}): opening '
        + ("kill" if x["won"] else "death" + (", traded" if x["traded"] else ", not traded"))
        + (", round won" if x["round_won"] else ", round lost") + '">'
        + f'R{x["round"]} · {x["side"]} · {"won" if x["won"] else "lost" + (" · traded" if x["traded"] else "")}</button>'
        for x in o["list"])
    head = '' if o["n"] else '<p class="muted">You weren\'t in any opening duel.</p>'
    return card("Opening duels", f'<div class="stats six">{stats_}</div>{head}<div class="cl-pills op-pills">{pills}</div>'
                '<p class="desc">The first kill of a round. Green = you got it · grey = you died but were traded · '
                'red = you died untraded. Click a round to watch it in the 2D review.</p>', 12,
                sub="the first kill of each round")


def team_matrix(m: dict) -> dict | None:
    """Edmondson's 2x2, read from behaviour: standards = how often the squad trades its deaths;
    safety = whether that holds in the round after a lost round (trades drop / more deaths alone = it cracks)."""
    q = m.get("squad") or {}
    ev = [e for e in q.get("events") or [] if e.get("kind") == "death"]
    pr = {x["round"]: x for x in (m.get("rounds") or {}).get("per_round") or []}
    if len(ev) < 12 or not pr:
        return None
    rate = lambda xs: (sum(xs) / len(xs)) if xs else None
    split = {True: [], False: []}
    for e in ev:
        prev = pr.get((e.get("round") or 0) - 1, {}).get("won")
        if prev is not None:
            split[prev].append(e)
    L, W = split[False], split[True]
    tr = lambda es: rate([bool(e.get("traded")) for e in es])
    al = lambda es: rate([e.get("spacing") == "alone" for e in es])
    nxt = [pr[n + 1]["won"] for n in pr if pr[n].get("won") is False and pr.get(n + 1, {}).get("won") is not None]
    nxt_w = [pr[n + 1]["won"] for n in pr if pr[n].get("won") is True and pr.get(n + 1, {}).get("won") is not None]
    r = dict(trade=tr(ev), trade_l=tr(L), trade_w=tr(W), alone_l=al(L), alone_w=al(W), n_l=len(L), n_w=len(W),
             bounce=rate(nxt), keep=rate(nxt_w))
    r["high_std"] = (r["trade"] or 0) >= .3
    r["cracks"] = len(L) >= 6 and len(W) >= 6 and (
        (r["trade_w"] or 0) - (r["trade_l"] or 0) >= .1 or (r["alone_l"] or 0) - (r["alone_w"] or 0) >= .1)
    r["zone"] = ("learning" if r["high_std"] and not r["cracks"] else "anxiety" if r["high_std"]
                 else "comfort" if not r["cracks"] else "apathy")
    return r


def team_matrix_card(r: dict | None) -> str:
    if not r:
        return ""
    p0 = lambda v: "—" if v is None else f"{v * 100:.0f}%"
    zones = [
        ("anxiety", "Anxiety zone", "High standards / low safety", "crit",
         "Mistakes trigger blame and panic: one lost round and the squad stops playing for each other."),
        ("learning", "Learning zone", "High standards / high safety", "good",
         "Safe to fail and still held to the standard: the squad keeps trading and sticking together after a loss."),
        ("apathy", "Apathy zone", "Low standards / low safety", "crit",
         "Few trades, and a lost round makes it worse: players drift off and play alone."),
        ("comfort", "Comfort zone", "Low standards / high safety", "warn",
         "Nobody tilts, but nobody is held to much either: trades are rare whatever the score."),
    ]
    mine = r["zone"]
    facts = (f'Squad deaths traded: <b>{p0(r["trade"])}</b> overall. In the round after a lost round: <b>{p0(r["trade_l"])}</b> traded '
             f'and <b>{p0(r["alone_l"])}</b> died alone (after a win: {p0(r["trade_w"])} and {p0(r["alone_w"])}). '
             f'Round after a loss won: <b>{p0(r["bounce"])}</b> (after a win: {p0(r["keep"])}).')
    tiles = "".join(
        f'<div class="tm-z {c}{" on" if k == mine else ""}"><div class="tm-h"><b>{_e(name)}</b><span>{_e(tag)}</span></div>'
        f'<p>{_e(txt)}</p>{"<p class=tm-you>Your squad this match</p>" if k == mine else ""}</div>'
        for k, name, tag, c, txt in zones)
    return (f'<section class="card s12 tmx"><div class="cb"><div class="tm-k">Amy Edmondson’s 2×2 team performance matrix</div>'
            f'<h2>Why safety enables accountability</h2>'
            f'<p class="desc">A demo shows behaviour, not feelings, so this reads it from play: <i>standards</i> = how often the squad '
            f'trades its deaths (30%+ is high), <i>safety</i> = whether that holds in the round after a lost round.</p>'
            f'<div class="tm-g">{tiles}</div><p class="tm-f">{facts}</p></div></section>')


def round_scorecard(m: dict, replay: dict) -> list:
    """Per replay round: winner side, why (elimination / bomb / defuse / time) and whether your team won."""
    rl = m.get("rounds_list") or []
    pr = {x["round"]: x for x in (m.get("rounds") or {}).get("per_round") or []}
    tac = {x["round"]: x for x in ((m.get("tactics") or {}).get("rounds") or [])}
    out = []
    for R in replay["rounds"]:
        n = R["n"]
        w = rl[n - 1].get("winner") if n - 1 < len(rl) else None
        mine = pr.get(n, {})
        side = {"T": 2, "CT": 3}.get(mine.get("side"))
        tr = tac.get(n, {})
        f = max(0, min((R["end"] - R["t0"]) // R["step"], len(R["players"][0]["l"]) - 1)) if R.get("players") else 0
        alive = {2: 0, 3: 0}
        for p in R.get("players") or []:
            alive[p["t"]] += p["l"][f:f + 1] == "1"
        lost = {2: 3, 3: 2}.get(w)
        why = ("bomb" if tr.get("exploded") else "defuse" if tr.get("defused")
               else "elim" if lost and alive.get(lost) == 0 else "bomb" if w == 2 else "time" if w == 3 else None)
        out.append(dict(n=n, w=w, why=why, side=side, won=mine.get("won")))
    return out


def _layers_css() -> str:
    from layers import CSS
    from plays import CSS as P
    from standouts import CSS as S
    return CSS + P + S


def _pro_css() -> str:
    from pro_compare import CSS as a
    from pro_positions import CSS as b
    return a + b


def render(meta: dict, m: dict, duels, replay: dict | None = None, profile: dict | None = None) -> str:
    m = _fresh(m)
    rx, a, cp, du, rs, ut = (m["reaction"], m["accuracy"] or {}, m["placement"] or {}, m["duels"],
                             m["rounds"] or {}, m["utility"])
    rt = m.get("rating") or {}
    prof = profile or {}
    display = prof.get("name") or m["player_name"]
    hes_ms = m["settings"]["hesitation_ms"]

    # header
    won, lost = rs.get("rounds_won"), rs.get("rounds_lost")
    if won is None or (won == 0 and lost == 0):
        result_html = ""
    else:
        res, cls = ("Victory", "good") if won > lost else ("Defeat", "critical") if lost > won else ("Tie", "warning")
        _rk = (m.get("ranks") or {}).get(str(m.get("player")))
        rank_html = (f'<div class="score-r" title="{"CS Rating" if _rk["kind"] == "premier" else "Skill group"} after this match">'
                     f'{rank_badge(_rk)}</div>') if _rk else ""
        result_html = (f'<div class="score {cls}" aria-label="{res} {won} to {lost}"><b><em>{won}</em><i>:</i>{lost}</b>'
                       f'<span>{res}</span>{rank_html}</div>')
    avatar = (f'<img src="{prof["avatar"]}" alt="">' if prof.get("avatar")
              else f'<span class="initials">{_e(display[:2].upper())}</span>')
    level = f'<span class="lvl" title="Steam level">{_e(prof["level"])}</span>' if prof.get("level") is not None else ""
    loc = f'<span class="loc">{_e(prof["location"])}</span>' if prof.get("location") else ""

    # ---------- overview
    r3me = (m.get("rating3") or {}).get("me")
    zones = [(0.4, 0.85, "critical", "Below average"), (0.85, 1.15, "neutral", "Average"), (1.15, 1.8, "good", "Above average")]
    if r3me:
        rating_g = (gauge(r3me["rating3"], 0.4, 1.8, zones, num(r3me["rating3"]), "HLTV Rating 3.0≈",
                          ticks=(0.4, 0.85, 1.15, 1.8), size=280, gold=star(r3me["rating3"], 1.30))
                    + f'<div class="mini">Rating 2.0≈ {num(rt.get("rating2"))} · Swing {r3me["swing_pct"]:+.2f}%</div>')
    else:
        rating_g = gauge(rt.get("rating2"), 0.4, 1.8, zones, num(rt.get("rating2")), "HLTV Rating 2.0≈",
                         ticks=(0.4, 0.85, 1.15, 1.8), size=280, gold=star(rt.get("rating2"), 1.30))
    on_shot = (rx.get("on_to_shot_ms") or {}).get("median")
    trig_zones = [(0, 120, "good", "Decisive"), (120, 200, "warning", "Hesitant"), (200, 400, "critical", "Severe hesitation")]
    trig_star = star(on_shot, 60, False) and (rx.get("hesitation_rate") or 0) < 0.1      # same bar as the Standout takeaway
    trig_g = gauge(on_shot, 0, 400, trig_zones, ms(rx.get("on_to_shot_ms")), "on target → shot",
                   ticks=(0, 120, 200, 400), size=250, gold=trig_star)
    trig_cls = "neutral" if on_shot is None else "gold" if trig_star else "good" if on_shot <= 120 else "warning" if on_shot <= 200 else "critical"
    trig_lab = {"gold": "Outstanding", "good": "Decisive", "warning": "Hesitant", "critical": "Severe hesitation"}.get(trig_cls, "")
    trig_kpi = (kpi(ms(rx.get("on_to_shot_ms")), "crosshair on enemy → first shot (median)", trig_cls, trig_lab,
                    f'hesitations {pct(rx.get("hesitation_rate"))} of aimed duels · freezes {rx.get("freezes", 0)}')
                + '<p class="desc center-t">Under 120 ms is decisive. Details on the Aim tab.</p>')
    kd = rs.get("kd")
    core = "".join([
        stat("K / D / A", f'{rs.get("kills", "—")} / {rs.get("deaths", "—")} / {rs.get("assists", "—")}', f'K/D {num(kd)}'),
        stat("ADR", num(rs.get("adr"), "{:.0f}"), "damage per round"),
        stat("Impact", num(rt.get("impact")), "Rating 2.0 impact"),
        stat("Multi-kills", ", ".join(f"{k}: {v}" for k, v in rs.get("multikills", {}).items()) or "—", "rounds with 2+ kills"),
    ])
    try:
        import openings as _op
        _o = _op.openings(m, replay)
    except Exception:
        _o = None
    if _o:
        op_w, op_n, op_rate = _o["w"], _o["n"], _o["win"]
    else:
        op_w, op_n, op_rate = rs.get("opening_wins", 0), rs.get("opening_attempts", 0), rs.get("opening_win_rate")
    rings_over = "".join([
        ring(rs.get("kast"), "KAST", "kill/assist/survive/trade", cls="gold" if star(rs.get("kast"), .85) else grade(rs.get("kast"), .72, .64)),
        ring(m.get("hs_pct"), "HS kills", "share of kills", cls="gold" if star(m.get("hs_pct"), .65) else grade(m.get("hs_pct"), .5, .38)),
        ring(op_rate, "Opening duels", f'{op_w}/{op_n} won',
             cls="gold" if star(op_rate, .7) and op_n >= 5 else grade(op_rate, .55, .45)),
        ring(rs.get("traded_death_rate"), "Deaths traded", "within 5 s", cls=grade(rs.get("traded_death_rate"), .35, .22)),
    ])
    tend = "".join(
        f'<li class="st {STATUS[s][1]}"><span class="ic" aria-hidden="true">{STATUS[s][2]}</span>'
        f'<span class="tl">{STATUS[s][0]}</span><span class="tx">{_e(t)}</span></li>'
        for s, t in sorted(m["tendencies"], key=lambda x: SEV_ORDER.get(x[0], 3))) \
        or '<li class="muted">Not enough data for observations.</li>'
    bw = m.get("best_weapon")
    best = (f'<div class="bw"><div class="bw-n">{_e(weapon_name(bw["weapon"]))}</div>'
            f'<div class="bw-s"><span><b>{bw["kills"]}</b>kills</span><span><b>{pct(bw["acc"])}</b>accuracy</span>'
            f'<span><b>{pct(bw["hs_kills"])}</b>HS kills</span><span><b>{bw["damage"]:.0f}</b>damage</span></div></div>'
            if bw else '<p class="muted">—</p>')

    try:
        import match_coach
        coach_html = coach_card(m, duels, replay, match_coach.baseline(meta.get("folder") and Path(meta["folder"]), m))
    except Exception as e:                       # never let coaching break the report
        coach_html = card("Coach: this match", f'<p class="muted">Not available: {_e(e)}</p>', 12)
    try:
        import layers
        nv, grid = layers.context(meta.get("folder"), meta.get("map"), replay)
        la = layers.analyse(m, duels, replay, nv, grid)
        layers_html = layers.match_card(la, card)
    except Exception as e:
        la, layers_html = None, ""
    try:
        import standouts
        standout_html = standouts.card(m, la, meta.get("folder"), card)
    except Exception:
        standout_html = ""
    overview = (
        '<div class="grid">'
        + card("Rating", rating_g, 4, cls="center")
        + card("Match", f'<div class="stats four">{core}</div>{lobby_html(m)}<div class="rings">{rings_over}</div>{GUIDE_NOTE}', 8)
        + standout_html
        + coach_html
        + layers_html
        + highlights(m, replay)
        + card("Rounds", round_strip(rs.get("per_round", [])), 12, sub="hover a round for details")
        + rating3_cards(m)
        + card("Best weapon", best, 5 if rating3_cards(m) else 12, cls="solo")
        + '</div>')

    # ---------- aim
    if a:
        sit = metric_bars([
            ("First bullet", a.get("first_bullet_acc"), f'{pct(a.get("first_bullet_acc"))} · {a.get("first_bullets", 0)} shots',
             grade(a.get("first_bullet_acc"), .35, .25), .30, "First shot of each burst or tap, enemy in sight"),
            ("Bullets 2–3 (burst)", a.get("burst_acc"), pct(a.get("burst_acc")),
             grade(a.get("burst_acc"), .30, .20), .25, "2nd and 3rd bullet of a burst (rifles, SMGs)"),
            ("Bullets 4+ (spray)", a.get("spray_acc"), f'{pct(a.get("spray_acc"))} · {a.get("spray_shots", 0)} shots',
             grade(a.get("spray_acc"), .22, .14), .18, "4th bullet onwards of a spray"),
        ], max_v=.6)
        overall = metric_bars([
            ("Enemy in sight", a.get("spotted_acc"), pct(a.get("spotted_acc")), grade(a.get("spotted_acc"), .30, .22), .26,
             "Shots fired with an enemy in sight in the last 0.5 s"),
            ("Hit the head", a.get("head_acc"), pct(a.get("head_acc")), grade(a.get("head_acc"), .18, .11), .14,
             "Shots (enemy in sight) that hit the head"),
            ("All shots", a.get("all_shots_acc"), f'{a.get("hits", 0)}/{a.get("shots", 0)} · {pct(a.get("all_shots_acc"))}',
             grade(a.get("all_shots_acc"), .25, .17), .21, "Every bullet, including wallbangs and spam"),
        ], max_v=.6)
        acc_body = ('<div class="two-col"><div><h3>By bullet in a burst</h3>' + sit
                    + '</div><div><h3>Overall</h3>' + overall + '</div></div>'
                    + '<p class="desc">Hit rate = % of shots that damaged an enemy. The white tick on each bar is a typical '
                      'matchmaking value.</p>' + GUIDE_NOTE)
    else:
        acc_body = '<p class="muted">No shots.</p>'
    bb = [(b["bullet"], b["acc"], f'Bullet {b["bullet"]}: {pct(b["acc"])} of {b["shots"]} shots hit',
           "first" if b["bullet"] == 1 else "") for b in a.get("by_bullet", []) if b["shots"]]
    moving = a.get("moving_first_bullet_rate")
    mv_cls = grade(moving, .15, .30, higher=False)
    move_body = (
        kpi(pct(moving), "of first bullets fired while moving", mv_cls,
            {"good": "Stopped before shooting", "warning": "Sometimes moving", "critical": "Often moving"}.get(mv_cls, ""))
        + metric_bars([("Stopped", a.get("stopped_first_acc"), pct(a.get("stopped_first_acc")) + " hit", "good", None,
                        "First-bullet hit rate when you were stopped"),
                       ("Moving", a.get("moving_first_acc"), pct(a.get("moving_first_acc")) + " hit", "critical", None,
                        "First-bullet hit rate when you were still moving")])
        + f'<p class="desc">First-bullet hit rate when stopped vs moving (faster than 34% of the gun\'s top speed, e.g. 73 u/s with an AK, 82 with a pistol: '
            f'below that the first shot is fully accurate even while still sliding). '
          'The gap is what counter-strafing is worth to you.</p>') if a else '<p class="muted">No shots.</p>'
    cp_body = ('<div class="cp">' + crosshair_target(cp) + '<div class="stats one">'
               + stat("Median distance", f'{cp["median_deg"]:.1f}°', "to the head at first sight")
               + stat("Within 5°", pct(cp["within_5"]), f'within 2°: {pct(cp["within_2"])}')
               + stat("Height", "level" if abs(cp["median_pitch_signed"]) < .5 else
                      f'{abs(cp["median_pitch_signed"]):.1f}° ' + ("low" if cp["median_pitch_signed"] > 0 else "high"),
                      f'too low {pct(cp["too_low_share"])} · too high {pct(cp["too_high_share"])}')
               + '</div></div>') if cp else '<p class="muted">Not enough duels.</p>'
    wmax = max([w["kills"] for w in m["weapons"]] + [1])
    wrows = [[("★ " if bw and w["weapon"] == bw["weapon"] else "") + _e(weapon_name(w["weapon"])),
              f'<div class="ib"><div class="ib-f" style="width:{w["kills"] / wmax * 100:.0f}%"></div><b>{w["kills"]}</b></div>',
              w["shots"], pct(w["acc"]), pct(w["head_hit_share"]), pct(w["hs_kills"]), f'{w["damage"]:.0f}']
             for w in m["weapons"]]
    ef = m.get("efficiency") or {}
    if ef.get("bullets"):
        eff_body = ('<div class="kpis">'
            + kpi(pct(ef["bullet_hit_rate"]), "bullets that did damage", grade(ef["bullet_hit_rate"], .25, .17),
                  f'{ef["bullets_hit"]} of {ef["bullets"]}', "every gun bullet you fired")
            + kpi(num(ef["damage_per_bullet"], "{:.1f}"), "damage per bullet", grade(ef["damage_per_bullet"], 7, 5),
                  "", f'{num(ef.get("damage_per_hit"), "{:.0f}")} per bullet that hit')
            + kpi(num(ef.get("bullets_per_kill"), "{:.1f}"), "bullets per kill",
                  grade(ef.get("bullets_per_kill"), 12, 18, higher=False), "",
                  f'{num(ef.get("hits_per_kill"), "{:.1f}")} hits per kill · {ef["gun_kills"]} gun kills')
            + kpi(num(ef.get("bullets_to_first_hit"), "{:.0f}"), "bullets before your first hit",
                  grade(ef.get("bullets_to_first_hit"), 2, 3.5, higher=False), "median per duel",
                  f'first bullet hit in {pct(ef.get("first_bullet_hit_duels"))} of duels')
            + kpi(str(ef["single_hit_kills"]), "single-hit kills", "neutral", pct(ef.get("single_hit_share")) + " of gun kills",
                  f'{ef["single_hit_head"]} of them headshots')
            + '</div>'
            + '<h3 style="margin-top:16px">Where your bullets went</h3>'
            + stack_bar([("hit the head", ef["head_hits"], "good"), ("hit the body", ef["body_hits"], "series"),
                         ("missed, enemy in sight", ef["missed_spotted"], "critical"),
                         ("missed, no enemy in sight", ef["missed_unspotted"], "neutral")], f'{ef["bullets"]} bullets')
            + spam_note(ef))
    else:
        eff_body = '<p class="muted">No shots.</p>'
    shooting = (
        '<div class="grid">'
        + card("Counter-strafing", move_body, 5)
        + card("Hit rate", acc_body, 7, sub="% of shots that damaged an enemy")
        + card("Spray control · hit % per bullet", columns(bb, note="bullet number in the burst/spray → hit % "
                                                                 "(rifles, SMGs, LMGs; enemy in sight). Gold = first bullet.") +
               f'<details><summary>Table</summary>{table(["Bullet", "Shots", "Hit %"], [[b["bullet"], b["shots"], pct(b["acc"])] for b in a.get("by_bullet", [])], num_cols=(1, 2))}</details>', 5)
        + card("Bullet efficiency", eff_body, 7, sub="what your bullets were worth")
        + card("Weapons", table(["Weapon", "Kills", "Shots", "Hit %", "Hits on head", "HS kills %", "Damage"], wrows,
                                num_cols=(2, 3, 4, 5, 6)) if wrows else '<p class="muted">No weapon data.</p>', 12)
        + '</div>')

    # ---------- reaction
    tiles = [("Seen → on target", "seen_to_on_ms", "crosshair reaches the opponent"), ("Seen → first shot", "seen_to_shot_ms", "reaction"),
             ("Time to damage", "seen_to_damage_ms", "hit, won or not"), ("Time to kill", "seen_to_kill_ms", "duels you won")]
    top = max([rx[k].get("p75") or 0 for _, k, _ in tiles if rx.get(k)] or [0]) * 1.15 or 1   # one scale for all four
    react_stats = "".join(spread_stat(lab, rx.get(k), sub, top) for lab, k, sub in tiles)
    worst = sorted([d for d in duels if "FREEZE" in d.flags or "hesitation" in d.flags],
                   key=lambda d: ("FREEZE" not in d.flags, -(d.on_to_shot_ms or 0)))[:14]
    worst_rows = [[(f'<button type="button" class="rw" onclick="rpJump({d.seen_tick})">▶ 2D</button>' if replay else ""),
                   f'<code>demo_gototick {d.seen_tick}</code>', _e(d.enemy_name), _e(d.weapon), metres(d.distance),
                   '<span class="pill critical">never fired</span>' if d.on_to_shot_ms is None else
                   f'<span class="pill {"critical" if d.on_to_shot_ms > 250 else "warning"}">{d.on_to_shot_ms:.0f} ms</span>',
                   OUTCOME.get(d.outcome, _e(d.outcome))] for d in worst]
    aim = (
        '<div class="grid">'
        + sec("Before the fight", "where your crosshair was and how it got to the opponent")
        + card("Crosshair placement", cp_body, 6, sub="where your crosshair was when each enemy appeared")
        + flicks_card(duels)
        + sec("In the fight", "how fast you got on the opponent and clicked")
        + card("Duel timeline", reaction_pipeline(duels) + f'<div class="stats four" style="margin-top:14px">{react_stats}</div>', 12,
               sub=f"a typical duel you won: median of {len(won_duels(duels))} clean duels with every step "
                   "(one enemy, gun in hand, not already firing)")
        + card("Trigger discipline", trig_g, 6, cls="center")
        + card("Consistency", '<div class="rings">'
               + ring(rx.get("hesitation_rate"), "Hesitations", f"> {hes_ms:.0f} ms, of aimed duels",
                      cls="gold" if star(rx.get("hesitation_rate"), .05, False) else grade(rx.get("hesitation_rate"), .2, .35, higher=False))
               + ring(rx.get("first_to_damage_rate"), "Hit first", "duels you damaged first",
                      cls="gold" if star(rx.get("first_to_damage_rate"), .7) else grade(rx.get("first_to_damage_rate"), .55, .45))
               + f'</div><div class="big-n"><b class="{"critical" if rx.get("freezes", 0) else "good"}">{rx.get("freezes", 0)}</b>'
                 f'<span>freezes: aimed, never fired, died</span></div>', 6, cls="center")
        + '</div>')

    # ---------- duels & rounds
    def wr_row(lab, w, cls=None):
        rate = w["rate"] if w and w["n"] else None
        return (lab, rate, f'{pct(rate)} ({w["wins"]}/{w["n"]})' if rate is not None else "no duels",
                cls or grade(rate, .55, .45))
    dist_lab = {"close (<500u)": "Close (under 13 m)", "mid (500-1500u)": "Mid (13–38 m)", "long (1500u+)": "Long (over 38 m)"}
    dist_rows = [wr_row(dist_lab.get(k, k), v) for k, v in du["by_distance"].items()]
    dtb = rs.get("death_time_buckets", {})
    cl = rs.get("clutches", [])
    dw = du["overall"]
    try:
        tilt = tilt_card(tilt_check(m, duels))
    except Exception:
        tilt = ""
    try:
        pk = peek_card(duels, replay)
    except Exception:
        pk = ""
    try:
        died = died_card(m, duels, replay)
    except Exception:
        died = ""
    try:
        import pressure
        import pandas as _pd
        _sh = Path(meta["folder"]) / "shots.csv" if meta.get("folder") else None
        pr_card = pressure_card(pressure.counts(m, duels, _pd.read_csv(_sh) if _sh and _sh.exists() else None, replay),
                                "sprays and duels when it mattered most, vs normal", per_match=True)
    except Exception:
        pr_card = ""
    try:
        opening_html = opening_card(m, replay)
    except Exception:
        opening_html = ""
    bad = bad_duels(duels)
    bad_rows = [[(f'<button type="button" class="rw" onclick="rpJump({d.seen_tick})">▶ 2D</button>' if replay else ""),
                 f'<code>demo_gototick {d.seen_tick}</code>', _e(d.enemy_name), _e(d.weapon), metres(d.distance),
                 " ".join(f'<span class="pill {BAD_LABEL[k][0]}">{_e(BAD_LABEL[k][1] + extra)}</span>' for k, extra in why)
                 or '<span class="muted">nothing obvious: watch it</span>',
                 OUTCOME.get(d.outcome, _e(d.outcome))] for d, why, _ in bad]
    bad_card = card("Duels to rewatch", (table(["", "Jump in CS2", "Enemy", "Your weapon", "Distance", "What went wrong", "Outcome"], bad_rows)
                                         + '<p class="desc">Lost duels and duels that went badly (no kill), most mistakes first. '
                                           'Slow click = 150 ms+ from on target to the shot · crosshair far off = 10°+ '
                                           'when the opponent appeared · opponent hit first = they damaged you before you damaged them.</p>')
                    if bad_rows else '<p class="muted">No lost or bad duels.</p>', 12, sub="▶ 2D opens the moment in the 2D review")
    duels_tab = (
        '<div class="grid">'
        + sec("Duels", "who won the gunfights, and where")
        + card("Duel win %", f'<div class="big-n"><b class="{grade(dw["rate"], .55, .45)}">{pct(dw["rate"])}</b>'
                             f'<span>{dw["wins"]} of {dw["n"]} decided duels won</span></div>'
               + hbars([wr_row("Peeking (you moving)", du["peek"]), wr_row("Holding (you still)", du["hold"])]), 4)
        + card("Duel win % by distance", hbars(dist_rows), 4, sub="1 unit ≈ 2.5 cm")
        + card("Duel win % by weapon type", hbars([wr_row(WCLASS.get(k, k.capitalize()), v) for k, v in du["by_class"].items()]), 4)
        + bad_card
        + opening_html
        + tilt
        + pr_card
        + (sec("Peeks", "how you moved into fights, and when it didn't suit the situation") + pk if pk else "")
        + sec("Deaths", "how and when you died")
        + died
        + card("When you die", columns([(k, v, f"{v} deaths at {k}", "alt") for k, v in dtb.items()],
                                       height=140, axis_fmt=lambda g: f"{g:.0f}", note="seconds into the round → deaths"), 6)
        + sec("Rounds", "damage and trades round by round")
        + card("Damage dealt vs taken", (
            '<div class="stats">'
            + stat("Dealt per round", num(ef.get("dealt_per_round"), "{:.0f}"), f'{num(ef.get("damage_dealt"), "{:.0f}")} total, incl. utility')
            + stat("Taken per round", num(ef.get("taken_per_round"), "{:.0f}"), f'{num(ef.get("damage_taken"), "{:.0f}")} total')
            + '</div>'
            + f'<div class="big-n"><b class="{grade(ef.get("damage_ratio"), 1.2, .9)}">{num(ef.get("damage_ratio"))}</b>'
              f'<span>damage ratio (dealt ÷ taken)</span></div>') if ef.get("damage_dealt") is not None else
            '<p class="muted">No damage data.</p>', 6)
        + card("Trades & clutches", '<div class="stats">'
               + stat("Trade kills", rs.get("trade_kills", 0), "you avenged a teammate within 5 s")
               + stat("Deaths traded", pct(rs.get("traded_death_rate")), "a teammate got your killer")
               + '</div>' + clutch_list(cl), 6)
        + card("Damage per round", columns([(str(x["round"]), x["damage"], f'Round {x["round"]}: {x["damage"]:.0f} damage', "" if x["won"] else "alt")
                                            for x in rs.get("per_round", [])], height=150, axis_fmt=lambda g: f"{g:.0f}",
                                           note="round → damage dealt · teal = round won, orange = round lost"), 12)
        + '</div>')

    # ---------- utility
    utility_tab = utility_section(m, replay)

    squad_tab = squad_section(m, replay, meta.get("folder"))
    try:                                             # optional add-on (src/tactics)
        import tactics as _tac
        tactics_tab = _tac.match_tab(m, replay)
    except ImportError:
        tactics_tab = None

    # ---------- scoreboard & 2D
    score_tab = '<div class="grid">' + card(f"All {len(m.get('scoreboard') or []) or 10} players", scoreboard_html(m, main=Path(str(meta.get("folder") or "x")).parent.name != "players"), 12) + '</div>'
    review_tab = ('<div class="grid">' + card("Round replay", replay_section(replay, part="replay"), 8,
                                              sub="click map or Space: play/pause · ←/→ 2 s")
                  + '<div class="s4 solo stack">' + card("Buy this round", replay_section(replay, part="buy"), 12)
                  + card("Where you kill and die", replay_section(replay, part="kd"), 12) + '</div></div>') if replay else \
        '<div class="grid">' + card("Round replay", '<p class="muted">Not included in this report.</p>', 12) + '</div>'

    pro_tab = None
    try:                                         # a pro on this map has been analysed (app › Progress › Compare with a pro)
        import pro_compare
        pro_tab = pro_compare.match_tab(meta, m, replay, card)
    except Exception:
        pro_tab = None
    try:
        import plays
        plays_tab = plays.match_tab(meta, m, replay, card)
    except Exception:
        plays_tab = None
    tabs = [("overview", "Overview", overview), ("scoreboard", "Scoreboard", score_tab),
            ("aim", "Aim", aim), ("shooting", "Shooting", shooting),
            ("duels", "Fights", duels_tab), ("utility", "Utility", utility_tab),
            ("squad", "Squad", squad_tab)] + ([("tactics", "Tactics", tactics_tab)] if tactics_tab else []) + [
            *([("plays", "Suggested plays", plays_tab)] if plays_tab else []),
            *([("pro", "Pro", pro_tab)] if pro_tab else []),
            ("review", "2D review", review_tab)]
    nav = "".join(f'<button role="tab" type="button" data-tab="{k}" aria-selected="{"true" if i == 0 else "false"}">{lab}</button>'
                  for i, (k, lab, _) in enumerate(tabs))
    panels = "".join(f'<div class="panel" role="tabpanel" id="tab-{k}" {"" if i == 0 else "hidden"}>{body}</div>'
                     for i, (k, _, body) in enumerate(tabs))

    if replay:
        try:
            replay["score"] = round_scorecard(m, replay)
        except Exception:
            replay["score"] = None
        try:                                     # reports from before the replay stored the bomb
            from replay import bomb_from_tactics
            bomb_from_tactics(replay, m)
        except Exception:
            pass
    if replay:
        try:                                     # game icons for grenades and the buy panel (cached download, optional)
            import game_icons
            replay["icons"] = game_icons.icons_for(replay, allow_download=ICON_DOWNLOAD)
            for r in replay["rounds"]:
                for b in r.get("buy") or []:
                    b["gi"] = game_icons.icon_file(b["gun"]) if b.get("gun") else None
                    b["pi"] = game_icons.icon_file(b["pistol"]) if b.get("pistol") else None
        except Exception:
            pass
    if replay and replay.get("radar") and (ut or {}).get("spots"):
        from radar import to_pixel
        replay["util"] = [dict(p=[round(v) for v in to_pixel(replay["radar"], sp["x"], sp["y"])], k=sp["kind"],
                               tick=sp["tick"], r=sp["round"], n=sp["note"], q=sp.get("q", "neutral"), v=sp.get("v", 0))
                          for sp in ut["spots"]]
    title = f'{display} · {meta.get("map", "")} · match report'
    _r3 = (m.get("rating3") or {}).get("me")
    hero_r3 = (f'<span><b class="{"gold" if _r3["rating3"] >= 1.30 else ""}">{num(_r3["rating3"])}</b>Rating 3.0≈</span>' if _r3 else "")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="dc-render" content="{RENDER_VERSION}"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0a1220"><title>{_e(title)}</title>
<style>{CSS}{REPLAY_CSS}{CSS_OVERRIDES}{BARS_CSS}{_layers_css()}{_pro_css() if pro_tab else ""}</style></head>
<body><div class="viz-root"><div class="stars" aria-hidden="true"></div>
<div class="wrap">
<header class="hero">
 <div class="av">{avatar}</div>
 <div class="who"><h1>{_e(display)} {level}</h1>{loc}
  <div class="meta">{_e(meta.get("map", ""))}{" · " + _e(meta["date"]) if meta.get("date") else ""} · {rs.get("rounds", "?")} rounds · {rx.get("duels_total", 0)} duels analysed</div></div>
 <div class="hero-r">{result_html}
  <div class="hero-k">{hero_r3}<span><b>{num(rt.get("rating2"))}</b>Rating 2.0≈</span><span><b>{rs.get("kills", "—")}/{rs.get("deaths", "—")}</b>K/D</span>
  <span><b>{num(rs.get("adr"), "{:.0f}")}</b>ADR</span><span><b>{pct(m.get("hs_pct"))}</b>HS</span></div></div>
</header>
<nav class="tabs" role="tablist">{nav}</nav>
{panels}
<p class="foot">Generated by demo-checker · {_e(meta.get("demo", ""))}. Line of sight comes from the demo's spotted flag; smokes and flashes are not modelled. 1 unit ≈ 2.5 cm.</p>
</div>
{replay_section(replay, part="script") if replay else ""}
<div id="tip" role="tooltip"></div>
</div>
<script>{JS}</script></body></html>"""


def to_json(m: dict) -> str:
    def conv(o):
        if hasattr(o, "item"):
            return o.item()
        return str(o)
    return json.dumps(m, indent=2, default=conv)


# ----------------------------------------------------------------------------- styles & script

CSS = r"""
.viz-root{color-scheme:dark;
--bg:#060b16;--panel:rgba(10,20,32,.72);--panel-2:rgba(255,255,255,.035);--border:rgba(120,200,220,.14);--grid:rgba(160,200,220,.10);
--surface-1:#0c1624;--surface-2:#101c2c;--outline:#26405a;
--text-primary:#e6eef4;--text-secondary:#8fa3b3;--accent:#57cbde;--gold:#d8b25a;
--series-1:#35adbd;--series-2:#e76624;--good:#0aac23;--warning:#fbb315;--critical:#dc3c3d;--neutral:#5f7385;
--head:linear-gradient(90deg,rgba(53,173,189,.38),rgba(40,70,90,.28) 55%,rgba(120,28,40,.34))}
*{box-sizing:border-box} body{margin:0;background:#060b16}
.viz-root{position:relative;min-height:100vh;color:var(--text-primary);font:14px/1.5 "Motiva Sans","Segoe UI",Arial,sans-serif;
background:
 radial-gradient(ellipse 38% 70% at 0% 30%,rgba(40,120,200,.30),transparent 70%),
 radial-gradient(ellipse 30% 50% at 4% 85%,rgba(60,200,170,.20),transparent 70%),
 radial-gradient(ellipse 38% 70% at 100% 25%,rgba(40,130,210,.28),transparent 70%),
 radial-gradient(ellipse 30% 50% at 96% 80%,rgba(70,210,160,.20),transparent 70%),
 radial-gradient(ellipse 60% 40% at 50% 0%,rgba(53,173,189,.18),transparent 70%),
 linear-gradient(#070d1a,#050912)}
.stars{position:fixed;inset:0;pointer-events:none;opacity:.55;
background-image:radial-gradient(1.4px 1.4px at 7% 12%,#fff,transparent),radial-gradient(1px 1px at 18% 64%,#cfe,transparent),
radial-gradient(1.6px 1.6px at 31% 28%,#fff,transparent),radial-gradient(1px 1px at 44% 82%,#bdf,transparent),
radial-gradient(1.2px 1.2px at 58% 17%,#fff,transparent),radial-gradient(1px 1px at 66% 55%,#dff,transparent),
radial-gradient(1.6px 1.6px at 79% 36%,#fff,transparent),radial-gradient(1px 1px at 88% 72%,#cfe,transparent),
radial-gradient(1.3px 1.3px at 95% 8%,#fff,transparent),radial-gradient(1px 1px at 3% 92%,#fff,transparent);
background-size:420px 420px}
.wrap{position:relative;max-width:1560px;margin:0 auto;padding:24px 24px 40px}
a{color:var(--accent)} .muted{color:var(--text-secondary)} .small{font-size:12px}
.hero{display:flex;align-items:center;gap:22px;padding:22px 26px;border-radius:6px;
background:linear-gradient(100deg,rgba(53,173,189,.22),rgba(10,20,32,.65) 45%,rgba(110,26,38,.35));border:1px solid var(--border);backdrop-filter:blur(6px)}
.av{width:112px;height:112px;flex:none;padding:4px;border-radius:4px;
background:linear-gradient(135deg,#f3d27a,#b8862c 40%,#f0cf7a 70%,#8a6420);box-shadow:0 0 24px rgba(216,178,90,.35)}
.av img,.av .initials{width:100%;height:100%;display:block;object-fit:cover;border-radius:2px;background:radial-gradient(circle,#2fb6c4,#0b3a46 70%)}
.av .initials{display:grid;place-items:center;font-size:38px;font-weight:300;color:#e6fbff}
.who h1{margin:0;font-size:30px;font-weight:400;color:#fff;display:flex;align-items:center;gap:12px}
.lvl{font-size:14px;width:34px;height:34px;border-radius:50%;border:2px solid #6fa8ff;display:inline-grid;place-items:center;color:#fff}
.loc{color:#c9d6df;font-size:13px} .meta{color:var(--text-secondary);margin-top:6px}
.hero-r{margin-left:auto;display:flex;align-items:center;gap:26px}
.score{text-align:center;line-height:1;min-width:120px}
.score b{font-size:58px;font-weight:700;color:#fff;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.score b em{font-style:normal}
.score.good b em{color:#4fdc63} .score.critical b em{color:#ff6b6b} .score.warning b em{color:var(--warning)}
.score b i{font-style:normal;color:var(--text-secondary);margin:0 4px;font-weight:400}
.score>span{display:block;margin-top:6px;font-size:11px;letter-spacing:.18em;text-transform:uppercase;font-weight:600;color:var(--text-secondary)}
.score-r{margin-top:8px;font-size:13px;line-height:1.2} .score-r .cs-r{font-size:13px}
.hero-k{display:grid;grid-template-columns:repeat(auto-fit,minmax(0,auto));grid-auto-flow:column;gap:4px 22px}
.hero-k span{display:flex;flex-direction:column;font-size:11px;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.08em}
.hero-k b{font-size:26px;font-weight:600;color:#fff;letter-spacing:0;text-transform:none}
.tabs{display:flex;gap:4px;margin:18px 0 16px;border-bottom:1px solid var(--border);position:sticky;top:0;z-index:5;
background:linear-gradient(#070d1aee,#070d1acc);backdrop-filter:blur(8px);padding-top:6px}
.tabs button{font:inherit;font-size:14.5px;color:var(--text-secondary);background:none;border:0;padding:10px 18px;cursor:pointer;
border-bottom:2px solid transparent;margin-bottom:-1px}
.tabs button:hover{color:#fff} .tabs button[aria-selected="true"]{color:#fff;border-bottom-color:var(--accent);
background:linear-gradient(0deg,rgba(87,203,222,.14),transparent)}
.grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:16px;align-items:stretch}
.card{background:var(--panel);border:1px solid var(--border);border-radius:6px;overflow:hidden;backdrop-filter:blur(6px)}
.card header{display:flex;align-items:baseline;gap:10px;padding:9px 16px;background:var(--head)}
.card h2{margin:0;font-size:15.5px;font-weight:400;color:#fff;letter-spacing:.01em} .card header small{color:#a9bccb;font-size:12px}
.cb{padding:16px}
.stack{display:flex;flex-direction:column;gap:16px;min-width:0;align-self:start;position:sticky;top:56px} .stack>.card{width:100%}
@media(max-width:1200px){.stack{position:static}}
.s3{grid-column:span 3}.s4{grid-column:span 4}.s5{grid-column:span 5}.s6{grid-column:span 6}.s7{grid-column:span 7}.s8{grid-column:span 8}.s12{grid-column:span 12}
@media(max-width:1200px){.s3,.s4{grid-column:span 6}.s5,.s7,.s8,.solo{grid-column:span 12}}
@media(max-width:760px){.grid>.card{grid-column:span 12}.hero{flex-wrap:wrap}.hero-r{margin-left:0;flex-wrap:wrap}}
.center .cb{display:flex;flex-direction:column;align-items:center;justify-content:center} .center .hbars,.center .desc{width:100%}
.stats{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px} .stats.four{grid-template-columns:repeat(4,minmax(0,1fr))} .stats.two{grid-template-columns:repeat(2,minmax(0,1fr))}
.stat{background:var(--panel-2);border-radius:4px;padding:10px 12px;border-left:2px solid rgba(87,203,222,.5)}
.sl{font-size:11px;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.07em} .sv{font-size:24px;color:#fff;font-weight:500} .stats.four .sv{font-size:clamp(17px,1.6vw,24px);white-space:nowrap}
.ss{font-size:12px;color:var(--text-secondary)}
.rings{display:flex;flex-wrap:wrap;gap:10px 12px;justify-content:space-around;margin-top:14px} .rings.six{margin-top:0}
.ring{text-align:center;width:112px} .r-track{fill:none;stroke:rgba(255,255,255,.07)} .r-val{fill:none;stroke:var(--series-1);stroke-linecap:round}
.r-txt{fill:#fff;font-size:19px;font-weight:600;text-anchor:middle} .r-lab{font-size:13px;color:#dce8ef;margin-top:2px} .r-sub{font-size:11.5px;color:var(--text-secondary)}
.gauge{width:100%;text-align:center;margin:0 auto} .gauge svg{width:100%;display:block;overflow:visible}
.g-track{fill:none;stroke:rgba(255,255,255,.07);stroke-linecap:round}
.g-fill{fill:none;stroke-linecap:round;stroke:var(--series-1);filter:drop-shadow(0 0 6px currentColor)}
.g-fill.good{stroke:var(--good);color:rgba(10,172,35,.55)} .g-fill.warning{stroke:var(--warning);color:rgba(251,179,21,.5)}
.g-fill.critical{stroke:var(--critical);color:rgba(220,60,61,.55)} .g-fill.neutral{stroke:var(--series-1);color:rgba(53,173,189,.55)}
.g-knob{fill:#fff} .gauge+.hbars{margin-top:16px}
.g-band{fill:none;stroke-width:2.5;stroke-linecap:round;opacity:.55}
.g-band.good{stroke:var(--good)} .g-band.warning{stroke:var(--warning)} .g-band.critical{stroke:var(--critical)} .g-band.neutral{stroke:var(--neutral)}
.g-mark{stroke:rgba(6,11,22,.9);stroke-width:2}
.g-tick{fill:var(--text-secondary);font-size:10px;text-anchor:middle;dominant-baseline:middle}
.g-num{fill:#fff;font-size:34px;font-weight:600;text-anchor:middle;letter-spacing:-.02em}
.g-sub{fill:var(--text-secondary);font-size:10.5px;text-anchor:middle;letter-spacing:.02em}
.pill{display:inline-block;white-space:nowrap;margin-top:2px;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:600;background:rgba(255,255,255,.08)}
.pill.good{background:rgba(10,172,35,.18);color:#5fe07a} .pill.warning{background:rgba(251,179,21,.18);color:#ffd166}
.pill.critical{background:rgba(220,60,61,.2);color:#ff8a8a} .pill.neutral{background:rgba(95,115,133,.3);color:#c9d6df}
.mini{font-size:12.5px;color:var(--text-secondary);margin-top:6px}
.big-n{text-align:center;margin:10px 0 14px} .big-n b{display:block;font-size:40px;font-weight:600;color:#fff;line-height:1.1}
.big-n span{font-size:12.5px;color:var(--text-secondary)}
ul.tend{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:1fr 1fr;gap:8px}
@media(max-width:1000px){ul.tend{grid-template-columns:1fr}}
.st{display:grid;grid-template-columns:20px 1fr;gap:2px 10px;padding:10px 12px;border-radius:4px;background:var(--panel-2);border-left:3px solid var(--neutral)}
.st.critical{border-left-color:var(--critical)} .st.warning{border-left-color:var(--warning)} .st.good{border-left-color:var(--good)}
.st .tl{font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--text-secondary)} .st .tx{grid-column:2;color:#dce8ef;font-size:13px}
.ic{display:inline-grid;place-items:center;width:20px;height:20px;border-radius:50%;font-size:11px;font-weight:700;color:#fff;background:var(--neutral)}
.critical .ic{background:var(--critical)} .warning .ic{background:var(--warning);color:#191919} .good .ic{background:var(--good)}
.bw-n{font-size:28px;color:#fff;font-weight:500;margin-bottom:10px}
.bw-s{display:grid;grid-template-columns:1fr 1fr;gap:8px} .bw-s span{background:var(--panel-2);padding:8px 10px;border-radius:4px;font-size:12px;color:var(--text-secondary)}
.bw-s b{display:block;font-size:20px;color:#fff;font-weight:500}
.rstrip{display:flex;gap:4px}
.rs{flex:1 1 0;min-width:34px;border-radius:4px;padding:5px 0;text-align:center;background:var(--panel-2);border-top:3px solid var(--neutral);outline:none;cursor:default}
.rs.w{border-top-color:var(--series-1);background:rgba(53,173,189,.12)} .rs.l{border-top-color:var(--series-2);background:rgba(231,102,36,.10)}
.rs:hover,.rs:focus{filter:brightness(1.35)} .rs-n{font-size:11px;color:var(--text-secondary)} .rs-k{font-size:9px;color:#fff;letter-spacing:1px;min-height:14px}
.rs-d{font-size:12px;color:#ff8a8a;min-height:16px} .rs-half{width:14px}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:var(--text-secondary);margin-top:10px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.lg{display:inline-block;width:12px;height:12px;border-radius:3px} .lg.rw{background:var(--series-1)} .lg.rl{background:var(--series-2)}
.lg.s0{background:#2c7f8b}.lg.s1{background:var(--warning)}.lg.s2{background:var(--series-1)}.lg.s3{background:#9be3ec}
.lg.dot{border-radius:50%} .lg.dot.k{background:var(--series-1)} .lg.dot.d{background:var(--series-2)} .lg.dot.n{background:var(--neutral)}
.lg.dot.head{background:transparent;border:2px solid #fff}
.hbars{display:grid;gap:10px} .hb{display:grid;grid-template-columns:150px 1fr 96px;gap:10px;align-items:center;outline:none}
.hb-l{font-size:13px;color:#dce8ef} .hb-t{height:12px;background:rgba(255,255,255,.06);border-radius:0 4px 4px 0}
.hb-f{height:100%;background:var(--series-1);border-radius:0 4px 4px 0} .hb-f.alt{background:var(--series-2)} .hb-f.good{background:var(--good)} .hb-f.critical{background:var(--critical)} .hb-f.neutral{background:var(--neutral)}
.hb-v{font-size:12.5px;color:var(--text-secondary);text-align:right;font-variant-numeric:tabular-nums}
.hb:hover .hb-f,.hb:focus .hb-f{filter:brightness(1.2)}
.chart{margin-top:4px} .plot{position:relative;display:flex;align-items:flex-end;gap:5px;padding-left:40px;border-bottom:1px solid rgba(255,255,255,.25)}
.gl{position:absolute;left:40px;right:0;border-top:1px solid var(--grid)} .gl span{position:absolute;left:-40px;top:-9px;font-size:11px;color:var(--text-secondary);width:34px;text-align:right}
.col{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;position:relative;outline:none}
.bar{width:100%;max-width:26px;background:var(--series-1);border-radius:4px 4px 0 0;position:relative;z-index:1} .bar.alt{background:var(--series-2)}
.col:hover .bar,.col:focus .bar{filter:brightness(1.25)}
.xl{position:absolute;bottom:-20px;font-size:11px;color:var(--text-secondary)} .axis-note{margin-top:26px;font-size:12px;color:var(--text-secondary)}
.pipe{padding:4px 0 50px;position:relative} .pipe-marks.up-row{height:46px}
.up-row .pm:not(.up){visibility:hidden} .pipe-marks:not(.up-row) .pm.up{visibility:hidden}
.up-row .pm{top:auto;bottom:0;display:flex;flex-direction:column-reverse} .pipe-bar{display:flex;height:30px;border-radius:4px;overflow:hidden;background:rgba(255,255,255,.05)}
.seg{display:grid;place-items:center;font-size:12px;font-weight:600;color:#071016;outline:none;border-right:2px solid #0c1624}
.seg.s0{background:#2c7f8b;color:#e6fbff}.seg.s1{background:var(--warning)}.seg.s2{background:var(--series-1)}.seg.s3{background:#9be3ec}
.seg:hover,.seg:focus{filter:brightness(1.15)}
.pipe-marks{position:relative;height:0} .pm{position:absolute;top:0;transform:translateX(-50%);text-align:center;white-space:nowrap}
.pm i{display:block;width:2px;height:8px;background:rgba(255,255,255,.5);margin:0 auto} .pm b{display:block;font-size:12px;font-weight:500;color:#dce8ef}
.pm em{display:block;font-style:normal;font-size:11px;color:var(--text-secondary)}
.pm.first{transform:none;text-align:left} .pm.first i{margin:0} .pm.last{transform:translateX(-100%);text-align:right} .pm.last i{margin:0 0 0 auto}
.cp{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:16px;align-items:center}
.stats.one{grid-template-columns:1fr}
@media(max-width:760px){.cp{grid-template-columns:1fr}}
.target{max-width:340px;margin:0 auto} .target svg{width:100%;display:block}
.t-ring{fill:none;stroke:rgba(255,255,255,.14)} .t-axis{stroke:rgba(255,255,255,.08)} .t-lab{fill:var(--text-secondary);font-size:10px}
.t-head{fill:none;stroke:#fff;stroke-width:2} .t-dot{stroke:#0c1624;stroke-width:2;outline:none} .t-dot.k{fill:var(--series-1)} .t-dot.d{fill:var(--series-2)} .t-dot.n{fill:var(--neutral)}
.t-dot:hover,.t-dot:focus{stroke:#fff} .t-dir{fill:var(--text-secondary);font-size:10.5px;text-anchor:middle}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:13px}
th{text-align:left;font-weight:500;color:var(--text-secondary);font-size:11.5px;border-bottom:1px solid var(--border);padding:7px 8px;text-transform:uppercase;letter-spacing:.05em}
td{border-bottom:1px solid var(--grid);padding:7px 8px;color:#dce8ef} .n{text-align:right} tbody tr:hover td{background:rgba(87,203,222,.05)}
tr.me td{background:rgba(216,178,90,.10);color:#fff} tr.me td:first-child{box-shadow:inset 3px 0 0 var(--gold)}
.rbar{position:relative;height:22px;background:rgba(255,255,255,.05);border-radius:3px;min-width:120px}
.rbar-f{position:absolute;inset:0 auto 0 0;border-radius:3px;opacity:.75} .rbar-f.good{background:var(--good)} .rbar-f.critical{background:var(--critical)} .rbar-f.neutral{background:var(--neutral)}
.rbar b{position:relative;padding-left:8px;line-height:22px;color:#fff}
.ib{position:relative;height:18px;min-width:80px;background:rgba(255,255,255,.05);border-radius:3px} .ib-f{position:absolute;inset:0 auto 0 0;background:var(--series-1);border-radius:3px;opacity:.8}
.ib b{position:relative;padding-left:6px;font-size:12px;line-height:18px;color:#fff}
h3{font-size:14px;font-weight:500;color:#dce8ef;margin:4px 0 6px} h3+table{margin-bottom:16px}
code{font-size:12px;color:#b9c9d4;background:rgba(0,0,0,.35);padding:1px 6px;border-radius:3px}
.desc{color:var(--text-secondary);font-size:12.5px;margin:10px 0 0}
details{margin-top:10px} summary{cursor:pointer;color:var(--accent);font-size:13px}
.rw{font:inherit;font-size:12px;padding:3px 10px;border-radius:3px;border:0;cursor:pointer;color:#fff;background:linear-gradient(90deg,#1f9fb0,#2a6fd6)}
#tip{position:fixed;pointer-events:none;background:#e6eef4;color:#0a1220;font-size:12.5px;padding:5px 9px;border-radius:4px;opacity:0;transition:opacity .08s;z-index:50;max-width:340px}
.foot{color:var(--text-secondary);font-size:12px;margin-top:18px}
"""

CMP_CSS = r"""
.sec{grid-column:span 12;display:flex;align-items:baseline;gap:12px;margin:18px 2px -4px;border-bottom:1px solid var(--border);padding-bottom:6px}
.sec h2{font-size:15px;letter-spacing:.06em;text-transform:uppercase;color:var(--accent);margin:0;font-weight:600}
.sec span{font-size:12.5px;color:var(--text-secondary)}
div.stats.six{grid-template-columns:repeat(6,minmax(0,1fr))} @media(max-width:1100px){div.stats.six{grid-template-columns:repeat(3,1fr)}}
.op-pills{margin-top:14px}
.stat.gold{border-left-color:var(--gold)} .stat.gold .sv{color:var(--gold);font-weight:700}
.stat.good .sv{color:#5fe07a} .stat.critical .sv{color:#ff8a8a}
button.pill{border:0;cursor:pointer;font:inherit;font-size:12px} button.pill:hover{filter:brightness(1.25)}
.pill.bad{background:rgba(229,83,75,.16);color:#ff8f87}
.cmp.pr small{color:var(--text-secondary);font-size:11px;font-weight:400} .cmp.pr tr.base td{color:#fff}
.cmp.pr tr.any td{border-top:1px solid var(--border);font-weight:600} .cmp td.good{color:var(--c-good,#46c08b)} .cmp td.bad{color:#ff8f87}
.pr-notes li{margin:10px 0 0;padding-left:12px;border-left:3px solid var(--warning,#f0a030)}
.cl-h{display:flex;align-items:baseline;gap:10px;margin:12px 0 8px} .cl-h b{font-size:24px;color:#fff} .cl-h b.gold{color:var(--gold)}
.cl-h span{color:var(--text-secondary);font-size:13px} .cl-pills{display:flex;flex-wrap:wrap;gap:6px}
.pill.gold{background:rgba(242,194,48,.16);color:var(--gold);font-weight:700}
.cl-star{background:linear-gradient(90deg,rgba(242,194,48,.18),rgba(242,194,48,0));border-left:3px solid var(--gold);color:var(--gold);
 font-weight:700;padding:8px 12px;border-radius:8px;margin-bottom:12px}
.cmp{width:100%;border-collapse:collapse;font-size:13.5px} .cmp th,.cmp td{padding:6px 10px;border-bottom:1px solid var(--grid)}
.cmp th{color:var(--text-secondary);font-weight:500;text-align:right} .cmp th.num,.cmp td.num{text-align:right} .cmp td:first-child{color:var(--text-secondary)}
.cmp tr.grp td{color:var(--accent);text-transform:uppercase;letter-spacing:.06em;font-size:11.5px;padding-top:14px}
.cmp td.best{color:var(--gold);font-weight:700}
.cmp th small{display:block;font-weight:400;color:var(--text-secondary);font-size:11px;text-transform:none;letter-spacing:0}
.cmp td small{color:var(--text-secondary);font-weight:400}
"""

CSS_OVERRIDES = r"""
.grid>.sec:first-child{margin-top:0}
.lobby{margin:12px 0 4px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:13px}
.co-lobby{margin:0 0 14px;padding:8px 12px;border-left:3px solid var(--gold);background:rgba(242,193,78,.07);border-radius:4px}
.co-grid{display:grid;grid-template-columns:3fr 2fr;gap:26px}
@media(max-width:900px){.co-grid{grid-template-columns:1fr}}
.co-fixes{list-style:none;padding:0;margin:0} .co-fixes li{margin:0 0 16px;padding-left:0} .co-fixes p{margin:5px 0 6px}
.co-t{display:flex;align-items:center;gap:10px;font-size:15px}
.co-n{display:inline-flex;width:22px;height:22px;border-radius:50%;background:rgba(229,83,75,.18);color:#ff8f87;
 align-items:center;justify-content:center;font-size:12px;font-weight:700;flex:none}
.co-fixes .muted{margin-left:32px} .co-fixes p,.co-fixes .jumps{margin-left:32px}
.co-good li{margin:0 0 10px;padding-left:14px;border-left:3px solid var(--c-good,#46c08b)}
.co-more li{margin:6px 0}

.pro-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px 24px} .pro-cols h4{margin:0 0 6px;font-size:13px;color:var(--text-secondary);font-weight:500}
details.deeper{grid-column:1/-1;margin-top:4px} details.deeper>summary{cursor:pointer;color:var(--text-secondary);font-size:14px;padding:8px 0}
details.deeper>.grid{margin-top:8px}
.tend .adv .ev,.tend .adv .why,.tend .adv .who{font-size:12.5px;color:var(--text-secondary);margin-top:3px}
.tend .adv .fx{margin-top:5px;font-size:13px} .tend .adv .fx div::before{content:"→ ";color:var(--accent)}
.subt-nav{display:flex;flex-wrap:wrap;gap:6px;margin:2px 0 14px}
.subt-nav button{font:inherit;font-size:13px;padding:5px 12px;border-radius:999px;border:1px solid var(--border);background:none;color:var(--text-secondary);cursor:pointer}
.subt-nav button small{opacity:.7;margin-left:3px} .subt-nav button.on{border-color:var(--accent);color:#fff;background:rgba(255,255,255,.04)}
.subt-pane[hidden]{display:none!important}

:root{--gold:#f2c14e}
.gold{color:var(--gold);font-weight:600} .kpi-v.gold{color:var(--gold);text-shadow:0 0 18px rgba(242,193,78,.35)}
.kpi-v.gold::after{content:" ★";font-size:.5em;vertical-align:super}
.rbar-f.gold{background:linear-gradient(90deg,#b8862c,#f2c14e)} .hero-k b.gold{color:var(--gold)}
.rs.star{box-shadow:inset 0 0 0 2px var(--gold)} .rs.star .rs-k{color:var(--gold)}
.st.gold{border-left-color:var(--gold)} .st.gold .ic{background:var(--gold);color:#1a1206}

.cs-r{display:inline-block;padding:1px 8px;border-radius:4px;font-weight:700;font-style:italic;color:#fff;border-left:3px solid currentColor}
.cs-r.grey{background:#4b5563;color:#d1d5db}.cs-r.lblue{background:#2e5f7a;color:#9fd6f5}.cs-r.blue{background:#22408a;color:#8fb2ff}
.cs-r.purple{background:#4c2a7a;color:#c79cff}.cs-r.pink{background:#6e2463;color:#f59ee6}.cs-r.red{background:#6e1f27;color:#ff8f8f}
.cs-r.gold{background:#6b5410;color:#ffd75e}.cs-sg{font-weight:600}
.hero-k .cs-r{font-size:.8em;font-style:normal}

.sq-list{display:flex;flex-wrap:wrap;gap:10px}
.sq-m{display:flex;flex-direction:column;gap:4px;padding:10px 14px;border:1px solid var(--border);border-radius:10px;background:rgba(255,255,255,.03);min-width:150px}
.sq-m.me{border-color:var(--series-1)} .sq-m small{color:var(--muted);font-size:12px}
.sq-m .btn.sm{align-self:flex-start;text-decoration:none;font-size:12px;padding:4px 10px;border-radius:6px;background:var(--series-1);color:#fff}
.kpis.col{display:flex;flex-direction:column;gap:14px}
ul.tend.one{grid-template-columns:1fr}
ul.plain{list-style:none;margin:0;padding:0;display:grid;gap:8px} ul.plain li{font-size:14px}
.jumps{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px} .jumps .rw{font-size:11px;padding:2px 6px}

.rp{max-width:none} .rp-bar select,.rp-bar button{border-radius:3px;background:rgba(0,0,0,.35);border-color:var(--border)}
.rp-bar button.primary{background:linear-gradient(90deg,#1f9fb0,#2a6fd6);color:#fff;border:0}
#rp-canvas,#kd-canvas{border-radius:4px;border-color:var(--border)}
#rp-canvas{width:auto;max-width:100%;max-height:calc(100vh - 210px);margin:0 auto}
.rp .desc{margin:0 0 10px}

.r-val.good{stroke:var(--good)} .r-val.warning{stroke:var(--warning)} .r-val.critical{stroke:var(--critical)} .r-val.neutral{stroke:#8fa3b5}
.hb-f.warning{background:var(--warning)} .hb-f.first,.bar.first{background:linear-gradient(180deg,#f3d27a,#b8862c)}
.lg.good{background:var(--good)} .lg.warning{background:var(--warning)} .lg.critical{background:var(--critical)} .lg.neutral{background:var(--neutral)}
.guide{margin-top:12px;display:flex;flex-wrap:wrap;gap:4px 12px;align-items:center} .guide span{display:inline-flex;align-items:center;gap:5px}
.hb.mb{grid-template-columns:150px 1fr 118px} .mb .hb-t{position:relative;overflow:visible} .mb-ref{position:absolute;top:-3px;bottom:-3px;width:2px;margin-left:-1px;background:#fff;opacity:.85;border-radius:1px}
.two-col{display:grid;grid-template-columns:1fr 1fr;gap:10px 28px} .two-col h3,.cb h3{margin:0 0 8px;font-size:12px;font-weight:500;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.06em}
@media(max-width:900px){.two-col{grid-template-columns:1fr}}
.kpi{display:flex;flex-direction:column;align-items:center;text-align:center;gap:4px;padding:6px 4px}
.kpi-v{font-size:42px;font-weight:600;line-height:1.05;color:#fff;font-variant-numeric:tabular-nums}
.kpi-v.good{color:#5fe07a} .kpi-v.warning{color:#ffcd52} .kpi-v.critical{color:#ff7b7b}
.kpi-l{font-size:13px;color:var(--text-secondary)} .kpi .pill{margin:2px 0 0} .kpi-s{font-size:12px;color:var(--text-secondary)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.kpis .kpi{background:var(--panel-2);border-radius:5px;padding:12px 8px}
.kpis .kpi-v{font-size:34px} .kpis.six{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))} .kpis.six .kpi-v{font-size:30px} .center-t{text-align:center}
.big-n b.good{color:#5fe07a} .big-n b.warning{color:#ffcd52} .big-n b.critical{color:#ff7b7b}
.sbar{display:flex;height:26px;border-radius:5px;overflow:hidden;gap:2px;background:rgba(255,255,255,.05)}
.sbar-s{display:grid;place-items:center;font-size:12px;font-weight:600;color:#0c1624;outline:none;min-width:4px}
.sbar-s.warning{background:var(--warning);color:#0c1624} .sbar-s.good{background:var(--good);color:#fff} .sbar-s.series{background:var(--series-1);color:#fff} .lg.series{background:var(--series-1)} .sbar-s.critical{background:var(--critical);color:#fff} .sbar-s.neutral{background:var(--neutral);color:#fff}
.ug{display:inline-block;width:9px;height:9px;border-radius:2px;margin:1px} .ug.flash{background:#f5e27a} .ug.smoke{background:#aebfd0}
.ug.he{background:var(--critical)} .ug.molotov{background:var(--series-2)}
.legend .ug{width:11px;height:11px;margin:0}
.rs.us{padding-bottom:6px} .ugs{display:flex;flex-wrap:wrap;justify-content:center;gap:1px;min-height:22px;padding:3px 2px 0;font-size:11px;color:var(--text-secondary)}
.rs.us.dry{opacity:.65}
td.pos,span.pos{color:#5fe07a} td.neg,span.neg{color:#ff8a8a} td.kdr.good{color:#5fe07a} td.kdr.warning{color:#ffcd52} td.kdr.critical{color:#ff8a8a}
tr.opp td{opacity:.72}
.vq{display:inline-block;width:12px;height:12px;border-radius:50%} .vq.great{background:var(--good);box-shadow:0 0 0 2px #7dffa0}
.vq.good{background:var(--good)} .vq.none{background:#5f7385} .vq.bad{background:var(--critical)} .vq.smoke{background:#aebfd0}
.seg-btns{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px} .rw{white-space:nowrap}
.seg-btns button{font:inherit;font-size:13px;padding:5px 12px;border-radius:6px;border:1px solid var(--border);background:var(--panel-2);
color:var(--text-secondary);cursor:pointer} .seg-btns button.on{background:var(--series-1);border-color:var(--series-1);color:#06141a;font-weight:600}
.uu{font-size:10.5px;color:#ff8a8a;font-weight:600;margin-top:2px} .uu-l{color:#ff8a8a} .tbl-wrap{overflow-x:auto}
"""
CSS_OVERRIDES = CMP_CSS + CSS_OVERRIDES

JS = r"""
const tabs=[...document.querySelectorAll('.tabs [role=tab]')];
function showTab(k,push){tabs.forEach(b=>b.setAttribute('aria-selected',b.dataset.tab===k));
 document.querySelectorAll('.panel').forEach(p=>p.hidden=p.id!=='tab-'+k);
 if(push!==false)history.replaceState(null,'','#'+k);}
window.showTab=showTab;
// a new tab starts at its top: if the page is scrolled past the tab bar, bring it back to just under it
const tabsBar=tabs.length?tabs[0].closest('.tabs'):null, tabsMark=document.createElement('div');
if(tabsBar)tabsBar.before(tabsMark);
function toTabTop(){const y=tabsMark.getBoundingClientRect().top+window.scrollY;if(window.scrollY>y)window.scrollTo({top:y});}
tabs.forEach((b,i)=>{b.onclick=()=>{showTab(b.dataset.tab);toTabTop();};
 b.onkeydown=e=>{if(e.key==='ArrowRight'||e.key==='ArrowLeft'){const n=tabs[(i+(e.key==='ArrowRight'?1:tabs.length-1))%tabs.length];n.focus();showTab(n.dataset.tab);toTabTop();}}});
const h=location.hash.slice(1); if(h&&document.getElementById('tab-'+h))showTab(h,false);
document.querySelectorAll('.subt').forEach(w=>{const bs=[...w.querySelectorAll(':scope>.subt-nav>button')];
 bs.forEach(b=>b.onclick=()=>{bs.forEach(x=>x.classList.toggle('on',x===b));
  w.querySelectorAll(':scope>.subt-pane').forEach(p=>p.hidden=p.dataset.sub!==b.dataset.sub);});});
const tip=document.getElementById('tip');
function show(el,x,y){tip.textContent=el.dataset.tip;tip.style.opacity=1;const w=tip.offsetWidth;
 tip.style.left=Math.min(x+14,innerWidth-w-8)+'px';tip.style.top=(y-38)+'px'}
document.querySelectorAll('[data-tip]').forEach(el=>{
 el.addEventListener('mousemove',e=>show(el,e.clientX,e.clientY));
 el.addEventListener('mouseleave',()=>tip.style.opacity=0);
 el.addEventListener('focus',()=>{const r=el.getBoundingClientRect();show(el,r.left,r.top)});
 el.addEventListener('blur',()=>tip.style.opacity=0);});
"""


# bars: thin, rounded, soft gradient from a faded start to the status colour, faint glow (both pages)
BARS_CSS = r"""
:root{--c-good:#3ddc84;--c-warn:#ffc24d;--c-crit:#ff5f5f;--c-ser:#3fc1d1;--c-ser2:#f0884a;--c-neu:#7d91a3}
.hb-t{height:8px;border-radius:999px;background:rgba(255,255,255,.05)}
.hb-f.hb-f{border-radius:999px;background:linear-gradient(90deg,color-mix(in srgb,var(--c) 30%,transparent),var(--c));
 box-shadow:0 0 10px -3px var(--c);transition:filter .15s}
.hb-f{--c:var(--c-ser)} .hb-f.alt{--c:var(--c-ser2)} .hb-f.good{--c:var(--c-good)} .hb-f.warning{--c:var(--c-warn)} .hb-f.critical,.hb-f.bad{--c:var(--c-crit)}
.hb-f.neutral{--c:var(--c-neu)} .hb-f.ug-flash{--c:#f5e27a} .hb-f.ug-smoke{--c:#aebfd0} .hb-f.ug-he{--c:var(--c-crit)} .hb-f.ug-molotov{--c:var(--c-ser2)}
.hb-f.first{--c:#e6c167}
.mb-ref{top:-4px;bottom:-4px;width:2px;background:#fff;opacity:.55}
.bar{--c:var(--c-ser)} .bar.bar{background:linear-gradient(0deg,color-mix(in srgb,var(--c) 30%,transparent),var(--c));border-radius:6px 6px 2px 2px;box-shadow:0 0 12px -4px var(--c)}
.bar.alt{--c:var(--c-ser2)} .bar.first{--c:#e6c167}
.sbar{height:22px;gap:3px;background:none;border-radius:0}
.sbar-s{--c:var(--c-ser)} .sbar-s.sbar-s{border-radius:6px;font-weight:500;color:#fff;text-shadow:0 1px 2px rgba(0,0,0,.45);
 background:linear-gradient(90deg,color-mix(in srgb,var(--c) 55%,transparent),var(--c))}
.sbar-s.good{--c:var(--c-good)} .sbar-s.warning{--c:var(--c-warn);color:#1a1200;text-shadow:none} .sbar-s.critical{--c:var(--c-crit)}
.sbar-s.neutral{--c:var(--c-neu)} .sbar-s.series{--c:var(--c-ser)}
.seg{border-right:0;border-radius:6px;margin-right:3px} .seg:last-child{margin-right:0}
.rbar-f.rbar-f,.ib-f.ib-f{opacity:1;border-radius:999px;background:linear-gradient(90deg,color-mix(in srgb,var(--c,var(--c-ser)) 30%,transparent),var(--c,var(--c-ser)))}
.rbar-f.good{--c:var(--c-good)} .rbar-f.critical{--c:var(--c-crit)} .rbar-f.neutral{--c:var(--c-neu)}
.lg{border-radius:999px} .lg.good{background:var(--c-good)} .lg.warning{background:var(--c-warn)} .lg.critical{background:var(--c-crit)}
.rbar-f.gold,.hb-f.gold{--c:var(--gold)} .pill.gold{background:rgba(242,193,78,.16);color:var(--gold)}
/* dials: arc fades in from the start, soft glow at the tip; gold when outstanding */
.gauge{--c:var(--c-ser)} .gauge.good{--c:var(--c-good)} .gauge.warning{--c:var(--c-warn)} .gauge.critical{--c:var(--c-crit)}
.gauge.neutral{--c:var(--c-ser)} .gauge.gold{--c:var(--gold)}
.g-s0{stop-color:var(--c);stop-opacity:.15} .g-s1{stop-color:var(--c);stop-opacity:1}
.g-fill.g-fill{color:inherit;filter:drop-shadow(0 0 6px color-mix(in srgb,var(--c) 45%,transparent))}
.g-track{stroke:rgba(255,255,255,.06)} .g-halo{fill:color-mix(in srgb,var(--c) 35%,transparent)} .g-knob{fill:#fff}
.g-band.g-band{stroke-width:2;opacity:.35} .gauge.gold .g-num{fill:var(--gold)}
.r-track.r-track{stroke:color-mix(in srgb,var(--c,var(--c-neu)) 12%,transparent)}
.r-val{--c:var(--c-neu)} .r-track.good,.r-val.good{--c:var(--c-good)} .r-track.warning,.r-val.warning{--c:var(--c-warn)}
.r-track.critical,.r-val.critical{--c:var(--c-crit)} .r-track.gold,.r-val.gold{--c:var(--gold)}
.r-val.r-val{stroke:var(--c);filter:drop-shadow(0 0 5px color-mix(in srgb,var(--c) 45%,transparent))}
.ring:has(.r-val.gold) .r-txt{fill:var(--gold)}
/* dials and rings, TRON style: sharp ends, neutral cyan frame lines, the fill keeps its fade-in gradient and glow,
   lit along its outer edge, white needle at the value */
.g-track.g-track{stroke:rgba(2,12,18,.75);stroke-linecap:butt}
.g-frame{fill:none;stroke:color-mix(in srgb,var(--c-ser) 45%,transparent);stroke-width:1;filter:drop-shadow(0 0 3px color-mix(in srgb,var(--c-ser) 60%,transparent))}
.g-fill.g-fill{stroke-linecap:butt}
.g-edge{fill:none;stroke:var(--c);stroke-width:2;filter:drop-shadow(0 0 4px var(--c))}
.g-needle{stroke:#fff;stroke-width:2;filter:drop-shadow(0 0 4px var(--c)) drop-shadow(0 0 8px var(--c))}
.g-band.g-band{stroke-linecap:butt;opacity:.5}
.g-num{filter:drop-shadow(0 0 10px color-mix(in srgb,var(--c) 45%,transparent))}
.g-tick{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;letter-spacing:.04em}
.r-track.r-track{stroke:rgba(2,12,18,.75)}
.r-frame{fill:none;stroke:color-mix(in srgb,var(--c-ser) 40%,transparent);stroke-width:.8;filter:drop-shadow(0 0 2px color-mix(in srgb,var(--c-ser) 50%,transparent))}
.r-val.r-val{stroke-linecap:butt;stroke:color-mix(in srgb,var(--c) 70%,transparent)}
.r-edge{fill:none;stroke:var(--c);stroke-width:1.6;filter:drop-shadow(0 0 3px var(--c))}
.r-zero{stroke:var(--c);stroke-width:1.6;filter:drop-shadow(0 0 3px var(--c))}
.r-edge.good,.r-zero.good{--c:var(--c-good)} .r-edge.warning,.r-zero.warning{--c:var(--c-warn)} .r-edge.critical,.r-zero.critical{--c:var(--c-crit)}
.r-edge.gold,.r-zero.gold{--c:var(--gold)} .r-edge.neutral,.r-zero.neutral{--c:var(--c-neu)}
/* stacked bars and duel timeline: flat blocks, sharp corners, wide gaps. Normal parts are shades of white
   (dimmer = less important); colour only where it means something: amber hesitation, red bad, green good */
.sbar.sbar,.pipe-bar.pipe-bar{position:relative;height:34px;gap:4px;padding:0;border-radius:0;overflow:visible;margin:4px 0 12px;
 background:none;border:0;box-shadow:none;outline:0}
.sbar.sbar::after,.pipe-bar.pipe-bar::after{content:none}
.sbar-s.sbar-s,.seg.seg{border:0;margin:0;border-radius:0;font-weight:700;font-size:14.5px;line-height:1;letter-spacing:.01em;text-shadow:none;
 color:#0b1622;background:var(--c);box-shadow:none}
.sbar-s.good{--c:#34c46e} .sbar-s.series{--c:#eef3f7} .sbar-s.critical{--c:#e5534b} .sbar-s.neutral{--c:#5d6b7a} .sbar-s.warning{--c:#f5a524}
.sbar-s.sbar-s.critical,.sbar-s.sbar-s.neutral{color:#fff}
.seg.s0{--c:#eef3f7} .seg.s1{--c:#f5a524} .seg.s2{--c:#b7c3ce} .seg.s3{--c:#7d8b99}
.lg.s0{background:#eef3f7} .lg.s1{background:#f5a524} .lg.s2{background:#b7c3ce} .lg.s3{background:#7d8b99}
.sbar+.legend .lg,.sbar~.legend .lg,.pipe+.legend .lg{border-radius:0;width:10px;height:10px}
.sbar~.legend .lg.good{background:#34c46e} .sbar~.legend .lg.series{background:#eef3f7} .sbar~.legend .lg.critical{background:#e5534b}
.sbar~.legend .lg.neutral{background:#5d6b7a} .sbar~.legend .lg.warning{background:#f5a524}
.kpis+.sbar.sbar{margin-top:18px}
.tmx .tm-k{font-size:11px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:#4cc27a;margin-bottom:4px}
.tmx h2{font-size:22px;margin:0 0 4px;color:#fff}
.tm-g{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}
.tm-z{padding:14px 16px;border:1px solid rgba(255,255,255,.07);background:rgba(255,255,255,.025);opacity:.45}
.tm-z.on{opacity:1} .tm-z.crit.on{border-color:rgba(229,83,75,.55);background:rgba(229,83,75,.10)}
.tm-z.good.on{border-color:rgba(52,196,110,.55);background:rgba(52,196,110,.10)} .tm-z.warn.on{border-color:rgba(245,177,61,.55);background:rgba(245,177,61,.08)}
.tm-h{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:6px}
.tm-h b{font-size:16px;letter-spacing:.04em;text-transform:uppercase;color:#fff}
.tm-h span{font-size:12px;font-weight:600;padding:3px 10px;border-radius:999px;background:rgba(255,255,255,.08);color:#cfdbe4;white-space:nowrap}
.tm-z.crit.on .tm-h span{background:rgba(229,83,75,.2);color:#ffb3ad} .tm-z.good.on .tm-h span{background:rgba(52,196,110,.2);color:#9be8b8}
.tm-z.warn.on .tm-h span{background:rgba(245,177,61,.2);color:#ffd591}
.tm-z p{margin:0;font-size:14px;line-height:1.5;color:#dce6ee} .tm-z .tm-you{margin-top:8px;font-size:12px;font-weight:700;color:#fff}
.tm-f{margin:12px 0 0;font-size:13px;color:#cfdbe4} .tm-f b{color:#fff}
@media(max-width:900px){.tm-g{grid-template-columns:1fr}}
.pk-list li{margin-bottom:10px} .pk-why{font-size:12px;margin:2px 0 4px}
.tilt{border-left:3px solid var(--c-crit)} .tc-k{font-size:11px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:#e5534b;margin-bottom:4px}
.tilt h2{font-size:22px;margin:0 0 4px;color:#fff}
.tc-g{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:12px}
.tc-t{background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.08);padding:14px 16px}
.tc-h{font-size:24px;font-weight:700;color:#7d8b99} .tc-t.on.warning .tc-h{color:#f5b13d} .tc-t.on.critical .tc-h{color:#f07a6e}
.tc-s{font-size:11.5px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:#9fb0be;margin:2px 0 10px}
.tc-t p{margin:0;font-size:13px;line-height:1.5;color:#cfdbe4} .tc-t p b{color:#fff}
.tc-v{margin-top:10px;font-size:11.5px;color:var(--text-secondary)} .tc-t.on .tc-v{color:#e6eef4;font-weight:600}
.tc-fix{margin:12px 0 0;font-size:13px;color:#e6eef4}
@media(max-width:900px){.tc-g{grid-template-columns:1fr}}
.sp{position:relative;height:6px;margin:10px 0 4px;background:rgba(255,255,255,.07)}
.sp i{position:absolute;top:0;bottom:0;background:#b7c3ce} .sp b{position:absolute;top:-3px;width:2px;height:12px;margin-left:-1px;background:#fff}
.sp-t{font-size:12px;color:#cfdbe4;font-variant-numeric:tabular-nums}
.pipe-bar.pipe-bar{margin:0}
.pm i{width:2px;height:8px;background:#c4cfdc;box-shadow:none}
"""


# pieces of the report styling the progress page reuses (stacked bars, legends, status-coloured bars)
SHARED_CSS = "\n".join(l for l in CSS_OVERRIDES.splitlines()
                        if l.startswith((".legend", ".lg", ".sbar", ".hb.mb", ".mb-ref", ".hb-f.", "td.pos", ".pill", ".tend", ".st",
                                          ".cs-r", ".hero-k .cs-r", ".sq-", ".rw", "ul.plain", ".kpi", ".jumps", ".pro-cols", "details.deeper", ".subt")))
