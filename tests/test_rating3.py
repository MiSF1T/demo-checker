"""Rating 3.0 estimate on simulated matches with known answers."""
import copy
import csv
import math
import random
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import rating3 as R  # noqa: E402

TRUE_WP = dict(b0=-0.2, b_diff=0.9, b_planted=1.1, b_eq=0.08)


def sim_match(seed, skill, rounds=24, name="m"):
    """Rounds of 5v5: each death picks a killer weighted by skill; outcome drawn from TRUE_WP states."""
    rng = random.Random(seed)
    T = [f"{name}T{i}" for i in range(5)]
    C = [f"{name}C{i}" for i in range(5)]
    ev = dict(demo=f"{name}.dem", map="de_test", tickrate=64.0, rounds=[], deaths=[], hurts=[], bomb=[],
              names={p: p for p in T + C})
    tick = 1000
    for rn in range(rounds):
        if rn == rounds // 2:
            T, C = C, T
        eq = {p: rng.choice([800, 4000, 5000, 5500]) for p in T + C}
        players = {p: dict(team=2 if p in T else 3, eq=eq[p], name=p) for p in T + C}
        start = tick
        alive_T, alive_C, planted = list(T), list(C), 0
        while alive_T and alive_C:
            tick += rng.randint(64, 640)
            p_t = R.win_prob_t(len(alive_T), len(alive_C), planted, sum(eq[p] for p in alive_T) - sum(eq[p] for p in alive_C), TRUE_WP)
            if not planted and alive_T and rng.random() < 0.15:
                planted = 1
                ev["bomb"].append(dict(tick=tick, kind="plant", player=rng.choice(alive_T)))
                continue
            t_kills = rng.random() < p_t ** 0.5 / (p_t ** 0.5 + (1 - p_t) ** 0.5)
            killers, victims = (alive_T, alive_C) if t_kills else (alive_C, alive_T)
            k = rng.choices(killers, weights=[skill.get(x, 1.0) for x in killers])[0]
            v = rng.choice(victims)
            helper = rng.choice(killers) if len(killers) > 1 and rng.random() < 0.3 else None
            if helper and helper != k:
                ev["hurts"].append(dict(tick=tick - 20, attacker=helper, victim=v, dmg=45.0))
                ev["hurts"].append(dict(tick=tick, attacker=k, victim=v, dmg=55.0))
            else:
                ev["hurts"].append(dict(tick=tick, attacker=k, victim=v, dmg=100.0))
            ev["deaths"].append(dict(tick=tick, attacker=k, victim=v, assister=helper if helper != k else None, flash=False, weapon="ak47"))
            victims.remove(v)
        winner = 2 if alive_T else 3
        if planted and not alive_T and alive_C and rng.random() < 0.35:
            winner = 2
            tick += 64
            ev["bomb"].append(dict(tick=tick, kind="explode", player=None))
        tick += 320
        ev["rounds"].append(dict(start=start, end=tick, winner=winner, players=players))
        tick += 640
    return ev


def test_swing_zero_sum_and_counts():
    ev = sim_match(1, {}, rounds=12)
    p = R.load_params(Path("/nonexistent")) | {"traded_death_refund": 0.0}
    vals = R.player_values(ev, p)
    total = sum(v["swing"] * v["rounds"] for v in vals.values())
    assert abs(total) < 1e-6, total
    assert sum(v["kills_n"] for v in vals.values()) == len(ev["deaths"])
    assert all(0 <= v["kast"] <= 1 and 0 <= v["survival"] <= 1 for v in vals.values())


def test_swing_direction():
    """Dying without a kill must cost swing; kills must earn it."""
    p = R.load_params(Path("/nonexistent"))
    died_only, killed = [], []
    for seed in range(6):
        ev = sim_match(40 + seed, {}, rounds=16, name=f"d{seed}")
        for r in ev["rounds"]:
            v = R.player_values(dict(ev, rounds=[r]), p)
            for s_ in r["players"]:
                k = sum(1 for d in ev["deaths"] if d["attacker"] == s_ and r["start"] <= d["tick"] <= r["end"])
                died = any(d["victim"] == s_ and r["start"] <= d["tick"] <= r["end"] for d in ev["deaths"])
                if died and k == 0:
                    died_only.append(v[s_]["swing"])
                if k >= 2:
                    killed.append(v[s_]["swing"])
    assert np.mean(died_only) < -0.03 and np.mean(killed) > 0.05, (np.mean(died_only), np.mean(killed))


def test_winprob_recovers_parameters():
    X, y = [], []
    for s in range(60):
        a, b = R.states_for_fit(sim_match(100 + s, {}, rounds=24, name=f"w{s}"))
        X += a
        y += b
    fit = R.fit_winprob(X, y, l2=0.1)
    assert abs(fit["b_diff"] - TRUE_WP["b_diff"]) < 0.35, fit
    assert fit["b_planted"] > 0.3 and fit["b_eq"] > 0, fit


def test_better_players_rate_higher():
    skill = {"sT0": 3.0, "sC0": 0.4}
    vals = R.player_values(sim_match(7, skill, rounds=30, name="s"), R.load_params(Path("/nonexistent")))
    rated = {s: R.rating(v, R.load_params(Path("/nonexistent")))["rating3"] for s, v in vals.items()}
    assert rated["sT0"] == max(rated.values()) and rated["sC0"] < np.median(list(rated.values()))


def test_calibration_recovers_known_formula(shape="linear"):
    """Fake 'HLTV' ratings = our structure with a hidden k plus noise; calibration should get close
    and pick the right scale shape."""
    import rating3_calibrate as C
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        C.PRO, C.REF = d, d / "hltv_ratings.csv"
        R.PARAMS_FILE = d / "rating3_params.json"
        R.CACHE = d / "cache"
        evs = {f"p{i}.dem": sim_match(500 + i, {f"p{i}T0": 2.5, f"p{i}C1": 0.5}, rounds=24, name=f"p{i}") for i in range(8)}
        for n in evs:
            (d / n).write_bytes(b"x")
        R.extract = lambda path, use_cache=True: evs[Path(path).name]
        hidden = copy.deepcopy(R.DEFAULTS)
        hidden["winprob"] = TRUE_WP
        all_vals = [(n, s, v) for n, ev in evs.items() for s, v in R.player_values(ev, hidden).items()]
        means = {k: np.mean([v[k] for *_, v in all_vals]) for k in R.SUBS}
        sds = {k: np.std([v[k] for *_, v in all_vals]) for k in R.SUBS}
        means["swing"] = 0
        rng = random.Random(3)
        with C.REF.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=C.COLS)
            w.writeheader()
            for n, s, v in all_vals:
                z = sum(hidden["weights"][k] * (v[k] - means[k]) / sds[k] for k in R.SUBS)
                true = math.exp(0.6 * z) if shape == "exp" else 1 + 0.22 * z
                w.writerow(dict(demo=n, map="de_test", steamid=s, name=s, our_kills=v["kills_n"], our_deaths=v["deaths_n"],
                                hltv_rating=round(true + rng.gauss(0, 0.02), 3), hltv_swing=round(v["swing"] * 100, 2)))
        res = C.calibrate(save=True)
        saved = R.load_params(R.PARAMS_FILE)
        best = res["3.0≈ HLTV weights, exp scale" if saved["shape"] == "exp" else "3.0≈ HLTV weights, linear scale"]
        assert best["mae"] < 0.08 and best["corr"] > 0.8, best
        assert saved["calibrated"]
        if shape == "exp":
            assert saved["shape"] == "exp" and abs(saved["k"] - 0.6) < 0.15, (saved["shape"], saved["k"])
        elif saved["shape"] == "linear":
            assert abs(saved["k"] - 0.22) < 0.06, saved["k"]
        # the saved params reproduce the calibrated numbers through rating()
        n, s_, v = all_vals[0]
        assert np.isfinite(R.rating(v, saved)["rating3"])


def test_swing_tuning_recovers_settings():
    """HLTV-like Swing generated with hidden sharing settings (and a 0.8 scale); tuning from the defaults
    should cut the difference a lot and land near the hidden settings."""
    import rating3_calibrate as C
    evs = {f"s{i}.dem": sim_match(900 + i, {f"s{i}T0": 2.0, f"s{i}C2": 0.6}, rounds=24, name=f"s{i}") for i in range(8)}
    params = R.load_params(Path("/nonexistent"))
    params["winprob"] = TRUE_WP
    hidden = C.with_swing(params, dict(damage=0.2, flash=0.05, refund=0.0, victim=0.7))
    ref = []
    for d, ev in evs.items():
        for sid, v in R.player_values(ev, hidden).items():
            ref.append(dict(demo=d, steamid=sid, name=sid, hltv_rating="1", hltv_swing=f"{v['swing'] * 80:+.2f}%"))
    res = C.tune_swing(evs, ref, params)
    assert res is not None
    assert res["after"][0] < res["before"][0] * 0.5, (res["before"], res["after"])
    assert res["held_after"][0] < res["held_before"][0]
    assert abs(res["after"][1] - 0.8) < 0.1, res["after"][1]
    ch = res["chosen"]
    assert abs(ch["damage"] - 0.2) <= 0.1 and abs(ch["victim"] - 0.7) <= 0.15 and ch["refund"] <= 0.15, ch
    # zero-sum still holds with the tuned settings
    vals = R.player_values(evs["s0.dem"], C.with_swing(params, ch))
    assert abs(sum(v["swing"] * v["rounds"] for v in vals.values())) < 1e-6


if __name__ == "__main__":
    test_swing_zero_sum_and_counts()
    test_swing_direction()
    test_winprob_recovers_parameters()
    test_better_players_rate_higher()
    test_calibration_recovers_known_formula("linear")
    test_calibration_recovers_known_formula("exp")
    test_swing_tuning_recovers_settings()
    print("rating 3.0 tests passed")
