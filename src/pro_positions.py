"""Pro tab › positions: the pro's CT (or T) spots on the map vs yours, and what they do there that you don't."""
from __future__ import annotations

import json
import math
from html import escape as _e
from pathlib import Path

import positions as P

PRO_C, YOU_C = "#f3c969", "#6fd3ff"
AREA_CT = {"A": "A site", "B": "B site", "Mid": "Mid / rotating", "?": "Unknown area"}
AREA_T = {"A": "A side", "B": "B side", "Mid": "Mid", "?": "Unknown area"}


def _places(c) -> str:
    return ", ".join(f"{_e(k)} {v}" for k, v in c.most_common(3))


def _read(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def your_rounds(cur, mapname: str, pro_pos: dict) -> tuple[list[dict], str | None, dict | None]:
    """Your per-round records on this map in the period, in the pro's radar pixels; plus a radar image."""
    recs, img, radar = [], None, None
    for x in cur:
        if x["map"] != mapname or not (x.get("stats") or x["path"].name == "stats.json"):
            continue
        rp = x.get("replay") or _read(x["path"].parent / "replay.json")
        if not rp:
            continue
        st = x.get("stats") or _read(x["path"]) or {}
        grid = P.merge_grids(pro_pos.get("grid"), P.place_grid(P.pairs_from_report(st, rp)))
        recs += [dict(r, match=f'{x["time"]:%d %b}') for r in P.rounds(rp, grid, radar_to=pro_pos.get("radar"))]
        if not img and (rp.get("radar") or {}).get("img"):
            img, radar = rp["radar"]["img"], rp["radar"]
    if not img:
        try:
            from radar import get_radar
            r = get_radar(mapname, allow_download=False)
            img, radar = (r or {}).get("img"), r
        except Exception:
            pass
    return recs, img, radar


def _crop(points, pad=70, min_size=260):
    xs = [p[0] for p in points] or [512]
    ys = [p[1] for p in points] or [512]
    x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    w = max(x1 - x0, min_size)
    h = max(y1 - y0, min_size)
    s = max(w, h)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    x0, y0 = max(0, min(1024 - s, cx - s / 2)), max(0, min(1024 - s, cy - s / 2))
    return x0, y0, min(s, 1024)


def _map(pro_recs, you_recs, has_img, crop=True, size=360, label=True) -> str:
    pts = [r["p"] for r in pro_recs + you_recs]
    fights = [r["first"]["p"] for r in pro_recs + you_recs if r.get("first") and r["first"].get("p")]
    x0, y0, s = _crop(pts + fights) if crop else (0, 0, 1024)
    k = s / size                      # marker sizes stay the same on screen whatever the zoom
    bg = '<use href="#pc-radar"/>' if has_img else f'<rect x="{x0}" y="{y0}" width="{s}" height="{s}" fill="#0c1626"/>'
    dots = ""

    def mark(r, col, big):
        nonlocal dots
        f = r.get("first")
        tip = f'{"Pro" if big else "You"} · round {r["round"]}{" · " + r["match"] if r.get("match") else ""} · {r.get("place") or "?"}'
        if f and f.get("p"):
            tip += f' · first fight {"won" if f["won"] else "lost"} at {f["dist"] or "?"} u, {f["s"]:.0f} s in'
            dots += (f'<line x1="{r["p"][0]:.1f}" y1="{r["p"][1]:.1f}" x2="{f["p"][0]:.1f}" y2="{f["p"][1]:.1f}" stroke="{col}" '
                     f'stroke-opacity=".45" stroke-width="{1.1 * k:.2f}" stroke-dasharray="{3 * k:.1f} {2.5 * k:.1f}"/>')
            xs = 3.6 * k
            fx, fy = f["p"]
            dots += (f'<path d="M{fx - xs:.1f},{fy - xs:.1f}L{fx + xs:.1f},{fy + xs:.1f}M{fx - xs:.1f},{fy + xs:.1f}L{fx + xs:.1f},{fy - xs:.1f}" '
                     f'stroke="{"#5fe07a" if f["won"] else "#ff6b6b"}" stroke-width="{1.8 * k:.2f}" stroke-linecap="round"/>')
        rr = (5.5 if big else 4.2) * k
        dots += (f'<circle cx="{r["p"][0]:.1f}" cy="{r["p"][1]:.1f}" r="{rr:.1f}" fill="{col}" fill-opacity="{.95 if big else .8}" '
                 f'stroke="#0b1322" stroke-width="{1.2 * k:.2f}" tabindex="0" data-tip="{_e(tip)}"/>')
    for r in you_recs:
        mark(r, YOU_C, False)
    for r in pro_recs:
        mark(r, PRO_C, True)
    return (f'<svg viewBox="{x0:.0f} {y0:.0f} {s:.0f} {s:.0f}" class="pp-map" style="max-width:{size}px" role="img" '
            f'aria-label="Spots on the radar">{bg}{dots}</svg>')


def _row(lab, a, b, fmt, hib=True, note="", plain=False):
    def f(v):
        if v is None:
            return "—"
        return fmt(v)
    cls = ""
    if not plain and a is not None and b is not None and isinstance(a, (int, float)) and isinstance(b, (int, float)):
        g = (a - b) if hib else (b - a)
        span = max(abs(b), 1e-9)
        cls = "pc-up" if g >= -0.03 * span else "pc-down" if g <= -0.25 * span else "pc-mid"
    return f'<tr><td>{_e(lab)}{f"<small>{_e(note)}</small>" if note else ""}</td><td class="num {cls}">{f(a)}</td><td class="num">{f(b)}</td></tr>'


def _table(you, pro, pro_name):
    pc = lambda v: f"{v * 100:.0f}%"
    g = lambda d, k: d.get(k) if d else None
    kd = lambda d: (d["kills"] - d["deaths"]) / d["n"] if d else None
    body = (
        _row("Rounds here", g(you, "n"), pro["n"], lambda v: f"{v:.0f}", plain=True)
        + _row("Survived the round", g(you, "survived"), pro["survived"], pc)
        + _row("Kills – deaths", kd(you), kd(pro), lambda v: f"{v:+.1f}/round")
        + _row("Team's first death", g(you, "died_first"), pro["died_first"], pc, hib=False)
        + _row("First fight won", g(you, "fight_won"), pro["fight_won"], pc)
        + _row("First fight distance", g(you, "dist"), pro["dist"], lambda v: f"{v:.0f} u", note="median")
        + _row("First fight at", g(you, "fight_s"), pro["fight_s"], lambda v: f"{v:.0f} s", note="into the round")
        + _row("Utility before the first fight", g(you, "util"), pro["util"], pc, note="rounds")
        + _row("Moved after a kill", g(you, "moved"), pro["moved"], pc, note=f"within {P.MOVE_S:.0f} s")
        + _row("Deaths traded", g(you, "traded"), pro["traded"], pc)
    )
    return (f'<table class="cmp pc pp-t"><thead><tr><th></th><th class="num">You</th><th class="num">{_e(pro_name)}</th></tr></thead>'
            f'<tbody>{body}</tbody></table>')


def section(pro: dict, cur, card_fn, side="CT", with_defs=True, scope="period") -> str:
    pos = pro.get("pos") or {}
    if not pos.get("rounds"):
        return ""
    name = pro.get("name") or "the pro"
    mp = pro.get("map") or ""
    mname = mp.replace("de_", "").title()
    you_recs, img, _ = your_rounds(cur, mp, pos)
    pro_recs = [r for r in pos["rounds"] if r["side"] == side]
    you_side = [r for r in you_recs if r["side"] == side]
    if not pro_recs:
        return ""
    scale = float((pos.get("radar") or {}).get("scale") or 5.0)
    centres = P.site_centres(pos.get("grid"))
    for r in pro_recs + you_side:
        r["area"] = P.area(r["p"], centres, scale)
    names = AREA_CT if side == "CT" else AREA_T
    for r in pro_recs + you_side:
        r["area"] = names.get(r["area"], r["area"])
    bp, by = P.by_place(pro_recs, side, "area"), P.by_place(you_side, side, "area")
    defs = (f'<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>'
            f'<image id="pc-radar" href="{img}" x="0" y="0" width="1024" height="1024"/></defs></svg>') if img and with_defs else ""

    # overview: every spot on the full map + the list of the pro's spots
    spots = sorted(bp.items(), key=lambda kv: -kv[1]["n"])
    li = "".join(
        f'<li><span class="pp-pl">{_e(pl)}<small>{_places(d["places"])}</small></span><span class="pp-n">{d["n"]} round{"s" if d["n"] != 1 else ""}</span>'
        f'<span class="pp-y">{"you " + str(by[pl]["n"]) if pl in by else "you never"}</span></li>' for pl, d in spots)
    yours_only = sorted(((pl, d) for pl, d in by.items() if pl not in bp), key=lambda kv: -kv[1]["n"])[:4]
    yo = ("<p class='pp-also'>You also play: " + ", ".join(f"{_e(pl)} ({d['n']})" for pl, d in yours_only) + "</p>") if yours_only else ""
    legend = (f'<div class="pp-leg"><span><i style="background:{PRO_C}"></i>{_e(name)}</span><span><i style="background:{YOU_C}"></i>you</span>'
              f'<span><b style="color:#5fe07a">✕</b> first fight won</span><span><b style="color:#ff6b6b">✕</b> lost</span>'
              f'<span>dot = where you stood {P.SETUP_S} s into the round</span></div>')
    head = card_fn(f"{name}'s {side} spots on {mname}",
                   f'<div class="pp-over">{_map(pro_recs, you_side, bool(img), crop=False, size=440)}'
                   f'<div><ul class="pp-list">{li}</ul>{yo}'
                   f'<p class="desc">{len(pro_recs)} {side} rounds of {_e(name)} from one match; you: {len(you_side)} {side} rounds {"in this match" if scope == "match" else "on " + mname + " this period"}.'
                   f' Hover a dot for the round.</p></div></div>{legend}', 12,
                   sub="where they stand, and where the first fight happens")

    # one card per spot the pro plays (most played first), with the comparison and what to change
    cards = ""
    for pl, d in spots[:3]:
        y = by.get(pl)
        tips = P.advice(d, y, name, scale)
        tl = "".join(f"<li>{_e(t)}</li>" for t in tips)
        rw = ", ".join(str(r["round"]) for r in d["rounds"])
        tl += f'<li class="pp-rw">Rewatch {_e(name)} here: round{"s" if len(d["rounds"]) != 1 else ""} {rw} of <code>{_e(pro.get("demo") or "")}</code></li>'
        if scope == "match" and y:                 # your own rounds here: jump to them in the 2D review
            btn = " ".join(f'<button type="button" class="pill" onclick="rpJump({max(0, r["tick"] - 192)})">R{r["round"]} ▶</button>'
                           for r in y["rounds"])
            tl += f'<li class="pp-rw">Your rounds here: {btn}</li>'
        body = (f'<div class="pp-spot">{_map(d["rounds"], (y or {}).get("rounds", []), bool(img))}'
                f'<div>{_table(y, d, name)}{f"<ul class=pp-tips>{tl}</ul>" if tl else ""}</div></div>')
        sub = f'{name}: {d["n"]} round{"s" if d["n"] != 1 else ""} ({_places(d["places"])})'
        sub += f' · you: {y["n"]} ({_places(y["places"])})' if y else (" · you: none this match" if scope == "match" else " · you: none this period")
        cards += card_fn(f"{pl}", body, 12, sub=sub)
    note = ('<p class="foot">One pro match: a spot played once or twice shows how they play it, not a rule. '
            'Callouts come from the demo\'s own place names. Numbers on a spot use only the rounds you started there.</p>')
    return defs + '<div class="grid">' + head + cards + '</div>' + note


CSS = f"""
.pp-map{{width:100%;height:auto;display:block;border-radius:8px;background:#0c1626}}
.pp-map circle[data-tip]{{cursor:default}} .pp-map circle[data-tip]:hover,.pp-map circle[data-tip]:focus{{stroke:#fff;outline:none}}
.pp-over{{display:grid;grid-template-columns:minmax(0,440px) 1fr;gap:24px;align-items:start}}
.pp-spot{{display:grid;grid-template-columns:minmax(0,360px) 1fr;gap:24px;align-items:start}}
.pp-list{{list-style:none;margin:0;padding:0}}
.pp-list li{{display:grid;grid-template-columns:1fr auto 90px;gap:12px;padding:8px 0;border-bottom:1px solid rgba(255,255,255,.05);font-size:13.5px}}
.pp-pl{{color:#fff}} .pp-pl small{{display:block;color:var(--text-secondary);font-size:11.5px;margin-top:2px}} .pp-n{{color:{PRO_C};font-variant-numeric:tabular-nums}} .pp-y{{color:{YOU_C};text-align:right;font-size:12.5px}}
.pp-also{{font-size:12.5px;color:var(--text-secondary);margin:10px 0 0}}
.pp-leg{{display:flex;flex-wrap:wrap;gap:16px;font-size:12px;color:var(--text-secondary);margin-top:12px}}
.pp-leg i{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;vertical-align:middle}}
.pp-t td small{{display:block;font-size:11px;color:var(--text-secondary)}} .pp-t{{margin-bottom:12px}}
.pp-tips{{margin:0;padding-left:18px}} .pp-rw{{color:var(--text-secondary)}} .pp-tips li{{margin:7px 0;line-height:1.45}}
details.pp-more{{margin-top:18px}} details.pp-more>summary{{cursor:pointer;color:#e8edf5;font-size:15px;padding:10px 0}}
@media(max-width:900px){{.pp-over,.pp-spot{{grid-template-columns:1fr}}}}
"""
