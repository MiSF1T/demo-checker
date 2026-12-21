"""Walkable distance on a map, learned from where players actually walked in your 2D replays.

No nav mesh ships with the demos, so every report of a map adds the cells players stood on (24 u squares,
64 u height bands, segments between samples filled in). Two cells connect when they touch and their heights
are within one band, so walls and floors split the map the way they do in game; a drop (falling 64 u+) is a
one-way link down. Distance = shortest path over those cells (Dijkstra, capped).

Replays made before heights were saved (analysis v8) fall back to one floor (or the lower/upper split on
Nuke and Vertigo).
"""
from __future__ import annotations

import heapq
import json
import math
from pathlib import Path

CELL_U, BAND_U = 24.0, 64.0
VERSION = 1
CAP_U = 4000.0                   # stop searching past this
STEP_DZ = 34                     # height change per sample that still counts as walking (stairs)
SNAP = 3                         # cells to look around when a point isn't on a walked cell


def _scale(replay) -> float:
    radar = replay.get("radar") or {}
    return float(radar.get("scale") or 5.0) * 1024.0 / float(radar.get("width") or 1024)


def _band(p, j):
    h = p.get("h")
    if h:
        return int(math.floor(h[min(j, len(h) - 1)] / BAND_U))
    z = p.get("z")
    if z:
        return -100 if z[min(j, len(z) - 1)] == "1" else 0
    return 0


class Nav:
    def __init__(self, cells=None, drops=None, scale=5.0, has_h=False):
        self.cells = set(map(tuple, cells or []))
        self.drops = {}
        for a, b in drops or []:
            self.drops.setdefault(tuple(a), set()).add(tuple(b))
        self.scale, self.has_h = scale, has_h
        self._xy = {}
        for c in self.cells:
            self._xy.setdefault(c[:2], []).append(c[2])

    # -- building
    def add_replay(self, replay):
        self._xy = {}
        sc = _scale(replay)
        for R in replay.get("rounds") or []:
            for p in R.get("players") or []:
                xs, ys, life = p.get("x") or [], p.get("y") or [], p.get("l") or ""
                h = p.get("h")
                prev, fall_from = None, None
                for j in range(len(xs)):
                    if j < len(life) and life[j] != "1":
                        prev = fall_from = None
                        continue
                    ux, uy = xs[j] * sc, ys[j] * sc
                    uz = h[j] if h and j < len(h) else None
                    cur = (ux, uy, uz, _band(p, j))
                    if prev is not None:
                        dz = 0 if uz is None or prev[2] is None else uz - prev[2]
                        step = math.hypot(ux - prev[0], uy - prev[1])
                        if step > 400:                      # respawn / teleport
                            prev = fall_from = None
                        elif abs(dz) <= STEP_DZ:
                            if fall_from is not None:
                                if fall_from[2] is not None and uz is not None and fall_from[2] - uz >= BAND_U:
                                    self.drops.setdefault(self._cell(*fall_from), set()).add(self._cell(*cur))
                                fall_from = None
                            self._line(prev, cur)
                        elif dz < 0 and fall_from is None:
                            fall_from = prev                # in the air: remember where it left the ground
                    if prev is None or (cur[2] is None or prev[2] is None or abs(cur[2] - prev[2]) <= STEP_DZ):
                        self.cells.add(self._cell(*cur))
                    prev = cur
        self.has_h = self.has_h or any(p.get("h") for R in replay.get("rounds") or [] for p in R.get("players") or [])

    def _cell(self, ux, uy, uz, band):
        return (int(ux // CELL_U), int(uy // CELL_U), band)

    def _line(self, a, b):
        n = max(1, math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / (CELL_U * .5)))
        for k in range(n + 1):
            f = k / n
            z = None if a[2] is None or b[2] is None else a[2] + (b[2] - a[2]) * f
            band = int(math.floor(z / BAND_U)) if z is not None else a[3]
            self.cells.add(self._cell(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, z, band))

    def to_json(self):
        return dict(version=VERSION, scale=self.scale, has_h=self.has_h, cells=sorted(self.cells),
                    drops=[[a, b] for a, bs in self.drops.items() for b in sorted(bs)])

    @classmethod
    def from_json(cls, d):
        return cls(d.get("cells"), d.get("drops"), d.get("scale") or 5.0, bool(d.get("has_h")))

    # -- queries (points in radar pixels, height in units or None)
    def snap(self, p, z=None, band=None):
        if not p or not self.cells:
            return None
        if not self._xy:
            for c in self.cells:
                self._xy.setdefault(c[:2], []).append(c[2])
        cx, cy = int(p[0] * self.scale // CELL_U), int(p[1] * self.scale // CELL_U)
        want = int(math.floor(z / BAND_U)) if (z is not None and self.has_h) else band
        best = None
        for r in range(SNAP + 1):
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) != r:
                        continue
                    for b in self._xy.get((cx + dx, cy + dy), ()):
                        cost = (abs(b - want) * 3 if want is not None else 0) + math.hypot(dx, dy)
                        if best is None or cost < best[0]:
                            best = (cost, (cx + dx, cy + dy, b))
            if best and best[0] <= r + 1:
                break
        return best[1] if best else None

    def dist(self, a, b, za=None, zb=None, band_a=None, band_b=None, cap=CAP_U):
        """Walking distance in units, None if no path within cap (or off the walked cells)."""
        s, t = self.snap(a, za, band_a), self.snap(b, zb, band_b)
        if s is None or t is None:
            return None
        if s == t:
            return 0.0
        tx, ty = t[0], t[1]
        best = {s: 0.0}
        q = [(math.hypot(s[0] - tx, s[1] - ty) * CELL_U, 0.0, s)]
        while q:
            _, g, c = heapq.heappop(q)
            if c == t:
                return g
            if g > best.get(c, 1e18) or g > cap:
                continue
            x, y, z = c
            nb = [((x + dx, y + dy, z + dz), (1.4142 if dx and dy else 1.0) * CELL_U)
                  for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1) if (dx or dy or dz)]
            nb += [(d, math.hypot(d[0] - x, d[1] - y) * CELL_U) for d in self.drops.get(c, ())]
            for n, w in nb:
                if n not in self.cells:
                    continue
                ng = g + w
                if ng < best.get(n, 1e18) and ng <= cap:
                    best[n] = ng
                    heapq.heappush(q, (ng + math.hypot(n[0] - tx, n[1] - ty) * CELL_U, ng, n))
        return None


def results_root(folder: Path) -> Path:
    folder = Path(folder)
    return folder.parent.parent.parent if folder.parent.name == "players" else folder.parent


def for_map(results: Path, mapname: str, current: dict | None = None) -> Nav | None:
    """Nav for a map from every replay of it under results/, cached in cache/nav/ until a report is added."""
    if not mapname:
        return None
    reps = sorted(p for p in Path(results).glob("*/replay.json")
                  if _map_of(p.parent) == mapname)
    stamp = [len(reps), sum(int(p.stat().st_mtime) for p in reps)]
    if (mapname, tuple(stamp)) in _NAVS:
        return _NAVS[(mapname, tuple(stamp))]
    cache = Path("cache") / "nav" / f"{mapname}.json"
    try:
        d = json.loads(cache.read_text(encoding="utf-8"))
        if d.get("version") == VERSION and d.get("stamp") == stamp:
            _NAVS[(mapname, tuple(stamp))] = Nav.from_json(d)
            return _NAVS[(mapname, tuple(stamp))]
    except (OSError, ValueError):
        pass
    nav = None
    withh = []
    for p in reps:
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        hasz = any(q.get("h") for R in (r.get("rounds") or [])[:2] for q in R.get("players") or [])
        withh.append((hasz, r))
    if not withh and current:
        withh = [(any(q.get("h") for R in (current.get("rounds") or [])[:2] for q in R.get("players") or []), current)]
    use = [r for h, r in withh if h] or [r for h, r in withh]   # heights where any replay has them
    for r in use:
        if nav is None:
            nav = Nav(scale=_scale(r))
        nav.add_replay(r)
    if nav is None:
        return None
    _NAVS[(mapname, tuple(stamp))] = nav
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(dict(nav.to_json(), stamp=stamp)), encoding="utf-8")
    except OSError:
        pass
    return nav


_MAPS: dict = {}
_NAVS: dict = {}


def _map_of(folder: Path) -> str | None:
    st = folder / "stats.json"
    try:
        key = (str(st), st.stat().st_mtime)
    except OSError:
        return None
    if key not in _MAPS:
        try:
            _MAPS[key] = json.loads(st.read_text(encoding="utf-8")).get("match", {}).get("map")
        except (OSError, ValueError):
            _MAPS[key] = None
    return _MAPS[key]
