"""Coach: style pick, findings gates."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import coach  # noqa: E402
from analysis import Duel  # noqa: E402


def mk(cp, won, peek=False, dist=700, on_shot=40.0):
    return Duel(round_tick=0, enemy="1", enemy_name="", weapon="AK-47", distance=dist, seen_tick=0,
                outcome="kill" if won else "died", cp_error_deg=cp, peeking=peek, my_speed=150 if peek else 0,
                on_to_shot_ms=on_shot, seen_to_on_ms=100.0)


def test_smooth_when_small_fights_win_and_flicks_lose():
    ds = ([mk(2, i % 10 < 6) for i in range(60)] + [mk(15, i % 10 < 3) for i in range(30)]
          + [mk(3, i % 10 < 5, peek=True) for i in range(30)])
    p = coach.profile(ds)
    assert coach.aim_style(p)["key"] == "smooth"
    assert "flick" in [f["key"] for f in coach.findings(p)]


def test_snappy_when_flicks_win():
    ds = [mk(2, i % 10 < 4) for i in range(50)] + [mk(15, i % 10 < 7, peek=True) for i in range(50)]
    assert coach.aim_style(coach.profile(ds))["key"] == "snappy"


def test_no_findings_on_small_sample():
    ds = [mk(15, False) for _ in range(10)] + [mk(2, True) for _ in range(10)]
    p = coach.profile(ds)
    assert coach.findings(p) == [] and coach.aim_style(p) is None
