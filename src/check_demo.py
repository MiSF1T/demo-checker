#!/usr/bin/env python3
"""Measure time-to-damage and hesitation for one player in a CS2 demo.

  python check_demo.py                      # pick from your CS2 demos by number
  python check_demo.py --latest             # newest CS2 demo, no questions
  python check_demo.py match.dem            # a specific file (or a folder)
  python check_demo.py --player "MISFIT"    # change the saved player

Your player is remembered in checker_settings.json. Each match gets its own folder,
results/<date>_<map>/, containing:
  report.html   full match report (opens in your browser)
  duels.csv, shots.csv, stats.json   raw data
and saves stats.json per match, which the progress report reads.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import sys
import traceback
from pathlib import Path

import pandas as pd

import webbrowser

import failures
from analysis import Settings, compute_view, find_duels, resolve_player
from report_html import render, to_json
from radar import get_radar
from replay import build_replay
from steam_profile import get_profile
from stats import match_stats


def fmt(st, key="median"):
    return "—" if not st else f"{st[key]:.0f} ms (n={st['n']})"


def report(name: str, summ: dict, duels) -> str:
    pct = lambda v: "—" if v is None else f"{v * 100:.0f}%"
    lines = [
        f"== {name}",
        f"duels found: {summ['duels_total']}  (clean, single-enemy, gun: {summ['duels_clean']})",
        f"kills / deaths in duels: {summ['kills']} / {summ['deaths']}",
        "",
        f"  seen -> crosshair on target : {fmt(summ['seen_to_on_ms'])}",
        f"  seen -> first shot          : {fmt(summ['seen_to_shot_ms'])}",
        f"  on target -> first shot     : {fmt(summ['on_to_shot_ms'])}   <- hesitation",
        f"  seen -> first damage        : {fmt(summ['seen_to_damage_ms'])}",
        f"  hesitations (> {summ['hesitation_threshold_ms']:.0f} ms) : {pct(summ['hesitation_rate'])} of aimed duels",
        f"  freezes (aimed, never fired, died): {summ['freezes']}",
        f"  dealt damage first          : {pct(summ['first_to_damage_rate'])}",
        f"  SEVERITY: {summ['severity'].upper()}",
        "",
        "worst duels (longest on-target -> shot, or freezes):",
    ]
    bad = sorted([d for d in duels if "FREEZE" in d.flags or "hesitation" in d.flags],
                 key=lambda d: (("FREEZE" not in d.flags), -(d.on_to_shot_ms or 0)))[:8]
    for d in bad:
        dwell = "never fired" if d.on_to_shot_ms is None else f"{d.on_to_shot_ms:.0f} ms"
        lines.append(f"  tick {d.seen_tick:>7}  vs {d.enemy_name[:16]:<16} {d.weapon[:14]:<14} "
                     f"{d.distance:6.0f}u  dwell {dwell:<12} {d.outcome:<13} {','.join(d.flags)}")
    lines.append("  (jump there in CS2 with: demo_gototick <tick>)")
    return "\n".join(lines)


SETTINGS_FILE = Path("checker_settings.json")


def match_time(dem: Path) -> dt.datetime:
    """When the match was played (see match_time.py for where it comes from)."""
    from match_time import match_time as _mt
    return _mt(dem)[0]


def pick_player(ticks) -> str:
    """First run: list the players in this demo and let the user pick themselves."""
    ids = (ticks[ticks["team_num"].isin([2, 3])][["steamid", "name"]]
           .drop_duplicates("steamid").sort_values("name", key=lambda s: s.astype(str).str.lower()))
    rows = list(ids.itertuples(index=False))
    print("\nFirst run: which player are you? (saved in checker_settings.json)\n")
    for i, r in enumerate(rows, 1):
        print(f"  {i:>2}. {r.name}  ({r.steamid})")
    while True:
        a = input("\nYour number: ").strip()
        if a.isdigit() and 1 <= int(a) <= len(rows):
            r = rows[int(a) - 1]
            print(f"  saved: {r.name} ({r.steamid}). Change later with --player <steamid>")
            return str(r.steamid)
        print("  not a valid choice")


def steam_api_key():
    c = Path("config.json")
    if c.exists():
        try:
            k = json.loads(c.read_text(encoding="utf-8-sig")).get("steam_api_key", "")
            return k if k and not k.startswith("YOUR") else None
        except json.JSONDecodeError:
            return None
    return None


def load_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError:
            pass
    return {}


def save_settings(cfg: dict):
    """Atomic write: several analyses can run at once, and a half-written file must never be read."""
    import os
    tmp = SETTINGS_FILE.with_name(f"{SETTINGS_FILE.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    os.replace(tmp, SETTINGS_FILE)


def checked_demos() -> set[str]:
    """Demo files that already have a report (results/), for the * marks in the picker."""
    try:
        from batch import analysed
        return {k.split(".dem")[0] for k in analysed()}
    except Exception:
        return set()


def pick_demos(extra_dirs: list[str], latest: bool, show: int = 20) -> list[Path]:
    from cs2_paths import cs2_demo_dirs, find_demos

    demos = find_demos(extra_dirs)
    if not demos:
        dirs = cs2_demo_dirs(extra_dirs)
        print("No .dem files found in:" if dirs else "Could not find your CS2 folder.")
        for d in dirs:
            print(f"  {d}")
        print("Download a match in CS2 (Watch > Your Matches > Download), or add a folder with\n"
              "  python check_demo.py --add-dir \"D:\\path\\to\\demos\"")
        return []
    if latest:
        return [demos[0]]

    done = checked_demos()
    print(f"\nCS2 demos (newest first)   * = already checked\n")
    for i, d in enumerate(demos[:show], 1):
        st = d.stat()
        when = dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
        mark = "*" if d.name.split(".dem")[0] in done else " "
        print(f"  {i:>2}. {mark} {when}  {st.st_size / 1e6:6.0f} MB  {d.name}")
    if len(demos) > show:
        print(f"  ... {len(demos) - show} older not shown")
    while True:
        ans = input("\nNumber to check (Enter = 1, e.g. 1,3 or 1-4, q = quit): ").strip().lower()
        if ans in ("q", "quit", "exit"):
            return []
        if not ans:
            return [demos[0]]
        try:
            picks = []
            for part in ans.replace(" ", "").split(","):
                if "-" in part:
                    a, b = map(int, part.split("-"))
                    picks += range(a, b + 1)
                else:
                    picks.append(int(part))
            if all(1 <= n <= min(show, len(demos)) for n in picks):
                return [demos[n - 1] for n in dict.fromkeys(picks)]
        except ValueError:
            pass
        print("  not a valid choice")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("demo", nargs="?",
                    help=".dem file or folder; omit it to choose from your CS2 demos")
    ap.add_argument("--player", help="SteamID64 or (part of) in-game name (remembered after first use)")
    ap.add_argument("--latest", action="store_true", help="check the newest CS2 demo without asking")
    ap.add_argument("--add-dir", action="append", default=[],
                    help="extra folder to search for demos (remembered)")
    ap.add_argument("--tickrate", type=float, default=64.0)
    ap.add_argument("--hesitation-ms", type=float, default=150.0)
    ap.add_argument("--no-spotted", action="store_true",
                    help="ignore the demo's line-of-sight mask (only if it is missing/broken)")
    ap.add_argument("--json", action="store_true", help="print all stats as JSON too")
    ap.add_argument("--no-open", action="store_true", help="don't open the HTML report in the browser")
    ap.add_argument("--no-2d", action="store_true", help="skip the 2D top-down review (smaller report)")
    ap.add_argument("--offline", action="store_true", help="don't download radar images")
    args = ap.parse_args()

    from demo_loader import load_demo  # imported here so --help works without demoparser2

    cfg = load_settings()
    if args.add_dir or args.player:          # only write when something changed (parallel runs read this file)
        if args.add_dir:
            cfg["demo_dirs"] = sorted(set(cfg.get("demo_dirs", []) + args.add_dir))
        if args.player:
            cfg["player"] = args.player
        save_settings(cfg)

    if args.demo:
        path = Path(args.demo)
        if path.is_dir():
            from cs2_paths import unpack_bz2
            demos = sorted(path.glob("*.dem")) + [x for x in (unpack_bz2(b) for b in sorted(path.glob("*.dem.bz2"))) if x]
        elif path.name.lower().endswith(".bz2"):
            from cs2_paths import unpack_bz2
            demos = [x for x in [unpack_bz2(path)] if x]
        else:
            demos = [path]
    else:
        demos = pick_demos(cfg.get("demo_dirs", []) + [str(Path("demos").resolve())], args.latest)
    if not demos:
        return
    s = Settings(tickrate=args.tickrate, hesitation_ms=args.hesitation_ms, use_spotted=not args.no_spotted)
    out_dir = Path("results")
    out_dir.mkdir(exist_ok=True)

    failed = 0
    for dem in demos:
        try:
            analyse_one(dem, cfg, s, args, out_dir, load_demo)
            failures.clear(dem)
        except (Exception, SystemExit) as e:
            failed += 1
            failures.record(dem, e)
            if not isinstance(e, SystemExit):
                traceback.print_exc()
            print(f"\n! {dem.name} could not be analysed: {failures.reason(e)}")
    try:                                         # one report per match, real-ish dates for undated demos
        from match_time import tidy_reports
        tidy_reports(out_dir, verbose=True)
    except Exception:
        pass
    if failed:
        sys.exit(1)



def analyse_one(dem: Path, cfg: dict, s: Settings, args, out_dir: Path, load_demo):
    s = copy.copy(s)                                   # use_spotted may be switched off for this demo only
    print(f"\nparsing {dem.name} ...")
    header, ticks, fires, hurts, deaths, events = load_demo(str(dem), with_events=True)
    bl = events.get("player_blind")
    if bl is not None and len(bl):
        d = bl["duration"]
        print(f"  flash blinds: {len(bl)} from {events.get('blind_source', '?')}, "
              f"{d.min():.1f}–{d.max():.1f} s (median {d.median():.1f} s)")
    if not cfg.get("player"):
        cfg["player"] = pick_player(ticks)
        save_settings(cfg)
    player = resolve_player(ticks, cfg["player"])
    if s.use_spotted and ("spotted_by" not in ticks.columns or ticks["spotted_by"].isna().all()):
        print("! no line-of-sight data in this demo; falling back to view-cone only "
              "(will over-count duels through walls)")
        s.use_spotted = False
    view = compute_view(ticks, player, s)
    duels = find_duels(ticks, fires, hurts, deaths, player, s, view=view)
    _peeks(duels, view, ticks, hurts, events, s)
    m, shots = match_stats(view, duels, ticks, fires, hurts, deaths, events, s)
    summ = m["reaction"]
    try:
        import rating3
        m["rating3"] = rating3.for_match(dem, player)
    except Exception as e:                       # never let the estimate break a report
        print(f"  (Rating 3.0≈ skipped: {e})")
        m["rating3"] = None

    when = match_time(dem)
    mapname = header.get("map_name", "") or "unknown_map"
    folder = _free_folder(out_dir / f"{when:%Y-%m-%d_%H%M}_{mapname}", dem.name)
    folder.mkdir(parents=True, exist_ok=True)
    names = {str(x["steamid"]): str(x["name"]) for x in m.get("scoreboard") or []}
    if not cfg.get("squad_analysis", True):            # turned off in Settings
        m["squad"] = dict(skipped=True)
    else:
        try:
            import squad as sqm
            import parties
            sq = sqm.detect_squad(player, m.get("scoreboard") or [], cfg,
                                  sqm.teammate_history(player, out_dir, skip_demo=dem.name),
                                  party=parties.party_of(player, parties.for_demo(dem)))
            m["squad"] = sqm.squad_stats(view, ticks, deaths, events, m["rounds_list"], sq["members"], names, s.tickrate)
            m["squad"]["how"] = sq["how"]
            m["squad"]["source"] = sq["source"]
            m["squad"]["history"] = sqm.checked_matches(player, out_dir, skip_demo=dem.name)
            m["squad"]["reports"] = ({sid: f"players/{_slug(names.get(sid, sid))}/report.html" for sid in sq["members"][1:]}
                                     if cfg.get("squad_reports", True) else {})
            m["squad"]["owner"] = str(player)
        except Exception as e:                       # never let the squad analysis break a report
            print(f"  (squad analysis skipped: {e})")
            m["squad"] = None
    try:                                             # optional add-on (src/tactics)
        import tactics
        sq_members = (m.get("squad") or {}).get("members") or [str(player)]
        m["tactics"] = tactics.analyse_match(ticks, deaths, events, m["rounds_list"], player, view.team_of,
                                             sq_members, names, s.tickrate, mapname)
    except ImportError:
        m["tactics"] = None
    except Exception as e:                           # never fatal
        print(f"  (tactics skipped: {e})")
        m["tactics"] = None
    member_cache = {}
    m["buddies"] = {}
    for sid in ((m.get("squad") or {}).get("members") or [])[1:]:     # compare with squad mates, no full report needed
        try:
            import buddies
            _, _, mm_b = _member(sid, ticks, fires, hurts, deaths, events, s, member_cache)
            m["buddies"][str(sid)] = buddies.compact(mm_b, sid, names.get(sid, sid), (m.get("rating3") or {}).get("players"))
        except Exception as e:
            print(f"  (comparison with {names.get(sid, sid)} skipped: {e})")
    (folder / "source.txt").write_text(str(dem.resolve()), encoding="utf-8")
    pd.DataFrame([d.row() for d in duels]).to_csv(folder / "duels.csv", index=False)
    shots.to_csv(folder / "shots.csv", index=False)
    from match_time import match_time as _mt
    m["match"] = dict(time=when.isoformat(timespec="minutes"), time_source=_mt(dem)[1], map=mapname, demo=dem.name)
    m["analysis_version"] = ANALYSIS_VERSION
    m["player_id"] = str(player)
    (folder / "stats.json").write_text(to_json(m), encoding="utf-8")
    meta = dict(map=mapname, demo=dem.name, date=f"{when:%d %b %Y, %H:%M}")
    profile = get_profile(player, api_key=steam_api_key(), offline=args.offline)
    import report_html as _rh
    _rh.ICON_DOWNLOAD = not args.offline
    replay = None
    if not args.no_2d:
        radar = get_radar(meta["map"], allow_download=not args.offline)
        if radar is None:
            print("  (no radar image for this map; the 2D review will use a traced map outline)")
        replay = build_replay(ticks, view, m["rounds_list"], deaths, fires, duels, radar, s,
                              grenades=events.get("grenades"), paths=events.get("grenade_paths"),
                              buys=events.get("buys"), blinds=events.get("player_blind"), events=events, hurts=hurts)
    html_path = folder / "report.html"
    save_replay(folder, replay)
    html_path.write_text(render(dict(meta, folder=str(folder)), m, duels, replay, profile), encoding="utf-8")
    for sid, rel in (((m.get("squad") or {}).get("reports") or {}).items() if cfg.get("squad_reports", True) else []):
        try:
            member_report(sid, folder / Path(rel).parent, meta, m, ticks, fires, hurts, deaths, events, s, args,
                          cache=member_cache)
            print(f"  squad report for {names.get(sid, sid)}: {rel}")
        except Exception as e:
            print(f"  (report for {names.get(sid, sid)} skipped: {e})")

    print(report(f"{dem.name}  map={meta['map']}", summ, duels))
    print_match(m)
    print(f"\nfull report: {html_path.resolve()}")
    if args.json:
        print(to_json(m))
    if not args.no_open:
        webbrowser.open(html_path.resolve().as_uri())


# Bump only when analysis reads something new from the demo that reports need (not for page changes:
# those are RENDER_VERSION in report_html and re-render from saved data).
ANALYSIS_VERSION = 8


def _peeks(duels, view, ticks, hurts, events, s):
    """Peek type, support and situation checks on each duel (optional: analysis works without)."""
    try:
        import peeks
        ev = dict(events or {})
        if "weapon" in hurts.columns:
            ev["he_hurts"] = hurts[hurts["weapon"].astype(str).str.contains("hegrenade", case=False, na=False)]
        peeks.classify(duels, view, ticks, ev, s)
    except Exception as e:
        print(f"  (peek analysis skipped: {e})")
    try:
        import flicks
        flicks.classify(duels, view, s)
    except Exception as e:
        print(f"  (flick analysis skipped: {e})")


def save_replay(folder: Path, replay):
    """2D review data next to the report, so the page can be rebuilt without the demo."""
    if replay:
        (folder / "replay.json").write_text(json.dumps(replay, separators=(",", ":")), encoding="utf-8")


def _free_folder(folder: Path, demo: str) -> Path:
    """Same minute and map as another demo's report: don't overwrite it."""
    base, i = folder, 2
    while (folder / "stats.json").exists():
        try:
            if json.loads((folder / "stats.json").read_text(encoding="utf-8")).get("match", {}).get("demo") in (demo, None):
                break
        except ValueError:
            break
        folder, i = base.with_name(f"{base.name}_{i}"), i + 1
    return folder


def _slug(name: str) -> str:
    s = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(name)).strip("_")
    return s[:40] or "player"


def _member(sid, ticks, fires, hurts, deaths, events, s, cache=None):
    """view, duels and match stats for another player in the demo (cached: used for the comparison and the report)."""
    if cache is not None and sid in cache:
        return cache[sid]
    view = compute_view(ticks, sid, s)
    duels = find_duels(ticks, fires, hurts, deaths, sid, s, view=view)
    _peeks(duels, view, ticks, hurts, events, s)
    mm, _ = match_stats(view, duels, ticks, fires, hurts, deaths, events, s)
    if cache is not None:
        cache[sid] = (view, duels, mm)
    return view, duels, mm


def member_report(sid, folder, meta, m, ticks, fires, hurts, deaths, events, s, args, cache=None):
    """Full match report for a squad mate, from the demo that is already parsed."""
    folder.mkdir(parents=True, exist_ok=True)
    view, duels, mm = _member(sid, ticks, fires, hurts, deaths, events, s, cache)
    mm = dict(mm)
    r3 = m.get("rating3")
    mm["rating3"] = dict(r3, me=(r3.get("players") or {}).get(str(sid))) if r3 else None
    mm["match"] = m.get("match")
    mm["tactics"] = m.get("tactics")
    owner = next((x["name"] for x in m.get("scoreboard") or [] if x.get("me")), "you")
    mate = str(sid) in [str(x) for x in ((m.get("squad") or {}).get("members") or [])]
    if not mate:                                   # any other player (scoreboard button): their own team's view
        mm["squad"] = None
        try:
            import tactics
            names = {str(x["steamid"]): str(x["name"]) for x in m.get("scoreboard") or []}
            mm["tactics"] = tactics.analyse_match(ticks, deaths, events, mm["rounds_list"], sid, view.team_of, [str(sid)],
                                                  names, s.tickrate, meta["map"])
        except Exception as e:
            print(f"  (tactics skipped: {e})")
            mm["tactics"] = None
    elif m.get("squad"):
        links = {k: f"../{Path(v).parent.name}/report.html" for k, v in m["squad"]["reports"].items() if k != str(sid)}
        links[m["squad"]["owner"]] = "../../report.html"
        mm["squad"] = dict(m["squad"], reports=links, owner_name=owner, viewer=str(sid))
    mm["analysis_version"] = ANALYSIS_VERSION
    mm["player_id"] = str(sid)
    (folder / "stats.json").write_text(to_json(mm), encoding="utf-8")
    pd.DataFrame([d.row() for d in duels]).to_csv(folder / "duels.csv", index=False)
    profile = get_profile(sid, api_key=steam_api_key(), offline=args.offline)
    replay = None
    if not args.no_2d:
        radar = get_radar(meta["map"], allow_download=not args.offline)
        replay = build_replay(ticks, view, mm["rounds_list"], deaths, fires, duels, radar, s,
                              grenades=events.get("grenades"), paths=events.get("grenade_paths"),
                              buys=events.get("buys"), blinds=events.get("player_blind"), events=events, hurts=hurts)
    save_replay(folder, replay)
    (folder / "report.html").write_text(render(dict(meta, folder=str(folder)), mm, duels, replay, profile), encoding="utf-8")


def print_match(m: dict):
    pct = lambda v: "-" if v is None else f"{v * 100:.0f}%"
    a, rs, cp = m["accuracy"], m["rounds"], m["placement"]
    print("\n-- match")
    if rs:
        rt = m.get("rating") or {}
        if rt:
            print(f"  HLTV rating 2.0 (approx) {rt['rating2']:.2f}   impact {rt['impact']:.2f}")
        rk = (m.get("ranks") or {}).get(str(m.get("player")))
        if rk:
            after = f" -> {rk['after']:,} ({rk['delta']:+,})" if rk.get("after") else ""
            print(f"  {'CS Rating' if rk['kind'] == 'premier' else 'skill group'} {rk['before']:,}{after}")
        r3 = (m.get("rating3") or {}).get("me")
        if r3:
            print(f"  HLTV rating 3.0 (approx) {r3['rating3']:.2f}   round swing {r3['swing_pct']:+.2f}%")
        print(f"  K/D {rs['kills']}/{rs['deaths']}  ADR {rs['adr'] or 0:.0f}  KAST {pct(rs['kast'])}  "
              f"HS% {pct(m['hs_pct'])}  openings {rs['opening_wins']}/{rs['opening_attempts']}")
    if a:
        print(f"  accuracy: all {pct(a['all_shots_acc'])}  spotted {pct(a['spotted_acc'])}  "
              f"first bullet {pct(a['first_bullet_acc'])}  spray {pct(a['spray_acc'])}  "
              f"head {pct(a['head_acc'])}")
    if cp:
        print(f"  crosshair placement: {cp['median_deg']:.1f} deg median from head, {pct(cp['within_5'])} within 5 deg")
    if m.get("best_weapon"):
        print(f"  best weapon: {m['best_weapon']['weapon'].upper()}")
    for sev, text in m["tendencies"]:
        print(f"  [{ {'bad': '!!', 'warn': ' !', 'good': ' +', 'star': ' *'}.get(sev, ' +') }] {text}")


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
