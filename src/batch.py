#!/usr/bin/env python3
"""Find every demo on this PC, see which ones already have a report, analyse the rest.

  python batch.py              # list demos and their status
  python batch.py --new        # analyse every demo that has no report yet (oldest first)
  python batch.py --files a.dem b.dem
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

import failures

RESULTS = Path("results")
CHECK = Path(__file__).resolve().parent / "check_demo.py"


def _settings() -> dict:
    p = Path("checker_settings.json")
    try:
        return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else {}
    except json.JSONDecodeError:
        return {}


def demo_time(p: Path) -> dt.datetime:
    from match_time import match_time
    return match_time(p)[0]


def all_demos(extra_dirs=None) -> list[Path]:
    from cs2_paths import find_demos
    cfg = _settings()
    dirs = list(cfg.get("demo_dirs", [])) + [str(Path("demos").resolve())] + list(extra_dirs or [])
    return find_demos(dirs)


def analysed() -> dict[str, dict]:
    """demo file stem -> info about its report (folder layout and the old flat layout)."""
    out: dict[str, dict] = {}
    if not RESULTS.exists():
        return out
    for f in RESULTS.glob("*/stats.json"):
        if f.parent.name.startswith("_"):
            continue
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        mt = s.get("match") or {}
        demo = mt.get("demo") or ""
        src = f.parent / "source.txt"
        if not demo and src.exists():
            demo = Path(src.read_text(encoding="utf-8").strip()).name
        if not demo:
            continue
        info = dict(report=f.parent / "report.html", folder=f.parent.name, stats=f,
                    map=mt.get("map") or "", rating=((s.get("rating3") or {}).get("me") or {}).get("rating3", (s.get("rating") or {}).get("rating2")),
                    player=s.get("player"), time=mt.get("time"), time_source=mt.get("time_source"))
        out[Path(demo).stem] = info
        from match_time import match_id
        mid = match_id(demo)
        if mid:                                  # the same match saved under another file name counts as analysed
            out.setdefault("id:" + mid, info)
    for f in RESULTS.glob("*_stats.json"):
        stem = f.name[: -len("_stats.json")]
        out.setdefault(stem, dict(report=RESULTS / f"{stem}_report.html", folder=stem, stats=f, map="", rating=None,
                                  player=None))
    return out


def status(extra_dirs=None) -> list[dict]:
    done = analysed()
    rows = []
    for p in all_demos(extra_dirs):
        st = p.stat()
        from match_time import match_id, match_time
        info = done.get(p.stem) or done.get("id:" + (match_id(p.name) or "-"))
        when, how = match_time(p)
        if info and how == "file" and info.get("time_source") == "estimated" and info.get("time"):
            import datetime as _dt
            when, how = _dt.datetime.fromisoformat(info["time"]), "estimated"
        bad = None if info else failures.get(p)
        rows.append(dict(path=str(p), name=p.name, size_mb=round(st.st_size / 1e6), played=when.isoformat(timespec="minutes"),
                         time_source=how, failed=bad["reason"] if bad else None,
                         analysed=info is not None, report=str(info["report"]) if info else None,
                         folder=info["folder"] if info else None, map=info["map"] if info else "",
                         rating=info["rating"] if info else None))
    rows.sort(key=lambda r: r["played"], reverse=True)
    return rows


def _ram_gb() -> float | None:
    try:
        if sys.platform == "win32":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.ullTotalPhys / 2 ** 30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except Exception:
        return None


def workers(cfg: dict | None = None, jobs: int = 99) -> int:
    """How many demos to analyse at once. Setting "workers" (1-16) wins; otherwise half the CPU cores,
    at most one per ~3 GB of RAM (a parsed demo takes 1-2 GB) and at most 4."""
    cfg = _settings() if cfg is None else cfg
    try:
        n = int(cfg.get("workers") or 0)
    except (TypeError, ValueError):
        n = 0
    if n <= 0:
        cores = os.cpu_count() or 2
        ram = _ram_gb()
        n = max(1, min(cores // 2, int(ram // 3) if ram else 2, 4))
    return max(1, min(n, 16, jobs))


def run_parallel(files: list, before=None, after=None, cfg: dict | None = None) -> list[tuple]:
    """Run check_demo.py on each file, several at once. Output lines are prefixed with the demo so they
    can be told apart. before(f) / after(f, ok) run in the worker around each analysis.
    Returns [(file, ok)] in the input order."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    n = workers(cfg, len(files))
    lock = threading.Lock()
    total = len(files)
    say = lambda s: (lock.acquire(), print(s, flush=True), lock.release())
    if n > 1:
        say(f"Analysing {total} demo(s), {n} at a time (setting \"workers\" in checker_settings.json changes this).")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    low = 0x00004000 if sys.platform == "win32" else 0   # BELOW_NORMAL_PRIORITY_CLASS: keep the PC responsive

    def job(i_f):
        i, f = i_f
        tag = f"[{i}/{total}]"
        say(f"\n=== {tag} {Path(f).name}")
        if before:
            try:
                before(f)
            except Exception as e:          # one locked folder shouldn't stop the whole batch
                say(f"{tag} skipped: couldn't set the old report aside ({e}). Close anything that has it open and run again.")
                return f, False
        cmd = [sys.executable, "-u", str(CHECK), str(f), "--no-open"]
        if n == 1:
            rc = subprocess.call(cmd)
        else:
            pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                  errors="replace", env=env, creationflags=low)
            for line in pr.stdout:
                line = line.rstrip()
                if line:
                    say(f"{tag} {line}")
            rc = pr.wait()
        ok = rc == 0
        if not ok:
            say(f"{tag} (failed, see the message above)")
        if after:
            try:
                after(f, ok)
            except Exception as e:
                say(f"{tag} (couldn't tidy up the old report: {e})")
        return f, ok

    items = list(enumerate(files, 1))
    if n == 1:
        return [job(x) for x in items]
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(job, items))


def run(files: list[str]) -> int:
    files = sorted(files, key=lambda f: demo_time(Path(f)))
    ok = sum(1 for _, good in run_parallel(files) if good)
    print(f"\nDone: {ok} of {len(files)} demo(s) analysed.", flush=True)
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--new", action="store_true", help="analyse every demo that has no report yet")
    ap.add_argument("--files", nargs="+", help="analyse these demo files")
    ap.add_argument("--fix-dates", action="store_true", help="correct the match dates of existing reports")
    args = ap.parse_args()
    if args.fix_dates:
        from match_time import fix_dates
        print(f"{fix_dates()} report date(s) corrected.")
        return
    if args.files:
        run(args.files)
        return
    rows = status()
    new = [r for r in rows if not r["analysed"] and not r["failed"]]
    if args.new:
        if not new:
            print("Every demo already has a report.")
            return
        print(f"{len(new)} demo(s) without a report.")
        run([r["path"] for r in new])
        return
    print(f"{len(rows)} demo(s) found, {len(rows) - len(new)} analysed, {len(new)} new:\n")
    for r in rows:
        print(f"  {'✓' if r['analysed'] else '•'} {r['played'].replace('T', ' ')}  {r['size_mb']:>4} MB  {r['name']}")
    if new:
        print("\nRun `python batch.py --new` to analyse the new ones.")


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
