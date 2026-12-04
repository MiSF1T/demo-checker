"""Demos that could not be analysed, so the app shows why instead of listing them as new forever.

cache/failed.json: demo file name -> reason, time, size. An entry is ignored once the file changes.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "cache" / "failed.json"


def reason(e: BaseException) -> str:
    msg = str(e).strip() or type(e).__name__
    return msg.splitlines()[0][:300]


def _load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(d: dict):
    try:
        FILE.parent.mkdir(exist_ok=True)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        tmp.replace(FILE)
    except OSError:
        pass


def record(dem: Path, e: BaseException):
    d = _load()
    try:
        size = Path(dem).stat().st_size
    except OSError:
        size = None
    d[Path(dem).name] = dict(reason=reason(e), at=time.strftime("%Y-%m-%d %H:%M"), size=size)
    _save(d)


def clear(dem: Path):
    d = _load()
    if d.pop(Path(dem).name, None) is not None:
        _save(d)


def get(dem: Path) -> dict | None:
    """The failure for this exact file (same size), else None."""
    x = _load().get(Path(dem).name)
    if not x:
        return None
    try:
        if x.get("size") is not None and Path(dem).stat().st_size != x["size"]:
            return None
    except OSError:
        return None
    return x
