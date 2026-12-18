"""Synthetic flicks onto a still enemy: clean, overshoot, undershoot -> sensitivity hint."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import flicks  # noqa: E402
from analysis import Duel, Settings, compute_view, find_duels  # noqa: E402

P, E = "100", "201"
SEEN = 1000


def run(path):
    """path: list of yaw values from SEEN on (deg); enemy straight ahead at yaw 0."""
    s = Settings()
    rows = []
    for t in range(900, 1100):
        k = t - SEEN
        yaw = 20.0 if k < 0 else path[min(k, len(path) - 1)]
        rows.append(dict(tick=t, steamid=P, name="me", X=0.0, Y=0.0, Z=0.0, pitch=0.0, yaw=yaw, is_alive=True,
                         team_num=2, active_weapon_name="AK-47", spotted_by=[]))
        rows.append(dict(tick=t, steamid=E, name="enemy", X=1000.0, Y=0.0, Z=0.0, pitch=0.0, yaw=180.0,
                         is_alive=t < 1040, team_num=3, active_weapon_name="AK-47",
                         spotted_by=[P] if t >= SEEN else []))
    ticks = pd.DataFrame(rows)
    fires = pd.DataFrame([dict(tick=SEEN + 25, steamid=P, weapon="weapon_ak47")])
    hurts = pd.DataFrame([dict(tick=SEEN + 26, attacker=P, victim=E, dmg=100)])
    deaths = pd.DataFrame([dict(tick=1040, attacker=P, victim=E)])
    view = compute_view(ticks, P, s)
    duels = find_duels(ticks, fires, hurts, deaths, P, s, view=view)
    flicks.classify(duels, view, s)
    return duels[0]


def lin(a, b, n):
    return [a + (b - a) * i / n for i in range(1, n + 1)]


def test_clean():
    d = run([20.0, 20.0] + lin(20, 0, 6) + [0.0] * 30)
    assert d.flick == "clean" and d.flick_deg >= 19


def test_overshoot():
    d = run([20.0, 20.0] + lin(20, -6, 6) + [-6.0] * 3 + lin(-6, 0, 4) + [0.0] * 30)
    assert d.flick == "over"


def test_undershoot():
    d = run([20.0, 20.0] + lin(20, 8, 5) + [8.0] * 4 + lin(8, 0, 4) + [0.0] * 30)
    assert d.flick == "under"


def test_sensitivity_verdict():
    mk = lambda k: Duel(round_tick=0, enemy="1", enemy_name="", weapon="", distance=0, seen_tick=0, flick=k)
    assert flicks.sensitivity([mk("over")] * 8 + [mk("clean")] * 10)["verdict"] == "high"
    assert flicks.sensitivity([mk("under")] * 8 + [mk("clean")] * 10 + [mk("over")])["verdict"] == "low"
    assert flicks.sensitivity([mk("clean")] * 16 + [mk("over"), mk("under")])["verdict"] == "fits"
    assert flicks.sensitivity([mk("over")] * 3)["verdict"] is None


def test_suggest():
    assert abs(flicks.cm360(1.0, 800) - 51.9) < .1
    sg = flicks.suggest(dict(verdict="high", over=.4, under=.1, n=50), 1.5, 800)
    assert sg["step"] == 6 and sg["new_sens"] == 1.41 and sg["new_cm"] > sg["cm"]
    sg = flicks.suggest(dict(verdict="low", over=.05, under=.3, n=50), 2.0, 400)
    assert sg["new_sens"] == 2.1
    assert "new_sens" not in flicks.suggest(dict(verdict="high", over=.4, under=.1, n=20), 1.5, 800)   # too few flicks
    assert "new_sens" not in flicks.suggest(dict(verdict="fits", over=.1, under=.1, n=50), 1.0, 800)
    assert flicks.suggest(dict(verdict="high", over=.4, under=.1), None, 800) is None


def test_verdict_is_conservative():
    from types import SimpleNamespace as N
    mk = lambda o, u, c: [N(flick="over", flick_deg=10)] * o + [N(flick="under", flick_deg=10)] * u + [N(flick="clean", flick_deg=10)] * c
    assert flicks.sensitivity(mk(5, 2, 13))["verdict"] == "lean_high"     # 25% vs 10%: a lean, not "too high"
    assert flicks.sensitivity(mk(14, 3, 23))["verdict"] == "high"
    assert flicks.sensitivity(mk(3, 3, 14))["verdict"] == "fits"


def test_history_halves_the_step():
    import datetime as dt
    import progress
    rows = [dict(setting=dict(sens=0.41, dpi=1600), n=13, over=.05, under=.18, cp=3.27, first=dt.datetime(2026, 12, 12), last=dt.datetime(2026, 12, 15)),
            dict(setting=dict(sens=0.43, dpi=1600), n=13, over=.25, under=.10, cp=2.74, first=dt.datetime(2026, 12, 15), last=dt.datetime(2026, 12, 18))]
    sn = dict(verdict="high", over=.35, under=.08, clean=.57, n=45)
    html = progress.sens_check_html(sn, {}, dict(sens=0.43, dpi=1600), rows, flicks)
    assert "Try <b>0.42</b>" in html and "You played 0.41" in html
    html = progress.sens_check_html(dict(sn, verdict="lean_high", over=.25, under=.10, n=20), {}, dict(sens=0.43, dpi=1600), rows, flicks)
    assert "Try" not in html and "Slight lean" in html
