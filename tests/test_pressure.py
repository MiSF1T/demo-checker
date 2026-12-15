"""Pressure situations from the round state."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pressure  # noqa: E402
from analysis import Duel  # noqa: E402


def test_counts_and_notes():
    # 2v2 round: at tick 100 even (normal); at 300 my mate is dead -> clutch (last alive vs 2)
    rp = dict(players=[dict(me=True), dict(), dict(), dict()],
              rounds=[dict(n=1, t0=0, players=[dict(i=0, t=2), dict(i=1, t=2), dict(i=2, t=3), dict(i=3, t=3)],
                           kills=[dict(tick=200, a=2, v=1)])])
    m = dict(rounds=dict(per_round=[dict(won=False)]))
    shots = pd.DataFrame([dict(tick=100, burst=1, hit=True, moving=False, spotted=True, **{"class": "rifle"})] * 3 +
                         [dict(tick=300, burst=2, hit=False, moving=True, spotted=True, **{"class": "rifle"})] * 9)
    duels = [Duel(round_tick=0, enemy="2", enemy_name="", weapon="AK-47", distance=500, seen_tick=100, outcome="kill"),
             Duel(round_tick=0, enemy="3", enemy_name="", weapon="AK-47", distance=500, seen_tick=300, outcome="died",
                  peeking=True)]
    c = pressure.counts(m, duels, shots, rp)
    assert c["normal"]["sprays"] == 1 and c["normal"]["won"] == 1
    assert c["clutch"]["long"] == 1 and c["any"]["duels"] == 1 and "outnumbered" not in c
    r = {x["key"]: x for x in pressure.rows(c)}
    assert r["clutch"]["long"] == 1 and r["normal"]["fb"] == 1
