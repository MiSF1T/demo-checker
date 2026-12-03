#!/usr/bin/env python3
"""Calibrate the Rating 3.0 estimate against HLTV's published ratings for pro matches.

Step 1  Put pro demos (one .dem per map, from HLTV match pages) in the proDemo folder.
Easiest: put the demos AND the HLTV match pages (Ctrl+S in your browser) in proDemo and run
  python rating3_calibrate.py --auto      (scripts/rating3_calibrate.bat)
which lists the players, reads the ratings from the saved pages and calibrates.

Manual alternative:
Step 2  python rating3_calibrate.py --template
        -> proDemo/hltv_ratings.csv with every player of every demo (plus our K-D to help you
           find the right row on HLTV). Fill in hltv_rating for each player from the HLTV
           stats of that map (Rating 3.0 column). hltv_swing (e.g. +3.25%) is optional but
           helps check the Round Swing part. Re-running --template keeps what you filled in.
Step 3  python rating3_calibrate.py
        -> fits the model, prints how close it gets, saves rating3_params.json,
           proDemo/calibration_report.txt and proDemo/calibration_results.csv

Accuracy is measured leave-one-demo-out: each demo is predicted by a model fitted on the
other demos only, so the numbers are what you can expect on matches it has never seen.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
from pathlib import Path

import numpy as np

import rating3 as R

PRO = Path("proDemo")
REF = PRO / "hltv_ratings.csv"
COLS = ["demo", "map", "steamid", "name", "our_kills", "our_deaths", "hltv_rating", "hltv_swing"]


def pro_demos():
    return sorted([p for p in PRO.rglob("*.dem")], key=lambda p: p.name)


def num(v):
    if v is None:
        return None
    s = str(v).strip().replace("%", "").replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _norm(name):
    return "".join(c for c in str(name).lower() if c.isalnum())


def find_player(vals, steamid, name):
    """Find a player's values by SteamID, tolerating Excel mangling the ID into
    scientific notation (7.65611980747628E+016 loses the last digits), then by name."""
    sid = str(steamid).strip()
    if sid in vals:
        return sid
    try:
        f = float(sid)
        near = [s for s in vals if s.isdigit() and abs(int(s) - f) <= 100]
        if len(near) == 1:
            return near[0]
    except ValueError:
        near = []
    n = _norm(name)
    named = [s for s, v in vals.items() if n and _norm(v.get("name", "")) == n]
    if len(named) == 1 and (not near or named[0] in near):
        return named[0]
    return None


# ----------------------------------------------------------------------------- template

def template():
    demos = pro_demos()
    if not demos:
        raise SystemExit(f"No .dem files in {PRO.resolve()}. Download pro demos from HLTV match pages, extract them there.")
    old = {}
    if REF.exists():
        with REF.open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                old.setdefault(r["demo"], []).append(r)
    params = R.load_params()
    rows = []
    for d in demos:
        print(f"reading {d.name} ...", flush=True)
        try:
            vals = R.player_values(R.extract(d), params)
        except Exception as e:
            print(f"  skipped: {e}")
            continue
        prev_by_sid = {}
        for r in old.get(d.name, []):
            hit = find_player(vals, r.get("steamid", ""), r.get("name", ""))
            if hit:
                prev_by_sid[hit] = r
        for s, v in sorted(vals.items(), key=lambda kv: (kv[1]["team"] or 0, -kv[1]["kills_n"])):
            prev = prev_by_sid.get(s, {})
            rows.append(dict(demo=d.name, map=R.extract(d)["map"], steamid=s, name=v["name"], our_kills=v["kills_n"],
                             our_deaths=v["deaths_n"], hltv_rating=prev.get("hltv_rating", ""), hltv_swing=prev.get("hltv_swing", "")))
    with REF.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    filled = sum(1 for r in rows if num(r["hltv_rating"]) is not None)
    print(f"\n{len(rows)} players from {len(demos)} demo(s) -> {REF}\n{filled} already have an HLTV rating.")
    print("Tip: Excel shows SteamIDs as 7.6561E+16 and saves them that way; that's fine, players are\n"
          "     also matched by name. Open it in Excel, fill hltv_rating (and optionally hltv_swing) from each map's HLTV stats page, save as CSV.")


# ----------------------------------------------------------------------------- fitting

def zmat(rows, means, sds):
    return np.array([[(r[s] - means[s]) / sds[s] for s in R.SUBS] for r in rows])


def fit_spread(rows):
    means = {s: float(np.mean([r[s] for r in rows])) for s in R.SUBS}
    sds = {s: float(np.std([r[s] for r in rows]) or 1e-6) for s in R.SUBS}
    means["swing"] = 0.0                      # swing is zero-sum by construction
    return means, sds


def fit_weighted(rows, weights):
    """HLTV's weights as given; fit only the global spread k (and average/spread from the data)."""
    means, sds = fit_spread(rows)
    Z = zmat(rows, means, sds)
    x = Z @ np.array([weights[s] for s in R.SUBS])
    y = np.array([r["ref"] for r in rows])
    k, a = np.polyfit(x, y, 1) if np.std(x) > 0 else (0.3, float(np.mean(y)))
    return dict(means=means, sds=sds, k=float(k), a=float(a))


def fit_weighted_exp(rows, weights):
    """HLTV's weights, multiplicative scale: log(rating) = c + k * weighted z-score."""
    means, sds = fit_spread(rows)
    x = zmat(rows, means, sds) @ np.array([weights[s] for s in R.SUBS])
    y = np.log(np.clip([r["ref"] for r in rows], 0.05, None))
    k, c = np.polyfit(x, y, 1)
    return dict(means=means, sds=sds, k=float(k), c=float(c))


def predict_weighted_exp(rows, m, weights):
    Z = zmat(rows, m["means"], m["sds"])
    return np.exp(m["c"] + m["k"] * (Z @ np.array([weights[s] for s in R.SUBS])))


def fit_free(rows):
    """Comparison model: weights also fitted (ridge), to see what the data says the weights are."""
    means, sds = fit_spread(rows)
    Z = zmat(rows, means, sds)
    y = np.array([r["ref"] for r in rows]) - 1.0
    A = np.c_[np.ones(len(Z)), Z]
    lam = 1.0
    beta = np.linalg.solve(A.T @ A + lam * np.diag(np.r_[0, np.ones(Z.shape[1])]), A.T @ y)
    return dict(means=means, sds=sds, beta=beta.tolist())


def predict_weighted(rows, m, weights):
    Z = zmat(rows, m["means"], m["sds"])
    return m.get("a", 1.0) + m["k"] * (Z @ np.array([weights[s] for s in R.SUBS]))


def predict_free(rows, m):
    Z = zmat(rows, m["means"], m["sds"])
    b = np.array(m["beta"])
    return 1 + b[0] + Z @ b[1:]


def stats(pred, ref):
    pred, ref = np.asarray(pred), np.asarray(ref)
    e = pred - ref
    c = float(np.corrcoef(pred, ref)[0, 1]) if len(ref) > 2 and np.std(pred) > 0 else float("nan")
    return dict(mae=float(np.mean(np.abs(e))), rmse=float(np.sqrt(np.mean(e ** 2))), corr=c,
                within_005=float(np.mean(np.abs(e) <= 0.05)), within_010=float(np.mean(np.abs(e) <= 0.10)))


# ----------------------------------------------------------------------------- Round Swing tuning

SWING_GRID = {"damage": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6], "flash": [0.0, 0.05, 0.1, 0.15, 0.25],
              "refund": [0.0, 0.15, 0.3, 0.45, 0.6], "victim": [0.4, 0.55, 0.7, 0.85, 1.0]}


def swing_settings(params):
    sh = params["swing_shares"]
    return dict(damage=sh["damage"], flash=sh["flash"], refund=params["traded_death_refund"],
                victim=params.get("victim_loss_share", 1.0))


def with_swing(params, x):
    p = dict(params)
    p["swing_shares"] = {"killer": round(1 - x["damage"] - x["flash"], 4), "damage": x["damage"], "flash": x["flash"]}
    p["traded_death_refund"] = x["refund"]
    p["victim_loss_share"] = x["victim"]
    p["swing_scale"] = 1.0
    return p


def swing_targets(events, ref, params):
    out = {}
    for d, ev in events.items():
        vals = R.player_values(ev, params)
        for r in ref:
            h = num(r.get("hltv_swing"))
            if r["demo"] == d and h is not None:
                sid = find_player(vals, r["steamid"], r["name"])
                if sid:
                    out.setdefault(d, []).append((sid, h))
    return out


def swing_error(events, targets, params, demos=None):
    """Mean abs difference to HLTV's Swing (in % points) after the best overall scale, plus scale and correlation."""
    o, h = [], []
    for d, tl in targets.items():
        if demos is not None and d not in demos:
            continue
        vals = R.player_values(events[d], dict(params, swing_scale=1.0))
        for sid, hv in tl:
            if sid in vals:
                o.append(vals[sid]["swing"] * 100)
                h.append(hv)
    o, h = np.array(o), np.array(h)
    scale = float(o @ h / (o @ o)) if o @ o > 0 else 1.0
    return float(np.mean(np.abs(scale * o - h))), scale, float(np.corrcoef(o, h)[0, 1])


def search_swing(events, targets, params, demos, passes=2, log=None):
    cur = swing_settings(params)
    best = swing_error(events, targets, with_swing(params, cur), demos)
    for _ in range(passes):
        changed = False
        for key, grid in SWING_GRID.items():
            for g in grid:
                cand = dict(cur, **{key: g})
                if cand["damage"] + cand["flash"] > 0.9 or cand == cur:
                    continue
                e = swing_error(events, targets, with_swing(params, cand), demos)
                if e[0] < best[0] - 1e-4:
                    best, cur, changed = e, cand, True
            if log:
                log(f"    {key:<7} -> {cur[key]}   (difference to HLTV {best[0]:.2f} pts)")
        if not changed:
            break
    return cur, best


def tune_swing(events, ref, params):
    """Fit how Round Swing credit is shared (killer / damage / flash, trade refund, victim vs teammates)
    to HLTV's own Swing numbers. Checked on maps the search didn't see."""
    targets = swing_targets(events, ref, params)
    n = sum(len(v) for v in targets.values())
    if n < 50 or len(targets) < 4:
        return None
    demos = sorted(targets)
    print(f"\nTuning Round Swing against HLTV's Swing ({n} players) ...", flush=True)
    start = swing_settings(params)
    before = swing_error(events, targets, with_swing(params, start))
    # honesty check: search on half the maps, score on the other half
    a, b = set(demos[::2]), set(demos[1::2])
    half, _ = search_swing(events, targets, params, a, passes=1)
    held_before = swing_error(events, targets, with_swing(params, start), b)
    held_after = swing_error(events, targets, with_swing(params, half), b)
    print(f"  check on unseen maps: {held_before[0]:.2f} -> {held_after[0]:.2f} pts", flush=True)
    chosen, after = search_swing(events, targets, params, None, passes=3, log=print)
    return dict(n=n, start=start, chosen=chosen, before=before, after=after,
                held_before=held_before, held_after=held_after)


def calibrate(save=True, tune=True):
    if not REF.exists():
        raise SystemExit("Run `python rating3_calibrate.py --template` first and fill in the HLTV ratings.")
    with REF.open(encoding="utf-8-sig") as f:
        ref = [r for r in csv.DictReader(f) if num(r.get("hltv_rating")) is not None]
    demos_with_ref = sorted({r["demo"] for r in ref})
    if len(demos_with_ref) < 2 or len(ref) < 20:
        raise SystemExit(f"Need HLTV ratings for at least 2 demos / 20 players (have {len(demos_with_ref)} / {len(ref)}). "
                         "More is better: 10+ maps gives a trustworthy result.")
    by_name = {p.name: p for p in pro_demos()}
    params = R.load_params()
    events = {}
    for d in demos_with_ref:
        if d not in by_name:
            print(f"! {d} is in the CSV but not in {PRO}")
            continue
        events[d] = R.extract(by_name[d])

    # 1) win probability from all pro rounds
    X, y = [], []
    for ev in events.values():
        a, b = R.states_for_fit(ev)
        X += a
        y += b
    before = dict(params["winprob"])
    params["winprob"] = R.fit_winprob(X, y)

    def logloss(wp):
        p = np.array([R._sig(wp["b0"] + wp["b_diff"] * x[1] + wp["b_planted"] * x[2] + wp["b_eq"] * x[3]) for x in X])
        yy = np.array(y)
        return float(-np.mean(yy * np.log(p + 1e-9) + (1 - yy) * np.log(1 - p + 1e-9)))

    # 1b) Round Swing credit sharing, fitted to HLTV's Swing (kept only if it also helps on unseen maps)
    sw_tune = tune_swing(events, ref, params) if tune else None
    if sw_tune and sw_tune["held_after"][0] < sw_tune["held_before"][0]:
        params = with_swing(params, sw_tune["chosen"])
        params["swing_scale"] = round(sw_tune["after"][1], 4)
        sw_tune["used"] = True
    elif sw_tune:
        sw_tune["used"] = False

    # 2) raw values per player-map, joined with HLTV's numbers
    rows = []
    for d, ev in events.items():
        vals = R.player_values(ev, params)
        for r in ref:
            if r["demo"] != d:
                continue
            sid = find_player(vals, r["steamid"], r["name"])
            v = vals.get(sid) if sid else None
            if not v:
                print(f"! {r['name']} ({r['steamid']}) not found in {d}")
                continue
            rows.append(dict(v, demo=d, ref=num(r["hltv_rating"]), ref_swing=num(r.get("hltv_swing")),
                             r2=R.rating2_from_values(v)))
    if len(rows) < 20:
        raise SystemExit("Too few matched players to calibrate.")

    W = params["weights"]
    # 3) leave-one-demo-out predictions
    loo_w, loo_e, loo_f, loo_default = (np.zeros(len(rows)) for _ in range(4))
    for d in events:
        tr = [r for r in rows if r["demo"] != d]
        te_idx = [i for i, r in enumerate(rows) if r["demo"] == d]
        if not te_idx or len(tr) < 10:
            continue
        te = [rows[i] for i in te_idx]
        mw, mf = fit_weighted(tr, W), fit_free(tr)
        loo_w[te_idx] = predict_weighted(te, mw, W)
        loo_e[te_idx] = predict_weighted_exp(te, fit_weighted_exp(tr, W), W)
        loo_f[te_idx] = predict_free(te, mf)
        loo_default[te_idx] = [R.rating(r, params | {"means": R.DEFAULTS["means"], "sds": R.DEFAULTS["sds"], "k": R.DEFAULTS["k"], "shape": "linear", "a": 1.0})["rating3"] for r in te]
    refv = [r["ref"] for r in rows]
    res = {
        "Rating 2.0≈ (current reports)": stats([r["r2"] for r in rows], refv),
        "3.0≈ uncalibrated defaults": stats(loo_default, refv),
        "3.0≈ HLTV weights, linear scale": stats(loo_w, refv),
        "3.0≈ HLTV weights, exp scale": stats(loo_e, refv),
        "3.0≈ weights fitted too (comparison)": stats(loo_f, refv),
    }
    use_exp = res["3.0≈ HLTV weights, exp scale"]["mae"] < res["3.0≈ HLTV weights, linear scale"]["mae"]
    best_name = "3.0≈ HLTV weights, exp scale" if use_exp else "3.0≈ HLTV weights, linear scale"
    loo_best = loo_e if use_exp else loo_w

    # 4) final fit on everything
    final_w, final_f = (fit_weighted_exp if use_exp else fit_weighted)(rows, W), fit_free(rows)
    b = np.array(final_f["beta"][1:])
    implied = {s: float(abs(x)) for s, x in zip(R.SUBS, b)}
    tot = sum(implied.values()) or 1
    implied = {s: v / tot for s, v in implied.items()}

    sw = [(r["swing"] * 100, r["ref_swing"]) for r in rows if r["ref_swing"] is not None]
    swing_txt = "no hltv_swing values filled in"
    if len(sw) >= 10:
        a_, b_ = np.array(sw).T
        slope = float(np.polyfit(a_, b_, 1)[0])
        swing_txt = (f"{len(sw)} players: correlation {np.corrcoef(a_, b_)[0, 1]:.2f}, mean abs difference "
                     f"{np.mean(np.abs(a_ - b_)):.2f} pts, HLTV ≈ {slope:.2f} × ours")

    lines = [f"Rating 3.0 calibration · {dt.datetime.now():%Y-%m-%d %H:%M}",
             f"{len(rows)} player-maps from {len(events)} demo(s); {len(X)} game states for the win model", "",
             "Win-probability model (P(T wins) per players alive, bomb, equipment):",
             f"  before {before}", f"  fitted {({k: round(v, 3) for k, v in params['winprob'].items()})}",
             f"  log-loss {logloss(before):.3f} -> {logloss(params['winprob']):.3f} (lower is better)", "",
             "Error against HLTV Rating 3.0 (leave-one-demo-out):",
             f"  {'model':<40}{'MAE':>7}{'RMSE':>7}{'corr':>7}{'±0.05':>8}{'±0.10':>8}"]
    for k_, s_ in res.items():
        lines.append(f"  {k_:<40}{s_['mae']:7.3f}{s_['rmse']:7.3f}{s_['corr']:7.2f}{s_['within_005'] * 100:7.0f}%{s_['within_010'] * 100:7.0f}%")
    shape_txt = (f"exp scale: rating = exp({final_w['c']:.3f} + {final_w['k']:.3f} × weighted score)" if use_exp
                 else f"linear scale: rating = {final_w['a']:.3f} + {final_w['k']:.3f} × weighted score")
    lines += ["", f"Saved model: {best_name} ({shape_txt})",
              "Weights the data prefers (comparison model) vs HLTV's:"]
    lines += [f"  {s:<9} {implied[s] * 100:5.1f}%   HLTV {W[s] * 100:4.0f}%" for s in R.SUBS]
    lines += ["", f"Round Swing vs HLTV: {swing_txt}"]
    if sw_tune:
        st, ch = sw_tune["start"], sw_tune["chosen"]
        fmt = lambda x: (f"killer {1 - x['damage'] - x['flash']:.2f} / damage {x['damage']:.2f} / flash {x['flash']:.2f}, "
                         f"trade refund {x['refund']:.2f}, victim carries {x['victim']:.2f} of the loss")
        lines += ["", "Round Swing tuning (credit sharing fitted to HLTV's Swing):",
                  f"  before  {fmt(st)}",
                  f"  after   {fmt(ch)}",
                  f"  difference to HLTV {sw_tune['before'][0]:.2f} -> {sw_tune['after'][0]:.2f} pts, "
                  f"correlation {sw_tune['before'][2]:.2f} -> {sw_tune['after'][2]:.2f}, display scale {sw_tune['after'][1]:.2f}",
                  f"  on maps the search didn't see: {sw_tune['held_before'][0]:.2f} -> {sw_tune['held_after'][0]:.2f} pts"
                  + ("" if sw_tune["used"] else "  -> NOT used (didn't help on unseen maps)")]
    report = "\n".join(lines)
    print("\n" + report)

    with (PRO / "calibration_results.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["demo", "name", "steamid", "hltv_rating", "rating3_est_loo", "rating2_est", "hltv_swing", "our_swing_pct",
                    "kills", "deaths", "adr", "kast"])
        for i, r in enumerate(rows):
            w.writerow([r["demo"], r["name"], r["steamid"], r["ref"], round(float(loo_best[i]), 3), round(r["r2"], 3),
                        r["ref_swing"], round(r["swing"] * 100, 2), r["kills_n"], r["deaths_n"], round(r["adr"], 1),
                        round(r["kast"], 3)])
    (PRO / "calibration_report.txt").write_text(report, encoding="utf-8")
    if save:
        params.update(means=final_w["means"], sds=final_w["sds"], k=final_w["k"], calibrated=True,
                      shape="exp" if use_exp else "linear", c=final_w.get("c", 0.0), a=final_w.get("a", 1.0),
                      calibration=dict(date=dt.datetime.now().isoformat(timespec="minutes"), player_maps=len(rows),
                                       demos=len(events), loo=res[best_name]))
        R.save_params(params)
        print(f"\nsaved {R.PARAMS_FILE} · details in {PRO / 'calibration_report.txt'} and calibration_results.csv")
    return res


def auto():
    """One click: list players, read saved HLTV pages, calibrate when there's enough."""
    template()
    from hltv_import import import_pages
    print("\nReading saved HLTV match pages in proDemo ...")
    if not list(PRO.glob("*.htm*")):
        print("  none found. On each match page on hltv.org press Ctrl+S and save it into the proDemo folder.")
    import_pages()
    with REF.open(encoding="utf-8-sig") as f:
        ref = [r for r in csv.DictReader(f) if num(r.get("hltv_rating")) is not None]
    if len({r["demo"] for r in ref}) >= 2 and len(ref) >= 20:
        print("\nCalibrating ...")
        calibrate(save=True)
    else:
        print(f"\nNot enough rated demos to calibrate yet ({len({r['demo'] for r in ref})} demo(s), {len(ref)} players; need 2+ demos).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--auto", action="store_true", help="template + import saved HLTV pages + calibrate (what the .bat runs)")
    ap.add_argument("--template", action="store_true", help="create/update proDemo/hltv_ratings.csv")
    ap.add_argument("--dry-run", action="store_true", help="report only, don't save rating3_params.json")
    ap.add_argument("--no-swing-tune", action="store_true", help="keep the current Round Swing sharing settings")
    args = ap.parse_args()
    PRO.mkdir(exist_ok=True)
    if args.auto:
        auto()
    elif args.template:
        template()
    else:
        calibrate(save=not args.dry_run, tune=not args.no_swing_tune)


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
