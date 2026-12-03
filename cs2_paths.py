"""Locate CS2 demo files on this machine (Windows registry + Steam library folders)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

CS2_REL = Path("steamapps/common/Counter-Strike Global Offensive/game/csgo")


def steam_roots() -> list[Path]:
    roots: list[Path] = []
    if sys.platform == "win32":
        import winreg
        for hive, key, val in [
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ]:
            try:
                with winreg.OpenKey(hive, key) as k:
                    roots.append(Path(winreg.QueryValueEx(k, val)[0]))
            except OSError:
                pass
        roots += [Path(r"C:\Program Files (x86)\Steam"), Path(r"C:\Program Files\Steam")]
    else:
        roots += [Path.home() / ".steam/steam", Path.home() / ".local/share/Steam",
                  Path.home() / "Library/Application Support/Steam"]
    seen, out = set(), []
    for r in roots:
        key = str(r).lower()
        if key not in seen and r.exists():
            seen.add(key)
            out.append(r)
    return out


def library_folders(root: Path) -> list[Path]:
    libs = [root]
    vdf = root / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        text = vdf.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r'"path"\s+"([^"]+)"', text):
            libs.append(Path(m.group(1).replace("\\\\", "\\")))
    return libs


def cs2_demo_dirs(extra: list[str] | None = None) -> list[Path]:
    dirs: list[Path] = []
    for root in steam_roots():
        for lib in library_folders(root):
            base = lib / CS2_REL
            if base.exists():
                dirs += [base, base / "replays"]
    dirs += [Path(d) for d in (extra or [])]
    seen, out = set(), []
    for d in dirs:
        key = str(d.resolve()).lower() if d.exists() else None
        if key and key not in seen:
            seen.add(key)
            out.append(d)
    return out


DEMOS_DIR = Path("demos")


def unpack_bz2(src: Path, dest_dir: Path = DEMOS_DIR) -> Path | None:
    """Extract a demo downloaded from the Steam match page (.dem.bz2) into the tool's demos folder.
    Skips it if already extracted; returns the .dem path (None if the file isn't a valid demo)."""
    import bz2
    import os
    src = Path(src)
    name = src.name[:-4] if src.name.lower().endswith(".bz2") else src.name
    if not name.lower().endswith(".dem"):
        name += ".dem"
    out = dest_dir / name
    if out.exists() and out.stat().st_size > 0:
        return out
    dest_dir.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".dem.part")
    try:
        with bz2.open(src, "rb") as fi, open(tmp, "wb") as fo:
            while True:
                chunk = fi.read(1 << 20)
                if not chunk:
                    break
                fo.write(chunk)
        with open(tmp, "rb") as f:
            if not f.read(8).startswith(b"PBDEMS2"):
                tmp.unlink(missing_ok=True)
                print(f"  (skipped {src.name}: not a CS2 demo)")
                return None
        tmp.replace(out)
        st = src.stat()
        os.utime(out, (st.st_atime, st.st_mtime))    # keep the download time for date fallbacks / sorting
        print(f"  extracted {src.name} -> {out}")
        return out
    except (OSError, EOFError) as e:
        tmp.unlink(missing_ok=True)
        print(f"  (could not extract {src.name}: {e})")
        return None


def bz2_dirs(extra: list[str] | None = None) -> list[Path]:
    """Where downloaded .dem.bz2 files are looked for: the demo folders plus your Downloads folder."""
    dirs = cs2_demo_dirs(extra)
    dl = Path.home() / "Downloads"
    if dl.exists():
        dirs.append(dl)
    return dirs


def find_demos(extra: list[str] | None = None) -> list[Path]:
    for d in bz2_dirs(extra):
        try:
            for f in d.glob("*.dem.bz2"):
                unpack_bz2(f)
        except OSError:
            pass
    if DEMOS_DIR.exists() and str(DEMOS_DIR.resolve()).lower() not in {str(Path(x).resolve()).lower() for x in (extra or [])}:
        extra = list(extra or []) + [str(DEMOS_DIR.resolve())]
    demos = {}
    for d in cs2_demo_dirs(extra):
        for f in d.glob("*.dem"):
            demos[str(f.resolve()).lower()] = f
    return sorted(demos.values(), key=lambda p: p.stat().st_mtime, reverse=True)
