"""Buy snapshot per round for the 2D review."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from replay import _loadout, _round_buy  # noqa: E402


class _View:
    def team_of(self, sid, tick):
        return {"a": 2, "b": 3}[sid]


def test_loadout_splits_guns_pistols_grenades():
    lo = _loadout(["knife", "Glock-18", "AK-47", "Smoke Grenade", "Flashbang", "Flashbang", "C4 Explosive"])
    assert lo == dict(gun="AK-47", gc="rifle", pistol="Glock-18", nades=["smoke", "flash", "flash"])
    assert _loadout(None) == dict(gun=None, gc=None, pistol=None, nades=[])


def test_round_buy_takes_first_snapshot_in_round():
    buys = pd.DataFrame([
        dict(tick=900, steamid="a", inventory=["USP-S"], balance=800, armor_value=0, has_helmet=False, has_defuser=False, current_equip_value=200),
        dict(tick=1100, steamid="a", inventory=["AK-47", "Molotov"], balance=350, armor_value=100, has_helmet=True,
             has_defuser=False, current_equip_value=4100),
        dict(tick=1100, steamid="b", inventory=["M4A1-S", "Incendiary Grenade"], balance=1200, armor_value=100,
             has_helmet=False, has_defuser=True, current_equip_value=4200),
        dict(tick=2000, steamid="a", inventory=["AWP"], balance=0, armor_value=100, has_helmet=True, has_defuser=False, current_equip_value=6000),
    ])
    out = _round_buy(buys, 1000, 1500, {"a": 0, "b": 1}, _View())
    a, b = sorted(out, key=lambda r: r["i"])
    assert (a["gun"], a["nades"], a["eq"], a["m"], a["a"], a["h"], a["tm"]) == ("AK-47", ["molotov"], 4100, 350, True, True, 2)
    assert (b["gun"], b["nades"], b["k"], b["h"], b["tm"]) == ("M4A1-S", ["incendiary"], True, False, 3)
    assert _round_buy(None, 0, 1, {}, _View()) is None


def test_flights_split_reused_ids_and_drop_resting_tail():
    from replay import _flights
    rows = [dict(tick=100 + 4 * i, x=10.0 * i, y=0.0) for i in range(6)]            # flight 1
    rows += [dict(tick=124 + 4 * i, x=50.0, y=0.0) for i in range(5)]               # lies on the ground
    rows += [dict(tick=600 + 4 * i, x=2000.0 + 10 * i, y=500.0) for i in range(4)]  # same id, next grenade
    parts = _flights(pd.DataFrame(rows))
    assert [len(p) for p in parts] == [6, 4]
    assert parts[0]["tick"].max() <= 124 and parts[1]["tick"].min() == 600
