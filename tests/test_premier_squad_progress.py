"""Premier rating from the demo's rank fields, and the progress report's Squad tab."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stats import rank_changes  # noqa: E402
from report_html import rank_badge  # noqa: E402


def test_rank_changes():
    sb = [dict(steamid="1", me=True, team=2), dict(steamid="2", team=3), dict(steamid="3", team=2)]
    ranks = {"1": dict(rank=15000, rank_if_win=15120, rank_if_loss=14890, rank_type=11),
             "2": dict(rank=16000, rank_if_win=16100, rank_if_loss=15880, rank_type=11),
             "3": dict(rank=14, rank_type=6)}                                   # competitive skill group
    r = rank_changes(ranks, sb, dict(rounds_won=13, rounds_lost=11))
    assert r["1"] == dict(before=15000, after=15120, delta=120, kind="premier", wins=None)
    assert r["2"]["after"] == 15880 and r["2"]["delta"] == -120
    assert r["3"]["kind"] == "skill" and r["3"]["after"] is None
    assert "purple" in rank_badge(r["1"]) and "+120" in rank_badge(r["1"])
    assert "Distinguished Master Guardian" in rank_badge(r["3"])
    assert rank_changes({}, sb, {}) == {}


def test_squad_progress_tab():
    import progress as P
    import squad_progress
    import squad
    from analysis import Settings, compute_view, find_duels
    from stats import match_stats
    from test_squad import build_squad_match, MATE, M2, P as ME
    ticks, fires, hurts, deaths, events = build_squad_match()
    import pandas as pd
    events["places"] = pd.DataFrame([dict(tick=2899, steamid=MATE, place="Ramp"), dict(tick=3029, steamid=ME, place="Hut")])
    s = Settings()
    view = compute_view(ticks, ME, s)
    duels = find_duels(ticks, fires, hurts, deaths, ME, s, view=view)
    m, _ = match_stats(view, duels, ticks, fires, hurts, deaths, events, s)
    names = {ME: "me", MATE: "mate", M2: "mate2"}
    m["squad"] = squad.squad_stats(view, ticks, deaths, events, m["rounds_list"], [ME, MATE, M2], names, s.tickrate)
    assert {e["place"] for e in m["squad"]["events"]} == {"Ramp", "Hut"}
    m["match"] = dict(map="de_nuke")
    matches = [dict(time=dt.datetime(2026, 11, d), map="de_nuke", player=ME, m=P.flatten(m), lobby=P.lobby_rows(m),
                    squad=m["squad"]) for d in (1, 2, 3)]
    html = squad_progress.squad_tab(matches, ME)
    assert "FACEIT Level 10" in html and "Nuke" in html and "What to work on together" in html
    assert "Ramp" in html                     # mate died there in all 3 matches
    both = squad_progress.squad_tab_switchable(matches, ME)
    assert both.count('class="bm-v"') == 2 and "Premier 20,000–24,999" in both and "≥ 86.7" not in both
    assert "≥ 87" in both and "≥ 84" in both  # ADR targets of the two benchmarks
