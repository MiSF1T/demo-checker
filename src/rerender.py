"""Rebuild report pages from saved data (stats.json, duels.csv, replay.json) without the demo.

Page changes (layout, wording, thresholds) only need this; see RENDER_VERSION in report_html.
  python src/rerender.py            # only reports built by an older page version
  python src/rerender.py --force    # all of them
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path

from analysis import load_duels
from report_html import RENDER_VERSION, render

_VER = re.compile(rb'<meta name="dc-render" content="(\d+)"')
_REPLAY = re.compile(r'<script id="replay-data" type="application/json">(.*?)</script>', re.S)


def report_version(html: Path) -> int:
    """0 for pages from before versioning."""
    try:
        with open(html, "rb") as f:
            m = _VER.search(f.read(4096))
        return int(m.group(1)) if m else 0
    except OSError:
        return 0


def is_stale(folder: Path) -> bool:
    return (folder / "stats.json").exists() and report_version(folder / "report.html") < RENDER_VERSION


def replay_for(folder: Path) -> dict | None:
    """replay.json, or pulled out of an older report.html (saved as replay.json for next time)."""
    f = folder / "replay.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    html = folder / "report.html"
    if not html.exists():
        return None
    m = _REPLAY.search(html.read_text(encoding="utf-8", errors="ignore"))
    if not m:
        return None
    try:
        data = json.loads(m.group(1).replace("<\\/", "</"))
    except ValueError:
        return None
    f.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    return data


def _player_id(m: dict) -> str | None:
    if m.get("player_id"):
        return str(m["player_id"])
    me = next((x for x in m.get("scoreboard") or [] if x.get("me")), None)
    if me:
        return str(me["steamid"])
    return (m.get("squad") or {}).get("viewer")


def _meta(m: dict, folder: Path) -> dict:
    mt = m.get("match") or {}
    date = ""
    try:
        date = f"{dt.datetime.fromisoformat(mt['time']):%d %b %Y, %H:%M}"
    except (KeyError, TypeError, ValueError):
        pass
    mapname = mt.get("map") or (folder.name.split("_", 1)[1] if "_" in folder.name else "")
    return dict(map=mapname, demo=mt.get("demo", ""), date=date, folder=str(folder))


def render_folder(folder: Path) -> None:
    m = json.loads((folder / "stats.json").read_text(encoding="utf-8"))
    d = folder / "duels.csv"
    duels = load_duels(d) if d.exists() else []
    profile = None
    sid = _player_id(m)
    if sid:
        try:
            from steam_profile import get_profile
            profile = get_profile(sid, offline=True)
        except Exception:
            pass
    replay = replay_for(folder)
    try:
        from rating import fix_sides
        if fix_sides(m, replay):                       # player who left before half-time on the wrong team
            from report_html import to_json
            (folder / "stats.json").write_text(to_json(m), encoding="utf-8")
    except Exception:
        pass
    tmp = folder / "report.html.tmp"
    tmp.write_text(render(_meta(m, folder), m, duels, replay, profile), encoding="utf-8")
    tmp.replace(folder / "report.html")


def folders(results: Path = Path("results")) -> list[Path]:
    """Match folders and their squad-mate reports."""
    out = []
    for f in sorted(results.glob("*/stats.json")):
        if f.parent.name.startswith("_"):
            continue
        out.append(f.parent)
        out += sorted(p.parent for p in f.parent.glob("players/*/stats.json"))
    return out


def rerender_all(results: Path = Path("results"), force: bool = False, log=print, progress=None) -> tuple[int, int]:
    """progress(i, n, folder) is called before each page (n = pages to rebuild)."""
    todo = [f for f in folders(results) if force or is_stale(f)]
    done = failed = 0
    for i, f in enumerate(todo, 1):
        if progress:
            progress(i, len(todo), f)
        try:
            render_folder(f)
            done += 1
        except Exception as e:
            failed += 1
            log(f"  {f.relative_to(results)}: skipped ({e})")
    return done, failed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="rebuild every report, not just outdated ones")
    ap.add_argument("--results", default="results")
    a = ap.parse_args(argv)
    done, failed = rerender_all(Path(a.results), force=a.force)
    print(f"{done} report(s) rebuilt" + (f", {failed} failed" if failed else "") + ". No demos needed.")


if __name__ == "__main__":
    main()
