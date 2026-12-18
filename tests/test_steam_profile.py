import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import steam_profile as sp  # noqa: E402


def test_failed_fetch_keeps_old_name(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, "CACHE", tmp_path)
    (tmp_path / "profile_1.json").write_text(json.dumps(dict(name="MiSF1T", avatar="x", fetched=time.time() - 30 * 86400)))
    monkeypatch.setattr(sp, "_get", lambda url, timeout=10: b'{"response":{"player_level":12}}' if "GetSteamLevel" in url else None)
    p = sp.get_profile("1", api_key="k")
    assert p["name"] == "MiSF1T" and p["avatar"] == "x" and p["level"] == 12


def test_web_api_when_xml_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, "CACHE", tmp_path)

    def get(url, timeout=10):
        if "GetPlayerSummaries" in url:
            return json.dumps({"response": {"players": [{"personaname": "MiSF1T", "loccountrycode": "IN"}]}}).encode()
        return None
    monkeypatch.setattr(sp, "_get", get)
    assert sp.get_profile("2", api_key="k")["name"] == "MiSF1T"
