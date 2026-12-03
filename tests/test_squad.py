"""Squad (queued teammates) analysis on the synthetic match: trades, spacing, flash support, detection."""
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis import Settings, compute_view, find_duels  # noqa: E402
from stats import match_stats  # noqa: E402
from report_html import render  # noqa: E402
import squad  # noqa: E402
from test_analysis import P, E1, E2  # noqa: E402
from test_stats import build_match, MATE  # noqa: E402

M2 = "400"


def build_squad_match():
    ticks, fires, hurts, deaths, events = build_match()
    m2 = ticks[ticks["steamid"] == P].copy()
    m2["steamid"], m2["name"], m2["X"], m2["Y"], m2["is_alive"] = M2, "mate2", 500.0, 0.0, True
    ticks = pd.concat([ticks, m2], ignore_index=True)
    # M2 kills E2 50 ticks after E2 killed you and 180 after he killed the first mate: both traded
    # (a kill after the round ended, at 3300, is ignored)
    deaths = pd.concat([deaths, pd.DataFrame([dict(tick=3080, attacker=M2, victim=E2, weapon="ak47", headshot=False,
                                                   assister=None),
                                              dict(tick=3300, attacker=M2, victim=E2, weapon="ak47", headshot=False,
                                                   assister=None)])], ignore_index=True)
    events["grenades"] = pd.DataFrame([dict(tick=1040, steamid=MATE, kind="flash", x=100.0, y=0.0)])
    events["player_blind"] = pd.DataFrame([dict(tick=1040, attacker=MATE, victim=E1, duration=2.0),
                                           dict(tick=1040, attacker=MATE, victim=M2, duration=1.5)])
    return ticks, fires, hurts, deaths, events


def test_squad_stats():
    ticks, fires, hurts, deaths, events = build_squad_match()
    s = Settings()
    view = compute_view(ticks, P, s)
    duels = find_duels(ticks, fires, hurts, deaths, P, s, view=view)
    m, _ = match_stats(view, duels, ticks, fires, hurts, deaths, events, s)
    names = {P: "me", MATE: "mate", M2: "mate2"}
    q = squad.squad_stats(view, ticks, deaths, events, m["rounds_list"], [P, MATE, M2], names, s.tickrate)
    ps = {x["sid"]: x for x in q["player_stats"]}
    assert q["deaths"] == 2 and q["traded"] == 2 and q["traded_rate"] == 1.0
    assert ps[P]["traded"] == 1 and ps[MATE]["traded"] == 1 and ps[MATE]["alone"] == 1
    assert ps[M2]["trade_kills"] == 1 and ps[M2]["kills"] == 1 and ps[P]["sup_w"] == 1 and ps[MATE]["dry_l"] == 1
    assert q["spacing"]["trade range"] == dict(n=1, traded=1) and q["spacing"]["alone"] == dict(n=1, traded=1)
    assert q["spacing"]["last alive"]["n"] == 0
    assert ps[MATE]["flash_help"] == 1 and {k: v for k, v in q["pairs_flash"][0].items() if k != "events"} == dict(by=MATE, to=P, n=1)
    assert q["pairs_flash"][0]["events"] == [dict(tick=1050, round=1)]
    assert ps[MATE]["team_flashes"] == 1 and any(x["by"] == M2 and x["of"] == P and x["n"] == 1 for x in q["pairs_trade"])
    assert ps[MATE]["open_d"] == 1 and q["open_d_traded"] == 1
    m["squad"] = dict(q, how={MATE: "saved squad"}, reports={MATE: "players/mate/report.html"}, owner=P)
    page = render(dict(map="de_test", demo="synthetic.dem"), m, duels)
    assert "Squad members" in page and "players/mate/report.html" in page and "Who trades whom" in page


def test_detect_squad():
    sb = [dict(steamid=P, name="me", team=2), dict(steamid=MATE, name="Mate", team=2),
          dict(steamid=M2, name="Rando", team=2), dict(steamid="500", name="Pal", team=2), dict(steamid=E2, name="e", team=3)]
    with tempfile.TemporaryDirectory() as d:
        for i, mates in enumerate([[MATE], [MATE, M2]]):
            f = Path(d) / f"m{i}" / "stats.json"
            f.parent.mkdir()
            f.write_text(json.dumps(dict(match=dict(demo=f"m{i}.dem"), scoreboard=[dict(steamid=P, team=3)]
                                         + [dict(steamid=x, team=3) for x in mates])))
        hist = squad.teammate_history(P, Path(d), skip_demo="m1.dem")
    assert hist == {MATE: 1}
    sq = squad.detect_squad(P, sb, dict(squad=["pal"], not_squad=[]), hist)
    assert sq["members"] == [P, "500"] and sq["how"]["500"] == "in your squad list"   # list set: no guessing
    sq = squad.detect_squad(P, sb, {}, hist)
    assert sq["members"] == [P, MATE] and sq["source"] == "guess"                       # empty list: guess
    sq = squad.detect_squad(P, sb, dict(not_squad=[MATE]), hist)
    assert sq["members"] == [P]
    # Valve's party data wins over the guess: M2 queued with you, MATE (seen before) didn't this time
    sq = squad.detect_squad(P, sb, {}, hist, party=[P, M2])
    assert sq["members"] == [P, M2] and sq["source"] == "valve" and "Valve" in sq["how"][M2]
    sq = squad.detect_squad(P, sb, dict(squad=["pal"]), hist, party=[P])        # solo queue + saved friend
    assert sq["members"] == [P, "500"]


def test_suggestions():
    with tempfile.TemporaryDirectory() as d:
        for i, (mates, won) in enumerate([([MATE, M2], 13), ([MATE], 5), ([MATE, "500"], 13)]):
            f = Path(d) / f"m{i}" / "stats.json"
            f.parent.mkdir()
            f.write_text(json.dumps(dict(match=dict(time=f"2026-11-0{i + 1}T20:00"), rounds=dict(rounds_won=won, rounds_lost=8),
                                         scoreboard=[dict(steamid=P, team=2, name="me")]
                                         + [dict(steamid=x, team=2, name=f"n{x}") for x in mates]
                                         + [dict(steamid=E2, team=3, name="e")])))
        got = squad.suggestions(P, Path(d), dict(squad=[MATE]))
    assert [g["steamid"] for g in got] == [MATE]             # 3+ matches only, opponents never
    assert got[0]["matches"] == 3 and got[0]["wins"] == 2 and got[0]["losses"] == 1 and got[0]["in_squad"]
    # a brand-new user with a single analysed demo sees every teammate from it
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "m0" / "stats.json"
        f.parent.mkdir()
        f.write_text(json.dumps(dict(match=dict(demo="m0.dem"), scoreboard=[dict(steamid=P, team=2), dict(steamid=MATE, team=2),
                                                                             dict(steamid=E2, team=3)])))
        assert [g["steamid"] for g in squad.suggestions(P, Path(d))] == [MATE]
        assert squad.checked_matches(P, Path(d)) == 1 and squad.checked_matches(P, Path(d), skip_demo="m0.dem") == 0


def _vint(n):
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def _ld(field, payload):
    return _vint(field << 3 | 2) + _vint(len(payload)) + payload


def test_parties_from_match_info():
    import parties
    acc = [11, 22, 33, 44]
    pids = [7, 7, 0, 9]
    reserve = _ld(1, b"".join(_vint(a) for a in acc)) + _ld(8, b"".join(_vint(x) for x in pids))
    roundstats = _vint(1 << 3) + _vint(5) + _ld(2, reserve)
    info = _vint(1 << 3) + _vint(123) + _vint(2 << 3) + _vint(1764000000) + _ld(5, b"") + _ld(5, roundstats)
    got = parties.from_match_info(info)
    sid = lambda a: str(parties.STEAM64 + a)
    assert got == {sid(11): 7, sid(22): 7, sid(33): 0, sid(44): 9}
    assert parties.party_of(sid(11), got) == [sid(11), sid(22)]
    assert parties.party_of(sid(33), got) == [sid(33)]               # party id 0 = solo
    assert parties.party_of(sid(55), got) is None and parties.from_match_info(b"\x10\x05") == {}


def test_progress_lobby_uses_squad():
    import progress
    s = dict(scoreboard=[dict(steamid=P, name="me", me=True, team=2), dict(steamid=MATE, name="Mate", team=2),
                         dict(steamid=M2, name="Rando", team=2), dict(steamid=E2, name="e", team=3)],
             squad=dict(members=[P, MATE], size=2), rounds=dict(rounds=20, rounds_won=13, rounds_lost=7))
    rel = {r["sid"]: r["rel"] for r in progress.lobby_rows(s)}
    assert rel == {P: "me", MATE: "mate", M2: "random", E2: "opp"}
    rel = {r["sid"]: r["rel"] for r in progress.lobby_rows(s, {"rando"})}    # saved list beats the stored guess
    assert rel[M2] == "mate" and rel[MATE] == "random"


def test_restrict_to_saved_and_cs_chain():
    import datetime as dt
    import progress
    from test_squad import build_squad_match  # noqa: F401  (same module)
    from analysis import Settings, compute_view, find_duels
    from stats import match_stats
    ticks, fires, hurts, deaths, events = build_squad_match()
    st = Settings()
    view = compute_view(ticks, P, st)
    duels = find_duels(ticks, fires, hurts, deaths, P, st, view=view)
    m, _ = match_stats(view, duels, ticks, fires, hurts, deaths, events, st)
    q = squad.squad_stats(view, ticks, deaths, events, m["rounds_list"], [P, MATE, M2], {}, st.tickrate)
    r = squad.restrict(q, {P, M2})                                            # MATE not in the saved list
    assert r["size"] == 2 and r["deaths"] == 1 and {e["who"] for e in r["events"]} == {P}
    assert all(MATE not in (x["by"], x["of"]) for x in r["pairs_trade"])
    assert squad.restrict(q, {P}) is None
    # CS Rating after a match = rating going into the next one; last match uses the prediction
    ms = [dict(time=dt.datetime(2026, 12, d), m=dict(cs_before=b, cs_pred=p_)) for d, b, p_ in
          [(1, 15000, 15150), (2, 15120, 15300), (3, 15330, 15210)]]
    progress._chain_cs_rating(ms)
    assert [x["m"]["cs_rating"] for x in ms] == [15120, 15330, 15210] and ms[0]["m"]["cs_delta"] == 120


if __name__ == "__main__":
    test_squad_stats()
    test_detect_squad()
    test_suggestions()
    test_parties_from_match_info()
    test_progress_lobby_uses_squad()
    test_restrict_to_saved_and_cs_chain()
    print("squad tests passed")


def test_caught_together():
    ev = lambda who, t, by, near, sp="stacked", w="ak47": dict(who=who, tick=t, round=1, by=by, near=near, spacing=sp,
                                                               weapon=w, traded=False)
    # A and B die 1 s apart to the same enemy while stacked: caught; C dies stacked but alone to another enemy: not
    es = [ev("A", 100, "E1", "B"), ev("B", 164, "E1", "A"), ev("C", 1000, "E2", "A")]
    squad.mark_caught(es, 64)
    assert es[0]["caught_with"] == "B" and es[1]["caught_with"] == "A" and "caught_with" not in es[2]
    assert squad.caught_pairs(es) == 1
    # a molotov counts even with different "killers"; 5 s apart does not
    es = [ev("A", 0, "E1", "B", w="inferno"), ev("B", 100, "E2", "A")]
    squad.mark_caught(es, 64)
    assert es[0].get("caught_with") == "B"
    es = [ev("A", 0, "E1", "B"), ev("B", 320, "E1", "A")]
    squad.mark_caught(es, 64)
    assert squad.caught_pairs(es) == 0
    # stacking alone (no double death) no longer raises a warning
    sp = {k: dict(n=0, traded=0) for k in ("stacked", "trade range", "far", "alone", "last alive")}
    sp["stacked"] = dict(n=10, traded=6)
    q = dict(spacing=sp, fights={k: dict(w=0, l=0, n=0, rate=None) for k in ("supported", "self", "dry")}, deaths=20,
             traded=6, traded_rate=.3, open_d=0, open_d_traded=0, pairs_trade=[], pairs_flash=[], pairs_team_flash=[],
             player_stats=[], events=[ev("A", 0, "E1", None)])
    t = squad.squad_tendencies(q, {})
    assert not any("Caught" in x or "Stacked" in x for _, x in t)
    assert any(s == "good" and x.startswith("Tight pairs trade") for s, x in t)
