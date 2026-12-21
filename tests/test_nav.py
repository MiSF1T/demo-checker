import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nav  # noqa: E402

SC = 5.0                       # units per radar pixel (scale 5, width 1024)


def _walk(pts, h=None):
    """A player walking through points (units), sampled ~30 u apart."""
    xs, ys, hs = [], [], []
    for (x0, y0, z0), (x1, y1, z1) in zip(pts, pts[1:]):
        n = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) // 30))
        for k in range(n):
            f = k / n
            xs.append((x0 + (x1 - x0) * f) / SC); ys.append((y0 + (y1 - y0) * f) / SC); hs.append(z0 + (z1 - z0) * f)
    xs.append(pts[-1][0] / SC); ys.append(pts[-1][1] / SC); hs.append(pts[-1][2])
    p = dict(i=0, t=2, x=xs, y=ys, l="1" * len(xs))
    if h:
        p["h"] = [round(v) for v in hs]
    return p


def _replay(*players):
    return dict(tickrate=64, radar=dict(scale=5.0, width=1024),
                rounds=[dict(n=1, t0=0, t1=1000, step=8, players=list(players))])


def test_wall_between_corridors():
    # U-shaped route: along y=0, round the end at x=1500, back along y=200; nothing crosses between them
    n = nav.Nav(scale=SC)
    n.add_replay(_replay(_walk([(0, 0, 0), (1500, 0, 0), (1500, 200, 0), (0, 200, 0)], h=True)))
    d = n.dist((0, 0), (0, 200 / SC), 0, 0)
    assert d is not None and d > 2800                     # straight line is 200 u


def test_floors_and_one_way_drop():
    n = nav.Nav(scale=SC)
    up = _walk([(0, 0, 0), (600, 0, 0), (1200, 0, 192), (1200, 300, 192), (0, 300, 192)], h=True)   # ramp up
    n.add_replay(_replay(up))
    assert n.dist((0, 0), (0, 300 / SC), 0, 192) > 1500   # other floor: via the ramp
    # a drop from the upper floor straight down
    fall = dict(i=1, t=2, x=[0, 0, 0, 0, 0], y=[300 / SC, 300 / SC, 250 / SC, 200 / SC, 150 / SC],
                h=[192, 192, 120, 0, 0], l="11111")
    n.add_replay(_replay(fall))
    down, up_ = n.dist((0, 300 / SC), (0, 150 / SC), 192, 0), n.dist((0, 150 / SC), (0, 300 / SC), 0, 192)
    assert down is not None and down < 400 and (up_ is None or up_ > 1500)   # no way back up the drop


def test_old_replays_without_heights():
    n = nav.Nav(scale=SC)
    n.add_replay(_replay(_walk([(0, 0, 0), (1500, 0, 0), (1500, 200, 0), (0, 200, 0)])))
    assert n.dist((0, 0), (0, 200 / SC)) > 2800
