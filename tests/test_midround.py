import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import midround  # noqa: E402


def _replay(kills, buy=None, n=3):
    k = 300
    pl = lambda i, t, x, y: dict(i=i, t=t, x=[x] * k, y=[y] * k, l="1" * k)
    R = dict(n=n, t0=0, t1=2400, end=2300, step=8, freeze_end=0, kills=kills, buy=buy or [], nades=[],
             players=[pl(0, 3, 100, 100), pl(1, 3, 120, 100), pl(2, 3, 140, 100),
                      pl(5, 2, 300, 100), pl(6, 2, 320, 100), pl(7, 2, 340, 100)])
    return dict(tickrate=64, radar=dict(scale=5.0, width=1024), players=[dict(me=True)] + [{}] * 7, rounds=[R])


def test_advantage_thrown_and_untraded():
    kills = [dict(tick=300, a=0, v=5, ap=[100, 100], vp=[300, 100]),           # 3v2 up
             dict(tick=600, a=6, v=1, ap=[250, 100], vp=[120, 100]),           # teammate dies next to you, nobody trades
             dict(tick=900, a=6, v=0, ap=[320, 100], vp=[100, 100]),
             dict(tick=1200, a=7, v=2, ap=[340, 100], vp=[140, 100])]
    m = dict(rounds=dict(per_round=[dict(round=3, won=False)]))
    out = midround.analyse(m, _replay(kills))
    kinds = {x["kind"] for x in out["moments"]}
    assert "adv" in kinds and "trade" in kinds
    ind = {x["label"]: x for x in out["indicators"]["meso"]}
    assert ind["Man-advantage rounds won"]["text"] == "0 of 1"
    assert ind["Trades taken when close"]["text"] == "0 of 1"


def test_anti_eco_and_mixed_buy():
    buy = [dict(i=0, eq=5000), dict(i=1, eq=900), dict(i=2, eq=800), dict(i=5, eq=900), dict(i=6, eq=1000), dict(i=7, eq=700)]
    kills = [dict(tick=600, a=5, v=0, ap=[150, 100], vp=[100, 100], w="mp9")]
    m = dict(rounds=dict(per_round=[dict(round=3, won=False)]))
    out = midround.analyse(m, _replay(kills, buy))
    assert out["antieco"] == {600} or out["antieco"] == set()          # team avg must be a full buy for anti-eco
    buy[1]["eq"] = buy[2]["eq"] = 4500
    out = midround.analyse(m, _replay(kills, buy))
    assert 600 in out["antieco"]
    ind = {x["label"]: x for x in out["indicators"]["macro"]}
    assert ind["Anti-eco rounds won"]["text"].startswith("0 of 1")


def test_trade_needs_view_or_reach_and_no_fight_of_your_own():
    kills = [dict(tick=600, a=6, v=1, ap=[600, 100], vp=[120, 100])]                # killer 50 m away
    m = dict(rounds=dict(per_round=[dict(round=3, won=False)]))
    rp = _replay(kills)
    me = rp["rounds"][0]["players"][0]
    ind = lambda o: {x["label"]: x for x in o["indicators"]["meso"]}
    assert "Trades taken when close" not in ind(midround.analyse(m, rp))          # out of reach, no view data
    me["sp"] = [0] * len(me["x"])
    me["sp"][600 // 8] = 1 << 6                                                    # killer in your view
    assert ind(midround.analyse(m, rp))["Trades taken when close"]["text"] == "0 of 1"
    me["sp"][600 // 8] = (1 << 6) | (1 << 7)                                       # another opponent in view too
    assert "Trades taken when close" not in ind(midround.analyse(m, rp))


def test_lead_you_built_is_not_yours_to_have_thrown():
    # you kill 2 (5v3), then die on 20 HP; the round is lost anyway
    kills = [dict(tick=300, a=0, v=5), dict(tick=350, a=0, v=6), dict(tick=600, a=7, v=0)]
    m = dict(rounds=dict(per_round=[dict(round=3, won=False)]))
    rp = _replay(kills)
    rp["rounds"][0]["hp"] = {"0": [[100, 100], [320, 20]]}
    whats = [x["what"] for x in midround.analyse(m, rp)["moments"] if x["kind"] == "adv"]
    assert whats and "gave it back" not in whats[0] and "after your 2 kills" in whats[0] and "20 HP" in whats[0]
