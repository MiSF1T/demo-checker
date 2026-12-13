#!/usr/bin/env python3
"""Update this tool to the latest version on GitHub, with or without git.

  python src/updater.py --check      # is a newer version out?
  python src/updater.py --update     # get it

With a git clone: `git pull --ff-only` on main (refuses if you changed the code yourself).
Without git (downloaded zip): downloads the latest zip and copies the tool's files over this folder.
Your data is never touched: config.json, checker_settings.json, cache/, results/, demos and reports
aren't in the download, and are skipped even if they were.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from paths import ROOT

REPO = "MiSF1T/demo-checker"
BRANCH = "main"
API = f"https://api.github.com/repos/{REPO}"
ZIP = f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}"
STAMP = ROOT / ".installed_commit"            # which commit a zip install came from (gitignored)
CACHE = ROOT / "cache" / "update_check.json"
CHECK_EVERY = 6 * 3600
KEEP = {"config.json", "checker_settings.json", ".installed_commit", ".env"}   # never overwritten
KEEP_DIRS = {"cache", "results", "demos", "proDemo", "myDemos", "maps", ".git"}


def _get(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "demo-checker-updater", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _git(*args, timeout=60):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)


def is_git() -> bool:
    if not (ROOT / ".git").exists() or not shutil.which("git"):
        return False
    try:
        return _git("rev-parse", "HEAD").returncode == 0
    except Exception:
        return False


def local_commit() -> str | None:
    if is_git():
        r = _git("rev-parse", "HEAD")
        return r.stdout.strip() or None
    try:
        return STAMP.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def check(force: bool = False) -> dict:
    """{available: True/False/None (unknown), local, remote, behind, commits[], method, error}"""
    if not force:
        try:
            c = json.loads(CACHE.read_text(encoding="utf-8"))
            if time.time() - c.get("checked", 0) < CHECK_EVERY and c.get("local") == local_commit():
                return c
        except Exception:
            pass
    out = dict(method="git" if is_git() else "zip", local=local_commit(), checked=time.time())
    if out["method"] == "git":                # ask git itself: works for local commits GitHub doesn't know
        try:
            if _git("fetch", "-q", "origin", BRANCH, timeout=30).returncode == 0:
                rng = f"HEAD..origin/{BRANCH}"
                n = int(_git("rev-list", "--count", rng).stdout.strip() or 0)
                msgs = [l for l in _git("log", "--no-merges", "--format=%s", "-n", "10", rng).stdout.splitlines() if l.strip()]
                rd = _git("log", "-1", "--format=%cs", f"origin/{BRANCH}").stdout.strip()
                out.update(available=n > 0, behind=n, commits=msgs, remote_date=rd,
                           remote=_git("rev-parse", f"origin/{BRANCH}").stdout.strip())
                _save(out)
                return out
        except Exception:
            pass
    try:
        head = json.loads(_get(f"{API}/commits/{BRANCH}"))
        out.update(remote=head["sha"], remote_date=head["commit"]["committer"]["date"][:10])
        if not out["local"]:
            out.update(available=None, behind=None, commits=[])
        elif out["local"] == out["remote"]:
            out.update(available=False, behind=0, commits=[])
        else:
            cmp = json.loads(_get(f"{API}/compare/{out['local']}...{BRANCH}"))
            msgs = [c["commit"]["message"].splitlines()[0] for c in cmp.get("commits") or []
                    if len(c.get("parents") or []) < 2]          # skip merge commits
            out.update(available=cmp.get("ahead_by", 0) > 0, behind=cmp.get("ahead_by", 0), commits=msgs[-10:][::-1])
    except Exception as e:                    # offline, rate-limited, or a commit GitHub doesn't know
        out.update(available=None, error=str(e)[:200])
    _save(out)
    return out


def _save(out):
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(out), encoding="utf-8")
    except OSError:
        pass


def _req_hash():
    try:
        return hashlib.sha1((ROOT / "requirements.txt").read_bytes()).hexdigest()
    except OSError:
        return ""


def _update_git() -> bool:
    br = _git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if br != BRANCH:
        print(f"This folder is on the git branch '{br}', not '{BRANCH}'. Switch with: git checkout {BRANCH}")
        return False
    dirty = [l for l in _git("status", "--porcelain", "--untracked-files=no").stdout.splitlines() if l.strip()]
    if dirty:
        print("You changed some of the tool's files yourself, so the update stops here to keep your changes:")
        for l in dirty[:10]:
            print("   ", l)
        print("Undo them (git checkout -- <file>) or commit them, then update again.")
        return False
    print("Getting the latest version with git…")
    r = _git("pull", "--ff-only", "origin", BRANCH, timeout=300)
    print((r.stdout + r.stderr).strip())
    return r.returncode == 0


def _update_zip(remote_sha: str | None) -> bool:
    print(f"Downloading the latest version from github.com/{REPO} …")
    data = _get(ZIP, timeout=120)
    z = zipfile.ZipFile(io.BytesIO(data))
    root = ROOT.resolve()
    n = 0
    for info in z.infolist():
        parts = Path(info.filename).parts[1:]          # drop the "demo-checker-main/" top folder
        if not parts or info.is_dir():
            continue
        if parts[0] in KEEP_DIRS or (len(parts) == 1 and parts[0] in KEEP):
            continue
        dest = (root / Path(*parts)).resolve()
        if root not in dest.parents:                    # never write outside this folder
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        new = z.read(info)
        if dest.exists() and dest.read_bytes() == new:
            continue
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(new)
        tmp.replace(dest)
        n += 1
    print(f"Updated {n} file(s).")
    if remote_sha:
        STAMP.write_text(remote_sha, encoding="utf-8")
    return True


def update() -> int:
    info = check(force=True)
    if info.get("available") is False:
        print("You already have the latest version.")
        return 0
    if info.get("behind"):
        print(f"{info['behind']} new change(s):")
        for c in info.get("commits") or []:
            print("  •", c)
    before = _req_hash()
    try:
        ok = _update_git() if is_git() else _update_zip(info.get("remote"))
    except Exception as e:
        print(f"Update failed: {e}")
        return 1
    if not ok:
        return 1
    if _req_hash() != before:
        print("Libraries changed: installing them…")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")])
    try:
        CACHE.unlink()
    except OSError:
        pass
    print("\nDone. Close this window and start Demo Checker again to use the new version "
          "(report pages rebuild by themselves; the app tells you if a re-analyse is needed).")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--update", action="store_true")
    a = ap.parse_args()
    if a.check:
        i = check(force=True)
        if i.get("available"):
            print(f"Update available: {i['behind']} new change(s).")
            for c in i.get("commits") or []:
                print("  •", c)
        elif i.get("available") is False:
            print("You have the latest version.")
        else:
            print("Couldn't tell which version this is" + (f" ({i['error']})" if i.get("error") else "")
                  + ". Running --update gets the latest anyway.")
        return 0
    return update()


if __name__ == "__main__":
    sys.exit(main())
