"""Opening duels: first kill between the teams; falls/team kills don't count; trades."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import openings  # noqa: E402


def test_openings():
    pl = [dict(i=0, t=2), dict(i=1, t=2), dict(i=2, t=3), dict(i=3, t=3)]
    rp = dict(players=[dict(me=True), {}, {}, {}], rounds=[
        dict(n=1, players=pl, kills=[dict(tick=10, a=2, v=2), dict(tick=20, a=0, v=3)]),      # fall, then my kill
        dict(n=2, players=pl, kills=[dict(tick=10, a=2, v=0), dict(tick=100, a=1, v=2)]),     # I die, traded
        dict(n=3, players=pl, kills=[dict(tick=10, a=3, v=1)])])                              # mate's opening
    m = dict(rounds=dict(per_round=[dict(round=1, won=True), dict(round=2, won=False), dict(round=3, won=False)]))
    o = openings.openings(m, rp)
    assert (o["n"], o["w"], o["rounds"]) == (2, 1, 3)
    assert o["traded"] == (1, 1) and o["after_win"] == (1, 1) and o["after_loss"] == (0, 1)
    assert o["team"] == (1, 3) and o["by_side"]["T"] == (1, 2)
