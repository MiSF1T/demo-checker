#!/usr/bin/env python3
"""Download your latest Valve matchmaking demo(s) and analyse them.

  python get_latest.py            # newest match only
  python get_latest.py --all      # every new match since the last run
  python get_latest.py --setup    # (re)enter your keys and codes

Steps: Steam Web API (new share codes) -> CS2 Game Coordinator (demo URL, needs a Steam
login) -> download into demos/ -> check_demo.py on each new demo.

First run asks for everything and saves it in config.json (keep that file private):
  Steam Web API key          https://steamcommunity.com/dev/apikey
  Match history auth code    https://help.steampowered.com/en/wizard/HelpWithGameIssue/?appid=730&issueid=128
  A recent match share code  CS2 > Watch > Your Matches > a match > "Copy share code"
  Steam login for the GC     preferably a secondary account; the password can be left out of
                             config.json, then you're asked for it the first time only
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from paths import SRC

CFG = Path("config.json")
URLS = Path("demo_urls.jsonl")
CODE_RE = re.compile(r"^CSGO(-[A-Za-z0-9]{5}){5}$")


def ask(prompt, current=None, check=None, secret=False):
    while True:
        hint = f" [{current[:4]}…]" if current and secret else f" [{current}]" if current else ""
        v = (getpass.getpass if secret else input)(f"{prompt}{hint}: ").strip()
        if not v and current:
            return current
        if v and (check is None or check(v)):
            return v
        print("  that doesn't look right, try again")


def info(*lines):
    print()
    for ln in lines:
        print("  " + ln)


def setup(cfg: dict) -> dict:
    print("\n=== Demo download setup ===")
    print("You need a few things from Steam. Each link below opens the right page; while signed in to Steam,")
    print("copy the value and paste it here (right-click pastes in this window). Saved in config.json, keep it private.")

    info("1/5  STEAM WEB API KEY",
         "Open: https://steamcommunity.com/dev/apikey",
         "If you have no key yet, enter any domain name (e.g. localhost), tick the box and click Register.",
         "Copy the 32-character key.")
    cfg["steam_api_key"] = ask("Steam Web API key", cfg.get("steam_api_key"),
                               lambda v: re.fullmatch(r"[0-9A-Fa-f]{32}", v) is not None, secret=True)

    saved = {}
    try:
        from check_demo import load_settings
        saved = load_settings()
    except Exception:
        pass
    default_id = cfg.get("steamid64") or (saved.get("player") if str(saved.get("player", "")).isdigit() else None)
    info("2/5  YOUR STEAMID64 (17 digits, starts with 7656)",
         "Find it at: https://steamid.io  (paste your Steam profile link there, copy 'steamID64')",
         "If you've already checked a demo, it's filled in for you: just press Enter.")
    cfg["steamid64"] = ask("SteamID64", default_id, lambda v: re.fullmatch(r"7656\d{13}", v) is not None)

    info("3/5  MATCH HISTORY AUTHENTICATION CODE (looks like AAAA-AAAAA-AAAA)",
         "Open: https://help.steampowered.com/en/wizard/HelpWithGameIssue/?appid=730&issueid=128",
         "Under 'Access to Your Match History', click 'Create Authentication Code' and copy it.")
    cfg["auth_code"] = ask("Authentication code", cfg.get("auth_code"),
                           lambda v: re.fullmatch(r"[A-Za-z0-9]{4}-[A-Za-z0-9]{5}-[A-Za-z0-9]{4}", v) is not None)

    info("4/5  SHARE CODE OF YOUR MOST RECENT MATCH (looks like CSGO-xxxxx-xxxxx-xxxxx-xxxxx-xxxxx)",
         "On the same page as step 3 it's shown as 'Your most recently completed match token'.",
         "Or in CS2: Watch > Your Matches > pick the latest match > copy the share code.")
    cfg["known_code"] = ask("Share code", cfg.get("known_code"), lambda v: CODE_RE.match(v) is not None)

    info("5/5  STEAM ACCOUNT FOR THE DEMO LOOKUP",
         "The download link comes from CS2's servers, which need a logged-in Steam account.",
         "Use a secondary account if you have one: logging in with your main account while",
         "you're playing CS2 will kick your game. Enter the account's login name (not the display name).")
    cfg["bot_user"] = ask("Steam login name", cfg.get("bot_user"))
    if input("Save its password in config.json? Otherwise you're asked once at first login. (y/N): ").strip().lower() == "y":
        cfg["bot_pass"] = ask("Password", cfg.get("bot_pass"), secret=True)
    else:
        cfg.pop("bot_pass", None)
    CFG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print("\nSaved config.json. Run scripts/get_latest.bat --setup any time to change these.\n")
    return cfg


def resolved_codes() -> dict:
    out = {}
    if URLS.exists():
        for line in URLS.read_text(encoding="utf-8-sig").splitlines():
            try:
                r = json.loads(line)
                out[r["sharecode"]] = r
            except Exception:
                pass
    return out


def gc_lookup(codes: list[str], cfg: dict) -> bool:
    if not shutil.which("node"):
        print("Node.js is needed for the demo lookup.\n  Install the LTS version from https://nodejs.org/en/download "
              "(default options), then run scripts/get_latest.bat again.")
        return False
    if not (SRC / "node_modules/steam-user").exists() or not (SRC / "node_modules/globaloffensive").exists():
        print("installing steam-user and globaloffensive (one time) ...")
        if subprocess.call("npm install --no-audit --no-fund", shell=True, cwd=SRC) != 0:
            print("npm install failed")
            return False
    Path("cache").mkdir(exist_ok=True)
    tmp = Path("cache/codes_to_lookup.txt")
    tmp.write_text("\n".join(codes), encoding="utf-8")
    env = dict(os.environ, STEAM_BOT_USER=cfg["bot_user"])
    token = Path(f"cache/steam_login_{cfg['bot_user'].lower()}.token")
    if not token.exists():
        env["STEAM_BOT_PASS"] = cfg.get("bot_pass") or os.environ.get("STEAM_BOT_PASS") or getpass.getpass(f"Steam password for {cfg['bot_user']} (first login only): ")
        print("Steam may now ask for a Steam Guard code: check the Steam app on your phone or your email.")
    return subprocess.call(["node", str(SRC / "gc_demo_urls.js"), str(tmp)], env=env) == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="download every new match, not just the newest")
    ap.add_argument("--setup", action="store_true", help="enter keys and codes again")
    ap.add_argument("--no-check", action="store_true", help="only download, don't analyse")
    ap.add_argument("--no-setup", action="store_true", help="never ask for keys (used by the app); stop if any are missing")
    ap.add_argument("--no-open", action="store_true", help="don't open the reports in the browser")
    args = ap.parse_args()

    cfg = json.loads(CFG.read_text(encoding="utf-8-sig")) if CFG.exists() else {}
    need = ("steam_api_key", "steamid64", "auth_code", "known_code", "bot_user")
    missing = any(not cfg.get(k) or str(cfg[k]).startswith(("YOUR", "XXXX", "7656119XXX", "CSGO-xxxxx"))
                         for k in need)
    if missing and args.no_setup:
        print("Steam details are missing: fill them in under Settings > Demo download first.")
        return
    if args.setup or missing:
        cfg = setup(cfg)
    first_code = cfg["known_code"]

    from fetch_sharecodes import fetch_new
    print("checking Steam for new matches ...")
    try:
        new = fetch_new(CFG)
    except SystemExit as e:
        print(f"Steam API: {e}")
        return
    done = resolved_codes()
    # the code you entered at setup is itself a match you may not have downloaded yet
    candidates = [c for c in ([first_code] + new) if c not in done]
    if not candidates:
        print("no new matches since the last download")
        return
    todo = candidates if args.all else candidates[-1:]
    print(f"{len(new)} new match(es) on Steam; looking up {len(todo)} demo(s) ...")
    if not gc_lookup(todo, cfg):
        return

    from download_demos import download
    done = resolved_codes()
    got = []
    for c in todo:
        rec = done.get(c)
        if not rec:
            continue
        p = download(rec)
        if p:
            got.append(p)
    if not got:
        print("nothing downloaded (demos are only kept by Valve for a limited time; run this soon after playing)")
        return
    if not args.no_check:
        if len(got) == 1:
            subprocess.call([sys.executable, "-u", str(SRC / "check_demo.py"), str(got[0])] + (["--no-open"] if args.no_open else []))
        else:                                    # several matches: analyse them in parallel
            import batch
            batch.run([str(p) for p in got])


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
