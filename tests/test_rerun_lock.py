"""A report folder that Windows won't rename (file in use) is copied aside instead of crashing the batch."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import rerun_all  # noqa: E402


def test_locked_folder_is_copied(monkeypatch):
    d = Path(tempfile.mkdtemp()) / "2026-12-10_0014_de_mirage"
    d.mkdir()
    (d / "report.html").write_text("old")

    def locked(self, target):
        raise PermissionError(5, "Access is denied")
    monkeypatch.setattr(Path, "rename", locked)
    monkeypatch.setattr("time.sleep", lambda s: None)
    b = rerun_all.move_aside(d, d.with_name(d.name + ".old"))
    assert (b / "report.html").read_text() == "old" and (d / "report.html").exists()
