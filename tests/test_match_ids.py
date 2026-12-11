"""One report per match, dates from match IDs for undated demos, per-weapon moving threshold."""
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import match_time as mt  # noqa: E402
from analysis import Settings, accurate_speed  # noqa: E402


def _rep(results, name, demo, time, src, av=1):
    d = results / name
    d.mkdir(parents=True)
    (d / "stats.json").write_text(json.dumps(dict(match=dict(demo=demo, time=time, time_source=src, map="de_x"),
                                                  analysis_version=av)))
    return d


def test_match_id():
    assert mt.match_id("match730_003856809829272125600_1461567130_382.dem") == "003856809829272125600"
    assert mt.match_id("003856809829272125600_1461567130.dem") == "003856809829272125600"
    assert mt.match_id("pro_navi_vs_g2.dem") is None


def test_same_match_twice_keeps_the_dated_one():
    r = Path(tempfile.mkdtemp())
    keep = _rep(r, "2026-11-29_2031_de_x", "match730_003856809829272125600_1_382.dem", "2026-11-29T20:31", "info")
    _rep(r, "2026-12-03_0206_de_x", "003856809829272125600_1.dem", "2026-12-03T02:06", "file")
    assert mt.dedupe_reports(r, verbose=False) == 1
    assert keep.exists() and (r / "_duplicates" / "2026-12-03_0206_de_x").exists()


def test_dates_interpolated_from_match_ids():
    r = Path(tempfile.mkdtemp())
    _rep(r, "2026-11-29_2000_de_x", "000000000000000001000_1.dem", "2026-11-29T20:00", "info")
    _rep(r, "2026-12-01_2000_de_x", "000000000000000003000_1.dem", "2026-12-01T20:00", "info")
    _rep(r, "2026-12-03_0200_de_x", "000000000000000002000_1.dem", "2026-12-03T02:00", "file")   # downloaded later
    assert mt.estimate_dates(r, verbose=False) == 1
    s = json.loads((r / "2026-11-30_2000_de_x" / "stats.json").read_text())
    assert s["match"]["time"] == "2026-11-30T20:00" and s["match"]["time_source"] == "estimated"


def test_never_later_than_download():
    r = Path(tempfile.mkdtemp())
    _rep(r, "a", "000000000000000001000_1.dem", "2026-11-29T20:00", "info")
    _rep(r, "b", "000000000000000002000_1.dem", "2026-11-30T20:00", "info")
    _rep(r, "c", "000000000000000009000_1.dem", "2026-12-01T10:00", "file")       # would extrapolate to 7 Dec
    mt.estimate_dates(r, verbose=False)
    s = json.loads(next(r.glob("*_de_x/stats.json")).read_text()) if list(r.glob("*_de_x")) else None
    assert s and dt.datetime.fromisoformat(s["match"]["time"]) <= dt.datetime(2026, 12, 1, 10, 0)


def test_moving_threshold_per_weapon():
    s = Settings()
    assert round(accurate_speed("weapon_ak47", s), 1) == 73.1
    assert round(accurate_speed("weapon_glock", s), 1) == 81.6
    assert round(accurate_speed("weapon_m4a1_silencer", s), 1) == 76.5
