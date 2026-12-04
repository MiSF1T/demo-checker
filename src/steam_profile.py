"""Public Steam profile info (name, avatar, location, level) for the report header.

Uses the public profile XML (no key needed). The Steam level comes from the Web API
if config.json has a steam_api_key. Cached in cache/profile_<steamid>.json so it is
fetched at most once a week.
"""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.request
from pathlib import Path

CACHE = Path("cache")
MAX_AGE = 7 * 86400      # re-fetch a profile after a week


def _get(url: str, timeout=10) -> bytes | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "demo-checker"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except Exception:
        return None


def _tag(xml: str, name: str):
    m = re.search(rf"<{name}>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</{name}>", xml, re.S)
    return m.group(1).strip() if m else None


def get_profile(steamid: str, api_key: str | None = None, offline: bool = False) -> dict:
    CACHE.mkdir(exist_ok=True)
    cache = CACHE / f"profile_{steamid}.json"
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if offline or time.time() - data.get("fetched", 0) < MAX_AGE:
            return data
    if offline:
        return {}

    data = {"fetched": time.time()}
    raw = _get(f"https://steamcommunity.com/profiles/{steamid}?xml=1")
    if raw:
        xml = raw.decode("utf-8", errors="ignore")
        data.update(name=_tag(xml, "steamID"), location=_tag(xml, "location"),
                    summary=re.sub(r"<[^>]+>", " ", _tag(xml, "summary") or "").strip()[:160],
                    member_since=_tag(xml, "memberSince"))
        url = _tag(xml, "avatarFull")
        img = _get(url) if url else None
        if img:
            data["avatar"] = "data:image/jpeg;base64," + base64.b64encode(img).decode()
    if api_key:
        lv = _get(f"https://api.steampowered.com/IPlayerService/GetSteamLevel/v1/?key={api_key}&steamid={steamid}")
        try:
            data["level"] = json.loads(lv)["response"]["player_level"]
        except Exception:
            pass
    if len(data) > 1:
        import os
        tmp = cache.with_name(f"{cache.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, cache)
    return data
