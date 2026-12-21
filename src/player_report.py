"""Full report for any player in an analysed match (scoreboard button), from the match's demo.

    python src/player_report.py --folder 2026-12-21_1051_de_inferno --player <steamid64>

Saved under the match folder in players/<name>/, like squad-mate reports; not counted in progress reports.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RESULTS = Path("results")


def report_path(m: dict, sid: str) -> str:
    from check_demo import _slug
    have = {**(((m.get("squad") or {}).get("reports")) or {}), **(m.get("player_reports") or {})}
    if sid in have:
        return have[sid]
    name = next((str(x["name"]) for x in m.get("scoreboard") or [] if str(x["steamid"]) == sid), sid)
    rel, used, i = f"players/{_slug(name)}/report.html", set(have.values()), 2
    while rel in used:
        rel, i = f"players/{_slug(name)}_{i}/report.html", i + 1
    return rel


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--folder", required=True, help="match folder name under results/")
    ap.add_argument("--player", required=True, help="SteamID64 from the match scoreboard")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    folder = (RESULTS / a.folder).resolve()
    if folder.parent != RESULTS.resolve() or not (folder / "stats.json").is_file():
        sys.exit("No such match report.")
    m = json.loads((folder / "stats.json").read_text(encoding="utf-8"))
    sid = str(a.player)
    row = next((x for x in m.get("scoreboard") or [] if str(x["steamid"]) == sid), None)
    if not row:
        sys.exit("That player isn't in this match.")
    if row.get("me"):
        sys.exit("That's you: this page is already your report.")
    try:
        dem = Path((folder / "source.txt").read_text(encoding="utf-8").strip())
    except OSError:
        dem = None
    if not dem or not dem.is_file():
        sys.exit("The demo for this match is gone, so a new player report can't be made (existing reports stay).")

    from analysis import Settings
    from check_demo import member_report
    from demo_loader import load_demo
    from report_html import to_json
    import rerender

    print(f"Report for {row['name']} from {dem.name} ...", flush=True)
    header, ticks, fires, hurts, deaths, events = load_demo(str(dem), with_events=True)
    s = Settings()
    if "spotted_by" not in ticks.columns or ticks["spotted_by"].isna().all():
        s.use_spotted = False
    rel = report_path(m, sid)
    meta = {k: v for k, v in rerender._meta(m, folder).items() if k != "folder"}
    member_report(sid, folder / Path(rel).parent, meta, m, ticks, fires, hurts, deaths, events, s,
                  argparse.Namespace(offline=a.offline, no_2d=False))
    if sid not in (((m.get("squad") or {}).get("reports")) or {}):
        m.setdefault("player_reports", {})[sid] = rel
        (folder / "stats.json").write_text(to_json(m), encoding="utf-8")
        rerender.render_folder(folder)                 # scoreboard button becomes a link
    print(f"Done: {rel}", flush=True)


if __name__ == "__main__":
    main()
