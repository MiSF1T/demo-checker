"""Deleting saved progress pages: only files in results/_progress, nothing else."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import app  # noqa: E402


def test_delete_progress(tmp_path, monkeypatch):
    res = tmp_path / "results"
    (res / "_progress").mkdir(parents=True)
    keep = res / "_progress" / "progress_2026-12-01_all-time.html"
    old = res / "_progress" / "progress_2026-11-01_7-days.html"
    rep = res / "match" / "report.html"
    rep.parent.mkdir()
    for f in (keep, old, rep):
        f.write_text("x")
    monkeypatch.setattr(app, "RESULTS", res)
    ok, msg = app.act({"action": "delete_progress", "names": [old.name, "../match/report.html", "nope.html"]})
    assert ok and "1" in msg
    assert not old.exists() and keep.exists() and rep.exists()
    assert [p["file"] for p in app.progress_pages()] == [keep.name]
