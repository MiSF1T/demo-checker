import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import progress  # noqa: E402
import sides  # noqa: E402


def test_sides_from_per_round():
    pr = [dict(side="T", won=True), dict(side="T", won=False), dict(side="CT", won=True), dict(side="CT", won=None)]
    assert progress._sides(pr) == dict(t_w=1, t_n=2, ct_w=1, ct_n=1)


def test_sides_card():
    mk = lambda mp, tw, tn, cw, cn: dict(map=mp, m=dict(t_w=tw, t_n=tn, ct_w=cw, ct_n=cn))
    cur = [mk("de_dust2", 3, 12, 8, 12), mk("de_mirage", 5, 12, 6, 12)]
    card = lambda t, b, s=4, sub="": f"<h2>{t}</h2><small>{sub}</small>{b}"
    html = sides.card(cur, [], card)
    assert "33%" in html and "58%" in html and "T side is costing you rounds" in html and "Dust2" in html
    assert sides.card([mk("de_x", 0, 0, 0, 0)], [], card) is None


def test_pro_compare(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    import pro_compare as pc
    (tmp_path / "proDemo").mkdir()
    (tmp_path / "proDemo" / "a.dem").write_bytes(b"x")
    (tmp_path / "secret.dem").write_bytes(b"x")
    assert pc.demo_path("a.dem") and pc.demo_path("../secret.dem") is None and pc.demo_path("a.txt") is None
    line = dict(name="Pro", rating2=1.3, kills=20, deaths=10, adr=95.0, kast=.8, cp=2.0, fb_acc=.4, util=2.0)
    pc._write(pc.CACHE / "a__1.json", dict(name="Pro", demo="a.dem", map="de_dust2", score=[13, 8], line=line))
    assert pc.active() is None
    pc.set_active("a__1.json")
    assert pc.active()["name"] == "Pro" and pc.saved()[0]["file"] == "a__1.json"
    me = dict(player="9", scoreboard=[dict(me=True, name="Me")], rounds=dict(kills=15, deaths=15, adr=70.0, kast=.7),
              rating=dict(rating2=1.0), placement=dict(median_deg=2.0), accuracy=dict(first_bullet_acc=.25))
    f = tmp_path / "r" / "stats.json"
    f.parent.mkdir()
    f.write_text(json.dumps(me))
    cur = [dict(path=f, map="de_dust2", time=dt.datetime(2026, 12, 1))]
    card = lambda t, b, s=4, sub="": f"<h2>{t}</h2>{b}"
    html = pc.tab(cur, card)
    assert "You vs Pro" in html and "You · Dust2" in html and "pc-down" in html and "pc-up" in html
    assert pc.gap(dict(cp=2.0), dict(cp=2.0), "cp", False) == 0
    pc.set_active(None)
    assert pc.tab(cur, card) is None


def test_match_tab(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    import pro_compare as pc
    line = dict(name="Pro", rating2=1.3, kills=20, deaths=10, adr=95.0)
    pc._write(pc.CACHE / "a__1.json", dict(name="Pro", demo="a.dem", map="de_dust2", line=line))
    me = dict(player="9", scoreboard=[dict(me=True, name="Me")], rounds=dict(kills=15, deaths=15, adr=70.0),
              rating=dict(rating2=1.0), match=dict(time="2026-12-01T20:00", map="de_dust2"))
    card = lambda t, b, s=4, sub="": f"<h2>{t}</h2>{b}"
    html = pc.match_tab(dict(map="de_dust2", folder=str(tmp_path)), me, None, card)
    assert "You vs Pro" in html and "this match" in html
    assert pc.match_tab(dict(map="de_mirage", folder=str(tmp_path)), me, None, card) is None
