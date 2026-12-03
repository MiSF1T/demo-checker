"""Synthetic duels with known timings -> check the measured numbers."""
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from analysis import Settings, find_duels, summarize  # noqa: E402

P, E1, E2 = "100", "201", "202"
T0, T1 = 900, 3100


def build():
    rows = []
    for t in range(T0, T1):
        # --- player
        if t < 1000:
            yaw = 20.0
        elif t < 1008:
            yaw = 20.0 - 2.5 * (t - 1000)          # flick onto E1, on target at 1008
        elif t < 2990:
            yaw = 0.0
        else:
            yaw = math.degrees(math.atan2(300, 800))  # pre-aimed at E2's spot
        rows.append(dict(tick=t, steamid=P, name="me", X=0.0, Y=0.0, Z=0.0, pitch=0.0, yaw=yaw,
                         is_alive=t < 3030, team_num=2, active_weapon_name="AK-47", spotted_by=[]))
        # --- enemy 1: visible 1000-1100, dies at 1030
        rows.append(dict(tick=t, steamid=E1, name="enemyOne", X=1000.0, Y=0.0, Z=0.0, pitch=0.0,
                         yaw=180.0, is_alive=t < 1030, team_num=3, active_weapon_name="M4A4",
                         spotted_by=[P] if 1000 <= t < 1100 else []))
        # --- enemy 2: glimpse at 2500-2505 (nothing happens), duel from 3000
        vis = (2500 <= t < 2506) or (3000 <= t < 3100)
        rows.append(dict(tick=t, steamid=E2, name="enemyTwo", X=800.0, Y=300.0, Z=0.0, pitch=0.0,
                         yaw=200.0, is_alive=True, team_num=3, active_weapon_name="M4A4",
                         spotted_by=[P] if vis else []))
    ticks = pd.DataFrame(rows)
    fires = pd.DataFrame([dict(tick=1024, steamid=P, weapon="weapon_ak47"),
                          dict(tick=1032, steamid=P, weapon="weapon_ak47"),
                          dict(tick=3025, steamid=E2, weapon="weapon_m4a1")])
    hurts = pd.DataFrame([dict(tick=1025, attacker=P, victim=E1, dmg=100),
                          dict(tick=3020, attacker=E2, victim=P, dmg=27),
                          dict(tick=3030, attacker=E2, victim=P, dmg=73)])
    deaths = pd.DataFrame([dict(tick=1030, attacker=P, victim=E1),
                           dict(tick=3030, attacker=E2, victim=P)])
    return ticks, fires, hurts, deaths


def test_measurements():
    duels = find_duels(*build(), player=P, s=Settings())
    assert len(duels) == 2, [d.row() for d in duels]          # glimpse at 2500 is skipped
    d1, d2 = duels

    assert d1.seen_tick == 1000 and d1.on_target_tick == 1008
    assert d1.first_shot_tick == 1024 and d1.first_damage_tick == 1025
    assert d1.seen_to_on_ms == 125.0
    assert d1.on_to_shot_ms == 250.0
    assert d1.seen_to_shot_ms == 375.0
    assert abs(d1.seen_to_damage_ms - 390.625) < 1e-6
    assert d1.outcome == "kill" and d1.first_to_damage is True
    assert "hesitation" in d1.flags

    assert d2.seen_tick == 3000 and d2.on_target_tick == 3000
    assert d2.first_shot_tick is None
    assert d2.outcome == "died" and d2.first_to_damage is False
    assert "FREEZE" in d2.flags

    s = summarize(duels)
    assert s["duels_clean"] == 2 and s["freezes"] == 1
    assert s["on_to_shot_ms"]["median"] == 250.0
    assert s["hesitation_rate"] == 1.0
    assert s["severity"] == "severe"


def test_fast_player_is_not_flagged():
    ticks, fires, hurts, deaths = build()
    fires.loc[fires["tick"] == 1024, "tick"] = 1010            # click 2 ticks after on target
    hurts.loc[hurts["attacker"] == P, "tick"] = 1011
    duels = find_duels(ticks, fires, hurts, deaths, player=P, s=Settings())
    d1 = duels[0]
    assert d1.on_to_shot_ms == 31.25 and "hesitation" not in d1.flags


if __name__ == "__main__":
    test_measurements()
    test_fast_player_is_not_flagged()
    print("all tests passed")
