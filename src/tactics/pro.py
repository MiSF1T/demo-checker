"""Pro playbook from pro demos.

Put pro match demos in proDemo/ and run scripts/pro_playbook.bat (python src/pro_playbook.py).
For each map it collects what pro T sides do (plans per site, the grenades thrown in executes,
flashes that blinded CTs, post-plant spots) and what pro CT sides do (setups, early utility,
retakes), and writes:
  proDemo/pro_playbook.json   read by the Tactics tabs ("What pros do here")
  proDemo/pro_playbook.md     readable summary (share it to refine playbook.py)
Each demo's extraction is cached in cache/pro/ and the playbook is built from all of it: adding demos parses only
the new ones, and deleting a .dem keeps what it taught (delete its cache/pro/ file to drop it).
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import numpy as np

from . import fights

PRO = Path("proDemo")
OUT_JSON = PRO / "pro_playbook.json"
OUT_MD = PRO / "pro_playbook.md"
CACHE = Path("cache/pro")
VERSION = 4              # bump to re-parse cached demos
_e = lambda s: html.escape(str(s), quote=True)


def team_lookup(ticks):
    """team_of(sid, tick) straight from the tick data (no tracked player needed)."""
    t = ticks[["tick", "steamid", "team_num"]].sort_values("tick")
    by = {sid: (g["tick"].to_numpy(), g["team_num"].to_numpy()) for sid, g in t.groupby("steamid")}

    def team_of(sid, tick):
        a = by.get(sid)
        if a is None:
            return None
        i = np.searchsorted(a[0], tick, side="right") - 1
        v = a[1][max(i, 0)]
        return None if v != v else int(v)
    return team_of


def extract(dem: Path) -> dict:
    """Rounds of one pro demo, side-neutral (plans are the T side's, setups the CT side's)."""
    from demo_loader import load_demo
    from stats import build_rounds
    from .rounds import analyse
    header, ticks, fires, hurts, deaths, events = load_demo(str(dem), with_events=True)
    rounds = build_rounds(events, int(ticks["tick"].min()), int(ticks["tick"].max()))
    team_of = team_lookup(ticks)
    anyone = str(ticks["steamid"].iloc[0])
    tac = analyse(ticks, deaths, events, rounds, anyone, team_of, [], {}, 64.0, header.get("map_name", ""))
    keep = ("winner", "style", "site", "hit_s", "util", "planted", "plant_site", "setup", "stack", "alive_at_plant",
            "post_spots", "ct_spots", "nades", "defused", "exploded")
    from .fights import pro_nades
    from .rounds import PlaceGrid
    nx = pro_nades(events, PlaceGrid(ticks, events.get("place_track")), team_of, rounds, 64.0)
    bl = events.get("player_blind")
    return dict(v=VERSION, map=header.get("map_name", ""), demo=dem.name, sites=tac["sites"],
                blinds=0 if bl is None else int(len(bl)), flashes_thrown=sum(1 for n in nx if n["kind"] == "flash"),
                flashes_blinding=sum(1 for n in nx if n["kind"] == "flash" and n["blinded"]),
                rounds=[{k: r.get(k) for k in keep} for r in tac["rounds"]], nades=nx)


def aggregate(extracts: list[dict]) -> dict:
    out = {}
    for ex in extracts:
        m = out.setdefault(ex["map"], dict(rounds=0, demos=0, plans={}, exec_nades={}, flashes={}, ct_setups={},
                                           ct_spots={}, ct_early={}, post_spots={}, retakes={}))
        m["demos"] += 1
        fights.pro_aggregate(m, ex["demo"], ex.get("nades") or [])
        for r in ex["rounds"]:
            if r["winner"] not in ("T", "CT"):
                continue
            m["rounds"] += 1
            t_won = r["winner"] == "T"
            if r["site"] and r["style"] != "no hit":
                a = m["plans"].setdefault(f'{r["style"]} {r["site"]}', [0, 0])
                a[0] += 1
                a[1] += t_won
            hit = r.get("hit_s")
            for side, kind, frm, to, secs, sid, blinded in (tuple(v) for v in r.get("nades") or []):
                if not frm or not to:
                    continue
                if side == "T" and hit is not None and r["site"] and hit - 15 <= secs <= hit + 3 and kind in ("smoke", "molotov", "he", "flash"):
                    k = f'{r["site"]}|{kind}|{frm}|{to}'
                    a = m["exec_nades"].setdefault(k, [0, 0])
                    a[0] += 1
                    a[1] += t_won
                    if kind == "flash" and blinded:
                        f = m["flashes"].setdefault(f'{r["site"]}|{frm}|{to}', [0, 0])
                        f[0] += 1
                        f[1] += blinded
                if side == "CT" and secs <= 20 and kind in ("smoke", "molotov", "he", "flash"):
                    a = m["ct_early"].setdefault(f"{kind}|{frm}|{to}", [0, 0])
                    a[0] += 1
                    a[1] += not t_won
            s = r.get("setup") or {}
            if s:
                k = " · ".join(f"{v} {kk}" for kk, v in s.items() if kk != "other")
                a = m["ct_setups"].setdefault(k, [0, 0])
                a[0] += 1
                a[1] += not t_won
            for spot in set(r.get("ct_spots") or []):
                m["ct_spots"][spot] = m["ct_spots"].get(spot, 0) + 1
            if r["planted"] and t_won:
                for spot in set(r.get("post_spots") or []):
                    k = f'{r.get("plant_site") or "?"}|{spot}'
                    m["post_spots"][k] = m["post_spots"].get(k, 0) + 1
            if r["planted"] and r.get("alive_at_plant"):
                a_ = r["alive_at_plant"]
                d = a_.get("CT", 0) - a_.get("T", 0)
                k = "more CTs" if d > 0 else "even" if d == 0 else "fewer CTs"
                a = m["retakes"].setdefault(k, [0, 0])
                a[0] += 1
                a[1] += not t_won
    return out


def load() -> dict:
    try:
        return json.loads(OUT_JSON.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _top(d: dict, n=6, min_n=2):
    return sorted(((k, v) for k, v in d.items() if (v[0] if isinstance(v, list) else v) >= min_n),
                  key=lambda kv: -(kv[1][0] if isinstance(kv[1], list) else kv[1]))[:n]


def summary_lines(pb: dict) -> list[tuple[str, list[str]]]:
    """[(section, [lines])] shared by the HTML card and the markdown file."""
    secs = []
    plans = [f"{k}: {v[0]} rounds, T won {v[1] / v[0] * 100:.0f}%" for k, v in _top(pb["plans"], 8)]
    secs.append(("T plans", plans))
    for site in ("A", "B"):
        nd = {k: v for k, v in pb["exec_nades"].items() if k.startswith(site + "|")}
        lines = [f"{k.split('|')[1]}: {k.split('|')[2]} → {k.split('|')[3]} ({v[0]}×, T won {v[1] / v[0] * 100:.0f}%)"
                 for k, v in _top(nd, 8)]
        secs.append((f"Grenades in hits on {site}", lines))
    fl = [f"{k.split('|')[0]}: {k.split('|')[1]} → {k.split('|')[2]} ({v[0]}×, {v[1] / v[0]:.1f} CTs blinded)"
          for k, v in _top(pb["flashes"], 6)]
    secs.append(("Flashes that blinded CTs before an entry", fl))
    secs.append(("Post-plant spots in won rounds", [f"{k.split('|')[0]} site: {k.split('|')[1]} ({v}×)"
                                                     for k, v in _top(pb["post_spots"], 8)]))
    secs.append(("CT setups (players per site at 0:15)", [f"{k}: {v[0]} rounds, CT won {v[1] / v[0] * 100:.0f}%"
                                                          for k, v in _top(pb["ct_setups"], 6)]))
    secs.append(("CT early utility (first 20 s)", [f"{k.split('|')[0]}: {k.split('|')[1]} → {k.split('|')[2]} ({v[0]}×)"
                                                   for k, v in _top(pb["ct_early"], 8)]))
    fo = [(k, opt, v) for k, d in pb.get("flash_on", {}).items() for opt, v in d.items() if v[0] >= 2]
    fo.sort(key=lambda x: -x[2][1])
    secs.append(("Flashes by the spot they blind", [f"{k.split('|')[0]}: blinds {k.split('|')[1]} — {o.split('|')[0]} → "
                                                     f"{o.split('|')[1]} ({v[0]}×, {v[1]} blinded; {v[2]} tick {v[3]})"
                                                     for k, o, v in fo[:12]]))
    sm = [(k, opt, v) for k, d in pb.get("smoke_to", {}).items() for opt, v in d.items() if v[0] >= 2]
    sm.sort(key=lambda x: -x[2][0])
    secs.append(("Smokes by the spot they cover", [f"{k.split('|')[0]}: {k.split('|')[1]} from {o.split('|')[0]} "
                                                    f"({v[0]}×, round won {v[1] / v[0] * 100:.0f}%; {v[2]} tick {v[3]})"
                                                    for k, o, v in sm[:12]]))
    secs.append(("Retakes", [f"{k}: CT won {v[1]} of {v[0]}" for k, v in pb["retakes"].items()]))
    return [(s, ln) for s, ln in secs if ln]


def summary_html(pb: dict) -> str:
    cols = "".join(f'<div><h4>{_e(s)}</h4><ul class="plain">' + "".join(f"<li>{_e(x)}</li>" for x in ln) + "</ul></div>"
                   for s, ln in summary_lines(pb))
    return (f'<div class="pro-cols">{cols}</div><p class="desc">From {pb.get("demos", 0)} pro demos in proDemo/. '
            'Callouts are where the grenade was thrown from and where it landed.</p>')


def write_md(pbs: dict):
    lines = ["# Pro playbook", "", "Generated by `scripts/pro_playbook.bat` from the demos in `proDemo/`.", ""]
    for mp, pb in sorted(pbs.items()):
        lines += [f"## {mp}  ({pb['demos']} demos, {pb['rounds']} rounds)", ""]
        for s, ln in summary_lines(pb):
            lines += [f"### {s}", ""] + [f"- {x}" for x in ln] + [""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    """New demos are parsed and cached in cache/pro/; the playbook is built from every cached demo, so deleting
    a .dem afterwards keeps what it taught. --only-present builds from the demos in proDemo/ only.
    To drop one demo for good, delete its cache/pro/<demo>.json."""
    argv = sys.argv[1:] if argv is None else argv
    only_present = "--only-present" in argv
    demos = sorted(PRO.glob("*.dem"))
    CACHE.mkdir(parents=True, exist_ok=True)
    extracts, seen = [], set()
    for i, dem in enumerate(demos, 1):
        c = CACHE / (dem.stem + ".json")
        seen.add(c.name)
        if c.exists() and c.stat().st_mtime >= dem.stat().st_mtime:
            ex = json.loads(c.read_text(encoding="utf-8"))
            if ex.get("v") == VERSION:
                extracts.append(ex)
                continue
        print(f"[{i}/{len(demos)}] {dem.name}", flush=True)
        try:
            ex = extract(dem)
        except Exception as e:
            import traceback
            tb = traceback.extract_tb(e.__traceback__)[-1]
            print(f"  skipped: {e} ({Path(tb.filename).name}:{tb.lineno})")
            continue
        print(f"  flashes: {ex['flashes_thrown']} thrown, {ex['flashes_blinding']} blinded an enemy "
              f"({ex['blinds']} blind events in the demo)")
        c.write_text(json.dumps(ex, default=str), encoding="utf-8")
        extracts.append(ex)
    kept = old = 0
    if not only_present:                       # demos already deleted: keep what they taught
        for c in sorted(CACHE.glob("*.json")):
            if c.name in seen:
                continue
            try:
                ex = json.loads(c.read_text(encoding="utf-8"))
            except Exception:
                continue
            extracts.append(ex)
            kept += 1
            old += ex.get("v") != VERSION
    if not extracts:
        print(f"No demos in {PRO.resolve()} and nothing cached. Put pro match .dem files there and run this again.")
        return 1
    pbs = aggregate(extracts)
    OUT_JSON.write_text(json.dumps(pbs, indent=1), encoding="utf-8")
    write_md(pbs)
    for mp, pb in sorted(pbs.items()):
        print(f"  {mp}: {pb['demos']} demos, {pb['rounds']} rounds")
    if kept:
        print(f"\n{kept} demo(s) no longer in proDemo/ included from cache/pro/."
              + (f" {old} of them were read by an older version (some sections may miss them)." if old else ""))
    print(f"\nWrote {OUT_JSON} and {OUT_MD}.")
    return 0
