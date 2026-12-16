import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import premier  # noqa: E402


def _m(day, before, after, win):
    return dict(time=dt.datetime(2026, 12, day, 20), map="de_x", m=dict(cs_before=before, cs_rating=after, win=win))


def test_summary_and_card():
    ms = [_m(1, 20000, 20300, 1), _m(2, 20300, 20100, 0), _m(3, 20100, 19800, 0), dict(time=dt.datetime(2026, 12, 4), map="de_x", m={})]
    pts = premier.series(ms)
    assert len(pts) == 3 and pts[1]["delta"] == -200
    s = premier.summary(pts)
    assert (s["start"], s["now"], s["change"], s["peak"], s["low"]) == (20000, 19800, -200, 20300, 19800)
    html = premier.card(ms)
    assert "Premier rating" in html and html.count('class="hit"') == 3 and "20,300" in html and "pr-tier" in html


def test_no_premier():
    assert premier.card([dict(time=dt.datetime(2026, 12, 1), map="de_x", m={})]) is None
