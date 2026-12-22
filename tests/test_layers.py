import sys
from pathlib import Path
from types import SimpleNamespace as N

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import layers  # noqa: E402


def _replay():
    n = 200
    pl = lambda i, t, x, y: dict(i=i, t=t, x=[x] * n, y=[y] * n, l="1" * n)
    R = dict(n=1, t0=0, t1=1600, end=1500, step=8, freeze_end=0,
             players=[pl(0, 3, 100, 100), pl(1, 3, 500, 500), pl(2, 2, 300, 100), pl(3, 2, 320, 120), pl(4, 2, 340, 140)],
             kills=[dict(tick=400, a=2, v=1), dict(tick=800, a=2, v=0, ap=[300, 100], vp=[100, 100])],
             buy=[dict(i=0, eq=5000, gc="rifle", gun="AK-47")])
    return dict(tickrate=64, radar=dict(scale=5.0, width=1024), players=[dict(me=True), {}, {}, {}, {}], rounds=[R])


def test_save_is_macro():
    m = dict(rounds=dict(per_round=[dict(round=1, won=False)]))
    d = layers.deaths(m, [], _replay())[0]
    assert d["layer"] == "macro" and d["kind"] == "save" and "an AK-47" in d["why"]


def test_dry_peek_and_duel():
    m = dict(rounds=dict(per_round=[dict(round=1, won=True)]))
    duel = N(outcome="died", seen_tick=780, peek="wide swing", peek_support="dry solo", other_enemies_visible=0, peek_flags="", flags="")
    assert layers.deaths(m, [duel], _replay())[0]["kind"] == "dry"
    duel.other_enemies_visible = 2
    assert layers.deaths(m, [duel], _replay())[0]["kind"] == "multi"
    duel.peek = "hold"
    assert layers.deaths(m, [duel], _replay())[0]["kind"] == "duel"


def test_caught_alone_and_card():
    m = dict(rounds=dict(per_round=[dict(round=1, won=True)]))
    d = layers.deaths(m, [], _replay())[0]
    assert d["layer"] == "meso" and d["kind"] == "clutch"          # teammate already dead: last alive
    a = layers.analyse(dict(m, duels=dict(overall=dict(rate=.5, n=10))), [], _replay())
    html = layers.match_card(a, lambda t, b, s=4, sub="": f"<h2>{t}</h2>{b}")
    assert "Micro · Meso · Macro" in html and "Every death" in html


def test_last_alive_is_not_caught_alone():
    rp = _replay()
    R = rp["rounds"][0]
    R["buy"] = [dict(i=0, eq=1200, gc="pistol", gun="Glock-18")]                  # no rifle: not a save call
    R["kills"] = [dict(tick=400, a=2, v=1), dict(tick=500, a=0, v=3),
                  dict(tick=800, a=2, v=0, ap=[300, 100], vp=[100, 100])]          # you die last, 1v2
    m = dict(rounds=dict(per_round=[dict(round=1, won=False)]))
    d = layers.deaths(m, [], rp)[0]
    assert d["kind"] == "clutch" and d["why"].startswith("caught as the last alive vs 2")
