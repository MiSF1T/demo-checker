"""Squad comparison lines and the bad-duels list."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import buddies  # noqa: E402
from analysis import Duel  # noqa: E402
from report_html import bad_duels  # noqa: E402


def test_compact_and_values():
    mm = dict(rounds=dict(kills=20, deaths=10, adr=90.0, kast=.8, opening_wins=2, opening_attempts=4,
                          traded_death_rate=.3, trade_kills=3),
              accuracy=dict(first_bullet_acc=.3, moving_first_bullet_rate=.2), reaction=dict(on_to_shot_ms=dict(median=70)),
              placement=dict(median_deg=2.5), duels=dict(overall=dict(rate=.6)), rating=dict(rating2=1.2),
              utility=dict(per_round_avg=1.5, flash=dict(effective_rate=.5), economy=dict(deaths_with_unused=4)))
    c = buddies.compact(mm, "1", "A", {"1": {"rating3": 1.1}})
    assert c["rating3"] == 1.1 and c["unused"] == .4 and c["on2shot"] == 70
    assert buddies.value(c, "kd") == (10, "20–10") and buddies.value(c, "open") == (.5, "2/4")


def test_bad_duels():
    d = lambda **k: Duel(**dict(dict(round_tick=0, enemy="1", enemy_name="", weapon="AK-47", distance=500, seen_tick=1), **k))
    ds = [d(seen_tick=1, outcome="kill"), d(seen_tick=2, outcome="died", cp_error_deg=15.0, first_to_damage=False),
          d(seen_tick=3, outcome="none", on_to_shot_ms=300.0), d(seen_tick=4, outcome="died")]
    out = bad_duels(ds)
    assert [x[0].seen_tick for x in out] == [2, 4, 3]
    assert [k for k, _ in out[0][1]] == ["far", "hit_first"]


def test_clutches():
    from report_html import clutch_standout
    mm = dict(rounds=dict(clutches=[dict(round=3, vs=3, won=True), dict(round=9, vs=1, won=False)]))
    c = buddies.compact(mm, "1", "A")
    assert (c["clutch_w"], c["clutch_n"], c["clutch_best"]) == (1, 2, 3)
    assert buddies.value(c, "clutch") == (1, "1/2")
    assert clutch_standout(mm["rounds"]["clutches"])
    assert clutch_standout([dict(round=i, vs=1, won=True) for i in range(3)])
    assert not clutch_standout([dict(round=1, vs=2, won=True), dict(round=2, vs=1, won=True)])
