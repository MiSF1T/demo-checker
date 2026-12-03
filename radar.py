"""Radar (minimap) image + world->pixel transform for a CS2 map.

Looks in ./maps first (drop in <map>.png and <map>.txt yourself if you like), otherwise
downloads the official radar and overview file once from the cs2-map-icons mirror of
Valve's game files and caches them in ./maps. Returns None if nothing is available;
the report then draws the map outline from player positions instead.
"""
from __future__ import annotations

import base64
import re
import struct
import urllib.request
from pathlib import Path

MIRROR = "https://raw.githubusercontent.com/MurkyYT/cs2-map-icons/main"


def _download(url: str, dest: Path) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            data = r.read()
        if not data:
            return False
        import os
        tmp = dest.with_name(f"{dest.name}.{os.getpid()}.part")    # atomic: parallel analyses may fetch the same map
        tmp.write_bytes(data)
        os.replace(tmp, dest)
        return True
    except Exception:
        return False


def _png_size(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", data[16:24])
    return w, h


def parse_overview(text: str) -> dict:
    def num(key, default=None):
        m = re.search(rf'"?{key}"?\s+"?(-?[\d.]+)"?', text, re.IGNORECASE)
        return float(m.group(1)) if m else default

    out = dict(pos_x=num("pos_x"), pos_y=num("pos_y"), scale=num("scale"), lower_max_z=None)
    m = re.search(r'"lower"\s*(?://[^\n]*)?\s*\{([^}]*)\}', text, re.IGNORECASE)
    if m:
        hi = re.search(r'"?AltitudeMax"?\s+"?(-?[\d.]+)', m.group(1), re.IGNORECASE)
        if hi:
            out["lower_max_z"] = float(hi.group(1))
    return out


def get_radar(map_name: str, cache_dir: str = "maps", allow_download: bool = True):
    if not map_name:
        return None
    cache = Path(cache_dir)
    cache.mkdir(exist_ok=True)
    png, txt = cache / f"{map_name}.png", cache / f"{map_name}.txt"
    lower = cache / f"{map_name}_lower.png"

    if allow_download:
        if not txt.exists():
            _download(f"{MIRROR}/data/radar_info/{map_name}.txt", txt)
        if not png.exists():
            _download(f"{MIRROR}/images/radars/{map_name}_radar_psd.png", png)
    if not (png.exists() and txt.exists()):
        return None

    info = parse_overview(txt.read_text(encoding="utf-8", errors="ignore"))
    if None in (info["pos_x"], info["pos_y"], info["scale"]):
        return None
    data = png.read_bytes()
    size = _png_size(data)
    if not size:
        return None

    out = dict(source="radar", pos_x=info["pos_x"], pos_y=info["pos_y"], scale=info["scale"],
               width=size[0], height=size[1], img="data:image/png;base64," + base64.b64encode(data).decode(),
               lower_img=None, lower_max_z=None)
    if info["lower_max_z"] is not None:
        if allow_download and not lower.exists():
            _download(f"{MIRROR}/images/radars/{map_name}_lower_radar_psd.png", lower)
        if lower.exists():
            out["lower_img"] = "data:image/png;base64," + base64.b64encode(lower.read_bytes()).decode()
            out["lower_max_z"] = info["lower_max_z"]
    return out


def to_pixel(radar: dict, x, y):
    """World X/Y -> radar pixel (overview images are authored at 1024 px)."""
    k = radar["width"] / 1024.0
    return (x - radar["pos_x"]) / radar["scale"] * k, (radar["pos_y"] - y) / radar["scale"] * k
