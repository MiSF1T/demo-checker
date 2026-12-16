"""Premier CS Rating progression for the progress report: one point per match, tier bands behind."""
from __future__ import annotations

from html import escape as _e

TIERS = [(0, 5000, "grey", "#9ca3af"), (5000, 10000, "lblue", "#9fd6f5"), (10000, 15000, "blue", "#8fb2ff"),
         (15000, 20000, "purple", "#c79cff"), (20000, 25000, "pink", "#f59ee6"), (25000, 30000, "red", "#ff8f8f"),
         (30000, 40000, "gold", "#ffd75e")]
WIN, LOSS, TIE = "#4ade80", "#f87171", "#9ca3af"


def series(matches) -> list[dict]:
    """[{time, map, win, before, after, delta}] for premier matches with a known rating after."""
    out = []
    for x in matches:
        m = x["m"]
        if m.get("cs_rating") and m.get("cs_before"):
            out.append(dict(time=x["time"], map=x["map"], win=m.get("win"), before=m["cs_before"],
                            after=m["cs_rating"], delta=m["cs_rating"] - m["cs_before"],
                            score=(m["rounds_won"], m["rounds_lost"]) if m.get("rounds_won") is not None else None))
    return out


def summary(pts: list[dict]) -> dict | None:
    if not pts:
        return None
    vals = [pts[0]["before"]] + [p["after"] for p in pts]
    hi = max(range(len(vals)), key=lambda i: vals[i])
    lo = min(range(len(vals)), key=lambda i: vals[i])
    times = [pts[0]["time"]] + [p["time"] for p in pts]
    return dict(peak_t=times[hi], low_t=times[lo], start=vals[0], now=vals[-1], change=vals[-1] - vals[0], peak=vals[hi], low=vals[lo],
                peak_i=hi, low_i=lo, from_peak=vals[-1] - vals[hi], n=len(pts))


def _step(span):
    for s in (250, 500, 1000, 2000, 2500, 5000):
        if span / s <= 6:
            return s
    return 10000


def _smooth(P):
    """Monotone cubic path through points (no overshoot past real values)."""
    n = len(P)
    if n < 3:
        return " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(P))
    d = [(P[i + 1][1] - P[i][1]) / ((P[i + 1][0] - P[i][0]) or 1) for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0.0
        else:
            a, b = m[i] / d[i], m[i + 1] / d[i]
            h = a * a + b * b
            if h > 9:
                t = 3 / h ** 0.5
                m[i], m[i + 1] = t * a * d[i], t * b * d[i]
    out = f"M{P[0][0]:.1f},{P[0][1]:.1f}"
    for i in range(n - 1):
        (x0, y0), (x1, y1) = P[i], P[i + 1]
        h = (x1 - x0) / 3
        out += f" C{x0 + h:.1f},{y0 + m[i] * h:.1f} {x1 - h:.1f},{y1 - m[i + 1] * h:.1f} {x1:.1f},{y1:.1f}"
    return out


def _tier(v):
    return next(t for t in TIERS if t[0] <= v < t[1]) if v < TIERS[-1][1] else TIERS[-1]


def chart(pts: list[dict]) -> str:
    vals = [pts[0]["before"]] + [p["after"] for p in pts]
    W, L, R, T = 1000, 50, 128, 18
    H1 = 232                                  # rating plot bottom
    S0, S1 = H1 + 46, H1 + 98                 # change-per-match strip
    H = S1 + 6
    lo, hi = min(vals), max(vals)
    pad = max(150, (hi - lo) * 0.1)
    lo, hi = lo - 2 * pad, hi + pad          # room for the "low" label under the lowest point
    st = _step(hi - lo)
    lo, hi = (lo // st) * st, -(-hi // st) * st
    y = lambda v: T + (hi - v) / (hi - lo) * (H1 - T)
    n = len(vals)
    x = lambda i: L + (W - L - R) * (i / (n - 1) if n > 1 else 0.5)

    # tier colours as a vertical gradient: the line changes colour as it crosses a tier
    stops = ""
    for a, b, _, col in reversed(TIERS):
        if b <= lo or a >= hi:
            continue
        o1 = (y(min(b, hi)) - T) / (H1 - T)
        o2 = (y(max(a, lo)) - T) / (H1 - T)
        stops += f'<stop offset="{o1:.4f}" stop-color="{col}"/><stop offset="{o2:.4f}" stop-color="{col}"/>'
    defs = (f'<defs><linearGradient id="pr-tier" gradientUnits="userSpaceOnUse" x1="0" y1="{T}" x2="0" y2="{H1}">{stops}</linearGradient>'
            f'<linearGradient id="pr-fade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".28"/>'
            f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
            f'<mask id="pr-mask"><rect x="0" y="{T}" width="{W}" height="{H1 - T}" fill="url(#pr-fade)"/></mask>'
            f'<filter id="pr-glow" x="-5%" y="-20%" width="110%" height="140%"><feGaussianBlur stdDeviation="4"/></filter></defs>')

    grid, v = "", lo
    while v <= hi:
        grid += (f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                 f'<text x="{L - 10}" y="{y(v) + 4:.1f}" class="yl">{int(v) // 1000 if v % 1000 == 0 else v / 1000:g}k</text>')
        v += st
    tiers = ""
    for a, b, _, col in TIERS:
        a2, b2 = max(a, lo), min(b, hi)
        if a2 >= b2:
            continue
        if lo < a < hi:
            tiers += f'<line x1="{L}" x2="{W - R}" y1="{y(a):.1f}" y2="{y(a):.1f}" stroke="{col}" stroke-opacity=".28" stroke-dasharray="1 5" stroke-linecap="round"/>'
        if y(a2) - y(b2) >= 18:
            tiers += (f'<rect x="{W - R + 82}" y="{y(b2) + 3:.1f}" width="3" height="{y(a2) - y(b2) - 6:.1f}" rx="1.5" fill="{col}" fill-opacity=".55"/>'
                      f'<text x="{W - R + 90}" y="{(y(a2) + y(b2)) / 2 + 4:.1f}" class="pr-tier" fill="{col}">{a // 1000}k+</text>')

    P = [(x(i), y(v)) for i, v in enumerate(vals)]
    path = _smooth(P)
    area = f'{path} L{x(n - 1):.1f},{H1} L{x(0):.1f},{H1} Z'

    # day labels; on a collision keep the day with more matches
    days = [pts[0]["time"]] + [p["time"] for p in pts]
    labs = []
    for i, t in enumerate(days):
        if i and t.date() == days[i - 1].date():
            continue
        cnt = sum(1 for d in days if d.date() == t.date())
        if labs and x(i) - x(labs[-1][0]) < 54:
            if cnt > labs[-1][2]:
                labs[-1] = (i, t, cnt)
            continue
        labs.append((i, t, cnt))
    xl = "".join(f'<text x="{x(i):.1f}" y="{H1 + 18}" class="xl" text-anchor="{"start" if i == 0 else "middle"}">{t:%d %b}</text>'
                 for i, t, _ in labs)

    # change per match strip
    big = max(abs(p["delta"]) for p in pts) or 1
    z = (S0 + S1) / 2
    slot = (W - L - R) / max(1, n - 1)
    bw = max(3.0, min(10.0, slot * 0.5))
    strip = (f'<line x1="{L}" x2="{W - R}" y1="{z:.1f}" y2="{z:.1f}" class="pr-zero"/>'
             f'<text x="{L - 10}" y="{z + 4:.1f}" class="yl">±0</text>'
             f'<text x="{W - R + 14}" y="{z + 4:.1f}" class="pr-sl">change</text>')
    dots, hits = "", ""
    for i, p in enumerate(pts, start=1):
        col = WIN if p["win"] == 1 else LOSS if p["win"] == 0 else TIE
        res = "won" if p["win"] == 1 else "lost" if p["win"] == 0 else "tied"
        h = max(1.5, abs(p["delta"]) / big * (S1 - S0) / 2)
        y0 = z - h if p["delta"] >= 0 else z
        bcol = WIN if p["delta"] > 0 else LOSS if p["delta"] < 0 else TIE
        strip += f'<rect x="{x(i) - bw / 2:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="{min(2.5, bw / 2):.1f}" fill="{bcol}" fill-opacity=".8"/>'
        tc = _tier(p["after"])[3]
        # won = filled, lost = hollow, tied = half-filled; all in the line's tier colour
        fill = tc if p["win"] == 1 else "#0b1322"
        dots += (f'<circle cx="{x(i):.1f}" cy="{y(p["after"]):.1f}" r="{3.6 if p["win"] == 1 else 3.2}" fill="{fill}" '
                 f'stroke="{tc}" stroke-width="{1 if p["win"] == 1 else 1.8}"/>'
                 + (f'<circle cx="{x(i):.1f}" cy="{y(p["after"]):.1f}" r="1.4" fill="{tc}"/>' if p["win"] not in (0, 1) else ""))
        sc = f' {p["score"][0]}–{p["score"][1]}' if p.get("score") else ""
        tip = f'{p["time"]:%d %b %H:%M} · {p["map"]} · {res}{sc} · {p["after"]:,} ({p["delta"]:+,})'
        hits += (f'<g class="pr-h" tabindex="0" data-tip="{_e(tip)}"><rect x="{x(i) - slot / 2:.1f}" y="{T}" width="{slot:.1f}" height="{S1 - T}" class="hit"/>'
                 f'<line x1="{x(i):.1f}" x2="{x(i):.1f}" y1="{T}" y2="{H1}" class="pr-cross"/>'
                 f'<circle cx="{x(i):.1f}" cy="{y(p["after"]):.1f}" r="6" fill="{tc if p["win"] == 1 else "#0b1322"}" stroke="{tc}" class="pr-hd"/></g>')

    s = summary(pts)
    marks = ""
    if s["peak_i"] != n - 1:
        i = s["peak_i"]
        anchor = "start" if i < n * 0.12 else "end" if i > n * 0.88 else "middle"
        lab = "start · peak" if i == 0 else "peak"
        marks += (f'<text x="{x(i):.1f}" y="{y(vals[i]) - 13:.1f}" class="pr-mark" text-anchor="{anchor}">'
                  f'<tspan class="pr-mk">{lab}</tspan> <tspan fill="{_tier(vals[i])[3]}">{vals[i]:,}</tspan></text>')
    if s["low_i"] not in (0, n - 1, s["peak_i"]):
        i = s["low_i"]
        anchor = "start" if i < n * 0.12 else "end" if i > n * 0.88 else "middle"
        marks += (f'<text x="{x(i):.1f}" y="{y(vals[i]) + 21:.1f}" class="pr-mark" text-anchor="{anchor}">'
                  f'<tspan class="pr-mk">low</tspan> <tspan fill="{_tier(vals[i])[3]}">{vals[i]:,}</tspan></text>')
    # the latest rating: halo + value pill
    nx, ny, ncol = x(n - 1), y(vals[-1]), _tier(vals[-1])[3]
    txt = f"{vals[-1]:,}"
    pw = 9 + 7.6 * len(txt)
    px, py = nx + 14, ny - 10
    now = (f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="11" fill="{ncol}" fill-opacity=".16"/>'
           f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="5.5" fill="{ncol}" stroke="#0b1322" stroke-width="2"/>'
           f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="20" rx="10" fill="{ncol}" fill-opacity=".18" stroke="{ncol}" stroke-opacity=".6"/>'
           f'<text x="{px + pw / 2:.1f}" y="{py + 14:.1f}" class="pr-now" fill="{ncol}" text-anchor="middle">{txt}</text>')
    start = f'<circle cx="{x(0):.1f}" cy="{y(vals[0]):.1f}" r="3.4" fill="#0b1322" stroke="url(#pr-tier)" stroke-width="2"/>'
    return (f'<svg viewBox="0 0 {W} {H}" class="pr-chart" role="img" aria-label="Premier CS Rating after each match">{defs}'
            f'{grid}{tiers}<path d="{area}" fill="url(#pr-tier)" mask="url(#pr-mask)"/>'
            f'<path d="{path}" class="pr-glow" stroke="url(#pr-tier)" filter="url(#pr-glow)"/>'
            f'<path d="{path}" class="pr-line" stroke="url(#pr-tier)"/>{start}{dots}{marks}{now}{xl}{strip}{hits}</svg>'
            f'<div class="spark-k"><span><i class="dot" style="background:#e8edf5"></i>won</span>'
            f'<span><i class="dot" style="border:1.5px solid #e8edf5"></i>lost</span>'
            f'<span><i class="dot half"></i>tied</span><span>line colour = rating tier</span>'
            f'<span>bars: <b style="color:{WIN}">gained</b> / <b style="color:{LOSS}">lost</b> per match</span></div>')


def _badge_stat(label, v, sub):
    from report_html import rank_badge
    return (f'<div class="stat"><div class="sl">{_e(label)}</div><div class="sv">{rank_badge(dict(before=v, kind="premier"), False)}</div>'
            f'<div class="ss">{_e(sub)}</div></div>')


def card(matches) -> str | None:
    """Overview card: now / change / peak / low, then the chart. None when no premier matches."""
    from report_html import card as _card, stat
    pts = series(matches)
    if not pts:
        return None
    s = summary(pts)
    w = sum(1 for p in pts if p["win"] == 1)
    l = sum(1 for p in pts if p["win"] == 0)
    best = max(pts, key=lambda p: p["delta"])
    worst = min(pts, key=lambda p: p["delta"])
    ch = s["change"]
    stats = ('<div class="stats six">'
             + _badge_stat("Now", s["now"], f'after {pts[-1]["time"]:%d %b %H:%M}')
             + stat("Change", f'{ch:+,}', f'from {s["start"]:,} · {w} won, {l} lost',
                    cls="good" if ch > 0 else "critical" if ch < 0 else "")
             + _badge_stat("Peak", s["peak"], f'{s["peak_t"]:%d %b}' + ("" if s["from_peak"] == 0 else f' · {s["from_peak"]:+,} since'))
             + _badge_stat("Lowest", s["low"], f'{s["low_t"]:%d %b}')
             + stat("Best match", f'{best["delta"]:+,}', f'{best["time"]:%d %b} · {best["map"]}')
             + stat("Worst match", f'{worst["delta"]:+,}', f'{worst["time"]:%d %b} · {worst["map"]}')
             + '</div>')
    return _card("Premier rating", stats + chart(pts), 12, sub="CS Rating after each match in this period")


CSS = """
.pr-chart{width:100%;height:auto;display:block;margin-top:14px;overflow:visible}
.pr-chart .grid{stroke:rgba(255,255,255,.05);stroke-dasharray:2 6}
.pr-chart .yl{fill:#7d8899;font-size:11px;text-anchor:end;font-variant-numeric:tabular-nums}
.pr-chart .xl{fill:#7d8899;font-size:11px} .pr-tier{font-size:11px;font-weight:600;letter-spacing:.02em}
.pr-line{fill:none;stroke-width:2.6;stroke-linejoin:round;stroke-linecap:round}
.pr-glow{fill:none;stroke-width:7;opacity:.45}
.pr-mark{fill:#e8edf5;font-size:12px;font-weight:600;font-variant-numeric:tabular-nums} .pr-mk{fill:#7d8899;font-weight:500}
.pr-now{font-size:12.5px;font-weight:700;font-variant-numeric:tabular-nums}
.pr-zero{stroke:rgba(255,255,255,.14)} .pr-sl{fill:#7d8899;font-size:10.5px;text-transform:uppercase;letter-spacing:.08em}
.pr-chart .hit{fill:transparent} .pr-h{outline:none}
.pr-cross,.pr-hd{opacity:0;transition:opacity .12s} .pr-cross{stroke:rgba(255,255,255,.22);stroke-dasharray:3 4}
.pr-hd{stroke-width:2}
.pr-h:hover .pr-cross,.pr-h:focus .pr-cross,.pr-h:hover .pr-hd,.pr-h:focus .pr-hd{opacity:1}
.spark-k .dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:middle;box-sizing:border-box}
.spark-k .dot.half{border:1.5px solid #e8edf5;background:radial-gradient(#e8edf5 30%,transparent 35%)}
.stat .ss{font-size:11.5px;color:var(--text-secondary);margin-top:2px}
"""
