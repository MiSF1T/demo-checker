import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import plays  # noqa: E402


def _r(n, side, **kw):
    base = dict(n=n, en_side=side, won=None, tick=n * 1000, style=None, site=None, hit_s=None, stack=None, setup=None,
                planted=False, en_buy="full", spots={}, first={}, awp=[], nades=[], saved=0)
    base.update(kw)
    return base


def test_clock():
    assert plays.clock(0) == "1:55" and plays.clock(32) == "1:23"


def test_findings_single_match():
    rs = [_r(i, "T", site="B", hit_s=40, style="default hit", spots={"Opp": "Banana"},
             nades=[dict(kind="molotov", to="Banana", s=8)]) for i in range(1, 6)]
    rs += [_r(i, "CT", stack="A", spots={"Anchor": "Pit"}) for i in range(13, 18)]
    fs = plays.findings([dict(rounds=rs)])
    titles = " | ".join(f["title"] for f in fs)
    assert "They hit B in 5 of 5" in titles and "Opp plays Banana" in titles and "Anchor plays Pit" in titles
    assert "They stack A" in titles and "Same round-start utility" in titles
    f = next(f for f in fs if f["who"] == "Anchor")
    assert f["rounds"][0] == (13, 13000 + plays.SETUP_S * 64)


def test_findings_across_matches_need_a_share():
    many = [dict(rounds=[_r(1, "CT", stack="B")] + [_r(i, "CT") for i in range(2, 13)]) for _ in range(4)]
    assert not any("stack" in f["title"] for f in plays.findings(many, per_player=False, min_rep=4))
