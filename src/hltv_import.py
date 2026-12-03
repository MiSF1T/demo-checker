#!/usr/bin/env python3
"""Fill proDemo/hltv_ratings.csv from HLTV match pages you saved from your browser.

  1. Open the match page on hltv.org (e.g. a BO3), press Ctrl+S, save it into the proDemo
     folder ("Webpage, HTML only" is enough). Several pages are fine.
  2. python hltv_import.py      (scripts/rating3_calibrate.bat does this for you)

Each per-map stats table on the page is matched to the right demo and the right player by
K-D (and name), so map names and table order don't matter. Totals tables for the whole
series and the CT/T split tables are ignored automatically.
"""
from __future__ import annotations

import csv
import difflib
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

PRO = Path("proDemo")
REF = PRO / "hltv_ratings.csv"


class Tables(HTMLParser):
    """Collect <table>s: class, rows -> cells -> (visible text, all text, links)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.stack, self.cur, self.row, self.cell = [], [], None, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        own_hidden = "hidden" in (a.get("class") or "").split() or "display:none" in (a.get("style") or "").replace(" ", "")
        if tag not in ("br", "img", "input", "meta", "link", "hr", "source", "wbr"):
            self.stack.append((tag, own_hidden))
        if tag == "table":
            # only the table's own class counts: HLTV hides whole map tabs that aren't selected
            self.cur = dict(cls=a.get("class") or "", hidden=own_hidden, rows=[], depth=len(self.stack))
            self.tables.append(self.cur)
        elif tag == "tr" and self.cur is not None:
            self.row = []
            self.cur["rows"].append(self.row)
        elif tag in ("td", "th") and self.row is not None:
            self.cell = dict(vis=[], all=[], links=[], cls=a.get("class") or "", th=tag == "th")
            self.row.append(self.cell)
        elif tag == "a" and self.cell is not None and a.get("href"):
            self.cell["links"].append(a["href"])

    def handle_endtag(self, tag):
        while self.stack:
            t, _ = self.stack.pop()
            if t == tag:
                break
        if tag in ("td", "th"):
            self.cell = None
        elif tag == "table":
            self.cur, self.row = None, None

    def handle_data(self, data):
        if self.cell is None or not data.strip():
            return
        self.cell["all"].append(data.strip())
        depth = self.cur["depth"] if self.cur else 0
        if not any(h for _, h in self.stack[depth:]):     # hidden inside the table = alternate value
            self.cell["vis"].append(data.strip())


def text(cell, visible=True):
    return " ".join(cell["vis"] if visible and cell["vis"] else cell["all"])


def parse_tables(html: str):
    """Player rows from every visible total-stats table: name, kills, deaths, rating, swing."""
    p = Tables()
    p.feed(html)
    out = []
    for t in p.tables:
        cls = t["cls"].lower()
        if t["hidden"] or "ctstats" in cls or "tstats" in cls.replace("totalstats", ""):
            continue
        if not t["rows"]:
            continue
        head = [text(c).lower() for c in t["rows"][0]]
        def col(*names):
            for i, h in enumerate(head):
                if any(n in h for n in names):
                    return i
            return None
        ci_kd, ci_r, ci_sw = col("k-d", "k - d", "kd"), col("rating"), col("swing")
        if ci_kd is None or ci_r is None:
            continue
        players = []
        for row in t["rows"][1:]:
            if len(row) <= max(ci_kd, ci_r):
                continue
            kd = re.search(r"(\d+)\s*-\s*(\d+)", text(row[ci_kd]))
            rt = re.search(r"-?\d+\.\d+", text(row[ci_r]))
            if not kd or not rt:
                continue
            name_cell = row[0]
            nick = None
            for href in name_cell["links"]:
                m = re.search(r"/player/\d+/([^/?#]+)", href)
                if m:
                    nick = m.group(1)
            if not nick:
                t_ = text(name_cell)
                q = re.search(r"'([^']+)'", t_)
                nick = q.group(1) if q else (t_.split()[-1] if t_.split() else "")
            sw = None
            if ci_sw is not None and ci_sw < len(row):
                m = re.search(r"[+-]?\d+(?:\.\d+)?\s*%", text(row[ci_sw]))
                sw = m.group(0).replace(" ", "") if m else None
            players.append(dict(nick=nick, kills=int(kd.group(1)), deaths=int(kd.group(2)), rating=float(rt.group(0)), swing=sw))
        if players:
            out.append(players)
    return out


def sim(a, b):
    a, b = re.sub(r"[^a-z0-9]", "", str(a).lower()), re.sub(r"[^a-z0-9]", "", str(b).lower())
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def match_table(players, rows_by_demo):
    """Best demo for one HLTV table (5 players) by K-D; returns (demo, [(player, csv row)]) or None."""
    best = None
    for demo, rows in rows_by_demo.items():
        pairs, used, score = [], set(), 0.0
        for pl in players:
            cands = []
            for i, r in enumerate(rows):
                if i in used:
                    continue
                dk, dd = abs(int(r["our_kills"]) - pl["kills"]), abs(int(r["our_deaths"]) - pl["deaths"])
                if dk <= 1 and dd <= 1:
                    cands.append((dk + dd - 1.5 * sim(pl["nick"], r["name"]), i))
            if cands:
                c, i = min(cands)
                used.add(i)
                pairs.append((pl, rows[i]))
                score += 2 - c
        # players whose K-D differs more (e.g. HLTV counts a suicide or team kill differently, or a
        # disconnect in overtime): accept them by name once the table is placed by everyone else
        if len(pairs) >= max(3, len(players) - 2):
            paired = {id(pl) for pl, _ in pairs}
            for pl in players:
                if id(pl) in paired:
                    continue
                cands = [(sim(pl["nick"], r["name"]), i) for i, r in enumerate(rows) if i not in used]
                ok = [(c, i) for c, i in cands if c >= 0.9 or (c >= 0.8 and abs(int(rows[i]["our_kills"]) - pl["kills"]) <= 6
                                                               and abs(int(rows[i]["our_deaths"]) - pl["deaths"]) <= 6)]
                cands = ok
                if cands:
                    i = max(cands)[1]
                    used.add(i)
                    pairs.append((pl, rows[i]))
                    score += 0.5
        if len(pairs) >= max(3, len(players) - 1) and (best is None or score > best[2]):
            best = (demo, pairs, score)
    return best[:2] if best else None


def import_pages(verbose=True) -> int:
    pages = sorted(list(PRO.glob("*.htm")) + list(PRO.glob("*.html")))
    if not pages or not REF.exists():
        return 0
    with REF.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0].keys()) if rows else []
    by_demo = {}
    for r in rows:
        by_demo.setdefault(r["demo"], []).append(r)
    filled = 0
    for page in pages:
        tables = parse_tables(page.read_text(encoding="utf-8", errors="ignore"))
        got = 0
        for players in tables:
            m = match_table(players, by_demo)
            if not m:
                continue
            demo, pairs = m
            if verbose and len(pairs) < len(players):
                done = {id(pl) for pl, _ in pairs}
                left = [r for r in by_demo[demo] if not any(r is rr for _, rr in pairs)]
                for pl in players:
                    if id(pl) not in done:
                        print(f"    ! {demo}: HLTV player '{pl['nick']}' ({pl['kills']}-{pl['deaths']}) not matched; "
                              f"unmatched in the demo: " + ", ".join(f"{r['name']} {r['our_kills']}-{r['our_deaths']}" for r in left[:6]))
            for pl, r in pairs:
                if r.get("hltv_rating") != str(pl["rating"]) or (pl["swing"] and r.get("hltv_swing") != pl["swing"]):
                    r["hltv_rating"] = str(pl["rating"])
                    if pl["swing"]:
                        r["hltv_swing"] = pl["swing"]
                    filled += 1
                got += 1
        if verbose:
            print(f"  {page.name}: {len(tables)} stats table(s), {got} player rows matched to demos")
    if filled:
        with REF.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
    if verbose:
        n = sum(1 for r in rows if (r.get("hltv_rating") or "").strip())
        print(f"{filled} rating(s) updated; {n} of {len(rows)} players now have an HLTV rating.")
        missing = sorted({r["demo"] for r in rows if not (r.get("hltv_rating") or "").strip()})
        if missing:
            print("Demos without ratings yet (save their match page too, or check the K-D matched):")
            for d in missing:
                print(f"  {d}")
    return filled


if __name__ == "__main__":
    from paths import to_root
    to_root()
    if not REF.exists():
        sys.exit("Run scripts/rating3_calibrate.bat first so it can list the players in your demos.")
    import_pages()
