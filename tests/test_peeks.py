"""Synthetic peeks: movement profile at the moment the enemy appears -> peek type and checks."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import peeks  # noqa: E402
from analysis import Settings, compute_view, find_duels  # noqa: E402

P, M, E = "100", "101", "201"
SEEN, SHOT = 1000, 1020


def run(vel, duck=lambda t: 0.0, z=lambda t: 0.0, mate_x=None, shot=True, enemy_w="AK-47", blind=False,
        enemy_yaw=180.0, mate_alive=True):
    """vel(t) -> player speed in u/s along Y (enemy straight ahead on X, so moving doesn't change the aim)."""
    s = Settings()
    rows, y = [], -200.0
    for t in range(900, 1100):
        y += vel(t) / s.tickrate
        rows.append(dict(tick=t, steamid=P, name="me", X=0.0, Y=y, Z=z(t), pitch=0.0, yaw=0.0, is_alive=True,
                         team_num=2, active_weapon_name="AK-47", spotted_by=[], duck_amount=duck(t)))
        rows.append(dict(tick=t, steamid=E, name="enemy", X=800.0, Y=y, Z=0.0, pitch=0.0, yaw=enemy_yaw,
                         is_alive=t < 1030, team_num=3, active_weapon_name=enemy_w,
                         spotted_by=[P] if t >= SEEN else [], duck_amount=0.0))
        rows.append(dict(tick=t, steamid=M, name="mate", X=-5000.0 if mate_x is None else mate_x, Y=y, Z=0.0,
                         pitch=0.0, yaw=0.0, is_alive=mate_alive, team_num=2, active_weapon_name="AK-47", spotted_by=[],
                         duck_amount=0.0))
    ticks = pd.DataFrame(rows)
    fires = pd.DataFrame([dict(tick=SHOT, steamid=P, weapon="weapon_ak47")] if shot else
                         [dict(tick=5, steamid=P, weapon="weapon_ak47")])
    hurts = pd.DataFrame([dict(tick=SHOT + 1, attacker=P, victim=E, dmg=100, weapon="ak47")])
    deaths = pd.DataFrame([dict(tick=1030, attacker=P, victim=E)])
    view = compute_view(ticks, P, s)
    duels = find_duels(ticks, fires, hurts, deaths, P, s, view=view)
    ev = {}
    if blind:
        ev["player_blind"] = pd.DataFrame([dict(tick=SEEN - 30, attacker=M, victim=E, duration=2.0)])
    peeks.classify(duels, view, ticks, ev, s)
    assert duels
    return duels[0]


def test_wide_swing_dry():
    d = run(lambda t: 250.0)
    assert d.peek == "wide swing"
    assert "shot moving" in d.peek_flags and "dry solo" in d.peek_flags


def test_short_strafe_counter_strafed_with_mate():
    d = run(lambda t: 200.0 if t < SEEN + 8 else 0.0, mate_x=-200.0)
    assert d.peek == "short strafe" and d.peek_support == "duo"
    assert "shot moving" not in d.peek_flags and "dry solo" not in d.peek_flags


def test_short_into_awp_and_flash():
    d = run(lambda t: 200.0 if t < SEEN + 8 else 0.0, enemy_w="AWP", blind=True)
    assert d.peek == "short strafe" and d.peek_support == "utility"
    assert "short into AWP" in d.peek_flags


def test_crouch_peek_counts_as_stopped():
    d = run(lambda t: 200.0 if t < SEEN + 8 else 120.0 if t < SEEN + 12 else 0.0, duck=lambda t: 1.0 if t >= SEEN + 5 else 0.0)
    assert d.peek == "crouch peek" and "shot moving" not in d.peek_flags


def test_jump_shooting_with_rifle():
    d = run(lambda t: 220.0, z=lambda t: max(0.0, 50 - abs(t - SEEN - 5) * 3.0))
    assert d.peek == "jump peek" and "jump shooting" in d.peek_flags


def test_hold():
    d = run(lambda t: 0.0)
    assert d.peek == "hold" and not d.peek_flags


def test_summary_and_csv_roundtrip(tmp_path):
    from analysis import load_duels
    d = run(lambda t: 250.0)
    sm = peeks.summary([d])
    assert sm["types"]["wide swing"]["n"] == 1 and "dry solo" in sm["checks"]
    p = tmp_path / "duels.csv"
    pd.DataFrame([d.row()]).to_csv(p, index=False)
    back = load_duels(p)[0]
    assert back.peek == "wide swing" and back.peek_flags == d.peek_flags


def test_1vx_not_dry():
    d = run(lambda t: 250.0, mate_alive=False)
    assert d.peek_support == "last alive" and "dry solo" not in d.peek_flags


def test_timing_on_unaware_enemy_not_dry():
    d = run(lambda t: 250.0, enemy_yaw=90.0)          # looking away from you
    assert d.enemy_aim_deg > 40 and "dry solo" not in d.peek_flags
    assert peeks.summary([d])["off_guard"]["n"] == 1
