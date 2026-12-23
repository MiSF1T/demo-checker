#!/usr/bin/env python3
"""Demo Checker: one window for everything (runs in your browser, only on this PC).

  python app.py            # opens http://127.0.0.1:8777
  python app.py --port 9000 --no-browser

Nothing is reachable from other computers: the server listens on 127.0.0.1 only, and
every action needs a per-session token that only the page it served knows.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import mimetypes
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from paths import ROOT, SRC
os.chdir(ROOT)
RESULTS = ROOT / "results"
SETTINGS = ROOT / "checker_settings.json"
CONFIG = ROOT / "config.json"
TOKEN = secrets.token_urlsafe(24)
UPDATE: dict = {}                                   # latest update check (Tools › Demo Checker version)
PY = sys.executable


# ----------------------------------------------------------------------------- background task

class Task:
    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.name = ""
        self.label = ""
        self.text = ""
        self.rc = None
        self.started = 0.0
        self.finished = 0.0

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, name, label, cmd, env_extra=None):
        with self.lock:
            if self.running:
                return False, f"'{self.label}' is still running"
            env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", **(env_extra or {}))
            kw = {}
            if os.name == "nt":
                kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            else:
                kw["start_new_session"] = True
            self.proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, **kw)
            self.name, self.label, self.rc = name, label, None
            self.text = f"$ {label}\n"
            self.started, self.finished = time.time(), 0.0
            threading.Thread(target=self._pump, args=(self.proc,), daemon=True).start()
            return True, ""

    def _pump(self, proc):
        out = proc.stdout
        while True:
            chunk = out.read1(4096) if hasattr(out, "read1") else out.read(1)
            if not chunk:
                break
            s = chunk.decode("utf-8", errors="replace").replace("\r\n", "\n")
            # progress lines that redraw with \r: keep only the latest version of the line
            with self.lock:
                for part in re.split(r"(\r)", s):
                    if part == "\r":
                        cut = self.text.rfind("\n")
                        self.text = self.text[: cut + 1]
                    else:
                        self.text += part
                if len(self.text) > 400_000:
                    self.text = "…\n" + self.text[-300_000:]
        proc.wait()
        with self.lock:
            self.rc = proc.returncode
            self.finished = time.time()
            self.text += f"\n[{'finished' if proc.returncode == 0 else f'stopped (code {proc.returncode})'}]\n"

    def send(self, line, secret=False):
        if self.running and self.proc.stdin:
            try:
                self.proc.stdin.write((line + "\n").encode("utf-8"))
                self.proc.stdin.flush()
                with self.lock:
                    self.text += ("••••" if secret else line) + "\n"
                return True
            except OSError:
                return False
        return False

    def stop(self):
        if not self.running:
            return
        if os.name == "nt":
            subprocess.call(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            import signal
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except OSError:
                self.proc.terminate()

    def info(self, since=0):
        with self.lock:
            return dict(name=self.name, label=self.label, running=self.running, rc=self.rc,
                        text=self.text[since:] if since <= len(self.text) else self.text,
                        reset=since > len(self.text), next=len(self.text), finished=self.finished)


TASK = Task()


# ----------------------------------------------------------------------------- data

def read_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else {}
    except (json.JSONDecodeError, OSError):
        return {}


def write_json(p: Path, d: dict):
    p.write_text(json.dumps(d, indent=2), encoding="utf-8")


def matches_list():
    out = []
    if not RESULTS.exists():
        return out
    items = [(f, f"/results/{f.parent.name}/report.html") for f in RESULTS.glob("*/stats.json") if not f.parent.name.startswith("_")]
    items += [(f, f"/results/{f.name[:-len('_stats.json')]}_report.html") for f in RESULTS.glob("*_stats.json")]
    av = _analysis_version()
    for f, url in items:
        s = read_json(f)
        if not s:
            continue
        mt = s.get("match") or {}
        when = mt.get("time")
        if not when:
            m = re.match(r"(\d{4}-\d{2}-\d{2})_(\d{2})(\d{2})", f.parent.name)
            if m:
                when = f"{m.group(1)}T{m.group(2)}:{m.group(3)}"
        mp = mt.get("map") or (re.match(r"\d{4}-\d{2}-\d{2}_\d{4}_(.+)", f.parent.name) or [None, ""])[1]
        rs = s.get("rounds") or {}
        pr = rs.get("per_round") or []
        won = rs.get("rounds_won", sum(1 for x in pr if x.get("won") is True))
        lost = rs.get("rounds_lost", sum(1 for x in pr if x.get("won") is False))
        rt = (s.get("rating") or {}).get("rating2")
        if rt is None and pr:
            try:
                from rating import ratings
                rt = ratings(pr).get("rating2")
            except Exception:
                pass
        r3 = ((s.get("rating3") or {}).get("me") or {}).get("rating3")
        kind = "3.0≈" if r3 is not None else "2.0≈"
        rt = r3 if r3 is not None else rt
        so = read_json(f.parent / "standout.json") if f.name == "stats.json" else None
        out.append(dict(url=url, time=when or "", time_source=mt.get("time_source", "?"), map=mp or "?", won=won, lost=lost, rating=rt,
                        rating_kind=kind, standout=(so or {}).get("labels") or None,
                        kills=rs.get("kills"), deaths=rs.get("deaths"), adr=rs.get("adr"), hs=s.get("hs_pct"),
                        hes=((s.get("reaction") or {}).get("on_to_shot_ms") or {}).get("median"),
                        freezes=(s.get("reaction") or {}).get("freezes"), player=s.get("player"),
                        outdated=s.get("analysis_version", 1) < av and _demo_exists(f.parent)))
    out.sort(key=lambda x: x["time"], reverse=True)
    return out


def _analysis_version() -> int:
    try:
        from check_demo import ANALYSIS_VERSION
        return ANALYSIS_VERSION
    except Exception:
        return 1


def _demo_exists(folder: Path) -> bool:
    try:
        return Path((folder / "source.txt").read_text(encoding="utf-8").strip()).is_file()
    except OSError:
        return False


RENDER_LOCK = threading.Lock()


def fresh_report(f: Path):
    """Rebuild a report page from its saved data if an older page version made it."""
    if f.name != "report.html":
        return
    try:
        import rerender
        if rerender.is_stale(f.parent):
            if RENDER_LOCK.locked():
                print(f"Opening {f.parent.name}: waiting for the page rebuild to finish...", flush=True)
            with RENDER_LOCK:
                if rerender.is_stale(f.parent):
                    print(f"Rebuilding {f.parent.name} for the current page version...", flush=True)
                    rerender.render_folder(f.parent)
    except Exception as e:
        print(f"(could not rebuild {f.parent.name}: {e})")


def _rerender_stale():
    try:
        import rerender
        from report_html import RENDER_VERSION

        def progress(i, n, f):
            if i == 1:
                print(f"Rebuilding {n} report page(s) for page version {RENDER_VERSION} (new layout or cards). "
                      "Reports open once their page is rebuilt.", flush=True)
            if n >= 5 and (i == n or i % max(1, n // 5) == 0):
                lab = f"{f.parent.parent.name} ({f.name})" if f.parent.name == "players" else f.name
                print(f"  {i}/{n} {lab}", flush=True)

        with RENDER_LOCK:
            done, failed = rerender.rerender_all(RESULTS, log=lambda s: None, progress=progress)
        if done or failed:
            print(f"Done: rebuilt {done} report page(s)" + (f" ({failed} failed)" if failed else "") + ".")
    except Exception as e:
        print(f"(could not rebuild report pages: {e})")
    _rebuild_progress()


def _rebuild_progress(only: Path | None = None):
    """Saved progress reports made by an older page version: rebuild for the same period."""
    try:
        import progress as P
        P.RESULTS = RESULTS
        todo = [only] if only else P.stale_reports(RESULTS)
        todo = [p for p in todo if p in P.stale_reports(RESULTS)]
        if not todo:
            return
        print(f"Rebuilding {len(todo)} saved progress report(s) for the current page version...", flush=True)
        ok = 0
        with RENDER_LOCK:
            for p in todo:
                try:
                    ok += bool(P.rebuild(p))
                except Exception as e:
                    print(f"  (could not rebuild {p.name}: {e})", flush=True)
        print(f"Done: rebuilt {ok} progress report(s).", flush=True)
    except Exception as e:
        print(f"(could not rebuild progress reports: {e})")


def progress_pages():
    d = RESULTS / "_progress"
    if not d.exists():
        return []
    def made(p):                                 # when it was first made (rebuilds keep it)
        return (read_json(p.with_suffix(".json")) or {}).get("made") or p.stat().st_mtime
    return [dict(url=f"/results/_progress/{p.name}", file=p.name, name=p.stem.replace("progress_", "").replace("_", " · "),
                 mtime=made(p)) for p in sorted(d.glob("*.html"), key=made, reverse=True)]


def state():
    import shutil
    settings = read_json(SETTINGS)
    cfg = read_json(CONFIG)
    try:
        from batch import status
        demos = status()
    except Exception as e:
        demos, err = [], str(e)
    else:
        err = ""
    for d in demos:
        d["report_url"] = None
        if d.get("report"):
            try:
                rel = Path(d["report"]).resolve().relative_to(RESULTS.resolve())
                d["report_url"] = "/results/" + urllib.parse.quote(rel.as_posix())
            except ValueError:
                pass
    try:
        from cs2_paths import cs2_demo_dirs
        dirs = [str(d) for d in cs2_demo_dirs(settings.get("demo_dirs", []) + [str(ROOT / "demos")])]
    except Exception:
        dirs = []
    profile = {}
    player = str(settings.get("player") or "")
    if player.isdigit():
        try:
            from steam_profile import get_profile
            key = cfg.get("steam_api_key") if cfg.get("steam_api_key", "").strip() and not cfg.get("steam_api_key", "").startswith("YOUR") else None
            profile = get_profile(player, api_key=key)
        except Exception:
            profile = {}
    if player and not (profile or {}).get("name"):
        profile = dict(profile or {}, name=_name_from_reports(player))
    bot = cfg.get("bot_user") or ""
    return dict(
        settings=dict(player=player, demo_dirs=settings.get("demo_dirs", []), squad=settings.get("squad", []),
                      not_squad=settings.get("not_squad", []), squad_analysis=settings.get("squad_analysis", True),
                      squad_reports=settings.get("squad_reports", True), workers=int(settings.get("workers") or 0),
                      auto_workers=_auto_workers(), mouse_dpi=settings.get("mouse_dpi"), game_sens=settings.get("game_sens"),
                      mouse_history=_mouse_hist(settings)),
        searched_dirs=dirs,
        config=dict(has_api_key=bool(cfg.get("steam_api_key")) and not str(cfg.get("steam_api_key")).startswith("YOUR"),
                    steamid64=cfg.get("steamid64", ""), auth_code=cfg.get("auth_code", ""),
                    known_code=cfg.get("known_code", ""), bot_user=bot, has_bot_pass=bool(cfg.get("bot_pass")),
                    has_login_token=bool(bot) and (ROOT / "cache" / f"steam_login_{bot.lower()}.token").exists()),
        node=shutil.which("node") is not None,
        profile={k: profile.get(k) for k in ("name", "avatar", "location", "level")},
        demos=demos, demo_error=err, matches=(ms := matches_list()), outdated=sum(1 for x in ms if x["outdated"]), analysis_version=_analysis_version(),
        progress=progress_pages(),
        pro=_pro_state(),
        update=dict(UPDATE, check_updates=settings.get("check_updates", True)),
        task=TASK.info(10 ** 12),
    )


def _rerender_maps(maps):
    """Match pages show the pro for their map: rebuild those pages in the background after a change."""
    if not maps:
        return

    def go():
        try:
            import pro_compare as pc
            for mp in maps:
                pc.rerender_map(mp, RESULTS, log=lambda *_: None)
        except Exception:
            pass
    threading.Thread(target=go, daemon=True).start()


def _name_from_reports(sid: str) -> str | None:
    """Your in-game name from the newest report, when the Steam profile can't be fetched."""
    try:
        for f in sorted(RESULTS.glob("*/stats.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]:
            st = read_json(f) or {}
            if str(st.get("player")) != sid:
                continue
            me = next((x for x in st.get("scoreboard") or [] if x.get("me")), None)
            if me and me.get("name"):
                return me["name"]
    except Exception:
        pass
    return None


def _mouse_hist(settings) -> list:
    try:
        import mouse
        return mouse.history(settings)
    except Exception:
        return []


def _pro_state() -> dict:
    try:
        import pro_compare as pc
        act_ = (read_json(SETTINGS).get("pro_compare") or {}).get("file")
        return dict(demos=pc.list_demos(), saved=pc.saved(), active=act_ if act_ and (pc.CACHE / act_).exists() else None)
    except Exception as e:
        return dict(demos=[], saved=[], active=None, error=str(e))


def _auto_workers() -> int:
    try:
        import batch
        return batch.workers({})
    except Exception:
        return 1


def players_in(demo: str):
    from demoparser2 import DemoParser
    p = DemoParser(demo)
    try:
        df = p.parse_player_info()
        team_col = "team_number" if "team_number" in df.columns else ("team_num" if "team_num" in df.columns else None)
    except Exception:
        df = p.parse_ticks(["team_num"]).drop_duplicates("steamid")
        team_col = "team_num"
    rows = []
    for r in df.to_dict("records"):
        team = r.get(team_col) if team_col else None
        if team not in (2, 3):
            continue
        sid = r.get("steamid")
        sid = str(int(sid)) if isinstance(sid, float) else str(sid)
        rows.append(dict(steamid=sid, name=str(r.get("name", "")), team="T" if team == 2 else "CT"))
    return sorted(rows, key=lambda x: (x["team"], x["name"].lower()))


# ----------------------------------------------------------------------------- actions

def act(body: dict):
    a = body.get("action")
    settings = read_json(SETTINGS)
    need_player = a in ("analyse", "analyse_new", "progress", "rerun_all", "download")
    if need_player and not settings.get("player"):
        return False, "Choose your player under Settings first."
    if a == "analyse_new":
        return TASK.start(a, "Analyse all new demos", [PY, "-u", str(SRC / "batch.py"), "--new"])
    if a == "analyse":
        files = [f for f in body.get("files", []) if f.lower().endswith(".dem") and Path(f).exists()]
        if not files:
            return False, "No demo files selected."
        return TASK.start(a, f"Analyse {len(files)} demo(s)", [PY, "-u", str(SRC / "batch.py"), "--files", *files])
    if a == "progress":
        cmd = [PY, "-u", str(SRC / "progress.py"), "--no-open"]
        if body.get("all"):
            cmd.append("--all"); lab = "all time"
        elif body.get("from"):
            cmd += ["--from", body["from"]] + (["--to", body["to"]] if body.get("to") else [])
            lab = f'{body["from"]} – {body.get("to") or "today"}'
        else:
            d = int(body.get("days") or 7); cmd += ["--days", str(d)]; lab = f"last {d} days"
        return TASK.start(a, f"Progress report ({lab})", cmd)
    if a == "download":
        cfg = read_json(CONFIG)
        bot = cfg.get("bot_user") or ""
        token = bot and (ROOT / "cache" / f"steam_login_{bot.lower()}.token").exists()
        pw = body.get("password") or ""
        if not token and not cfg.get("bot_pass") and not pw:
            return False, "First login: enter the Steam password for the lookup account."
        cmd = [PY, "-u", str(SRC / "get_latest.py"), "--no-setup", "--no-open"] + (["--all"] if body.get("all") else [])
        return TASK.start(a, "Download latest match" + ("es" if body.get("all") else ""), cmd,
                          {"STEAM_BOT_PASS": pw} if pw else None)
    if a == "pro_analyse":
        import pro_compare as pc
        dem = pc.demo_path(str(body.get("demo") or ""))
        sid = str(body.get("player") or "").strip()
        if not dem or not re.fullmatch(r"\d{15,20}", sid):
            return False, "Pick a demo in proDemo and one of its players."
        return TASK.start(a, f"Analyse pro: {str(body.get('name') or sid)[:32]}",
                          [PY, "-u", str(SRC / "pro_compare.py"), "--demo", dem.name, "--player", sid])
    if a == "pro_use":
        import pro_compare as pc
        f = str(body.get("file") or "")
        if f and not (pc.CACHE / Path(f).name).exists():
            return False, "That saved pro is gone."
        old = (pc.active() or {}).get("map")
        pc.set_active(f or None)
        new = (pc.active() or {}).get("map")
        _rerender_maps({old, new} - {None, ""})
        return True, ""
    if a == "pro_delete":
        import pro_compare as pc
        f = (pc.CACHE / Path(str(body.get("file") or "")).name).resolve()
        if f.parent == pc.CACHE.resolve() and f.suffix == ".json" and "__" in f.name and f.exists():
            gone = (read_json(f) or {}).get("map")
            f.unlink()
            _rerender_maps({gone} - {None, ""})
            if (read_json(SETTINGS).get("pro_compare") or {}).get("file") == f.name:
                pc.set_active(None)
        return True, ""
    if a == "player_report":
        folder = str(body.get("folder") or "")
        sid = str(body.get("player") or "").strip()
        f = (RESULTS / folder).resolve()
        if f.parent != RESULTS.resolve() or not (f / "stats.json").is_file() or not re.fullmatch(r"\d{15,20}", sid):
            return False, "Unknown match or player."
        if not _demo_exists(f):
            return False, "The demo for this match is gone, so a new player report can't be made."
        name = next((str(x.get("name")) for x in (read_json(f / "stats.json").get("scoreboard") or [])
                     if str(x.get("steamid")) == sid), sid)
        return TASK.start(a, f"Player report: {name[:32]}",
                          [PY, "-u", str(SRC / "player_report.py"), "--folder", f.name, "--player", sid])
    if a == "rerun_all":
        return TASK.start(a, "Re-analyse all demos", [PY, "-u", str(SRC / "rerun_all.py"), "--yes"])
    if a == "export":
        return TASK.start(a, "Export a clean copy", [PY, "-u", str(SRC / "export_tool.py")])
    if a == "export_reports":
        return TASK.start(a, "Back up all reports", [PY, "-u", str(SRC / "reports_io.py"), "export"])
    if a == "delete_progress":
        d = (RESULTS / "_progress").resolve()
        names = body.get("names") or []
        gone = 0
        for n in names if isinstance(names, list) else []:
            f = (d / str(n)).resolve()
            if f.parent == d and f.suffix == ".html" and f.name.startswith("progress_") and f.exists():
                f.unlink()
                f.with_suffix(".json").unlink(missing_ok=True)       # its saved period
                gone += 1
        return True, f"Deleted {gone} progress report(s)."
    if a == "update":
        return TASK.start(a, "Update to the latest version", [PY, "-u", str(SRC / "updater.py"), "--update"])
    if a == "check_update":
        _check_update(force=True)
        if UPDATE.get("available"):
            return True, f"Update available: {UPDATE.get('behind')} new change(s)."
        if UPDATE.get("available") is False:
            return True, "You have the latest version."
        return True, "Couldn't tell which version this is" + (" (no internet?)" if UPDATE.get("error") else "") + \
            ": Update gets the latest anyway."
    if a == "restart":
        if TASK.running:
            return False, f"'{TASK.label}' is still running."
        threading.Timer(0.8, _restart).start()
        return True, "Restarting…"
    if a == "stop":
        TASK.stop()
        return True, ""
    if a == "input":
        return (TASK.send(str(body.get("text", "")), bool(body.get("secret"))), "Nothing is running.")
    if a == "settings":
        s = read_json(SETTINGS)
        if "player" in body:
            s["player"] = str(body["player"]).strip()
        if "demo_dirs" in body:
            s["demo_dirs"] = [d for d in body["demo_dirs"] if d.strip()]
        for k in ("squad", "not_squad"):
            if k in body:
                s[k] = [str(v).strip() for v in body[k] if str(v).strip()]
        for k in ("squad_analysis", "squad_reports", "check_updates"):
            if k in body:
                s[k] = bool(body[k])
        if "game_sens" in body or "mouse_dpi" in body:
            import mouse

            def num(k, lo, hi, cast):
                try:
                    v = float(body.get(k) or 0)
                    return cast(v) if lo <= v <= hi else None
                except (TypeError, ValueError):
                    return None
            when = None
            try:
                when = dt.datetime.fromisoformat(str(body.get("mouse_from") or "")[:16]) if body.get("mouse_from") else None
            except ValueError:
                pass
            mouse.record(s, num("game_sens", 0.01, 20, lambda v: round(v, 4)), num("mouse_dpi", 50, 40000, int), when)
        if "mouse_history" in body and isinstance(body["mouse_history"], list):
            import mouse
            mouse.set_history(s, body["mouse_history"])
        if "workers" in body:
            try:
                s["workers"] = max(0, min(16, int(body["workers"])))   # 0 = automatic
            except (TypeError, ValueError):
                pass
        write_json(SETTINGS, s)
        return True, ""
    if a == "config":
        cfg = read_json(CONFIG)
        for k in ("steam_api_key", "steamid64", "auth_code", "known_code", "bot_user"):
            v = str(body.get(k, "")).strip()
            if v:
                cfg[k] = v
        errs = []
        if cfg.get("steam_api_key") and not re.fullmatch(r"[0-9A-Fa-f]{32}", cfg["steam_api_key"]):
            errs.append("API key should be 32 letters/digits")
        if cfg.get("steamid64") and not re.fullmatch(r"7656\d{13}", cfg["steamid64"]):
            errs.append("SteamID64 should be 17 digits starting with 7656")
        if cfg.get("auth_code") and not re.fullmatch(r"[A-Za-z0-9]{4}-[A-Za-z0-9]{5}-[A-Za-z0-9]{4}", cfg["auth_code"]):
            errs.append("authentication code looks like AAAA-AAAAA-AAAA")
        if cfg.get("known_code") and not re.fullmatch(r"CSGO(-[A-Za-z0-9]{5}){5}", cfg["known_code"]):
            errs.append("share code looks like CSGO-xxxxx-xxxxx-xxxxx-xxxxx-xxxxx")
        if errs:
            return False, "Not saved: " + "; ".join(errs) + "."
        write_json(CONFIG, cfg)
        return True, ""
    if a == "open_folder":
        target = RESULTS if RESULTS.exists() else ROOT
        if body.get("which") == "pro":
            target = ROOT / "proDemo"
            target.mkdir(exist_ok=True)
        try:
            if os.name == "nt":
                os.startfile(str(target))  # noqa
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
            return True, ""
        except Exception as e:
            return False, str(e)
    return False, f"unknown action {a}"


# ----------------------------------------------------------------------------- http

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", headers=None):
        data = body if isinstance(body, bytes) else (json.dumps(body) if not isinstance(body, str) else body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass          # the browser closed or reloaded the tab mid-download: nothing to do

    def _authed(self):
        return secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            from app_ui import page
            return self._send(200, page(TOKEN), "text/html; charset=utf-8")
        if u.path.startswith("/results/"):
            rel = urllib.parse.unquote(u.path[len("/results/"):])
            f = (RESULTS / rel).resolve()
            if RESULTS.resolve() not in f.parents or not f.is_file():
                return self._send(404, "not found", "text/plain")
            fresh_report(f)
            if f.parent.name == "_progress" and f.suffix == ".html":
                _rebuild_progress(f)
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            data = f.read_bytes()
            if f.name == "report.html" and f.parent.parent == RESULTS.resolve():   # match page: scoreboard buttons
                live = json.dumps(dict(token=TOKEN, demo=_demo_exists(f.parent)))
                data = data.replace(b"</head>", f"<script>window.DC_APP={live}</script></head>".encode(), 1)
            if ctype.startswith("text/") or ctype.endswith("json"):
                ctype += "; charset=utf-8"
            return self._send(200, data, ctype, headers={"Cache-Control": "no-store"} if f.suffix == ".html" else None)
        if not u.path.startswith("/api/"):
            return self._send(404, "not found", "text/plain")
        if not self._authed():
            return self._send(403, {"error": "bad token"})
        try:
            if u.path == "/api/state":
                return self._send(200, state())
            if u.path == "/api/log":
                return self._send(200, TASK.info(int(q.get("since", ["0"])[0])))
            if u.path == "/api/players":
                if q.get("pro"):
                    import pro_compare as pc
                    dem = pc.demo_path(q["demo"][0])
                    if not dem:
                        return self._send(404, {"error": "not in proDemo"})
                    return self._send(200, {"players": players_in(str(dem))})
                return self._send(200, {"players": players_in(q["demo"][0])})
            if u.path == "/api/squad_suggest":
                import squad
                s = read_json(SETTINGS)
                player = str(s.get("player") or "")
                if player and not player.isdigit():         # a name: look up the SteamID from any report
                    player = squad.resolve_from_reports(player, RESULTS) or player
                return self._send(200, {"players": squad.suggestions(player, RESULTS, s),
                                        "matches": squad.checked_matches(player, RESULTS), "min": squad.SUGGEST_MIN})
            if u.path == "/api/rerun_preview":
                import rerun_all
                demos = rerun_all.all_demos(read_json(SETTINGS))
                stems = {d.name.split(".dem")[0] for d in demos}
                idx = rerun_all.report_index()
                from check_demo import ANALYSIS_VERSION as av

                def old(paths):
                    for f in paths:
                        try:
                            return json.loads((Path(f) / "stats.json").read_text(encoding="utf-8")).get("analysis_version", 1) < av
                        except Exception:
                            continue
                    return False
                have = [s for s in stems if s in idx]
                lost = [k for k in idx if k not in stems]
                return self._send(200, dict(demos=len(demos), replaced=len(have), new=len(stems) - len(have),
                                            outdated=sum(old(idx[s]) for s in have), kept=len(lost),
                                            kept_outdated=sum(old(idx[k]) for k in lost)))
        except SystemExit as e:
            return self._send(500, {"error": str(e)})
        except Exception as e:
            return self._send(500, {"error": f"{type(e).__name__}: {e}"})
        return self._send(404, {"error": "unknown"})

    def do_POST(self):
        if not self._authed():
            return self._send(403, {"error": "bad token"})
        n = int(self.headers.get("Content-Length") or 0)
        if urllib.parse.urlparse(self.path).path == "/api/import_reports":   # raw zip upload, streamed to disk
            return _import_upload(self, n)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            ok, msg = act(body)
        except Exception as e:
            ok, msg = False, f"{type(e).__name__}: {e}"
        return self._send(200 if ok else 400, {"ok": ok, "error": msg})


def _import_upload(handler, n):
    if n <= 0 or n > 4 * 1024 ** 3:
        return handler._send(400, {"ok": False, "error": "empty or too large"})
    if TASK.running:
        return handler._send(400, {"ok": False, "error": f"'{TASK.label}' is still running"})
    d = ROOT / "cache"
    d.mkdir(exist_ok=True)
    f = d / "import_reports.zip"
    left = n
    with open(f, "wb") as out:
        while left > 0:
            chunk = handler.rfile.read(min(1 << 20, left))
            if not chunk:
                break
            out.write(chunk)
            left -= len(chunk)
    if left:
        return handler._send(400, {"ok": False, "error": "upload interrupted"})
    ok, msg = TASK.start("import_reports", "Import reports", [PY, "-u", str(SRC / "reports_io.py"), "import", str(f)])
    return handler._send(200 if ok else 400, {"ok": ok, "error": msg})


def free_port(start):
    for p in range(start, start + 30):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise SystemExit("no free port")


def _check_update(force=False):
    try:
        import updater
        UPDATE.clear()
        UPDATE.update(updater.check(force=force))
        if UPDATE.get("available"):
            print(f"A newer version of Demo Checker is out ({UPDATE.get('behind')} change(s)): app › Tools › Demo Checker version.", flush=True)
    except Exception as e:
        UPDATE.update(error=str(e))


def _restart():
    """Start a fresh copy of the app (new window on Windows), then quit this one."""
    if os.name == "nt":
        subprocess.Popen(["cmd", "/c", "start", "", str(ROOT / "Demo Checker.bat")], cwd=ROOT)
    else:
        subprocess.Popen([PY, str(SRC / "app.py")], cwd=ROOT, start_new_session=True)
    os._exit(0)


class QuietServer(ThreadingHTTPServer):
    """Don't print a traceback when the browser drops a connection (tab closed or reloaded mid-page)."""
    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8777)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    try:
        from match_time import fix_dates
        n = fix_dates(verbose=False)
        if n:
            print(f"Corrected the match date of {n} report(s).")
    except Exception as e:
        print(f"(could not check match dates: {e})")
    # load the heavy libraries once, here, before any thread does: pandas/numpy imported from two threads
    # at the same time (page rebuild + the browser's first request) can leave them half-initialised
    import app_ui  # noqa: F401
    import rerender  # noqa: F401
    import report_html  # noqa: F401
    threading.Thread(target=_rerender_stale, daemon=True).start()
    if read_json(SETTINGS).get("check_updates", True):
        threading.Thread(target=_check_update, daemon=True).start()
    port = free_port(args.port)
    srv = QuietServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Demo Checker is running at {url}\nKeep this window open while you use it; close it to quit.")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        TASK.stop()


if __name__ == "__main__":
    from paths import to_root
    to_root()
    main()
