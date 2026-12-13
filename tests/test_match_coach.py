"""Per-match coach: no-fight deaths, first deaths, fixes gated on sample and gap."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import match_coach  # noqa: E402
from analysis import Duel  # noqa: E402


def mk_duel(seen, outcome):
    return Duel(round_tick=0, enemy="1", enemy_name="", weapon="AK-47", distance=700, seen_tick=seen, outcome=outcome)


def stats(deaths, unused=0, mov1=.2, hold=(6, 10)):
    return dict(rounds=dict(deaths=len(deaths), rounds=24, kills=15, opening_attempts=0, opening_wins=0),
                utility=dict(economy=dict(deaths_with_unused=unused, unused_value=unused * 300,
                                          by_death=[dict(tick=t, value=300 if i < unused else 0) for i, t in enumerate(deaths)])),
                accuracy=dict(moving_first_bullet_rate=mov1), reaction=dict(on_to_shot_ms=dict(median=60)),
                placement=dict(median_deg=3.0), duels=dict(hold=dict(wins=hold[0], n=hold[1], rate=hold[0] / hold[1]),
                                                          overall=dict(wins=8, n=16, rate=.5)))


def test_no_fight_and_fixes():
    deaths = [1000 * i for i in range(1, 9)]
    duels = [mk_duel(d - 100, "died") for d in deaths[:3]]          # 3 deaths after a duel, 5 without
    m = stats(deaths, unused=5, mov1=.5)
    nf, nd, ticks = match_coach.no_fight(m, duels)
    assert (nf, nd) == (5, 8) and ticks == deaths[3:]
    c = match_coach.coach(m, duels)
    titles = [f["title"] for f in c["fixes"]]
    assert titles == ["Dying without a fight", "Grenades left unthrown", "First bullet while moving"]


def test_quiet_match_says_little():
    c = match_coach.coach(stats([1000, 2000], unused=1), [])
    assert c["fixes"] == []


def test_first_deaths():
    rp = dict(players=[dict(me=True), dict(me=False), dict(me=False)],
              rounds=[dict(players=[dict(i=0, t=2), dict(i=1, t=2), dict(i=2, t=3)],
                           kills=[dict(tick=5, a=2, v=0), dict(tick=9, a=2, v=1)]),
                      dict(players=[dict(i=0, t=2), dict(i=1, t=2), dict(i=2, t=3)],
                           kills=[dict(tick=5, a=2, v=1), dict(tick=9, a=2, v=0)])])
    assert match_coach.first_deaths(rp) == (1, 2, [5])
