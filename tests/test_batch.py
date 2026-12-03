"""Parallel analysis settings and the squad-analysis switch."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import batch  # noqa: E402


def test_workers():
    assert batch.workers({"workers": 3}, jobs=10) == 3
    assert batch.workers({"workers": 3}, jobs=2) == 2          # never more than there are demos
    assert batch.workers({"workers": 99}) == 16
    assert 1 <= batch.workers({}) <= 4                          # automatic
    assert batch.workers({"workers": "x"}, jobs=1) == 1


def test_squad_switched_off():
    from report_html import render
    from test_stats import build_match
    from analysis import Settings, compute_view, find_duels
    from stats import match_stats
    from test_analysis import P
    ticks, fires, hurts, deaths, events = build_match()
    s = Settings()
    view = compute_view(ticks, P, s)
    duels = find_duels(ticks, fires, hurts, deaths, P, s, view=view)
    m, _ = match_stats(view, duels, ticks, fires, hurts, deaths, events, s)
    m["squad"] = dict(skipped=True)
    assert "Squad analysis is turned off" in render(dict(map="de_test", demo="x.dem"), m, duels)
