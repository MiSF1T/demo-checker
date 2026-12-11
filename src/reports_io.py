"""Back up all your reports to one zip, and bring them back (on this PC or another one).

The zip holds each match's saved data (stats.json, duels.csv, shots.csv, replay.json, source.txt) and
the squad-mate data under players/. Report pages aren't included: they're rebuilt from that data,
which keeps the zip small and gives imported matches the current page design.

  python src/reports_io.py export [zip]        -> demo-checker_reports_<date>.zip next to the tool folder
  python src/reports_io.py import <zip>        -> adds the matches you don't have, updates older analyses
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from paths import ROOT

RESULTS = ROOT / "results"
KEEP = {"stats.json", "duels.csv", "shots.csv", "replay.json", "source.txt"}
FORMAT = 1


def _match_dirs(results: Path) -> list[Path]:
    return sorted(f.parent for f in results.glob("*/stats.json") if not f.parent.name.startswith("_"))


def export_reports(out: Path | None = None, results: Path = RESULTS, log=print) -> Path:
    from rerender import replay_for
    out = out or ROOT.parent / f"demo-checker_reports_{dt.date.today():%Y-%m-%d}.zip"
    dirs = _match_dirs(results)
    files = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for d in dirs:
            for folder in [d] + sorted(p.parent for p in d.glob("players/*/stats.json")):
                replay_for(folder)                       # older reports keep their replay only inside the page
                for f in sorted(folder.iterdir()):
                    if f.is_file() and f.name in KEEP:
                        z.write(f, PurePosixPath("results") / f.relative_to(results).as_posix())
                        files += 1
        for f in sorted(results.glob("*_stats.json")) + sorted(results.glob("*_duels.csv")):     # oldest flat layout
            z.write(f, PurePosixPath("results") / f.name)
            files += 1
        z.writestr("demo-checker-reports.json", json.dumps(dict(format=FORMAT, matches=len(dirs), files=files,
                                                                exported=dt.datetime.now().isoformat(timespec="seconds"))))
    log(f"{len(dirs)} matches ({files} files, {out.stat().st_size / 1e6:.1f} MB) -> {out}")
    return out


def _stats(folder: Path) -> dict:
    try:
        return json.loads((folder / "stats.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def import_reports(zpath: Path, results: Path = RESULTS, log=print) -> dict:
    """Matches you don't have are added; one you have is replaced only if the zip's analysis is newer."""
    added = updated = same = kept = 0
    with zipfile.ZipFile(zpath) as z:
        if "demo-checker-reports.json" not in z.namelist():
            raise SystemExit("This zip isn't a Demo Checker reports export.")
        tmp = Path(tempfile.mkdtemp(prefix="dc_import_"))
        try:
            for info in z.infolist():
                p = PurePosixPath(info.filename)
                if info.is_dir() or p.parts[:1] != ("results",) or ".." in p.parts or p.is_absolute():
                    continue                              # only results/..., nothing outside it
                if p.name not in KEEP and not p.name.endswith(("_stats.json", "_duels.csv")):
                    continue
                dest = tmp.joinpath(*p.parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            src_root = tmp / "results"
            results.mkdir(exist_ok=True)
            for f in sorted(src_root.glob("*_stats.json")) + sorted(src_root.glob("*_duels.csv")):
                if not (results / f.name).exists():
                    shutil.copy2(f, results / f.name)
            from match_time import match_id
            have = {}                                     # demo file / match ID -> its report folder here
            for f in _match_dirs(results):
                demo = _stats(f).get("match", {}).get("demo")
                have.setdefault(demo, f)
                if match_id(demo):
                    have.setdefault("id:" + match_id(demo), f)
            for d in _match_dirs(src_root):
                new = _stats(d)
                demo = new.get("match", {}).get("demo")
                here = (have.get(demo) or have.get("id:" + (match_id(demo) or "-"))) if demo else \
                    (results / d.name if (results / d.name).exists() else None)
                if here is None:
                    target, i = results / d.name, 2        # free name (same minute and map can happen)
                    while target.exists():
                        target, i = results / f"{d.name}_{i}", i + 1
                    shutil.copytree(d, target)
                    added += 1
                    continue
                old = _stats(here)
                if (d / "stats.json").read_bytes() == (here / "stats.json").read_bytes():
                    same += 1
                elif new.get("analysis_version", 1) > old.get("analysis_version", 1):
                    for f in d.rglob("*"):
                        if f.is_file():
                            t = here / f.relative_to(d)
                            t.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(f, t)
                    (here / "report.html").unlink(missing_ok=True)
                    updated += 1
                else:
                    kept += 1
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    log(f"{added} added, {updated} updated (newer analysis), {same} already here, {kept} kept (yours is as new or newer).")
    if added or updated:
        try:
            from match_time import tidy_reports
            tidy_reports(results, verbose=False)
        except Exception:
            pass
        try:
            import rerender
            done, failed = rerender.rerender_all(results, log=log)
            log(f"{done} report page(s) built" + (f", {failed} failed" if failed else "") + ".")
        except Exception as e:
            log(f"(pages will be built when you open them: {e})")
    return dict(added=added, updated=updated, same=same, kept=kept)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="all reports into one zip")
    e.add_argument("zip", nargs="?")
    i = sub.add_parser("import", help="bring reports in from a zip")
    i.add_argument("zip")
    a = ap.parse_args(argv)
    if a.cmd == "export":
        export_reports(Path(a.zip) if a.zip else None)
    else:
        import_reports(Path(a.zip))


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
