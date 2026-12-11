"""When was a demo's match actually played?

1. "info": the match730_*.dem.info file CS2 saves next to a demo it downloads. It is a
   CDataGCCStrike15_v2_MatchInfo protobuf; field 2 is matchtime (unix seconds).
2. "gc":   demos downloaded by get_latest.py (match730_<id>_<matchtime>_gc.dem), where the
   time comes straight from Valve's matchmaking servers.
3. "file": the demo file's modified time. This is when the demo was downloaded, not
   played, so it's only a fallback.
4. "estimated": a "file" date replaced by one worked out from the match ID. Valve's match IDs
   (the 21-digit number in the file name) grow with time, so a match placed between two matches
   with known dates gets an interpolated date. Never later than the download date.
The second number in Valve's file names is NOT a time and is ignored.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

CS2_RELEASE = dt.datetime(2023, 9, 1).timestamp()


def _plausible(ts) -> bool:
    return ts is not None and CS2_RELEASE <= ts <= dt.datetime.now().timestamp() + 2 * 86400


def _varint(b: bytes, i: int):
    v = shift = 0
    while i < len(b):
        c = b[i]
        i += 1
        v |= (c & 0x7F) << shift
        if not c & 0x80:
            return v, i
        shift += 7
        if shift > 63:
            break
    raise ValueError("bad varint")


def info_matchtime(data: bytes):
    """Read top-level field 2 (matchtime) from a CDataGCCStrike15_v2_MatchInfo message."""
    i = 0
    while i < len(data):
        key, i = _varint(data, i)
        field, wt = key >> 3, key & 7
        if wt == 0:
            v, i = _varint(data, i)
            if field == 2:
                return v
        elif wt == 1:
            i += 8
        elif wt == 2:
            n, i = _varint(data, i)
            i += n
        elif wt == 5:
            i += 4
        else:
            return None
    return None


def info_file(dem: Path) -> Path | None:
    for cand in (dem.with_name(dem.name + ".info"), dem.with_suffix(".dem.info"), dem.with_suffix(".info")):
        if cand.exists():
            return cand
    return None


def match_time(dem: Path) -> tuple[dt.datetime, str]:
    dem = Path(dem)
    inf = info_file(dem)
    if inf:
        try:
            ts = info_matchtime(inf.read_bytes())
            if _plausible(ts):
                return dt.datetime.fromtimestamp(ts), "info"
        except (OSError, ValueError):
            pass
    m = re.search(r"_(\d{10})_gc$", dem.stem)
    if m and _plausible(int(m.group(1))):
        return dt.datetime.fromtimestamp(int(m.group(1))), "gc"
    return dt.datetime.fromtimestamp(dem.stat().st_mtime), "file"


def fix_dates(results: Path = Path("results"), demos: list[Path] | None = None, verbose=True) -> int:
    """Correct the match time of existing reports (stats.json + folder name) without re-analysing."""
    import json
    if not results.exists():
        return 0
    if demos is None:
        from batch import all_demos
        demos = all_demos()
    by_name = {p.name: p for p in demos}
    fixed = 0
    for f in sorted(results.glob("*/stats.json")):
        if f.parent.name.startswith("_"):
            continue
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        mt = s.setdefault("match", {})
        name = mt.get("demo")
        src = f.parent / "source.txt"
        dem = by_name.get(name or "")
        if dem is None and src.exists():
            p = Path(src.read_text(encoding="utf-8").strip())
            dem = p if p.exists() else None
        if dem is None:
            continue
        when, how = match_time(dem)
        if how == "file" and mt.get("time_source") == "estimated":
            continue                                   # keep the date worked out from the match ID
        new_iso = when.isoformat(timespec="minutes")
        if mt.get("time") == new_iso and mt.get("time_source") == how:
            continue
        mt.update(time=new_iso, time_source=how, demo=dem.name)
        f.write_text(json.dumps(s, indent=2), encoding="utf-8")
        mapname = mt.get("map") or re.sub(r"^\d{4}-\d{2}-\d{2}_\d{4}_", "", f.parent.name)
        target = results / f"{when:%Y-%m-%d_%H%M}_{mapname}"
        if target != f.parent and not target.exists():
            f.parent.rename(target)
        fixed += 1
        if verbose:
            print(f"  date fixed: {dem.name} -> {when:%d %b %Y %H:%M} ({how})")
    return fixed + tidy_reports(results, verbose)


_MID = re.compile(r"(?<!\d)(\d{21})(?!\d)")


def match_id(demo_name: str | None) -> str | None:
    """Valve's match ID from a demo file name (match730_<id>_..., <id>_....dem), or None."""
    m = _MID.search(demo_name or "")
    return m.group(1) if m else None


def _reports(results: Path):
    import json
    for f in sorted(results.glob("*/stats.json")):
        if f.parent.name.startswith("_"):
            continue
        try:
            yield f, json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue


def dedupe_reports(results: Path = Path("results"), verbose=True) -> int:
    """The same match analysed from two demo files (match730_<id>_….dem and <id>_….dem): keep one
    report, move the others to results/_duplicates/ (nothing is deleted)."""
    groups: dict[str, list] = {}
    for f, s in _reports(results):
        mid = match_id((s.get("match") or {}).get("demo"))
        if mid:
            groups.setdefault(mid, []).append((f, s))
    moved = 0
    for mid, xs in groups.items():
        if len(xs) < 2:
            continue
        rank = lambda fs: ((fs[1].get("match") or {}).get("time_source") in ("info", "gc"),
                           fs[1].get("analysis_version", 1), fs[0].stat().st_mtime)
        xs.sort(key=rank, reverse=True)
        dup = results / "_duplicates"
        dup.mkdir(exist_ok=True)
        for f, _ in xs[1:]:
            target, i = dup / f.parent.name, 2
            while target.exists():
                target, i = dup / f"{f.parent.name}_{i}", i + 1
            try:
                f.parent.rename(target)
                moved += 1
                if verbose:
                    print(f"  duplicate of {xs[0][0].parent.name}: {f.parent.name} moved to _duplicates/")
            except OSError:
                pass
    return moved


def estimate_dates(results: Path = Path("results"), verbose=True) -> int:
    """Replace download dates ("file") with a date interpolated from the match ID between matches
    whose real date is known. Capped at the download date (a match is played before it's downloaded)."""
    import json
    known, todo = [], []
    for f, s in _reports(results):
        mt = s.get("match") or {}
        mid = match_id(mt.get("demo"))
        if not mid or not mt.get("time"):
            continue
        try:
            when = dt.datetime.fromisoformat(mt["time"])
        except ValueError:
            continue
        if mt.get("time_source") in ("info", "gc"):
            known.append((int(mid), when.timestamp()))
        elif mt.get("time_source") == "file":
            todo.append((f, s, int(mid), when))
    if len(known) < 2 or not todo:
        return 0
    known.sort()
    ids = [k for k, _ in known]
    fixed = 0
    for f, s, mid, filetime in todo:
        import bisect
        i = bisect.bisect_left(ids, mid)
        a, b = (known[i - 1], known[i]) if 0 < i < len(known) else (known[0], known[1]) if i == 0 else (known[-2], known[-1])
        if b[0] == a[0]:
            continue
        ts = a[1] + (mid - a[0]) * (b[1] - a[1]) / (b[0] - a[0])
        when = min(dt.datetime.fromtimestamp(ts), filetime).replace(second=0, microsecond=0)
        mt = s["match"]
        mt.update(time=when.isoformat(timespec="minutes"), time_source="estimated")
        f.write_text(json.dumps(s, indent=2), encoding="utf-8")
        mapname = mt.get("map") or re.sub(r"^\d{4}-\d{2}-\d{2}_\d{4}_", "", f.parent.name)
        target, folder = results / f"{when:%Y-%m-%d_%H%M}_{mapname}", f.parent
        if target != folder and not target.exists():
            try:
                folder.rename(target)
                folder = target
            except OSError:
                pass
        try:                                           # the page shows the date: rebuild it
            import rerender
            if (folder / "report.html").exists():
                rerender.render_folder(folder)
        except Exception:
            pass
        fixed += 1
        if verbose:
            print(f"  date estimated from match ID: {mt.get('demo')} -> {when:%d %b %Y %H:%M}")
    return fixed


def tidy_reports(results: Path = Path("results"), verbose=True) -> int:
    if not results.exists():
        return 0
    return dedupe_reports(results, verbose) + estimate_dates(results, verbose)
