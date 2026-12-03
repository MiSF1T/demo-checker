"""Round plans, site holds and post-plants on a scripted 3-round match."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import tactics  # noqa: E402

A, B, START = (2000.0, 0.0), (-2000.0, 0.0), (0.0, -1500.0)
MINE, OPP = ["1", "2", "3"], ["7", "8", "9"]
ROUNDS = [dict(start=100, end=3000, winner=2), dict(start=3100, end=8000, winner=3), dict(start=8100, end=12000, winner=2)]


def side(sid, t):            # my team: T in rounds 1-2, CT in round 3
    mine = sid in MINE
    return (2 if mine else 3) if t < 8100 else (3 if mine else 2)


def where(sid, t):
    """Scripted positions."""
    if t < 3100:                                            # R1: Ts run to A, plant 0:19
        if sid in MINE:
            f = min(1, max(0, (t - 100) / (800 - 100)))     # running (~230 u/s)
            return START[0] + f * (A[0] - START[0]), START[1] + f * (A[1] - START[1])
        return (B if sid == "9" else A)[0], 300.0
    if t < 8100:                                            # R2: Ts walk to B, arrive at 1:05
        if sid in MINE:
            f = min(1, max(0, (t - 3100) / (3100 + 65 * 64 - 3100)))
            return START[0] + f * (B[0] - START[0]), START[1] + f * (B[1] - START[1])
        return B[0], 300.0
    if sid in MINE:                                         # R3: my team CT, 1 holds A, others at B
        return A if sid == "1" else (B[0], 200.0)
    f = min(1, max(0, (t - 8100) / (9000 - 8100)))          # enemies hit A at 9000
    return START[0] + f * (A[0] - START[0]), START[1] + f * (A[1] - START[1])


def build():
    rows = []
    dead = {("2", 7400): None, ("1", 9050): None}
    for t in range(100, 12000, 32):
        for sid in MINE + OPP:
            x, y = where(sid, t)
            alive = not any(s == sid and t >= dt and (dt < 8100) == (t < 8100) for (s, dt) in dead)
            rows.append(dict(tick=t, steamid=sid, X=x, Y=y, is_alive=alive, team_num=side(sid, t), equip=4500.0))
    ticks = pd.DataFrame(rows)
    deaths = pd.DataFrame([dict(tick=7400, attacker="8", victim="2", weapon="ak47"),
                           dict(tick=9050, attacker="7", victim="1", weapon="ak47")])
    def callout(x, y):                                      # what the game's place names would say
        return "BombsiteA" if np.hypot(x - A[0], y - A[1]) < 500 else "BombsiteB" if np.hypot(x - B[0], y - B[1]) < 500 else "Mid"
    tr = ticks[(ticks["tick"] - 100) % 64 == 0]
    place = pd.DataFrame(dict(tick=tr["tick"], steamid=tr["steamid"], place=[callout(x, y) for x, y in zip(tr["X"], tr["Y"])]))
    nades = pd.DataFrame([dict(tick=5800, steamid="2", kind=k, x=B[0] + 100, y=0.0) for k in ("smoke", "smoke", "flash")])
    events = dict(place_track=place, grenades=nades,
                  bomb_planted=pd.DataFrame([dict(tick=1300, steamid="1"), dict(tick=9100, steamid="7")]),
                  bomb_defused=pd.DataFrame(columns=["tick"]),
                  bomb_exploded=pd.DataFrame([dict(tick=2900), dict(tick=11900)]))
    return ticks, deaths, events


def test_tactics():
    ticks, deaths, events = build()
    assert set(tactics.site_centres(ticks, events)) == {"A", "B"}
    tac = tactics.analyse(ticks, deaths, events, ROUNDS, "1", side, MINE, {"1": "me", "2": "mate"}, 64, "de_mirage")
    r1, r2, r3 = tac["rounds"]
    assert (r1["side"], r1["style"], r1["site"], r1["result"]) == ("T", "rush", "A", "planted, won")
    assert (r2["style"], r2["site"], r2["util"], r2["won"]) == ("execute", "B", 3, False)
    assert r1["buy"] == "full"
    assert (r3["side"], r3["site"], r3["result"]) == ("CT", "A", "lost the site")
    me = tac["players"]["1"]
    assert me["hold"] == {"A": dict(n=1, held=0)}
    assert me["post"] == dict(n=1, won=1)
    assert me["costs"]["hold:died first"] == 1 and me["costs"]["hold:died untraded"] == 1
    s = tac["summary"]
    assert s["t_plans"] == {"rush A": dict(n=1, w=1), "execute B": dict(n=1, w=0)} and s["post_plant"] == dict(n=1, w=1)
    # same walk into B without utility = contact play
    events["grenades"] = events["grenades"].iloc[0:0]
    events.pop("grenade_paths", None)
    tac = tactics.analyse(ticks, deaths, events, ROUNDS, "1", side, MINE, {}, 64, "de_mirage")
    assert tac["rounds"][1]["style"] == "contact"


def test_best_spots_and_setup():
    deaths = pd.DataFrame([dict(tick=t, attacker="1", victim="7") for t in (9000, 9100)]
                          + [dict(tick=9200, attacker="8", victim="2")])
    pt = pd.DataFrame([dict(tick=8999, steamid="1", place="Jungle"), dict(tick=8999, steamid="2", place="Jungle")])
    sp = tactics.best_spots({}, deaths, ROUNDS, side, MINE, pt)
    assert sp["1"]["CT"][0] == ("Jungle", 2, 0) and sp["2"]["CT"][0] == ("Jungle", 0, 1)
    assert tactics.suggest_setup(sp, {"1": "me"}) == [("me", "Jungle", 2, 0)]


def test_pro_aggregate():
    from tactics import pro
    ticks, deaths, events = build()
    tac = tactics.analyse(ticks, deaths, events, ROUNDS, "1", side, MINE, {}, 64, "de_mirage")
    keep = ("winner", "style", "site", "hit_s", "util", "planted", "plant_site", "setup", "stack", "alive_at_plant",
            "post_spots", "ct_spots", "nades", "defused", "exploded")
    rows = [{k: r.get(k) for k in keep} for r in tac["rounds"]]
    rows[1]["nades"] = [["T", "smoke", "Palace", "CT", rows[1]["hit_s"] - 5, "2", 0]] * 2
    pb = pro.aggregate([dict(map="de_mirage", demo="x", sites=["A", "B"], rounds=rows)] * 2)["de_mirage"]
    assert pb["demos"] == 2 and pb["plans"]["rush A"] == [4, 4]      # R1 and R3 (the other team on T)
    assert pb["exec_nades"]["B|smoke|Palace|CT"] == [4, 0]
    html = pro.summary_html(pb)
    assert "Palace → CT" in html and "rush A" in html


def test_fights_and_learn_list():
    from tactics import fights
    rows = [dict(round=1, side="T", start=0, won=False, buy=None, style="rush", site="A", setup={}, nades=[]),
            dict(round=2, side="T", start=1000, won=True, buy="full", style="execute", site="B", setup={},
                 nades=[("T", "flash", "Jungle", "Connector", 5.0, "1", 1)] * 2),
            dict(round=3, side="T", start=2000, won=False, buy="full", style="rush", site="A", setup={}, nades=[])]
    deaths = pd.DataFrame([dict(tick=100, attacker="8", victim="1"),       # dry death to Connector
                           dict(tick=1500, attacker="1", victim="8"),      # flashed-for kill
                           dict(tick=2100, attacker="8", victim="2")])     # dry death to Connector again
    places = pd.DataFrame([dict(tick=t - 1, steamid=s, place=p) for t in (100, 1500, 2100)
                           for s, p in (("1", "Jungle"), ("2", "Jungle"), ("8", "Connector"))])
    blind = pd.DataFrame([dict(tick=1450, attacker="2", victim="8", duration=2.0)])
    team = lambda sid, t: 2 if sid in ("1", "2") else 3
    ds = fights.duels(dict(places=places, player_blind=blind), deaths, rows, team, ["1", "2"], 64)
    assert [(d["res"], d["sup"], d["en"], d["buy"]) for d in ds] == [("d", None, "Connector", "pistol"),
                                                                      ("k", "flash", "Connector", "full"),
                                                                      ("d", None, "Connector", "full")]
    st = fights.fight_stats(ds)
    assert st["sup"]["flash"] == [1, 1] and st["sup"]["dry"] == [2, 0]
    m = {}
    fights.pro_aggregate(m, "pro.dem", [dict(side="T", kind="flash", frm="Jungle", to="Connector", tick=500,
                                             blinded=["Connector", "Connector"], won=True)] * 3
                         + [dict(side="T", kind="smoke", frm="Top Mid", to="Connector", tick=600, blinded=[], won=True)] * 2)
    items = fights.learn_list(st, m, fights.own_throws(rows, ["1"]))
    assert items[0]["en"] == "Connector" and items[0]["flash"]["frm"] == "Jungle" and items[0]["flash"]["known"]
    assert items[0]["smoke"]["frm"] == "Top Mid" and not items[0]["smoke"]["known"]
    bp = fights.buy_plays(rows, ds)
    assert bp["pistol"]["T"]["n"] == 1 and bp["full"]["T"]["k"] == 1


def test_place_grid_skips_missing_positions():
    ticks = pd.DataFrame([dict(tick=1, steamid="1", X=100.0, Y=100.0), dict(tick=1, steamid="2", X=np.nan, Y=np.nan)])
    track = pd.DataFrame([dict(tick=1, steamid="1", place="LongA"), dict(tick=1, steamid="2", place="Mid")])
    g = tactics.PlaceGrid(ticks, track)
    assert g(100.0, 100.0) == "Long A" and len(g.cells) == 1


def test_stacked_sites_and_callouts():
    from tactics.rounds import callout, _near, site_centres
    assert callout("TopofMid") == "Top of Mid" and callout("BackofB") == "Back of B" and callout("Roof") == "Roof"
    # Nuke-like: B right under A
    rows = [dict(tick=t, steamid=s, X=0.0, Y=0.0 if s == "a" else 200.0, Z=-400.0 if s == "a" else -760.0)
            for t in range(0, 640, 64) for s in ("a", "b")]
    ticks = pd.DataFrame(rows)
    track = pd.DataFrame(dict(tick=ticks["tick"], steamid=ticks["steamid"],
                              place=["BombsiteA" if s == "a" else "BombsiteB" for s in ticks["steamid"]]))
    c = site_centres(ticks, dict(place_track=track))
    assert len(c["A"]) == 3 and abs(c["B"][2] + 760) < 1
    one = pd.DataFrame([dict(X=50.0, Y=50.0, Z=-760.0)])
    assert not _near(one, c["A"]).any() and _near(one, c["B"]).all()
    g = tactics.PlaceGrid(ticks, track)
    assert g(0.0, 0.0, -400.0) == "A site" and g(0.0, 200.0, -760.0) == "B site"


def test_flash_blind_window():
    from tactics.rounds import grenade_list, PlaceGrid
    gp = pd.DataFrame([dict(eid=1, tick=t, x=0.0, y=0.0, z=0.0, steamid="1", kind="flash") for t in (100, 140, 180)])
    events = dict(grenade_paths=gp, grenades=pd.DataFrame([dict(tick=200, steamid="1", kind="flash", x=0.0, y=0.0)]),
                  player_blind=pd.DataFrame([dict(tick=200, attacker="1", victim="7", duration=2.5)]))
    team = lambda sid, t: 2 if sid == "1" else 3
    gl = grenade_list(events, PlaceGrid(pd.DataFrame(columns=["tick", "steamid", "X", "Y"]), None), team,
                      [dict(start=0, end=1000)], 64)
    assert gl[1][0][6] == 1          # path ends at 180, the flash went off at 200


def test_pro_main_keeps_deleted_demos(tmp_path, monkeypatch):
    import json
    from tactics import pro
    monkeypatch.chdir(tmp_path)
    (tmp_path / "proDemo").mkdir()
    (tmp_path / "cache" / "pro").mkdir(parents=True)
    ex = dict(v=pro.VERSION, map="de_mirage", demo="old.dem", sites=["A", "B"],
              rounds=[dict(winner="T", style="rush", site="A", planted=False)], nades=[])
    (tmp_path / "cache" / "pro" / "old.json").write_text(json.dumps(ex))
    assert pro.main([]) == 0
    assert json.loads((tmp_path / "proDemo" / "pro_playbook.json").read_text())["de_mirage"]["demos"] == 1
    assert pro.main(["--only-present"]) == 1


def test_advice_specific():
    from tactics.advice import advise
    row = lambda r, side, **k: dict(dict(round=r, side=side, won=False, buy="full", style="rush", site="B", hit_s=20, util=0,
                                         result="lost the site", setup={"A": 3, "B": 1}, opening="lost", planted=True,
                                         plant_site="B", alive_at_plant={"T": 3, "CT": 2}, post_spots=[], stack=None), **k)
    rows = [row(r, "CT") for r in (3, 5, 8)] + [row(2, "CT", won=True, result="held the hit")]
    players = {"1": dict(hold={"B": dict(n=3, held=0)}, retake=dict(n=0, won=0), post=dict(n=0, won=0),
                         costs={"hold:died first": 2}, cost_rounds={"hold:died first": [3, 5]})}
    duels = [dict(r=r, sid="1", res="d", me="B site", en="Banana", sup=None, first=True) for r in (3, 5, 8)]
    pro = dict(smoke_to={"CT|Banana": {"CT Spawn|Banana": [35, 23, "x.dem", 1000]}}, ct_setups={"2 A · 3 B": [29, 16]})
    adv = advise(rows, players, duels, {"1": "Rook"}, "de_inferno", pro, ["1"])
    item = next(x for x in adv["fix"] if x["title"].startswith("CT: B fell"))
    assert "R3" in item["ev"] and "1 on B" in item["ev"]
    assert any("Banana (3)" in w for w in item["why"]) and any("0–1 players" in w for w in item["why"])
    assert item["who"] == ["Rook: first 2×"]
    assert any("smoke Banana from CT Spawn" in f for f in item["fix"]) and any("2 A · 3 B" in f for f in item["fix"])
    assert any(x["title"].startswith("CT: lost 3 rounds to rushes") for x in adv["fix"])
