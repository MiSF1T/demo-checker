"""CS2 equipment icons for the buy panel, fetched on demand into cache/icons/.

The icons are Valve's. They are not part of this repo: they're downloaded on your PC from the community
mirror below (extracted from the game files) and cached, like the radar images. Without them the report
falls back to its own simple outlines.
"""
from __future__ import annotations

import base64
import time
import urllib.request
from pathlib import Path

SOURCE = "https://raw.githubusercontent.com/Juknum/counter-strike-icons/main/cs2/panorama/images/icons/{}.svg"
CACHE = Path(__file__).resolve().parents[1] / "cache" / "icons"
RETRY = 86400                     # after a failed download, wait a day before trying that icon again

# weapon_key() of an inventory name -> icon file
WEAPONS = {
    "ak47": "ak47", "m4a4": "m4a1", "m4a1": "m4a1", "m4a1s": "m4a1_silencer", "m4a1silencer": "m4a1_silencer",
    "galilar": "galilar", "famas": "famas", "aug": "aug", "sg553": "sg556", "sg556": "sg556", "awp": "awp",
    "ssg08": "ssg08", "g3sg1": "g3sg1", "scar20": "scar20", "mp9": "mp9", "mac10": "mac10", "mp7": "mp7",
    "mp5sd": "mp5sd", "ump45": "ump45", "p90": "p90", "ppbizon": "bizon", "bizon": "bizon", "nova": "nova",
    "xm1014": "xm1014", "mag7": "mag7", "sawedoff": "sawedoff", "negev": "negev", "m249": "m249",
    "glock18": "glock", "glock": "glock", "usps": "usp_silencer", "uspsilencer": "usp_silencer", "p2000": "p2000",
    "hkp2000": "hkp2000", "p250": "p250", "deserteagle": "deagle", "deagle": "deagle", "fiveseven": "fiveseven",
    "tec9": "tec9", "cz75auto": "cz75a", "cz75a": "cz75a", "dualberettas": "elite", "elite": "elite",
    "r8revolver": "revolver", "revolver": "revolver", "zeusx27": "taser",
}
ROUND = {"elim": "ui_elimination", "bomb": "ui_bomb_icon", "defuse": "ui_defuser_white", "time": "ui_time_exp"}
GEAR = {"kevlar": "kevlar", "helmet": "helmet", "kit": "defuser", "flash": "flashbang", "smoke": "smokegrenade",
        "he": "hegrenade", "molotov": "molotov", "incendiary": "incgrenade", "decoy": "decoy"}


# kill-feed only: what else kills (grenades, bomb, knife)
KILLERS = {"plantedc4": "c4", "c4": "c4", "inferno": "molotov", "molotov": "molotov", "incgrenade": "incgrenade",
           "hegrenade": "hegrenade", "flashbang": "flashbang", "smokegrenade": "smokegrenade", "decoy": "decoy",
           "taser": "taser"}


def icon_file(weapon: str) -> str | None:
    from analysis import weapon_key
    return WEAPONS.get(weapon_key(weapon))


def kill_icon(weapon: str) -> str | None:
    from analysis import weapon_key
    k = weapon_key(weapon or "")
    if "knife" in k or "bayonet" in k or "karambit" in k:
        return "knife"
    k2 = k.replace("_", "")
    return WEAPONS.get(k) or KILLERS.get(k) or WEAPONS.get(k2) or KILLERS.get(k2)


def _get(name: str, allow_download: bool) -> str | None:
    f = CACHE / f"{name}.svg"
    if f.exists():
        return f.read_text(encoding="utf-8")
    miss = CACHE / f"{name}.missing"
    if not allow_download or (miss.exists() and time.time() - miss.stat().st_mtime < RETRY):
        return None
    try:
        path = "ui/" + name[3:] if name.startswith("ui_") else "equipment/" + name
        req = urllib.request.Request(SOURCE.format(path), headers={"User-Agent": "demo-checker"})
        with urllib.request.urlopen(req, timeout=5) as r:
            svg = r.read().decode("utf-8")
        if "<svg" not in svg:
            raise ValueError("not an svg")
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_text(svg, encoding="utf-8")
        return svg
    except Exception:
        try:
            CACHE.mkdir(parents=True, exist_ok=True)
            miss.touch()
        except OSError:
            pass
        return None


def icons_for(replay: dict | None, allow_download: bool = True) -> dict:
    """Icon name -> data URI for every weapon and item in the replay's buy snapshots."""
    if not replay or not replay.get("rounds"):
        return {}
    names = set(GEAR.values()) | set(ROUND.values()) | {"c4"}
    for r in replay.get("rounds") or []:
        for k in r.get("kills") or []:                  # kill feed: weapon icon name on each kill
            n = kill_icon(k.get("w"))
            if n:
                k["wi"] = n
                names.add(n)
        for b in r.get("buy") or []:
            for w in (b.get("gun"), b.get("pistol")):
                n = icon_file(w) if w else None
                if n:
                    names.add(n)
    out = {}
    for n in sorted(names):
        svg = _get(n, allow_download)
        if svg:
            out[n] = "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode()
    return out
