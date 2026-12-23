import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rating import fix_sides  # noqa: E402


def test_player_who_left_before_half_time_goes_to_the_other_side():
    # you are i=0; i=1 a teammate; i=2 an opponent who left after round 2 (sides swap after round 1)
    rounds = [dict(players=[dict(i=0, t=2), dict(i=1, t=2), dict(i=2, t=3)]),
              dict(players=[dict(i=0, t=3), dict(i=1, t=3), dict(i=2, t=2)]),
              dict(players=[dict(i=0, t=3), dict(i=1, t=3)])]
    rp = dict(players=[dict(name="Me", me=True), dict(name="Mate"), dict(name="Gone")], rounds=rounds)
    sb = [dict(name="Me", me=True, team=3, rating2=1.0), dict(name="Mate", team=3, rating2=1.0),
          dict(name="Gone", team=3, rating2=1.5)]                       # last team = yours: wrong
    m = dict(scoreboard=sb)
    assert fix_sides(m, rp) and {x["name"]: x["team"] for x in m["scoreboard"]} == dict(Me=3, Mate=3, Gone=2)
    assert m["scoreboard"][-1]["name"] == "Gone" and not fix_sides(m, rp)
