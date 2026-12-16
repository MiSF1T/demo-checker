"""Compare your numbers with your squad mates' for the same match, without full reports for them.

At analysis time each squad member gets a compact line in stats.json (m["buddies"][steamid]); full squad
reports are optional (Settings › Full reports for squad mates). Older matches fall back to the stats.json
of full squad reports when they exist.
"""
from __future__ import annotations

import json
from pathlib import Path


def compact(mm: dict, sid: str, name: str, r3_players: dict | None = None) -> dict:
    """The numbers worth comparing, from a match_stats() result."""
    rs, a, rx, cp, du = (mm.get("rounds") or {}, mm.get("accuracy") or {}, mm.get("reaction") or {},
                         mm.get("placement") or {}, mm.get("duels") or {})
    ut = mm.get("utility") or {}
    fl, ec = ut.get("flash") or {}, ut.get("economy") or {}
    r3 = (r3_players or {}).get(str(sid)) or {}
    med = lambda k: (rx.get(k) or {}).get("median")
    cl = rs.get("clutches") or []
    won = [c["vs"] for c in cl if c.get("won")]
    return dict(
        name=name, rating2=(mm.get("rating") or {}).get("rating2"), rating3=r3.get("rating3"),
        kills=rs.get("kills"), deaths=rs.get("deaths"), adr=rs.get("adr"), kast=rs.get("kast"),
        open_w=rs.get("opening_wins"), open_n=rs.get("opening_attempts"), traded=rs.get("traded_death_rate"),
        trade_kills=rs.get("trade_kills"), clutch_w=len(won), clutch_n=len(cl), clutch_best=max(won) if won else None,
        cp=cp.get("median_deg"), within5=cp.get("within_5"), s2on=med("seen_to_on_ms"), on2shot=med("on_to_shot_ms"),
        ttd=med("seen_to_damage_ms"), ttk=med("seen_to_kill_ms"),
        hes=rx.get("hesitation_rate"), duel_win=(du.get("overall") or {}).get("rate"),
        fb_acc=a.get("first_bullet_acc"), mov1=a.get("moving_first_bullet_rate"), spray=a.get("spray_acc"),
        head=a.get("head_hit_share"), hs=mm.get("hs_pct"),
        util=ut.get("per_round_avg"), flash_eff=fl.get("effective_rate"), flashed=ut.get("enemies_flashed"),
        ud=ut.get("ud_per_round"),
        unused=(ec["deaths_with_unused"] / rs["deaths"]) if rs.get("deaths") and ec.get("deaths_with_unused") is not None else None,
    )


def for_report(m: dict, folder: Path | None) -> dict:
    """steamid -> compact line: from stats.json, else from full squad reports next to this one."""
    out = dict(m.get("buddies") or {})
    if out or not folder:
        return out
    q = m.get("squad") or {}
    names = {p.get("steamid"): p.get("name") for p in m.get("scoreboard") or []}
    r3 = (m.get("rating3") or {}).get("players") or {}
    for sid, rel in (q.get("reports") or {}).items():
        if sid == m.get("player"):
            continue
        f = Path(folder) / Path(rel).parent / "stats.json"
        if not f.exists():
            continue
        try:
            out[sid] = compact(json.loads(f.read_text(encoding="utf-8")), sid, names.get(sid, sid), r3)
        except Exception:
            continue
    return out


# (label, key, format, higher is better)
ROWS = [
    ("Overall", [("Rating 3.0≈", "rating3", "{:.2f}", True), ("Rating 2.0≈", "rating2", "{:.2f}", True),
                 ("Kills – deaths", "kd", None, True), ("ADR", "adr", "{:.0f}", True), ("KAST", "kast", "%", True),
                 ("Opening duels", "open", None, True), ("Deaths traded", "traded", "%", True),
                 ("Trade kills", "trade_kills", "{:.0f}", True), ("Clutches won", "clutch", None, True),
                 ("Hardest clutch won", "clutch_best", "1v{:.0f}", True)]),
    ("Aim", [("Crosshair placement", "cp", "{:.1f}°", False), ("Within 5° of the head", "within5", "%", True),
             ("Seen → on target", "s2on", "{:.0f} ms", False), ("On target → shot", "on2shot", "{:.0f} ms", False),
             ("Time to damage", "ttd", "{:.0f} ms", False), ("Time to kill", "ttk", "{:.0f} ms", False),
             ("Hesitations", "hes", "%", False), ("Duels won", "duel_win", "%", True)]),
    ("Shooting", [("First bullet hit", "fb_acc", "%", True), ("First bullets while moving", "mov1", "%", False),
                  ("Spray (bullet 4+) hit", "spray", "%", True), ("Hits on the head", "head", "%", True),
                  ("Headshot kills", "hs", "%", True)]),
    ("Utility", [("Grenades per round", "util", "{:.2f}", True), ("Flashes that blinded", "flash_eff", "%", True),
                 ("Enemies flashed", "flashed", "{:.0f}", True), ("Utility damage per round", "ud", "{:.1f}", True),
                 ("Deaths with grenades unthrown", "unused", "%", False)]),
]


def value(p: dict, key: str):
    """(sort value, text) for one cell."""
    if key == "kd":
        if p.get("kills") is None:
            return None, "—"
        k, d = p["kills"], p.get("deaths") or 0
        f = (lambda v: f"{v:.0f}") if float(k).is_integer() and float(d).is_integer() else (lambda v: f"{v:.1f}")
        return k - d, f"{f(k)}–{f(d)}"
    if key == "clutch":
        n, w = p.get("clutch_n") or 0, p.get("clutch_w") or 0
        return (w if n else None), (f"{w:.0f}/{n:.0f}" if n else "—")
    if key == "open":
        n, w = p.get("open_n") or 0, p.get("open_w") or 0
        if not n:
            return None, "—"
        txt = f"{w:.0f}/{n:.0f}" if float(n).is_integer() and float(w).is_integer() else f"{w / n * 100:.0f}% · {n:.1f}/match"
        return w / n, txt
    return p.get(key), None


def period(stats_list: list[dict], folders: list) -> tuple[dict, dict, dict]:
    """Average each squad mate's line over the matches you played together (and yours over the same matches).

    -> (you, {sid: averaged line}, {sid: matches together})"""
    from collections import defaultdict
    lines, mine = defaultdict(list), []
    for m, folder in zip(stats_list, folders):
        others = for_report(m, folder)
        if not others:
            continue
        me_name = next((x["name"] for x in m.get("scoreboard") or [] if x.get("me")), "You")
        me = compact(m, m.get("player"), me_name, (m.get("rating3") or {}).get("players"))
        mine.append(me)
        for sid, line in others.items():
            lines[sid].append(line)
    if not lines:
        return {}, {}, {}

    def avg(ls):
        out = {"name": ls[-1].get("name")}
        for k in ls[0]:
            if k == "name":
                continue
            vs = [x.get(k) for x in ls if isinstance(x.get(k), (int, float))]
            if k in ("clutch_w", "clutch_n"):          # totals over the period, not an average
                out[k] = sum(vs)
            elif k == "clutch_best":
                out[k] = max(vs) if vs else None
            else:
                out[k] = sum(vs) / len(vs) if vs else None
        return out
    avg_others = {sid: avg(ls) for sid, ls in lines.items()}
    together = {sid: len(ls) for sid, ls in lines.items()}
    me_all = avg(mine)
    return me_all, avg_others, together
