"""Zip update: copies the tool's files, never user data or anything outside the folder."""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import updater  # noqa: E402


def fake_zip():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("demo-checker-main/src/new.py", "print('new')")
        z.writestr("demo-checker-main/README.md", "readme v2")
        z.writestr("demo-checker-main/config.json", '{"steam_api_key": "x"}')
        z.writestr("demo-checker-main/results/a/stats.json", "{}")
        z.writestr("demo-checker-main/../../evil.txt", "no")
    return b.getvalue()


def test_zip_update(tmp_path, monkeypatch):
    root = tmp_path / "tool"
    root.mkdir()
    (root / "config.json").write_text("mine")
    (root / "README.md").write_text("readme v1")
    monkeypatch.setattr(updater, "ROOT", root)
    monkeypatch.setattr(updater, "STAMP", root / ".installed_commit")
    monkeypatch.setattr(updater, "_get", lambda url, timeout=8: fake_zip())
    assert updater._update_zip("abc123")
    assert (root / "src" / "new.py").read_text() == "print('new')"
    assert (root / "README.md").read_text() == "readme v2"
    assert (root / "config.json").read_text() == "mine"
    assert not (root / "results").exists() and not (tmp_path / "evil.txt").exists()
    assert (root / ".installed_commit").read_text() == "abc123"


def test_check_unknown_version_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "ROOT", tmp_path)
    monkeypatch.setattr(updater, "STAMP", tmp_path / ".installed_commit")
    monkeypatch.setattr(updater, "CACHE", tmp_path / "cache" / "u.json")
    monkeypatch.setattr(updater, "is_git", lambda: False)
    def boom(url, timeout=8):
        raise OSError("offline")
    monkeypatch.setattr(updater, "_get", boom)
    i = updater.check(force=True)
    assert i["available"] is None and "offline" in i["error"] and i["method"] == "zip"
