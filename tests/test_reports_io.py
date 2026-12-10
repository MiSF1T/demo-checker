"""Reports export/import round trip: adds missing matches, updates older analyses, never removes yours."""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import reports_io  # noqa: E402


def _match(results, name, demo, av=1, extra=""):
    d = results / name
    d.mkdir(parents=True)
    (d / "stats.json").write_text(json.dumps(dict(match=dict(demo=demo, map="de_x", time="2026-12-01T20:00"),
                                                  analysis_version=av, note=extra)))
    (d / "duels.csv").write_text("round_tick\n")
    (d / "report.html").write_text("page")
    return d


def test_round_trip(monkeypatch):
    import rerender
    monkeypatch.setattr(rerender, "rerender_all", lambda results, log=print: (0, 0))
    a = Path(tempfile.mkdtemp()) / "results"
    _match(a, "2026-12-01_2000_de_x", "one.dem", av=2)
    _match(a, "2026-12-02_2000_de_x", "two.dem")
    (a / "2026-12-01_2000_de_x" / "players" / "Rook").mkdir(parents=True)
    (a / "2026-12-01_2000_de_x" / "players" / "Rook" / "stats.json").write_text("{}")
    z = reports_io.export_reports(a.parent / "r.zip", results=a, log=lambda s: None)
    names = zipfile.ZipFile(z).namelist()
    assert "results/2026-12-01_2000_de_x/stats.json" in names and "results/2026-12-01_2000_de_x/players/Rook/stats.json" in names
    assert not any(n.endswith("report.html") for n in names)

    b = Path(tempfile.mkdtemp()) / "results"
    _match(b, "2026-12-01_2000_de_x", "one.dem", av=1, extra="mine")      # older analysis -> updated
    _match(b, "2026-12-02_2000_de_x", "other.dem")                        # same name, other match -> imported beside it
    _match(b, "2026-12-03_2000_de_x", "three.dem")                        # only here -> untouched
    r = reports_io.import_reports(z, results=b, log=lambda s: None)
    assert r == dict(added=1, updated=1, same=0, kept=0)
    assert json.loads((b / "2026-12-01_2000_de_x" / "stats.json").read_text())["analysis_version"] == 2
    assert (b / "2026-12-02_2000_de_x_2" / "stats.json").exists() and (b / "2026-12-03_2000_de_x").exists()
    assert reports_io.import_reports(z, results=b, log=lambda s: None) == dict(added=0, updated=0, same=2, kept=0)


def test_rejects_other_zips():
    z = Path(tempfile.mkdtemp()) / "x.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../evil.txt", "x")
    try:
        reports_io.import_reports(z, results=z.parent / "results", log=lambda s: None)
        raise AssertionError("should refuse")
    except SystemExit:
        pass
