"""Guard for the public repository: no real SteamIDs, API keys, auth codes or share codes in tracked files."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", "results", "cache", "demos", "proDemo", "myDemos", "maps"}
PRIVATE = {"config.json", "checker_settings.json", "sharecodes.txt", "demo_urls.jsonl"}
PATTERNS = {
    "SteamID64": re.compile(r"\b7656119\d{10}\b"),
    "Steam Web API key": re.compile(r"\b[0-9A-F]{32}\b"),
    "match history auth code": re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{5}-[A-Z0-9]{4}\b"),
    "share code": re.compile(r"\bCSGO(-[A-Za-z0-9]{5}){5}\b"),
}
ALLOWED = {"76561197960265728",                   # SteamID64 of account id 0: the public conversion offset
           "AAAA-AAAAA-AAAA", "XXXX-XXXXX-XXXX", "CSGO-xxxxx-xxxxx-xxxxx-xxxxx-xxxxx"}


def tracked_files():
    for f in ROOT.rglob("*"):
        rel = f.relative_to(ROOT)
        if f.is_file() and not set(rel.parts) & SKIP_DIRS and f.name not in PRIVATE \
                and f.suffix not in (".png", ".jpg", ".dem", ".bz2", ".zip", ".pyc"):
            yield f


def test_no_secrets_in_repo():
    hits = []
    for f in tracked_files():
        text = f.read_text(encoding="utf-8", errors="ignore")
        for what, rx in PATTERNS.items():
            for m in rx.finditer(text):
                if m.group(0) not in ALLOWED:
                    hits.append(f"{f.relative_to(ROOT)}: {what} {m.group(0)[:6]}…")
    assert not hits, "possible private data:\n" + "\n".join(hits)
