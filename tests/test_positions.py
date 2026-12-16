import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import positions as P  # noqa: E402


def _replay():
    # me = 0 (CT), mate = 1 (CT), enemy = 2 (T); 8 Hz samples, 64 tick
    n = 400
    pl = lambda i, t, x, y, alive_to=n: dict(i=i, t=t, x=[x] * n, y=[y] * n, a=[0] * n, l="1" * alive_to + "0" * (n - alive_to))
    r = dict(n=1, t0=0, t1=n * 8, end=n * 8, step=8, freeze_end=0,
             players=[pl(0, 3, 100, 100), pl(1, 3, 120, 100), pl(2, 2, 300, 100)],
             kills=[dict(tick=1600, a=0, v=2, ap=[100, 100], vp=[300, 100]), dict(tick=2000, a=2, v=0, ap=[300, 100], vp=[100, 100]),
                    dict(tick=2100, a=1, v=2, ap=[120, 100], vp=[300, 100])],
             nades=[dict(t=1000, k="flash", me=True), dict(t=1900, k="he", me=True)])
    return dict(tickrate=64, radar=dict(pos_x=0, pos_y=0, scale=5.0, width=1024), players=[dict(name="me", me=True), {}, {}], rounds=[r])


def test_grid_and_rounds():
    g = P.place_grid([(100, 100, "B site"), (130, 100, "B site"), (300, 100, "B Doors"), (40, 40, "A site"), (70, 40, "A site")])
    assert P.place_at(g, (102, 103)) == "B site" and P.place_at(g, (900, 900)) is None
    rec = P.rounds(_replay(), g)[0]
    assert rec["side"] == "CT" and rec["place"] == "B site" and rec["kills"] == 1 and rec["died"]
    assert rec["first"]["won"] and rec["first"]["dist"] == 1000 and rec["nades"] == {"flash": 1}
    assert rec["traded"] is True and rec["died_first"] is True
    c = P.site_centres(g)
    assert set(c) == {"A", "B"} and P.area((100, 100), c, 5.0) == "B"


def test_advice():
    base = dict(n=4, survived=.75, died_first=0, traded=.5, fight_won=.75, dist=1500, fight_s=30, util=.75,
                nades=__import__("collections").Counter(molotov=3), moved=.75, centre=[100, 100])
    you = dict(base, survived=.25, dist=600, util=0.0, moved=0.0, died_first=.5, centre=[200, 100])
    tips = " ".join(P.advice(base, you, "Pro", 5.0))
    assert "further back" in tips and "utility" in tips and "Move after a kill" in tips and "first death" in tips
    assert "haven't played" in P.advice(base, None, "Pro", 5.0)[0]
