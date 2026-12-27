import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import standouts  # noqa: E402


def test_standouts_need_top_10_percent_and_history():
    hist = [dict(deaths_pr=.7 + i * .005, kast=.6 + i * .01, placement=2.0 + i * .1) for i in range(20)]
    got = standouts.find(dict(deaths_pr=.5, kast=.7, placement=2.9), hist)       # only deaths stand out
    assert [x["key"] for x in got] == ["deaths_pr"] and "your best in 21 matches" in got[0]["text"]
    assert standouts.find(dict(deaths_pr=.5), hist[:5]) == []                # too little history


def test_clean_flashes_only_when_rare():
    common = [dict(mates_blinded=0)] * 8 + [dict(mates_blinded=2)] * 12
    rare = [dict(mates_blinded=0)] * 2 + [dict(mates_blinded=2)] * 18
    assert standouts.find(dict(mates_blinded=0), common) == []
    assert standouts.find(dict(mates_blinded=0), rare)[0]["key"] == "mates_blinded"


def test_short_matches_are_left_out(tmp_path):
    import json
    from pathlib import Path as P
    sb = [dict(me=True, deaths=2, kast=1.0)]
    for i, n in enumerate([7] + [24] * 3):
        f = tmp_path / f"m{i}"
        f.mkdir()
        (f / "stats.json").write_text(json.dumps(dict(player="1", scoreboard=sb, rounds=dict(per_round=[{}] * n))))
    h = standouts.history(tmp_path, None, "1")
    assert len(h) == 3 and all(x["rounds"] == 24 for x in h)
