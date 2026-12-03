#!/usr/bin/env python3
"""Rating 2.0≈ vs Rating 3.0≈ on your own demos (experimental; reports are not changed).

  python compare_ratings.py              # every demo on this PC
  python compare_ratings.py --limit 10   # newest 10
  python compare_ratings.py --dir D:\\some\\demos

For every player of every match it computes both ratings and the 3.0 sub-ratings, then checks
which rating tracks winning better. Writes results/_ratings/ratings_compare.csv and
ratings_summary.txt: send both to compare the two ratings.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path

import numpy as np

import rating3 as R

OUT = Path("results/_ratings")


def corr(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3 or a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def icc(groups):
    """Share of rating variance that belongs to the player rather than the match (one-way ICC).
    Higher = the rating says more about the person and less about the game around them."""
    groups = [np.asarray(g, float) for g in groups if len(g) >= 2]
    if len(groups) < 3:
        return float("nan"), 0
    allv = np.concatenate(groups)
    n, k, gm = len(allv), len(groups), allv.mean()
    msb = sum(len(g) * (g.mean() - gm) ** 2 for g in groups) / (k - 1)
    msw = sum(((g - g.mean()) ** 2).sum() for g in groups) / (n - k)
    n0 = (n - sum(len(g) ** 2 for g in groups) / n) / (k - 1)
    den = msb + (n0 - 1) * msw
    return (float((msb - msw) / den) if den > 0 else float("nan")), k


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, help="only the newest N demos")
    ap.add_argument("--dir", help="folder with demos (default: the same demos the app finds)")
    args = ap.parse_args()

    from batch import all_demos, demo_time
    demos = sorted(Path(args.dir).rglob("*.dem")) if args.dir else all_demos()
    demos = sorted(demos, key=demo_time, reverse=True)[: args.limit] if args.limit else demos
    if not demos:
        raise SystemExit("No demos found.")
    settings = json.loads(Path("checker_settings.json").read_text(encoding="utf-8")) if Path("checker_settings.json").exists() else {}
    me = str(settings.get("player", ""))
    params = R.load_params()
    print(f"Rating 3.0 parameters: {'calibrated on ' + str(params.get('calibration', {}).get('player_maps', '?')) + ' pro player-maps' if params.get('calibrated') else 'uncalibrated defaults'}")

    rows = []
    for i, d in enumerate(demos, 1):
        print(f"[{i}/{len(demos)}] {d.name}", flush=True)
        try:
            est = R.estimate(d, params)
        except Exception as e:
            print(f"  skipped: {e}")
            continue
        when = demo_time(d)
        for p in est:
            lost = p["rounds"] - p["rounds_won"]
            rows.append(dict(demo=d.name, played=when.isoformat(timespec="minutes"), map=p["map"], steamid=p["steamid"],
                             name=p["name"], me=p["steamid"] == me or (me and me.lower() in str(p["name"]).lower()),
                             rounds=p["rounds"], rounds_won=p["rounds_won"], round_win_share=p["rounds_won"] / max(1, p["rounds"]),
                             match_won=1 if p["rounds_won"] > lost else 0 if p["rounds_won"] < lost else 0.5,
                             kills=p["kills_n"], deaths=p["deaths_n"], adr=round(p["adr"], 1), kast=round(p["kast"], 3),
                             rating2=round(p["rating2"], 3), rating3=round(p["rating3"], 3),
                             swing_pct=round(p["swing"] * 100, 2),
                             **{f"sub_{k}": round(v, 3) for k, v in p["sub"].items()}))
    if not rows:
        raise SystemExit("Nothing could be analysed.")
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "ratings_compare.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # --- which rating tracks winning better?
    r2, r3 = [r["rating2"] for r in rows], [r["rating3"] for r in rows]
    share = [r["round_win_share"] for r in rows]
    won = [r["match_won"] for r in rows]
    # within each match: does the team with the higher average rating win?
    team_pick = {"2.0": [0, 0], "3.0": [0, 0]}
    by_match = {}
    for r in rows:
        by_match.setdefault(r["demo"], {}).setdefault(r["match_won"], []).append(r)
    for teams in by_match.values():
        if 1 in teams and 0 in teams:
            for key, col in (("2.0", "rating2"), ("3.0", "rating3")):
                a = np.mean([x[col] for x in teams[1]])
                b = np.mean([x[col] for x in teams[0]])
                team_pick[key][0] += a > b
                team_pick[key][1] += 1
    mine = [r for r in rows if r["me"]]

    # --- individual output: how much does the rating ride on the team result, and how
    #     consistent is it for the same player across different matches?
    def gap(col):
        w = [r[col] for r in rows if r["match_won"] == 1]
        l = [r[col] for r in rows if r["match_won"] == 0]
        sd = np.std([r[col] for r in rows]) or 1
        return (np.mean(w) - np.mean(l)) / sd if w and l else float("nan")

    per_player = {}
    for r in rows:
        per_player.setdefault(r["steamid"], []).append(r)
    icc2, n_rep = icc([[x["rating2"] for x in v] for v in per_player.values()])
    icc3, _ = icc([[x["rating3"] for x in v] for v in per_player.values()])
    n_rep_maps = sum(len(v) for v in per_player.values() if len(v) >= 2)

    lines = [f"Rating 2.0≈ vs 3.0≈ · {dt.datetime.now():%Y-%m-%d %H:%M}",
             f"{len(by_match)} matches, {len(rows)} player-maps · 3.0 params: "
             f"{'calibrated' if params.get('calibrated') else 'UNCALIBRATED defaults'}", "",
             "Individual output (what the rating is for):",
             f"{'':<44}{'2.0≈':>8}{'3.0≈':>8}",
             f"{'winners minus losers, in rating spreads':<44}{gap('rating2'):8.2f}{gap('rating3'):8.2f}   lower = less riding on the team result",
             f"{'same player across matches (ICC)':<44}{icc2:8.2f}{icc3:8.2f}   higher = says more about the player",
             f"  ({n_rep} players with 2+ matches, {n_rep_maps} player-maps; ICC needs ~20+ repeat players to be firm)", "",
             "Team result (secondary: a good rating can be high on a losing team):",
             f"{'':<44}{'2.0≈':>8}{'3.0≈':>8}",
             f"{'correlation with own team round-win share':<44}{corr(r2, share):8.2f}{corr(r3, share):8.2f}",
             f"{'correlation with match won':<44}{corr(r2, won):8.2f}{corr(r3, won):8.2f}",
             f"{'winning team has higher average rating':<44}"
             f"{team_pick['2.0'][0]:>4}/{team_pick['2.0'][1]:<3}{team_pick['3.0'][0]:>4}/{team_pick['3.0'][1]:<3}",
             f"{'average rating':<44}{np.mean(r2):8.2f}{np.mean(r3):8.2f}",
             f"{'spread (sd)':<44}{np.std(r2):8.2f}{np.std(r3):8.2f}",
             f"{'correlation between the two ratings':<44}{corr(r2, r3):8.2f}", "",
             "Note: Round Swing is built from round win probability, so 3.0 tracks winning partly by design;",
             "a higher correlation is expected and only part of the story.", ""]
    if mine:
        lines += [f"Your matches ({len(mine)}):", f"  {'played':<17}{'map':<14}{'K-D':>7}{'ADR':>6}{'2.0≈':>7}{'3.0≈':>7}{'swing':>8}  result"]
        for r in sorted(mine, key=lambda x: x["played"], reverse=True):
            lines.append(f"  {r['played'].replace('T', ' '):<17}{r['map']:<14}{str(r['kills']) + '-' + str(r['deaths']):>7}"
                         f"{r['adr']:6.0f}{r['rating2']:7.2f}{r['rating3']:7.2f}{r['swing_pct']:+7.2f}%  "
                         f"{'W' if r['match_won'] == 1 else 'L' if r['match_won'] == 0 else 'T'}")
        lines += ["", f"  your average: 2.0≈ {np.mean([r['rating2'] for r in mine]):.2f} · 3.0≈ {np.mean([r['rating3'] for r in mine]):.2f}"]
    text = "\n".join(lines)
    (OUT / "ratings_summary.txt").write_text(text, encoding="utf-8")
    print("\n" + text)
    print(f"\nSaved {OUT / 'ratings_compare.csv'} and {OUT / 'ratings_summary.txt'}")


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
