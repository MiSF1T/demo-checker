"""Match dates: .dem.info protobuf, _gc names, file-time fallback, and fixing old reports."""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from match_time import fix_dates, info_matchtime, match_time  # noqa: E402


def varint(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        out.append(b | (0x80 if v else 0))
        if not v:
            return bytes(out)


def info_bytes(matchid, matchtime):
    sub = varint((1 << 3) | 0) + varint(7)                         # nested message junk
    return (varint((1 << 3) | 0) + varint(matchid) + varint((2 << 3) | 0) + varint(matchtime)
            + varint((3 << 3) | 2) + varint(len(sub)) + sub)


def test_all():
    played = int(dt.datetime(2026, 11, 28, 21, 15).timestamp())
    assert info_matchtime(info_bytes(3857006117867487477, played)) == played
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        # Valve-style name whose middle number looks like a 2025 timestamp: must NOT be used
        dem = d / "match730_003857006117867487477_1758981210_383.dem"
        dem.write_bytes(b"x")
        old = dt.datetime(2026, 12, 2, 10, 0).timestamp()
        os.utime(dem, (old, old))
        when, how = match_time(dem)
        assert how == "file" and when.date() == dt.date(2026, 12, 2)
        (d / (dem.name + ".info")).write_bytes(info_bytes(3857006117867487477, played))
        when, how = match_time(dem)
        assert how == "info" and when == dt.datetime.fromtimestamp(played)

        gc = d / f"match730_42_{played}_gc.dem"
        gc.write_bytes(b"x")
        assert match_time(gc) == (dt.datetime.fromtimestamp(played), "gc")

        # an old report dated by download time gets corrected and its folder renamed
        res = d / "results"
        rep = res / "2026-12-02_1000_de_anubis"
        rep.mkdir(parents=True)
        (rep / "stats.json").write_text(json.dumps({"match": {"time": "2026-12-02T10:00", "map": "de_anubis", "demo": dem.name}}))
        assert fix_dates(res, [dem], verbose=False) == 1
        new = res / f"{dt.datetime.fromtimestamp(played):%Y-%m-%d_%H%M}_de_anubis"
        assert new.exists() and not rep.exists()
        s = json.loads((new / "stats.json").read_text())
        assert s["match"]["time_source"] == "info"
        assert fix_dates(res, [dem], verbose=False) == 0               # idempotent


if __name__ == "__main__":
    test_all()
    print("match time tests passed")
