"""End-to-end check of match stats on a synthetic two-round match with known answers."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis import Settings, compute_view, find_duels  # noqa: E402
from stats import match_stats  # noqa: E402
from report_html import render  # noqa: E402
from test_analysis import build, P, E1, E2  # noqa: E402

MATE = "300"


def build_match():
    ticks, fires, hurts, deaths = build()
    # teammate standing far away; dies at 2900 to E2 (so 3000-3030 is a 1v1 clutch)
    mate = ticks[ticks["steamid"] == P].copy()
    mate["steamid"], mate["name"], mate["X"], mate["Y"] = MATE, "mate", -2000.0, -2000.0
    mate["is_alive"] = mate["tick"] < 2900
    mate["spotted_by"] = [[] for _ in range(len(mate))]
    ticks = pd.concat([ticks, mate], ignore_index=True)
    ticks["place"] = "Long A"
    e1 = ticks["steamid"] == E1
    ticks.loc[e1, "is_alive"] = ticks.loc[e1, "tick"] < 1050      # E1 survives the spray until 1050

    # E1 duel: 5-bullet AK spray: shots at 1024(hit, head), 1030(hit), 1037, 1043, 1050(hit)
    fires = pd.DataFrame([dict(tick=t, steamid=P, weapon="weapon_ak47") for t in (1024, 1030, 1037, 1043, 1050)]
                         + [dict(tick=1200, steamid=P, weapon="weapon_flashbang"),
                            dict(tick=3025, steamid=E2, weapon="weapon_m4a1")])
    hurts = pd.DataFrame([dict(tick=1024, attacker=P, victim=E1, dmg=40, weapon="ak47", hitgroup="head"),
                          dict(tick=1030, attacker=P, victim=E1, dmg=30, weapon="ak47", hitgroup="chest"),
                          dict(tick=1050, attacker=P, victim=E1, dmg=30, weapon="ak47", hitgroup="stomach"),
                          dict(tick=2900, attacker=E2, victim=MATE, dmg=100, weapon="m4a1", hitgroup="head"),
                          dict(tick=3020, attacker=E2, victim=P, dmg=27, weapon="m4a1", hitgroup="chest"),
                          dict(tick=3030, attacker=E2, victim=P, dmg=73, weapon="m4a1", hitgroup="head")])
    deaths = pd.DataFrame([dict(tick=1050, attacker=P, victim=E1, weapon="ak47", headshot=False, assister=None),
                           dict(tick=2900, attacker=E2, victim=MATE, weapon="m4a1", headshot=True, assister=None),
                           dict(tick=3030, attacker=E2, victim=P, weapon="m4a1", headshot=True, assister=None)])
    events = {"round_freeze_end": pd.DataFrame({"tick": [950, 2800]}),
              "round_end": pd.DataFrame({"tick": [1100, 3090], "winner": ["T", "CT"]}),
              "player_blind": pd.DataFrame([dict(tick=1210, attacker=P, victim=E2, duration=2.5)])}
    return ticks, fires, hurts, deaths, events


def test_match_stats():
    ticks, fires, hurts, deaths, events = build_match()
    s = Settings()
    view = compute_view(ticks, P, s)
    duels = find_duels(ticks, fires, hurts, deaths, P, s, view=view)
    m, shots = match_stats(view, duels, ticks, fires, hurts, deaths, events, s)

    a = m["accuracy"]
    assert a["shots"] == 5 and a["hits"] == 3
    assert list(shots["bullet"]) == [1, 2, 3, 4, 5]          # one spray
    assert a["first_bullet_acc"] == 1.0
    assert abs(a["spray_acc"] - 0.5) < 1e-9                    # bullets 4,5 -> 1 of 2
    assert abs(a["head_hit_share"] - 1 / 3) < 1e-9
    assert a["moving_first_bullet_rate"] == 0.0

    rs = m["rounds"]
    assert rs["rounds"] == 2 and rs["kills"] == 1 and rs["deaths"] == 1
    assert rs["opening_attempts"] == 1 and rs["opening_wins"] == 1       # round 1 first kill
    assert abs(rs["adr"] - 50.0) < 1e-9                                  # 100 dmg / 2 rounds
    assert rs["traded_death_rate"] == 0.0
    assert len(rs["clutches"]) == 1 and rs["clutches"][0]["vs"] == 1 and not rs["clutches"][0]["won"]
    assert m["hs_pct"] == 0.0

    assert m["reaction"]["seen_to_kill_ms"]["median"] == 50 * 1000 / 64   # seen 1000 -> kill 1050
    cp = m["placement"]
    assert cp["n"] == 2 and cp["median_deg"] > 0

    ef = m["efficiency"]
    assert ef["bullets"] == 5 and ef["bullets_hit"] == 3 and ef["damage_per_bullet"] == 20 and ef["bullets_per_kill"] == 5
    assert ef["bullets_to_first_hit"] == 1 and ef["damage_ratio"] == 1.0 and ef["single_hit_kills"] == 0
    assert len(m["positions"]["kills"]) == 1 and len(m["positions"]["deaths"]) == 1
    ut = m["utility"]
    assert ut["thrown"]["flash"] == 1 and ut["enemies_flashed"] == 1
    assert m["best_weapon"]["weapon"] == "ak47"
    assert any(sev == "bad" and "froze" in t.lower() for sev, t in m["tendencies"])

    sb = m["scoreboard"]
    me = next(x for x in sb if x["me"])
    assert me["kills"] == 1 and me["deaths"] == 1 and len(sb) == 4
    assert abs(me["rating2"] - m["rating"]["rating2"]) < 1e-9

    from replay import build_replay
    rp = build_replay(ticks, view, m["rounds_list"], deaths, fires, duels, None, s)
    assert len(rp["rounds"]) == 2 and rp["outline"]["n"] > 0
    r2 = rp["rounds"][1]
    assert r2["flagged"][0]["kind"] == "FREEZE"
    assert len(rp["my_kills"]) == 1 and len(rp["my_deaths"]) == 1
    assert all(0 <= v <= 1024 for pl in r2["players"] for v in pl["x"])
    me_r1 = next(pl for pl in rp["rounds"][0]["players"] if pl["i"] == 0)
    assert all("h" in pl for pl in r2["players"]) and len(me_r1["sp"]) == len(me_r1["x"])
    e1 = next(i for i, p in enumerate(rp["players"]) if p["name"] == str(view.names.get(E1, E1)))
    assert any(v >> e1 & 1 for v in me_r1["sp"])                      # E1 in your view before the duel

    page = render(dict(map="de_test", demo="synthetic.dem"), m, duels, rp)
    assert "Bullet efficiency" in page and "Damage dealt vs taken" in page
    assert "<html" in page and "Spray control" in page and "rp-canvas" in page and "Utility at a glance" in page
    assert "<th class=\"n\">K/D</th>" in page
    assert "Rating 3.0≈" not in page                      # no estimate stored -> 2.0 layout as before

    # with a Rating 3.0 estimate stored (as check_demo adds it)
    subs = dict(kills=1.2, damage=1.1, multi=0.9, swing=1.4, survival=0.8, kast=1.0)
    m["rating3"] = dict(players={str(x["steamid"]): dict(rating3=1.0 + i / 10, swing_pct=i - 1.5, sub=subs)
                                 for i, x in enumerate(sb)}, calibrated=True, player_maps=210)
    m["rating3"]["me"] = m["rating3"]["players"][str(me["steamid"])]
    page = render(dict(map="de_test", demo="synthetic.dem"), m, duels, rp)
    assert "HLTV Rating 3.0≈" in page and "Rating 3.0≈ breakdown" in page and "Round Swing" in page
    assert page.count("<th>Rating 3.0≈</th>") == 2
    Path(__file__).with_name("_preview_report.html").write_text(page, encoding="utf-8")


def test_utility_detail():
    """Flash that blinds E1 just before you kill him + a teammate; an HE on E2; positions from detonations."""
    ticks, fires, hurts, deaths, events = build_match()
    fires = pd.concat([fires, pd.DataFrame([dict(tick=1030, steamid=P, weapon="weapon_flashbang"),
                                            dict(tick=2950, steamid=P, weapon="weapon_hegrenade")])], ignore_index=True)
    hurts = pd.concat([hurts, pd.DataFrame([dict(tick=2990, attacker=P, victim=E2, dmg=40, weapon="hegrenade", hitgroup="generic"),
                                            dict(tick=2990, attacker=P, victim=MATE, dmg=10, weapon="hegrenade", hitgroup="generic")])],
                      ignore_index=True)
    events["player_blind"] = pd.DataFrame([dict(tick=1040, attacker=P, victim=E1, duration=2.0),
                                           dict(tick=1040, attacker=P, victim=MATE, duration=1.5),
                                           dict(tick=1210, attacker=P, victim=E2, duration=0.4)])
    events["grenades"] = pd.DataFrame([dict(tick=1040, steamid=P, kind="flash", x=10.0, y=20.0),
                                       dict(tick=1210, steamid=P, kind="flash", x=30.0, y=40.0),
                                       dict(tick=2990, steamid=P, kind="he", x=50.0, y=60.0)])
    events["inventory"] = pd.DataFrame([dict(tick=3029, steamid=P, inventory=["AK-47", "Flashbang", "Smoke Grenade", "knife"]),
                                        dict(tick=2899, steamid=MATE, inventory=["M4A4"])])
    s = Settings()
    view = compute_view(ticks, P, s)
    duels = find_duels(ticks, fires, hurts, deaths, P, s, view=view)
    m, _ = match_stats(view, duels, ticks, fires, hurts, deaths, events, s)
    u = m["utility"]
    f = u["flash"]
    assert u["thrown"] == dict(flash=2, he=1, smoke=0, molotov=0) and u["total"] == 3
    assert f["enemies_blinded"] == 1 and f["mates_blinded"] == 1          # the 0.4 s blind doesn't count
    assert f["effective"] == 1 and f["nobody"] == 1 and f["team_only"] == 0
    assert f["flash_kills"] == 1 and f["flash_kills_own"] == 1            # E1 died at 1050 while blind
    assert u["he"]["damage"] == 40 and u["he"]["team_damage"] == 10 and u["he"]["hits"] == 1
    assert [r["flash"] + r["he"] for r in u["per_round"]] == [1, 1]   # the 1210 flash is after round 1 ended
    sp = u["spots"]
    assert len(sp) == 3 and sp[0]["q"] == "good" and "blinded 1 enemy" in sp[0]["note"] and "kill" in sp[0]["note"]
    assert sp[1]["q"] == "none" and sp[2]["kind"] == "he" and sp[2]["q"] == "great" and sp[2]["v"] == 40
    assert "10 to teammates" in sp[2]["note"] and len(u["review"]) == 3
    ec = u["economy"]
    assert ec["unused_value"] == 500 and ec["deaths_with_unused"] == 1 and ec["thrown_value"] == 2 * 200 + 300
    assert ec["unused_kinds"] == {"flash": 1, "smoke": 1} and u["per_round"][1]["unused"] == 500
    lob = {x["steamid"]: x for x in m["lobby_utility"]}
    assert lob[P]["thrown"] == 3 and lob[P]["enemies_flashed"] == 1 and len(lob) == 4
    from replay import build_replay
    paths = pd.DataFrame([dict(tick=tk, eid=7, kind="flash", x=10.0 + tk, y=20.0, steamid=P) for tk in range(1020, 1044, 4)])
    rp = build_replay(ticks, view, m["rounds_list"], deaths, fires, duels, None, s, grenades=events["grenades"], paths=paths)
    tr = rp["rounds"][0]["trails"]
    assert len(tr) == 1 and tr[0]["k"] == "flash" and tr[0]["me"] and len(tr[0]["tk"]) == 6
    assert any(n["k"] == "flash" for n in rp["rounds"][0]["nades"])
    page = render(dict(map="de_test", demo="synthetic.dem"), m, duels, rp)
    assert "nadeIcon" in page and "ut-canvas" in page and '"util":' in page and "Flashbangs" in page and "Utility in this lobby" in page


if __name__ == "__main__":
    test_utility_detail()
    test_match_stats()
    print("stats tests passed")


def test_jump_buttons_named_by_round():
    import report_html
    rp = dict(rounds=[dict(n=1, t0=100, t1=900), dict(n=2, t0=1000, t1=1900)])
    h = report_html._jumps([200, 1100, 1500, 5000], rp)
    assert "▶ R1<" in h and "▶ R2<" in h and "▶ R2·2<" in h and "▶ 4<" in h


def test_lobby_strength():
    import match_coach
    sb = [dict(steamid=str(i), team=3 if i < 5 else 2, me=i == 0) for i in range(10)]
    ranks = {str(i): dict(kind="premier", before=22000 if i < 5 else 28000) for i in range(10)}
    lb = match_coach.lobby(dict(scoreboard=sb, ranks=ranks))
    assert lb["gap"] == 6000 and lb["tough"] and not lb["easy"]
    assert match_coach.lobby(dict(scoreboard=sb, ranks={})) is None
