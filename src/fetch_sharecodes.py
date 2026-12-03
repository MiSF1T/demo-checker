#!/usr/bin/env python3
"""Fetch your new match share codes from the Steam Web API.

Uses ICSGOPlayers_730/GetNextMatchSharingCode, which still serves CS2 matches.
Needs (in config.json, which you should keep private):
  steam_api_key   - https://steamcommunity.com/dev/apikey
  steamid64       - your SteamID64
  auth_code       - "Game Authentication Code" from
                    https://help.steampowered.com/en/wizard/HelpWithGameIssue/?appid=730&issueid=128
  known_code      - any recent match share code (CS2 > Watch > Your Matches > copy share code)

New codes are appended to sharecodes.txt; the last one is saved back to config.json
so the next run only returns newer matches.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.steampowered.com/ICSGOPlayers_730/GetNextMatchSharingCode/v1"


def next_code(key, steamid, auth, known):
    q = urllib.parse.urlencode(dict(key=key, steamid=steamid, steamidkey=auth, knowncode=known))
    try:
        with urllib.request.urlopen(f"{API}?{q}", timeout=20) as r:
            status = r.status
            body = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        if e.code == 403:
            sys.exit("403: API key or authentication code rejected.")
        if e.code == 412:
            sys.exit("412: known_code is not a valid share code for this account.")
        if e.code == 429:
            time.sleep(10)
            return next_code(key, steamid, auth, known)
        raise
    code = body.get("result", {}).get("nextcode")
    if status == 202 or not code or code == "n/a":
        return None
    return code


def fetch_new(cfg_path: Path) -> list[str]:
    """Walk forward from known_code; returns new share codes (oldest first) and saves progress."""
    cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    known = cfg["known_code"]
    found = []
    while True:
        code = next_code(cfg["steam_api_key"], cfg["steamid64"], cfg["auth_code"], known)
        if not code:
            break
        found.append(code)
        known = code
        time.sleep(1.0)
    if found:
        with open("sharecodes.txt", "a", encoding="utf-8") as f:
            f.write("\n".join(found) + "\n")
        cfg["known_code"] = known
        cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return found


def main():
    found = fetch_new(Path(sys.argv[1] if len(sys.argv) > 1 else "config.json"))
    print(f"{len(found)} new match(es)")
    for c in found:
        print(c)


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
