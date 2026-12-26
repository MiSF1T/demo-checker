"""Standout match: what you did clearly better than usual, as positive reinforcement.

Each metric of this match is compared with your other reports (same player). A metric is a standout when
it is in your top 10% (best 10% for lower-is-better) with at least MIN_HISTORY matches to compare. The
card shows only when MIN_ITEMS or more metrics stand out, so ordinary matches stay quiet. It is gold
("Standout match", gold bar in the app) only when your Rating 3.0≈ is GOLD_RATING or more; otherwise it
is a plain "Bright spots" card.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

MIN_HISTORY, MIN_ITEMS, TOP = 10, 3, 0.10
MIN_ROUNDS = 13          # surrendered / very short matches: too few rounds to call anything a standout
GOLD_RATING = 1.15        # gold (card and app bar) only when the match itself was good: otherwise "Bright spots"
VERSION = 2

# key, layer, higher is better, label, sentence (value, rank, median), minimum sample key
METRICS = [
    ("deaths_pr", "meso", False, "Stayed alive", "{v:.2f} deaths a round ({med:.2f} usually): {rank}."),
    ("kast", "meso", True, "KAST", "{v:.0%} of rounds with a kill, assist, survival or trade ({med:.0%} usually): {rank}."),
    ("traded", "meso", True, "Played in trade range", "{v:.0%} of your deaths were traded ({med:.0%} usually): {rank}."),
    ("dry", "meso", False, "Fewer solo peeks", "{v:.0%} of your peeks had no utility and no teammate ({med:.0%} usually): {rank}."),
    ("man_adv", "meso", True, "Closed out advantages", "won {v:.0%} of rounds your team was up in players ({med:.0%} usually): {rank}."),
    ("caught", "meso", False, "Rarely caught out", "{v:.0%} of your deaths came without a fight ({med:.0%} usually): {rank}."),
    ("nades_pr", "macro", True, "Used your utility", "{v:.1f} grenades a round ({med:.1f} usually): {rank}."),
    ("blind_pf", "micro", True, "Flashes that worked", "each flash blinded {v:.1f} enemies ({med:.1f} usually): {rank}."),
    ("mates_blinded", "micro", False, "Clean flashes", "{v:.0f} teammates flashed ({med:.0f} usually): {rank}."),
    ("placement", "micro", False, "Crosshair placement", "{v:.1f}° from the head at first sight ({med:.1f}° usually): {rank}."),
    ("first_bullet", "micro", True, "First bullets landed", "{v:.0%} first-bullet accuracy ({med:.0%} usually): {rank}."),
    ("duels", "micro", True, "Won your fights", "{v:.0%} of duels won ({med:.0%} usually): {rank}."),
    ("seen_to_dmg", "micro", False, "Quick to damage", "{v:.0f} ms from seeing an enemy to hitting them ({med:.0f} ms usually): {rank}."),
    ("hs", "micro", True, "Headshots", "{v:.0%} of your kills ({med:.0%} usually): {rank}."),
]


def _pct(text):
    if not text:
        return None
    x = re.match(r"([\d.]+)%", text)
    if x:
        return float(x.group(1)) / 100
    x = re.match(r"(\d+) of (\d+)", text)
    return int(x.group(1)) / int(x.group(2)) if x and int(x.group(2)) >= 4 else None


def metrics(m: dict, lay: dict | None) -> dict:
    """The comparable numbers of one match (missing ones left out)."""
    out = {}
    rounds = len((m.get("rounds") or {}).get("per_round") or []) or None
    out["rounds"] = rounds
    me = next((x for x in m.get("scoreboard") or [] if x.get("me")), None)
    if me and rounds:
        out["deaths_pr"] = me.get("deaths", 0) / rounds
        out["kast"] = me.get("kast")
    a, pl, rc, d = m.get("accuracy") or {}, m.get("placement") or {}, m.get("reaction") or {}, m.get("duels") or {}
    out["placement"] = pl.get("median_deg")
    out["first_bullet"] = a.get("first_bullet_acc")
    out["hs"] = m.get("hs_pct")
    out["seen_to_dmg"] = (rc.get("seen_to_damage_ms") or {}).get("median")
    if ((d.get("overall") or {}).get("n") or 0) >= 8:
        out["duels"] = d["overall"].get("rate")
    u = m.get("utility") or {}
    fl = u.get("flash") or {}
    out["nades_pr"] = u.get("per_round_avg")
    if (fl.get("thrown") or 0) >= 5:
        out["blind_pf"] = fl.get("enemies_per_flash")
    if fl and rounds:
        out["mates_blinded"] = fl.get("mates_blinded") or 0
    if lay:
        ind = {i["label"]: i["text"] for v in (lay.get("indicators") or {}).values() for i in v}
        out["traded"] = _pct(ind.get("Your deaths traded"))
        out["dry"] = _pct(ind.get("Dry peeks"))
        out["man_adv"] = _pct(ind.get("Man-advantage rounds won"))
        ds = lay.get("deaths") or []
        if len(ds) >= 6:
            out["caught"] = sum(x.get("kind") in ("caught", "alone", "clutch") for x in ds) / len(ds)
    return {k: v for k, v in out.items() if v is not None}


_MEM: dict = {}


def history(results: Path, exclude: Path | None, player) -> list[dict]:
    """Metrics of your other reports, cached in cache/standouts.json by file times."""
    cache = Path("cache") / "standouts.json"
    try:
        disk = json.loads(cache.read_text(encoding="utf-8")) if not _MEM else _MEM
        if disk.get("version") != VERSION:
            disk = {}
    except (OSError, ValueError):
        disk = {}
    disk.setdefault("version", VERSION)
    items, dirty = disk.setdefault("items", {}), False
    out = []
    for st in sorted(Path(results).glob("*/stats.json")):
        f = st.parent
        if f.name.startswith("_") or (exclude is not None and f.resolve() == Path(exclude).resolve()):
            continue
        lp = f / "layers.json"
        key = f"{st.stat().st_mtime:.0f}:{lp.stat().st_mtime if lp.exists() else 0:.0f}"
        hit = items.get(f.name)
        if not hit or hit.get("k") != key:
            try:
                m = json.loads(st.read_text(encoding="utf-8"))
                lay = json.loads(lp.read_text(encoding="utf-8")) if lp.exists() else None
            except (OSError, ValueError):
                continue
            hit = items[f.name] = dict(k=key, p=str(m.get("player") or ""), m=metrics(m, lay))
            dirty = True
        if (player is None or hit.get("p") == str(player)) and (hit["m"].get("rounds") or 0) >= MIN_ROUNDS:
            out.append(hit["m"])
    _MEM.clear()
    _MEM.update(disk)
    if dirty:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(disk), encoding="utf-8")
        except OSError:
            pass
    return out


def find(cur: dict, hist: list[dict]) -> list[dict]:
    out = []
    for key, layer, hib, label, sentence in METRICS:
        v = cur.get(key)
        vals = sorted(h[key] for h in hist if h.get(key) is not None)
        if v is None or len(vals) < MIN_HISTORY:
            continue
        better = sum((x < v) if hib else (x > v) for x in vals) / len(vals)     # share of matches this one beats
        best = all((v >= x) if hib else (v <= x) for x in vals)
        if key == "mates_blinded":                                            # zero is the goal: only when that's rare
            if v > 0 or sum(x == 0 for x in vals) / len(vals) > .35:
                continue
            best = False
            rank = f"only {sum(x == 0 for x in vals)} of your other {len(vals)} matches had none"
        elif best and better >= .5:
            rank = f"your best in {len(vals) + 1} matches"
        elif 1 - better <= TOP:
            rank = f"top {max(1, math.ceil((1 - better) * 100))}% of your {len(vals) + 1} matches"
        else:
            continue
        med = vals[len(vals) // 2]
        out.append(dict(key=key, layer=layer, label=label, text=sentence.format(v=v, med=med, rank=rank),
                        score=1.0 if best else better))
    out.sort(key=lambda x: -x["score"])
    return out


def card(cur_m: dict, lay: dict | None, folder, card_fn) -> str:
    """Overview card, or "" when fewer than MIN_ITEMS metrics stand out (or too little history)."""
    if not folder or Path(folder).parent.name == "players":
        return ""
    folder = Path(folder)
    cur = metrics(cur_m, lay)
    items = [] if (cur.get("rounds") or 0) < MIN_ROUNDS else find(cur, history(folder.parent, folder, cur_m.get("player")))
    r3 = ((cur_m.get("rating3") or {}).get("me") or {}).get("rating3")
    gold = r3 is not None and r3 >= GOLD_RATING
    mark = folder / "standout.json"                  # the app's match cards turn gold from this
    try:
        if len(items) >= MIN_ITEMS and gold:
            mark.write_text(json.dumps(dict(n=len(items), labels=[x["label"] for x in items])), encoding="utf-8")
        elif mark.exists():
            mark.unlink()
    except OSError:
        pass
    if len(items) < MIN_ITEMS:
        return ""
    lay_c = dict(micro="#57cbde", meso="#b48cff", macro="#f28cb8")
    li = "".join(f'<li><span class="so-k" style="--c:{lay_c[x["layer"]]}">{x["layer"]}</span><b>{x["label"]}</b> {x["text"]}</li>'
                 for x in items[:6])
    kinds = {x["layer"] for x in items}
    note = ""
    if "micro" not in kinds and kinds & {"meso", "macro"}:
        note = '<p class="so-n">Your aim was about usual: the difference was how you played the rounds.</p>'
    elif kinds == {"micro"}:
        note = '<p class="so-n">This one was your mechanics: aim and timing above your usual.</p>'
    body = f'<ul class="so">{li}</ul>{note}'
    if gold:
        return card_fn("Standout match", body, 12, sub="what you did better than usual: keep doing this", cls="so-card")
    return card_fn("Bright spots", body, 12, sub="not your best match overall, but these were better than usual: keep them",
                   cls="so-card so-dim")


CSS = """
.so-card{border-color:rgba(242,193,78,.45);box-shadow:0 0 0 1px rgba(242,193,78,.12) inset}
.so-card header h2{color:var(--gold)}
.so-card.so-dim{border-color:var(--border);box-shadow:none}.so-card.so-dim header h2{color:inherit}
ul.so{list-style:none;margin:0;padding:0;display:grid;gap:8px}
ul.so li{display:flex;gap:10px;align-items:baseline;line-height:1.45}
ul.so li b{color:#fff;font-weight:600;white-space:nowrap}
.so-k{font-size:10px;text-transform:uppercase;letter-spacing:.08em;color:var(--c);border:1px solid var(--c);border-radius:4px;
padding:1px 5px;flex:none;min-width:38px;text-align:center}
.so-n{margin:12px 0 0;color:var(--text-secondary)}
"""
