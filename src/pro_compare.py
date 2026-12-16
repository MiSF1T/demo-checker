"""Compare your numbers with one pro player from a demo in proDemo/.

  python src/pro_compare.py --list                       demos in proDemo and their players
  python src/pro_compare.py --demo NAME.dem --player X   analyse that player (SteamID64 or part of the name)
                                                         and make them the pro the progress report compares with
  python src/pro_compare.py --use FILE | --clear         switch between saved pros / stop comparing

The pro's line is saved in cache/pro_players/ (not in the repo); the choice in checker_settings.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

PRO = Path("proDemo")
CACHE = Path("cache") / "pro_players"         # cache/pro/ belongs to the playbook
SETTINGS = Path("checker_settings.json")


def _read(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write(p: Path, d: dict):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, indent=2), encoding="utf-8")
    tmp.replace(p)


def list_demos(root: Path = PRO) -> list[dict]:
    """[{name, map}] for the .dem files in proDemo (map read once, then cached)."""
    if not root.exists():
        return []
    idx_f = CACHE / "demos.json"
    idx, out, changed = _read(idx_f), [], False
    for f in sorted(root.glob("*.dem"), key=lambda p: p.stat().st_mtime, reverse=True):
        key = f"{f.name}|{f.stat().st_size}"
        if key not in idx:
            try:
                from demoparser2 import DemoParser
                idx[key] = (DemoParser(str(f)).parse_header() or {}).get("map_name") or ""
            except Exception:
                idx[key] = ""
            changed = True
        out.append(dict(name=f.name, map=idx[key]))
    if changed:
        _write(idx_f, idx)
    return out


def demo_path(name: str, root: Path = PRO) -> Path | None:
    """A file directly inside proDemo, or None (no paths from outside)."""
    f = (root / Path(str(name)).name).resolve()
    return f if f.parent == root.resolve() and f.suffix == ".dem" and f.exists() else None


def saved() -> list[dict]:
    out = []
    for f in sorted(CACHE.glob("*__*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        d = _read(f)
        if d.get("line"):
            out.append(dict(file=f.name, name=d.get("name"), map=d.get("map"), demo=d.get("demo"), team=d.get("team")))
    return out


def active() -> dict | None:
    sel = (_read(SETTINGS).get("pro_compare") or {}).get("file")
    if not sel:
        return None
    d = _read(CACHE / Path(sel).name)
    return d if d.get("line") else None


def set_active(file: str | None):
    s = _read(SETTINGS)
    if file:
        s["pro_compare"] = {"file": Path(file).name}
    else:
        s.pop("pro_compare", None)
    _write(SETTINGS, s)


def analyse(dem: Path, who: str) -> dict:
    """Run the same analysis as your reports for one player of the pro demo; save and return their line."""
    import buddies
    from analysis import Settings, resolve_player
    from check_demo import _member
    from demo_loader import load_demo
    print(f"parsing {dem.name} ...", flush=True)
    header, ticks, fires, hurts, deaths, events = load_demo(str(dem), with_events=True)
    sid = str(resolve_player(ticks, who))
    s = Settings()
    if "spotted_by" not in ticks.columns or ticks["spotted_by"].isna().all():
        s.use_spotted = False
    names = ticks.drop_duplicates("steamid").set_index("steamid")["name"].to_dict() if "name" in ticks.columns else {}
    name = str(next((v for k, v in names.items() if str(k) == sid), sid))
    print(f"analysing {name} ...", flush=True)
    view, duels, mm = _member(sid, ticks, fires, hurts, deaths, events, s)
    try:
        import rating3
        r3 = rating3.for_match(dem, sid).get("players")
    except Exception as e:
        print(f"  (Rating 3.0≈ skipped: {e})")
        r3 = None
    line = buddies.compact(mm, sid, name, r3)
    side = {"T": 0, "CT": 0}
    for x in (mm.get("rounds") or {}).get("per_round") or []:
        if x.get("side") in side:
            side[x["side"]] += 1
    rs = mm.get("rounds") or {}
    pos = None
    try:                                             # where they stand and how they play it (Pro tab › positions)
        import positions
        from radar import get_radar
        from replay import build_replay
        radar = get_radar(header.get("map_name") or "")
        if radar:
            rp = build_replay(ticks, view, mm["rounds_list"], deaths, fires, duels, radar, s,
                              grenades=events.get("grenades"), paths=None, buys=None, blinds=None)
            grid = positions.grid_from_ticks(ticks, events.get("place_track"), radar)
            pos = dict(grid=grid, radar={k: radar.get(k) for k in ("pos_x", "pos_y", "scale", "width")},
                       rounds=positions.rounds(rp, grid))
            print(f"  positions: {len(pos['rounds'])} rounds, {len(grid['g'])} map cells named", flush=True)
        else:
            print("  (no radar for this map: position comparison skipped)")
    except Exception as e:
        print(f"  (position comparison skipped: {e})")
    d = dict(name=name, steamid=sid, demo=dem.name, map=header.get("map_name") or "", pos=pos,
             rounds=rs.get("rounds"), score=[rs.get("rounds_won"), rs.get("rounds_lost")],
             analysed=dt.datetime.now().isoformat(timespec="minutes"), line=line)
    f = CACHE / f"{dem.stem}__{sid}.json"
    _write(f, d)
    set_active(f.name)
    n = rerender_map(d["map"])
    if n:
        print(f"  match pages on {d['map']} rebuilt with the Pro tab: {n}", flush=True)
    print(f"saved: {name} on {d['map']} ({rs.get('kills')}–{rs.get('deaths')}, ADR {rs.get('adr') or 0:.0f}). "
          "New progress reports compare you with this player (Pro tab).", flush=True)
    return d


# ----------------------------------------------------------------------------- comparing

def _you(items: list) -> tuple[dict | None, int]:
    """Your line averaged over these matches (stats.json paths, or {"stats": dict} already loaded)."""
    import buddies
    lines = []
    for p in items:
        m = p.get("stats") if isinstance(p, dict) else _read(p)
        if not m:
            continue
        me = next((x["name"] for x in m.get("scoreboard") or [] if x.get("me")), "You")
        lines.append(buddies.compact(m, m.get("player"), me, (m.get("rating3") or {}).get("players")))
    if not lines:
        return None, 0
    out = {"name": "You"}
    for k in lines[0]:
        if k == "name":
            continue
        vs = [x.get(k) for x in lines if isinstance(x.get(k), (int, float))]
        if k in ("clutch_w", "clutch_n"):
            out[k] = sum(vs)
        elif k == "clutch_best":
            out[k] = max(vs) if vs else None
        else:
            out[k] = sum(vs) / len(vs) if vs else None
    return out, len(lines)


NO_GAP = {"clutch", "clutch_best", "trade_kills", "flashed"}       # totals: not comparable between 1 match and an average


def gap(you, pro, key, hib):
    """Relative gap in your favour (+) or the pro's (−), or None."""
    import buddies
    if key in NO_GAP:
        return None
    a, _ = buddies.value(you, key)
    b, _ = buddies.value(pro, key)
    if a is None or b is None:
        return None
    if key == "kd":
        return (a - b) / 10
    base = abs(b) if abs(b) > 1e-9 else 1.0
    g = (a - b) / base
    return g if hib else -g


def gaps(you, pro) -> list[tuple]:
    """[(gap, label, key, fmt)] sorted pro-ahead first."""
    import buddies
    out = []
    for _, rows in buddies.ROWS:
        for lab, key, fmt, hib in rows:
            g = gap(you, pro, key, hib)
            if g is not None:
                out.append((g, lab, key, fmt))
    return sorted(out)


def _txt(p, key, fmt):
    import buddies
    v, t = buddies.value(p, key)
    if t is not None:
        return t
    if v is None:
        return "—"
    return f"{v * 100:.0f}%" if fmt == "%" else fmt.format(v)


def for_map(mapname: str) -> dict | None:
    """The pro to compare a match on this map with: the chosen one if it's on this map, else the newest saved."""
    a = active()
    if a and a.get("map") == mapname:
        return a
    for x in saved():
        if x.get("map") == mapname:
            d = _read(CACHE / x["file"])
            if d.get("line"):
                return d
    return None


def match_tab(meta: dict, m: dict, replay: dict | None, card_fn) -> str | None:
    """Match report's Pro tab, when a pro on this map has been analysed."""
    mp = meta.get("map") or ""
    pro = for_map(mp) if mp else None
    if not pro:
        return None
    try:
        t = dt.datetime.fromisoformat(((m.get("match") or {}).get("time") or "")[:16])
    except ValueError:
        t = dt.datetime.now()
    folder = Path(meta.get("folder") or ".")
    item = dict(path=folder / "stats.json", map=mp, time=t, stats=m, replay=replay)
    return tab([item], card_fn, pro=pro, scope="match")


def rerender_map(mapname: str, results: Path = Path("results"), log=print) -> int:
    """Rebuild the match pages on this map (a pro was added, switched or removed)."""
    n = 0
    try:
        import rerender
    except Exception:
        return 0
    for f in rerender.folders(results):
        st = _read(f / "stats.json")
        if (st.get("match") or {}).get("map") != mapname:
            continue
        try:
            rerender.render_folder(f)
            n += 1
        except Exception as e:
            log(f"  {f.name}: page not rebuilt ({e})")
    return n


def tab(cur, card_fn, pro: dict | None = None, scope: str = "period") -> str | None:
    """Pro tab: you vs the pro. scope "period" (progress report: on the pro's map and overall) or "match"."""
    import buddies
    from html import escape as _e
    pro = pro or active()
    if not pro:
        return None
    pl = pro["line"]
    mp = pro.get("map") or ""
    one = scope == "match"
    items = [x if x.get("stats") else x["path"] for x in cur if x.get("stats") or x["path"].name == "stats.json"]
    on_map = [x if x.get("stats") else x["path"] for x in cur if (x.get("stats") or x["path"].name == "stats.json") and x["map"] == mp]
    you_all, n_all = _you(items)
    you_map, n_map = _you(on_map) if mp else (None, 0)
    if not you_all:
        return card_fn("Pro comparison", '<p class="muted">No matches with full stats in this period.</p>', 12)
    main = you_map if n_map else you_all
    mname = mp.replace("de_", "").title()
    if one:
        cols = [("You", "this match", you_all), (pl.get("name") or "Pro", mname, pl)]
    else:
        cols = ([(f"You · {mname}", f"{n_map} match{'es' if n_map != 1 else ''}", you_map)] if n_map else []) + \
               [("You · all maps", f"{n_all} match{'es' if n_all != 1 else ''}", you_all), (pl.get("name") or "Pro", mname, pl)]
    head = "".join(f'<th class="num">{_e(a)}<small>{_e(b)}</small></th>' for a, b, _ in cols)
    body = ""
    for group, rows in buddies.ROWS:
        body += f'<tr class="grp"><td colspan="{len(cols) + 1}">{_e(group)}</td></tr>'
        for lab, key, fmt, hib in rows:
            cells = ""
            for i, (_, _, p) in enumerate(cols):
                cls = ""
                if i < len(cols) - 1:
                    g = gap(p, pl, key, hib)
                    cls = "" if g is None else "pc-up" if g >= -0.03 else "pc-down" if g <= -0.15 else "pc-mid"
                cells += f'<td class="num {cls}">{_txt(p, key, fmt)}</td>'
            body += f'<tr><td>{_e(lab)}</td>{cells}</tr>'
    table = f'<div class="tw"><table class="cmp pc"><thead><tr><th></th>{head}</tr></thead><tbody>{body}</tbody></table></div>'

    gs = gaps(main, pl)
    behind = [g for g in gs if g[0] <= -0.1][:4]
    level = [g for g in reversed(gs) if g[0] >= -0.03][:4]

    def li(g):
        return (f'<li><b>{_e(g[1])}</b><span>you {_txt(main, g[2], g[3])} · {_e(pl.get("name") or "pro")} '
                f'{_txt(pl, g[2], g[3])}</span></li>')
    summary = (f'<div class="grid">'
               + card_fn(f'Where {pl.get("name") or "the pro"} is clearly ahead', f'<ul class="pc-l down">{"".join(li(g) for g in behind)}</ul>'
                         if behind else '<p class="muted">Nothing by a clear margin.</p>', 6)
               + card_fn("Where you're level or ahead", f'<ul class="pc-l up">{"".join(li(g) for g in level)}</ul>'
                         if level else '<p class="muted">Nothing yet.</p>', 6) + '</div>')
    score = pro.get("score") or [None, None]
    sc = f' · their team {score[0]}–{score[1]}' if score[0] is not None else ""
    sub = f'{pro.get("demo")} · {mname}{sc}'
    if one:
        note = ('One match each: treat small differences as noise. Green = level with or better than the pro, amber = a bit behind, '
                'red = clearly behind (15%+). Uses the pro you compare with in the app if it\'s on this map, else your newest saved pro '
                'on it (Progress › Compare with a pro).')
    else:
        note = (f'One pro match against your average{" on " + mname if n_map else ""} this period: treat small differences as noise. '
                'Green = level with or better than the pro, amber = a bit behind, red = clearly behind (15%+). '
                'Totals (trade kills, enemies flashed, clutches) aren\'t coloured: one match vs an average. '
                'Change the pro in the app: Progress › Compare with a pro.')
    try:
        import pro_positions
        ct_side = pro_positions.section(pro, cur, card_fn, "CT", scope=scope)
        t_side = pro_positions.section(pro, cur, card_fn, "T", with_defs=not ct_side, scope=scope)
        spots = ct_side + (
            f'<details class="pp-more"><summary>T side spots</summary>{t_side}</details>' if t_side else "")
    except Exception as e:                       # never break the report over the positions part
        spots = f'<p class="muted">Positions comparison unavailable: {_e(str(e))}</p>'
    if not spots and not (pro.get("pos") or {}).get("rounds"):
        spots = ('<p class="foot">Analyse this pro again (Progress › Compare with a pro) to add the comparison of '
                 'positions: where they stand on CT and T, and what they do there that you don\'t.</p>')
    return (summary + '<div class="grid">' + card_fn(f'You vs {pl.get("name") or "pro"}', table + f'<p class="desc">{note}</p>', 12, sub=sub)
            + '</div>' + spots)


CSS = """
table.pc th small{display:block;font-weight:400;color:var(--text-secondary);font-size:11px;text-transform:none;letter-spacing:0}
table.pc td.pc-up{color:#5fe07a} table.pc td.pc-mid{color:#f3c969} table.pc td.pc-down{color:#ff8a8a}
table.pc td:last-child{color:#fff;font-weight:600;background:rgba(255,255,255,.03)}
.pc-l{list-style:none;margin:0;padding:0} .pc-l li{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-bottom:1px solid rgba(255,255,255,.05)}
.pc-l li:last-child{border-bottom:0} .pc-l b{font-weight:500;color:#e8edf5} .pc-l span{color:var(--text-secondary);font-variant-numeric:tabular-nums;white-space:nowrap}
.pc-l.down li{border-left:2px solid #ff8a8a;padding-left:10px} .pc-l.up li{border-left:2px solid #5fe07a;padding-left:10px}
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--demo")
    ap.add_argument("--player")
    ap.add_argument("--use")
    ap.add_argument("--clear", action="store_true")
    a = ap.parse_args()
    if a.clear:
        set_active(None)
        print("No pro comparison.")
        return
    if a.use:
        if not (CACHE / Path(a.use).name).exists():
            sys.exit(f"not found: {a.use}")
        set_active(a.use)
        print(f"Comparing with {(_read(CACHE / Path(a.use).name)).get('name')}.")
        return
    if a.list or not a.demo:
        ds = list_demos()
        if not ds:
            print("No demos in proDemo/. Download a pro match demo (e.g. from HLTV), unpack it and put the .dem there.")
        for d in ds:
            print(f"{d['name']}  ({d['map'] or '?'})")
        return
    dem = demo_path(a.demo)
    if not dem:
        sys.exit(f"{a.demo} is not a .dem file in {PRO}/")
    if not a.player:
        sys.exit("--player: SteamID64 or part of the in-game name")
    analyse(dem, a.player)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
