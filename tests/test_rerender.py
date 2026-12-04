"""Reports rebuild from saved data: duels.csv round-trip, replay pulled from an old page, version check."""
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis import Settings, compute_view, find_duels, load_duels  # noqa: E402
from stats import match_stats  # noqa: E402
from report_html import RENDER_VERSION, render, to_json  # noqa: E402
import rerender  # noqa: E402
from test_analysis import P  # noqa: E402
from test_stats import build_match  # noqa: E402


def _folder():
    ticks, fires, hurts, deaths, events = build_match()
    s = Settings()
    view = compute_view(ticks, P, s)
    duels = find_duels(ticks, fires, hurts, deaths, P, s, view=view)
    m, _ = match_stats(view, duels, ticks, fires, hurts, deaths, events, s)
    m["match"] = dict(time="2026-11-29T21:05", map="de_nuke", demo="x.dem")
    f = Path(tempfile.mkdtemp()) / "results" / "2026-11-29_2105_de_nuke"
    f.mkdir(parents=True)
    (f / "stats.json").write_text(to_json(m), encoding="utf-8")
    pd.DataFrame([d.row() for d in duels]).to_csv(f / "duels.csv", index=False)
    return f, m, duels


def test_duels_round_trip():
    f, _, duels = _folder()
    back = load_duels(f / "duels.csv")
    assert [d.row() for d in back] == [d.row() for d in duels]


def test_old_page_migrates():
    f, m, duels = _folder()
    replay = {"rounds": [], "note": "</script> safe"}
    blob = json.dumps(replay).replace("</", "<\\/")
    old = render(dict(map="de_nuke"), m, duels).replace(f'<meta name="dc-render" content="{RENDER_VERSION}">', "")
    old = old.replace("</body>", f'<script id="replay-data" type="application/json">{blob}</script></body>')
    (f / "report.html").write_text(old, encoding="utf-8")
    assert rerender.report_version(f / "report.html") == 0 and rerender.is_stale(f)

    got = rerender.replay_for(f)
    assert got["note"] == "</script> safe" and (f / "replay.json").exists()

    done, failed = rerender.rerender_all(f.parent)
    assert (done, failed) == (1, 0) and not rerender.is_stale(f)
    html = (f / "report.html").read_text(encoding="utf-8")
    assert "29 Nov 2026, 21:05" in html and f'content="{RENDER_VERSION}"' in html
    assert json.loads((f / "replay.json").read_text())["note"] == "</script> safe"
    assert rerender.rerender_all(f.parent) == (0, 0)          # current pages are left alone


def test_squad_mate_folders_found():
    f, _, _ = _folder()
    mate = f / "players" / "mate"
    mate.mkdir(parents=True)
    (mate / "stats.json").write_text("{}")
    assert rerender.folders(f.parent) == [f, mate]


def test_failed_demo_not_new():
    import batch
    import failures
    d = Path(tempfile.mkdtemp())
    failures.FILE = d / "failed.json"
    dem = d / "x.dem"
    dem.write_bytes(b"PBDEMS2 data")
    batch.all_demos = lambda extra=None: [dem]
    batch.RESULTS = d / "results"
    failures.record(dem, SystemExit("Your player (1) is not in this demo. Players: a (2)"))
    r = batch.status()[0]
    assert not r["analysed"] and r["failed"].startswith("Your player")
    dem.write_bytes(b"PBDEMS2 data, downloaded again")         # file changed: try again
    assert batch.status()[0]["failed"] is None
    failures.record(dem, ValueError("x"))
    failures.clear(dem)
    assert batch.status()[0]["failed"] is None
