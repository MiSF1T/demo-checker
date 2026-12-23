import datetime as dt
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import progress  # noqa: E402


def _f(tmp, name, when):
    p = tmp / name
    p.write_text("<html></html>")
    t = when.timestamp()
    os.utime(p, (t, t))
    return p


def test_legacy_period_from_file_name(tmp_path):
    made = dt.datetime(2026, 12, 23, 21, 0)
    a, b, lab = progress._legacy_period(_f(tmp_path, "progress_2026-12-23_last-week.html", made))
    assert (a, lab) == (made - dt.timedelta(days=7), "last week") and b > made
    a, b, lab = progress._legacy_period(_f(tmp_path, "progress_2026-12-20_01-dec-2026-15-dec-2026.html", made))
    assert (a, b) == (dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 16)) and lab == "01 Dec 2026 – 15 Dec 2026"
    assert progress._legacy_period(_f(tmp_path, "progress_2026-12-23_last-3-days.html", made))[2] == "last 3 days"
    assert progress._legacy_period(_f(tmp_path, "notes.html", made)) is None


def test_stale_without_or_with_old_sidecar(tmp_path):
    d = tmp_path / "_progress"
    d.mkdir()
    p = _f(d, "progress_2026-12-23_last-week.html", dt.datetime(2026, 12, 23))
    assert progress.stale_reports(tmp_path) == [p]
    p.with_suffix(".json").write_text('{"version": %s}' % progress._version())
    assert progress.stale_reports(tmp_path) == []
