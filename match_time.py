"""When was a demo's match actually played?

1. "info": the match730_*.dem.info file CS2 saves next to a demo it downloads. It is a
   CDataGCCStrike15_v2_MatchInfo protobuf; field 2 is matchtime (unix seconds).
2. "gc":   demos downloaded by get_latest.py (match730_<id>_<matchtime>_gc.dem), where the
   time comes straight from Valve's matchmaking servers.
3. "file": the demo file's modified time. This is when the demo was downloaded, not
   played, so it's only a fallback.
The number inside Valve's own file names is NOT a time and is ignored.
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
    return fixed
