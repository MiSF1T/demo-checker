#!/usr/bin/env python3
"""Make a clean copy of the tool to give to someone else.

Leaves out everything personal: your saved player (checker_settings.json), Steam API key
and bot login (config.json), match results, history, share codes, cached profile and demos.
Radar images in maps/ are kept so the other person doesn't have to download them.

  python export_tool.py            -> demo-checker_share.zip next to this folder
"""
import zipfile
from pathlib import Path

from paths import ROOT
SKIP_DIRS = {"results", "cache", "demos", "proDemo", "myDemos", "node_modules", "__pycache__", ".git", ".pytest_cache"}
SKIP_FILES = {"_preview_report.html", "checker_settings.json", "config.json", "history.csv", "history_v2.csv",
              "sharecodes.txt", "demo_urls.jsonl"}
SKIP_SUFFIXES = {".dem", ".bz2", ".part", ".pyc", ".info", ".old"}


def main():
    out = ROOT.parent / "demo-checker_share.zip"
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(ROOT.rglob("*")):
            rel = f.relative_to(ROOT)
            if f.is_dir() or set(rel.parts[:-1]) & SKIP_DIRS or rel.parts[0] in SKIP_DIRS:
                continue
            if f.name in SKIP_FILES or f.suffix in SKIP_SUFFIXES or f.name.endswith(("_duels.csv", ".parties.json")):
                continue
            z.write(f, Path("demo-checker") / rel)
            n += 1
    print(f"{n} files -> {out}")
    print("Personal files left out: settings, config.json, results, history, cache, demos.")


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
