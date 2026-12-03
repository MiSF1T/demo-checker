"""Who queued together, from Valve's own match data, IF it is there.

Checked on a real CS2 Premier match (Nov 2026): the .dem.info reservation holds only account_ids
(field 1) and game_type (field 2), no party_ids, so this currently finds nothing for CS2 and the
squad falls back to your saved list + match-history guess. Kept so party ids are used
automatically if Valve (re)adds them.

The .dem file itself has no party information, but Valve's match record does:
CDataGCCStrike15_v2_MatchInfo (the match730_*.dem.info file CS2 saves next to a demo, and what
the Steam match-history lookup returns) holds round stats whose `reservation` lists every
player's account id with a parallel list of party ids. Players sharing a party id queued together.

  MatchInfo:      matchid=1, matchtime=2, watchablematchinfo=3, roundstats_legacy=4, roundstatsall=5
  RoundStats:     reservationid=1, reservation=2, ...
  GC2ServerReserve: account_ids=1, ..., party_ids=8

Sources, in order: <demo>.parties.json (written by get_latest.py) then <demo>.dem.info.
"""
from __future__ import annotations

import json
from pathlib import Path

STEAM64 = 76561197960265728

from match_time import _varint  # noqa: E402  (shared protobuf varint reader)


def _fields(b: bytes):
    """Yield (field, wiretype, value) of one protobuf message; length-delimited values as bytes."""
    i = 0
    while i < len(b):
        key, i = _varint(b, i)
        f, wt = key >> 3, key & 7
        if wt == 0:
            v, i = _varint(b, i)
        elif wt == 1:
            v, i = b[i:i + 8], i + 8
        elif wt == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        elif wt == 5:
            v, i = b[i:i + 4], i + 4
        else:
            raise ValueError("unsupported wire type")
        yield f, wt, v


def _uints(wt, v) -> list[int]:
    """A repeated uint32 field, packed or not."""
    if wt == 0:
        return [v]
    out, i = [], 0
    while i < len(v):
        x, i = _varint(v, i)
        out.append(x)
    return out


def from_reserve(b: bytes) -> dict[str, int]:
    acc, party = [], []
    for f, wt, v in _fields(b):
        if f == 1 and wt in (0, 2):
            acc += _uints(wt, v)
        elif f == 8 and wt in (0, 2):
            party += _uints(wt, v)
    if not acc or len(party) != len(acc):
        return {}
    return {str(STEAM64 + a): p for a, p in zip(acc, party)}


def from_match_info(data: bytes) -> dict[str, int]:
    """steamid64 -> party id, or {} when the record has no party list."""
    try:
        for f, wt, v in _fields(data):
            if f in (4, 5) and wt == 2:
                for g, wt2, r in _fields(v):
                    if g == 2 and wt2 == 2:
                        got = from_reserve(r)
                        if got:
                            return got
    except (ValueError, IndexError):
        pass
    return {}


def for_demo(dem: Path) -> dict[str, int]:
    dem = Path(dem)
    side = dem.with_name(dem.name + ".parties.json")
    if side.exists():
        try:
            return {str(k): int(v) for k, v in json.loads(side.read_text(encoding="utf-8")).items()}
        except Exception:
            pass
    from match_time import info_file
    inf = info_file(dem)
    if inf:
        try:
            return from_match_info(inf.read_bytes())
        except OSError:
            pass
    return {}


def party_of(player: str, parties: dict[str, int]) -> list[str] | None:
    """Your party (steamids, you first), [you] if you queued solo, None if Valve's data is missing."""
    if not parties or str(player) not in parties:
        return None
    pid = parties[str(player)]
    mates = [s for s, p in parties.items() if s != str(player) and pid and p == pid]
    return [str(player)] + mates


def _dump(b: bytes, depth=0, max_depth=3, out=None):
    """Field outline of a protobuf message (numbers, types, sizes) for troubleshooting."""
    out = [] if out is None else out
    try:
        for f, wt, v in _fields(b):
            pad = "  " * depth
            if wt == 2:
                out.append(f"{pad}{f}: {len(v)} bytes")
                if depth < max_depth and len(v) > 2:
                    try:
                        list(_fields(v))
                        _dump(v, depth + 1, max_depth, out)
                    except (ValueError, IndexError):
                        pass
            else:
                out.append(f"{pad}{f}: {v if wt == 0 else v.hex()}")
    except (ValueError, IndexError):
        out.append("  " * depth + "(not a message)")
    return out


if __name__ == "__main__":
    from paths import to_root
    to_root()
    import sys
    if len(sys.argv) < 2:
        print("usage: python parties.py <demo.dem | demo.dem.info>")
        sys.exit(1)
    p = Path(sys.argv[1])
    dem = p if p.suffix == ".dem" else Path(str(p).removesuffix(".info"))
    got = for_demo(dem)
    print("party data:", json.dumps(got, indent=1) if got else "none found")
    from match_time import info_file
    inf = info_file(dem) or (p if p.name.endswith(".info") else None)
    if inf and inf.exists():
        print(f"\nstructure of {inf.name}:")
        print("\n".join(_dump(inf.read_bytes())[:120]))
