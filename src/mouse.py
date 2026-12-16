"""Mouse settings over time: which sensitivity / DPI each match was played with.

checker_settings.json keeps `mouse_history`: [{"from": "2026-12-15T00:00" | null, "sens": 0.43, "dpi": 800}, ...].
`from` is when that setting started (null = since before the first match). `game_sens` / `mouse_dpi` stay as the
current values for older code.
"""
from __future__ import annotations

import datetime as dt
import math
import statistics as st


def _t(v) -> dt.datetime | None:
    if not v:
        return None
    try:
        return dt.datetime.fromisoformat(str(v)[:16])
    except ValueError:
        return None


def history(s: dict) -> list[dict]:
    """Sorted oldest first; seeded from the current values when there's no history yet."""
    h = [dict(x) for x in s.get("mouse_history") or [] if x.get("sens")]
    if not h and s.get("game_sens"):
        h = [dict(sens=s["game_sens"], dpi=s.get("mouse_dpi"))]
    h.sort(key=lambda x: _t(x.get("from")) or dt.datetime.min)
    for x in h:
        x["from"] = (_t(x.get("from")) or None) and _t(x["from"]).isoformat(timespec="minutes")
    return h


def _sync(s: dict, h: list[dict]):
    s["mouse_history"] = h
    if h:
        s["game_sens"], s["mouse_dpi"] = h[-1]["sens"], h[-1].get("dpi")
        if not s["mouse_dpi"]:
            s.pop("mouse_dpi")
    else:
        s.pop("game_sens", None)
        s.pop("mouse_dpi", None)
        s.pop("mouse_history", None)


def record(s: dict, sens: float | None, dpi: int | None, when: dt.datetime | None = None) -> bool:
    """Save the current setting; a change starts a new history entry from `when` (default now). True if changed."""
    h = history(s)
    cur = h[-1] if h else None
    if cur and cur["sens"] == sens and cur.get("dpi") == dpi:
        return False
    when = (when or dt.datetime.now()).replace(second=0, microsecond=0)
    if not sens:                                    # cleared: keep the history, stop tracking a current value
        _sync(s, h)
        s.pop("game_sens", None)
        if dpi:
            s["mouse_dpi"] = dpi
        return True
    if cur and _t(cur.get("from")) and _t(cur["from"]) >= when:
        h[-1] = dict(sens=sens, dpi=dpi, **{"from": cur["from"]})    # same moment or a correction: replace
    else:
        h.append({"from": when.isoformat(timespec="minutes") if h else None, "sens": sens, "dpi": dpi})
    _sync(s, h)
    return True


def set_history(s: dict, rows: list) -> list[dict]:
    """Replace the whole history from the Settings list (edit / remove / add an earlier change)."""
    out = []
    for r in rows or []:
        try:
            sens = round(float(r.get("sens")), 4)
        except (TypeError, ValueError):
            continue
        if not 0.01 <= sens <= 20:
            continue
        try:
            dpi = int(float(r.get("dpi"))) if r.get("dpi") else None
        except (TypeError, ValueError):
            dpi = None
        if dpi is not None and not 50 <= dpi <= 40000:
            dpi = None
        f = _t(r.get("from"))
        out.append({"from": f.isoformat(timespec="minutes") if f else None, "sens": sens, "dpi": dpi})
    out.sort(key=lambda x: _t(x["from"]) or dt.datetime.min)
    if out:
        out[0]["from"] = out[0]["from"] if len(out) > 1 else None      # one entry = always
    _sync(s, out)
    return out


def at(h: list[dict], t: dt.datetime) -> dict | None:
    """The setting in use at time t."""
    if not h:
        return None
    best = h[0]
    for x in h:
        f = _t(x.get("from"))
        if f is None or f <= t:
            best = x
    return best


def label(x: dict) -> str:
    return f'{x["sens"]:g}' + (f' @ {x["dpi"]} DPI' if x.get("dpi") else "")


def key(x: dict) -> tuple:
    return (x["sens"], x.get("dpi"))


# ----------------------------------------------------------------------------- comparing settings

def _mean(v):
    v = [x for x in v if x is not None and not (isinstance(x, float) and math.isnan(x))]
    return sum(v) / len(v) if v else None


def _median(v):
    v = [x for x in v if x is not None and not (isinstance(x, float) and math.isnan(x))]
    return st.median(v) if v else None


def compare(matches, h: list[dict]) -> list[dict]:
    """One row per setting used (same sens+DPI grouped), oldest first: matches and the numbers that sensitivity moves."""
    import csv
    groups: dict[tuple, dict] = {}
    for x in matches:
        e = at(h, x["time"])
        if not e:
            continue
        g = groups.setdefault(key(e), dict(setting=e, matches=[], first=x["time"], last=x["time"]))
        g["matches"].append(x)
        g["last"] = x["time"]
    rows = []
    for g in groups.values():
        ms = g["matches"]
        fl = {"clean": 0, "over": 0, "under": 0}
        s2on, ttd, ttk = [], [], []
        for x in ms:
            f = x["path"].parent / "duels.csv"
            if x["path"].name != "stats.json" or not f.exists():
                continue
            try:
                for d in csv.DictReader(open(f, encoding="utf-8")):
                    if d.get("flick") in fl:
                        fl[d["flick"]] += 1
                    for k, arr in (("seen_to_on_ms", s2on), ("seen_to_damage_ms", ttd), ("seen_to_kill_ms", ttk)):
                        try:
                            arr.append(float(d[k]))
                        except (KeyError, TypeError, ValueError):
                            pass
            except OSError:
                continue
        nfl = sum(fl.values())
        befores = [x["m"].get("cs_before") for x in ms if x["m"].get("cs_before")]
        after = next((x["m"].get("cs_rating") for x in reversed(ms) if x["m"].get("cs_rating")), None)
        rows.append(dict(
            setting=g["setting"], first=g["first"], last=g["last"], n=len(ms),
            w=sum(1 for x in ms if x["m"].get("win") == 1), l=sum(1 for x in ms if x["m"].get("win") == 0),
            d=sum(1 for x in ms if x["m"].get("win") is None and x["m"].get("rounds_won") is not None),
            premier=(after - befores[0]) if befores and after else None,
            rating=_mean([x["m"].get("rating2") for x in ms]), adr=_mean([x["m"].get("adr") for x in ms]),
            cp=_mean([x["m"].get("cp_deg") for x in ms]), first_acc=_mean([x["m"].get("first_acc") for x in ms]),
            head=_mean([x["m"].get("head_acc") for x in ms]), moving=_mean([x["m"].get("moving") for x in ms]),
            s2on=_median(s2on), ttd=_median(ttd), ttk=_median(ttk),
            flicks=nfl, over=fl["over"] / nfl if nfl else None, under=fl["under"] / nfl if nfl else None,
        ))
    rows.sort(key=lambda r: r["first"])
    return rows
