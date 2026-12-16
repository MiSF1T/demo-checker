"""T / CT round win rates for the progress report: one bar split in two halves, per map below."""
from __future__ import annotations

from html import escape as _e

T_COL, CT_COL = "#e3a14a", "#6fa3ef"


def totals(matches) -> dict:
    out = dict(t_w=0, t_n=0, ct_w=0, ct_n=0)
    for x in matches:
        for k in out:
            out[k] += x["m"].get(k) or 0
    return out


def _pct(w, n):
    return w / n if n else None


def _bar(t, ct, big=False) -> str:
    """Two halves meeting in the middle; each fills outward with that side's win rate."""
    def half(v, side):
        w = 0 if v is None else v * 100
        return (f'<div class="sd-half {side}"><div class="sd-fill" style="width:{w:.1f}%"></div>'
                f'<i class="sd-50"></i></div>')
    return f'<div class="sd-bar{" big" if big else ""}">{half(t, "t")}<div class="sd-mid"></div>{half(ct, "ct")}</div>'


def _delta(cur, prev):
    if cur is None or prev is None:
        return ""
    d = (cur - prev) * 100
    if abs(d) < 0.5:
        return '<span class="sd-d">same as before</span>'
    return f'<span class="sd-d {"up" if d > 0 else "down"}">{"▲" if d > 0 else "▼"} {abs(d):.0f} pts vs before</span>'


def card(cur, prev, card_fn) -> str | None:
    c, p = totals(cur), totals(prev)
    if not (c["t_n"] or c["ct_n"]):
        return None
    t, ct = _pct(c["t_w"], c["t_n"]), _pct(c["ct_w"], c["ct_n"])
    pt, pct_ = _pct(p["t_w"], p["t_n"]), _pct(p["ct_w"], p["ct_n"])

    def side(lab, v, w, n, d, cls):
        val = "—" if v is None else f"{v * 100:.0f}%"
        return (f'<div class="sd-side {cls}"><div class="sd-lab">{lab}</div><div class="sd-v">{val}</div>'
                f'<div class="sd-n">{w} of {n} rounds won</div>{d}</div>')
    head = (f'<div class="sd-head">{side("T side", t, c["t_w"], c["t_n"], _delta(t, pt), "t")}'
            f'<div class="sd-main">{_bar(t, ct, True)}<div class="sd-axis"><span>100%</span><span>50%</span><span>0</span>'
            f'<span>50%</span><span>100%</span></div></div>'
            f'{side("CT side", ct, c["ct_w"], c["ct_n"], _delta(ct, pct_), "ct")}</div>')

    by = {}
    for x in cur:
        by.setdefault(x["map"], []).append(x)
    rows = ""
    for mp, xs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        s = totals(xs)
        if not (s["t_n"] or s["ct_n"]):
            continue
        a, b = _pct(s["t_w"], s["t_n"]), _pct(s["ct_w"], s["ct_n"])
        fa = "—" if a is None else f"{a * 100:.0f}%"
        fb = "—" if b is None else f"{b * 100:.0f}%"
        tip = f'{mp}: T {s["t_w"]}/{s["t_n"]} · CT {s["ct_w"]}/{s["ct_n"]} rounds won · {len(xs)} match{"es" if len(xs) != 1 else ""}'
        rows += (f'<div class="sd-row" tabindex="0" data-tip="{_e(tip)}"><span class="sd-map">{_e(mp.replace("de_", "").title())}'
                 f'<small>{len(xs)}</small></span><b class="t">{fa}</b>{_bar(a, b)}<b class="ct">{fb}</b></div>')
    body = head + (f'<div class="sd-maps"><div class="sd-mh">Per map <small>(matches)</small></div>{rows}</div>' if len(by) > 1 else "")
    weak = None
    if t is not None and ct is not None and abs(t - ct) >= 0.08:
        weak = "T" if t < ct else "CT"
    sub = f"{weak} side is costing you rounds" if weak else "rounds won on each side this period"
    return card_fn("Rounds won by side", body, 12, sub=sub)


CSS = f"""
.sd-head{{display:grid;grid-template-columns:170px 1fr 170px;gap:22px;align-items:center}}
.sd-side .sd-lab{{font-size:11px;text-transform:uppercase;letter-spacing:.08em;font-weight:600}}
.sd-side.t .sd-lab{{color:{T_COL}}} .sd-side.ct .sd-lab{{color:{CT_COL}}} .sd-side.ct{{text-align:right}}
.sd-v{{font-size:34px;font-weight:600;color:#fff;line-height:1.1;font-variant-numeric:tabular-nums}}
.sd-n{{font-size:12px;color:var(--text-secondary)}}
.sd-d{{display:block;font-size:12px;margin-top:3px;color:var(--text-secondary)}} .sd-d.up{{color:#5fe07a}} .sd-d.down{{color:#ff8a8a}}
.sd-bar{{display:flex;align-items:stretch;height:12px;gap:0}} .sd-bar.big{{height:22px}}
.sd-half{{position:relative;flex:1;background:rgba(255,255,255,.05);overflow:hidden;display:flex}}
.sd-half.t{{justify-content:flex-end;border-radius:999px 0 0 999px}} .sd-half.ct{{border-radius:0 999px 999px 0}}
.sd-fill{{height:100%}}
.sd-half.t .sd-fill{{background:linear-gradient(90deg,{T_COL},{T_COL}88);border-radius:999px 0 0 999px}}
.sd-half.ct .sd-fill{{background:linear-gradient(270deg,{CT_COL},{CT_COL}88);border-radius:0 999px 999px 0}}
.sd-50{{position:absolute;top:0;bottom:0;left:50%;border-left:1px dashed rgba(255,255,255,.35)}}
.sd-mid{{width:2px;background:#0b1322}}
.sd-axis{{display:flex;justify-content:space-between;font-size:10.5px;color:#7d8899;margin-top:5px;font-variant-numeric:tabular-nums}}
.sd-axis span{{width:0;display:flex;justify-content:center;white-space:nowrap}}
.sd-maps{{margin-top:18px;border-top:1px solid rgba(255,255,255,.06);padding-top:12px}}
.sd-mh{{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--text-secondary);margin-bottom:6px}}
.sd-mh small{{text-transform:none;letter-spacing:0}}
.sd-row{{display:grid;grid-template-columns:150px 48px 1fr 48px;gap:12px;align-items:center;padding:5px 0;outline:none}}
.sd-row:hover,.sd-row:focus{{background:rgba(255,255,255,.03)}}
.sd-map{{color:#e8edf5;font-size:13px}} .sd-map small{{color:#7d8899;margin-left:6px}}
.sd-row b{{font-size:13px;font-weight:600;font-variant-numeric:tabular-nums}} .sd-row b.t{{color:{T_COL};text-align:right}} .sd-row b.ct{{color:{CT_COL}}}
@media(max-width:800px){{.sd-head{{grid-template-columns:1fr 1fr}} .sd-main{{grid-column:1/3;grid-row:2}} .sd-row{{grid-template-columns:90px 40px 1fr 40px}}}}
"""
