import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import player_report  # noqa: E402
import report_html  # noqa: E402

SB = [dict(steamid="1" * 17, name="Me", team=3, me=True), dict(steamid="2" * 17, name="Mate", team=3, me=False),
      dict(steamid="3" * 17, name="Opp One", team=2, me=False), dict(steamid="4" * 17, name="Opp/One", team=2, me=False)]


def test_report_path_reuses_and_avoids_clashes():
    m = dict(scoreboard=SB, squad=dict(reports={"2" * 17: "players/Mate/report.html"}),
             player_reports={"3" * 17: "players/Opp_One/report.html"})
    assert player_report.report_path(m, "2" * 17) == "players/Mate/report.html"
    assert player_report.report_path(m, "3" * 17) == "players/Opp_One/report.html"
    assert player_report.report_path(m, "4" * 17) == "players/Opp_One_2/report.html"


def test_scoreboard_buttons_only_on_main_page():
    sb = [dict(x, kills=1, deaths=1, assists=0, adr=50.0, kast=.5, impact=1.0, rating2=1.0) for x in SB]
    m = dict(scoreboard=sb, squad=dict(reports={"2" * 17: "players/Mate/report.html"}))
    main = report_html.scoreboard_html(m, main=True)
    assert main.count('class="sb-gen"') == 2 and 'href="players/Mate/report.html"' in main
    assert "sb-gen" not in report_html.scoreboard_html(m)


def test_missing_match_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(player_report, "RESULTS", tmp_path)
    try:
        player_report.main(["--folder", "nope", "--player", "3" * 17])
    except SystemExit as e:
        assert "No such match" in str(e)
    else:
        raise AssertionError
