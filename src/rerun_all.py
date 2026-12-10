#!/usr/bin/env python3
"""Re-analyse every demo on this PC with the current version of the tool, keeping your history.

  python rerun_all.py          # asks for confirmation first
  python rerun_all.py --yes    # no question

Finds demos in your CS2 folders, demos/ and any extra folders you added, plus demos that
earlier reports point to (source.txt). For each demo it replaces that match's old report with a
fresh one, oldest first.

Nothing else is deleted:
  * Reports whose demo file is gone (Valve's download expired, demo deleted) are kept as they
    are. They stay in the progress report with the numbers they were made with; sections added
    in later versions are simply empty for them.
Your saved player, Steam login, calibration, map radars and cache are not touched.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

RESULTS = Path("results")


def all_demos(cfg: dict) -> list[Path]:
    from cs2_paths import find_demos
    found = {str(p.resolve()).lower(): p for p in find_demos(cfg.get("demo_dirs", []) + [str(Path("demos").resolve())])}
    for src in RESULTS.glob("*/source.txt"):
        p = Path(src.read_text(encoding="utf-8").strip())
        if p.exists():
            found.setdefault(str(p.resolve()).lower(), p)
    return sorted(found.values(), key=lambda p: p.stat().st_mtime)


def report_index() -> dict[str, list[Path]]:
    """demo file stem -> report files/folders made from it (folder layout and the old flat layout)."""
    out: dict[str, list[Path]] = {}
    if not RESULTS.exists():
        return out
    for f in list(RESULTS.glob("*/stats.json")) + list(RESULTS.glob("*_stats.json")):
        if f.parent.name.startswith("_"):
            continue
        demo = ""
        try:
            demo = (json.loads(f.read_text(encoding="utf-8")).get("match") or {}).get("demo", "")
        except Exception:
            pass
        if not demo and f.name.endswith("_stats.json"):
            demo = f.name[: -len("_stats.json")]
        src = f.parent / "source.txt"
        if not demo and f.name == "stats.json" and src.exists():
            demo = Path(src.read_text(encoding="utf-8").strip()).name
        if not demo:
            continue
        stem = Path(demo).name.split(".dem")[0]
        if f.name == "stats.json":
            out.setdefault(stem, []).append(f.parent)
        else:   # old flat layout: <demo>_stats.json, <demo>_report.html, ...
            base = f.name[: -len("_stats.json")]
            out.setdefault(stem, []).extend(sorted(RESULTS.glob(f"{base}_*")))
    return out


def remove_report(paths: list[Path]):
    for p in paths:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        elif p.exists():
            p.unlink()


def move_aside(p: Path, b: Path) -> Path:
    """Rename p to b. Windows refuses while something holds a file in the folder (Explorer, antivirus,
    the app rebuilding that page), so retry, then fall back to a copy and leave p in place."""
    import time
    for i in range(6):
        try:
            p.rename(b)
            return b
        except PermissionError:
            time.sleep(0.5 * (i + 1))
    if p.is_dir():
        shutil.copytree(p, b)
    else:
        shutil.copy2(p, b)
    print(f"  ({p.name} is in use by another program: kept a copy as {b.name} and analysing over it)")
    return b


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    args = ap.parse_args()

    from check_demo import load_settings
    cfg = load_settings()
    demos = all_demos(cfg)
    idx = report_index()
    stems = {p.name.split(".dem")[0] for p in demos}
    legacy = sorted(k for k in idx if k not in stems)

    print(f"\nDemos found: {len(demos)}")
    for d in demos:
        print(f"  {d}{'   (has a report, will be refreshed)' if d.name.split('.dem')[0] in idx else ''}")
    if legacy:
        print(f"\n{len(legacy)} older report(s) have no demo on this PC. They are KEPT as they are and stay in "
              "your progress report:")
        for x in legacy:
            print(f"  {x}")
    if not demos:
        print("\nNo demos found, nothing to re-check.")
        return
    print("\nEach demo above gets a fresh report (its old report is replaced). Nothing else is deleted.")
    if not args.yes and input("Type YES to continue: ").strip() != "YES":
        print("Cancelled, nothing changed.")
        return

    import batch
    backups = {}

    def before(d):
        # move the old report aside first, so a failed re-check doesn't lose it
        backups[d] = []
        for p in idx.get(d.name.split(".dem")[0], []):
            if p.exists():
                b = p.with_name(p.name + ".old")
                remove_report([b])
                backups[d].append((move_aside(p, b), p))

    def after(d, good):
        if good:
            remove_report([b for b, _ in backups[d]])
            return
        print(f"  ({d.name}: the previous report is kept)")
        for b, p in backups[d]:
            if p.exists():
                remove_report([p])          # a half-written new report, or the original we analysed over
            if p.exists():                  # still locked: keep the copy next to it
                print(f"  ({p.name} is still in use; the previous report is in {b.name})")
                continue
            b.rename(p)

    ok = sum(1 for _, good in batch.run_parallel(demos, before, after, cfg) if good)
    print(f"\nDone: {ok} of {len(demos)} demos re-analysed, {len(legacy)} older report(s) kept. "
          f"Reports are in {RESULTS.resolve()}")
    if ok:
        print("Run scripts/progress.bat (or the app) for the period report.")


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
