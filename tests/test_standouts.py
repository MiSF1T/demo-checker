import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import standouts  # noqa: E402


def test_standouts_need_top_10_percent_and_history():
    hist = [dict(deaths_pr=.7 + i * .005, kast=.7, placement=2.8) for i in range(20)]
    got = standouts.find(dict(deaths_pr=.5, kast=.71, placement=2.7), hist)
    assert [x["key"] for x in got] == ["deaths_pr"] and "your best in 21 matches" in got[0]["text"]
    assert standouts.find(dict(deaths_pr=.5), hist[:5]) == []                # too little history


def test_clean_flashes_only_when_rare():
    common = [dict(mates_blinded=0)] * 8 + [dict(mates_blinded=2)] * 12
    rare = [dict(mates_blinded=0)] * 2 + [dict(mates_blinded=2)] * 18
    assert standouts.find(dict(mates_blinded=0), common) == []
    assert standouts.find(dict(mates_blinded=0), rare)[0]["key"] == "mates_blinded"
