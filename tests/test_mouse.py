import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import mouse  # noqa: E402


def test_record_and_at():
    s = {"game_sens": 0.45, "mouse_dpi": 800}
    assert mouse.history(s) == [{"from": None, "sens": 0.45, "dpi": 800}]
    assert mouse.record(s, 0.41, 800, dt.datetime(2026, 12, 13))
    assert not mouse.record(s, 0.41, 800, dt.datetime(2026, 12, 14))          # unchanged: nothing new
    assert mouse.record(s, 0.43, 800, dt.datetime(2026, 12, 15, 9, 30))
    h = mouse.history(s)
    assert [x["sens"] for x in h] == [0.45, 0.41, 0.43] and s["game_sens"] == 0.43
    assert mouse.at(h, dt.datetime(2026, 12, 1))["sens"] == 0.45
    assert mouse.at(h, dt.datetime(2026, 12, 14, 23))["sens"] == 0.41
    assert mouse.at(h, dt.datetime(2026, 12, 15, 10))["sens"] == 0.43


def test_set_history_validates():
    s = {}
    h = mouse.set_history(s, [{"from": "2026-12-15T00:00", "sens": "0.43", "dpi": 800}, {"from": None, "sens": 0.45, "dpi": "800"},
                              {"sens": "x"}, {"sens": 99}])
    assert [x["sens"] for x in h] == [0.45, 0.43] and h[0]["from"] is None and s["game_sens"] == 0.43
    mouse.set_history(s, [])
    assert "game_sens" not in s and "mouse_history" not in s
