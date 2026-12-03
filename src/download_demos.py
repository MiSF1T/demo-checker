#!/usr/bin/env python3
"""Download and unpack the demos listed in demo_urls.jsonl into demos/.

  python download_demos.py demo_urls.jsonl
Valve keeps match demos only for a limited time, so run this soon after playing.
"""
from __future__ import annotations

import bz2
import json
import shutil
import sys
import urllib.request
from pathlib import Path


def demo_path(rec: dict, out: Path) -> Path:
    # match730_<matchid>_<unix time>_gc.dem: the checker reads the match time from this name
    return out / f"match730_{rec.get('matchid') or 'unknown'}_{int(rec.get('matchtime') or 0)}_gc.dem"


def download(rec: dict, out: Path = Path("demos")) -> Path | None:
    out.mkdir(exist_ok=True)
    url = rec.get("url")
    if not url:
        return None
    dem = demo_path(rec, out)
    if rec.get("parties"):     # who queued together (Valve's match data), read by parties.py
        dem.with_name(dem.name + ".parties.json").write_text(json.dumps(rec["parties"]), encoding="utf-8")
    if dem.exists():
        return dem
    tmp = dem.with_suffix(".dem.bz2.part")
    print(f"downloading {url}")
    try:
        with urllib.request.urlopen(url, timeout=120) as r, tmp.open("wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if total:
                    print(f"\r  {got / 1e6:5.0f} / {total / 1e6:.0f} MB", end="", flush=True)
        print()
    except Exception as e:
        print(f"\n  failed: {e} (Valve may have deleted this demo already)")
        tmp.unlink(missing_ok=True)
        return None
    if url.endswith(".bz2"):
        print("  unpacking ...")
        with bz2.open(tmp, "rb") as fi, dem.open("wb") as fo:
            shutil.copyfileobj(fi, fo, 1 << 20)
        tmp.unlink()
    else:
        tmp.rename(dem)
    print(f"  -> {dem}")
    return dem


def main():
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "demo_urls.jsonl")
    for line in src.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            download(json.loads(line))


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
