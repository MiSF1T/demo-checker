"""HLTV saved-page import: mock page with per-map tables, hidden CT/T tables, series totals, hidden alt values."""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import hltv_import as H  # noqa: E402


def row(nick, k, d, rating, swing, alt="9.99"):
    return (f'<tr><td class="players"><a href="/player/1{k}{d}/{nick}"><span class="player-nick">{nick}</span></a></td>'
            f'<td class="kd text-center">{k}-{d}</td><td class="adr">80.1</td><td class="kast">72.0%</td>'
            f'<td class="roundSwing">{swing}</td><td class="rating text-center"><span>{rating}</span>'
            f'<span class="hidden">{alt}</span></td></tr>')


def table(players, cls="table totalstats", hidden=False):
    head = '<tr class="header-row"><th>Team</th><th>K-D</th><th>ADR</th><th>KAST</th><th>Swing</th><th>Rating<span>3.0</span></th></tr>'
    return f'<table class="{cls}{" hidden" if hidden else ""}">{head}{"".join(row(*p) for p in players)}</table>'


def test_import():
    m1a = [("m0NESY", 25, 12, 1.42, "+4.10%"), ("NiKo", 20, 15, 1.15, "+1.20%"), ("kyxsan", 14, 16, 0.95, "-0.50%"),
           ("TeSeS", 12, 17, 0.83, "-1.10%"), ("Magisk", 15, 14, 1.01, "+0.30%")]
    m1b = [("device", 18, 17, 1.05, "+0.80%"), ("Ax1Le", 16, 18, 0.92, "-0.40%"), ("sirah", 13, 18, 0.80, "-1.60%"),
           ("rain", 14, 17, 0.88, "-0.90%"), ("poiii", 13, 18, 0.79, "-2.00%")]
    m2a = [("m0NESY", 19, 10, 1.33, "+3.00%"), ("NiKo", 17, 13, 1.12, "+1.00%"), ("kyxsan", 11, 13, 0.97, "+0.10%"),
           ("TeSeS", 15, 12, 1.10, "+0.90%"), ("Magisk", 10, 14, 0.86, "-0.80%")]
    totals = [(n, a[1] + b[1], a[2] + b[2], 1.30, "+3.5%") for n, a, b in zip(["m0NESY", "NiKo", "kyxsan", "TeSeS", "Magisk"], m1a, m2a)]
    page = ("<html><body>"
            '<div id="all-content" class="stats-content">' + table(totals) + "</div>"
            '<div id="111-content" class="stats-content hidden">' + table(m1a) + table(m1b) + table(m1a, "table ctstats", True) + "</div>"
            '<div id="222-content" class="stats-content">' + table(m2a) + table(m1a, "table tstats", True) + "</div>"
            "</body></html>")
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        H.PRO, H.REF = d, d / "hltv_ratings.csv"
        (d / "match.html").write_text(page, encoding="utf-8")
        rows = []
        for demo, team_a, team_b in (("map1.dem", m1a, m1b), ("map2.dem", m2a, [])):
            for i, (n, k, de, *_ ) in enumerate(team_a + team_b):
                k2 = k + (1 if n == "NiKo" else 0)                       # our count is off by one: still matched
                rows.append(dict(demo=demo, map="de_x", steamid=f"{demo}{i}", name=n.lower() + "-", our_kills=k2,
                                 our_deaths=de, hltv_rating="", hltv_swing=""))
        with H.REF.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        # hidden ct/t tables excluded; the hidden per-map container still counts (HLTV hides non-selected maps)
        H.import_pages(verbose=False)
        got = {(r["demo"], r["name"]): (r["hltv_rating"], r["hltv_swing"]) for r in csv.DictReader(H.REF.open(encoding="utf-8"))}
        assert got[("map1.dem", "m0nesy-")] == ("1.42", "+4.10%"), got
        assert got[("map2.dem", "m0nesy-")] == ("1.33", "+3.00%"), got
        assert got[("map1.dem", "niko-")] == ("1.15", "+1.20%")
        assert got[("map1.dem", "poiii-")] == ("0.79", "-2.00%")
        assert all(v[0] for v in got.values()), [k for k, v in got.items() if not v[0]]


if __name__ == "__main__":
    test_import()
    print("hltv import tests passed")


def test_name_fallback_for_kd_mismatch():
    import hltv_import as H
    rows = {"a.dem": [dict(name=n, our_kills=str(k), our_deaths=str(d)) for n, k, d in
                      [("Wicadia", 26, 26), ("XANTARES", 25, 24), ("Jimpphat", 22, 21), ("kyxsan", 20, 23), ("woxic", 17, 26)]],
            "b.dem": [dict(name=n, our_kills="5", our_deaths="5") for n in ("x1", "x2", "x3", "x4", "x5")]}
    hl = [dict(nick=n, kills=k, deaths=d, rating=1.0, swing="") for n, k, d in
          [("Wicadia", 26, 26), ("XANTARES", 25, 24), ("Jimpphat", 19, 21), ("kyxsan", 20, 23), ("woxic", 17, 26)]]
    demo, pairs = H.match_table(hl, rows)
    assert demo == "a.dem" and len(pairs) == 5
    assert any(pl["nick"] == "Jimpphat" and r["name"] == "Jimpphat" for pl, r in pairs)
    # a different name with a far-off K-D is still not taken
    hl[2]["nick"] = "someoneelse"
    demo, pairs = H.match_table(hl, rows)
    assert len(pairs) == 4


if __name__ == "__main__":
    test_name_fallback_for_kd_mismatch()
    print("hltv name fallback test passed")
