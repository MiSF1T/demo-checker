"""Coaching over many matches: what is clearly holding you back, the aim style your numbers fit,
and a sensitivity hint. Only says something when the sample is big enough and the gap is clear.

Guides follow "how to get aim like the pros" (fight setup and crosshair placement are the walls,
raw aim is the roof; micro-corrections and click timing win most duels; deathmatch is the core;
aim trainers 10-20% of play time; train the whole arm but mostly wrist and fingers; find your own style).
"""
from __future__ import annotations

import statistics as st

ROUTINE = ("Routine: deathmatch is the core. For a month, get 500 clean kills a day (counter-strafe, crosshair at head "
           "height, one tap or short burst per kill). Aim trainer at most 10-20% of your play time, mostly micro-"
           "adjustment and click-timing scenarios, some flicks with the whole arm.")


def _med(xs):
    xs = [x for x in xs if x is not None and x == x]
    return st.median(xs) if xs else None


def _rate(ds):
    return (sum(d.outcome == "kill" for d in ds) / len(ds)) if ds else None


def profile(duels, stats_list=()) -> dict:
    dec = [d for d in duels if d.outcome in ("kill", "died")]
    cp = lambda d: d.cp_error_deg if d.cp_error_deg is not None else 99
    small = [d for d in dec if cp(d) <= 5]
    big = [d for d in dec if 10 < cp(d) < 99]
    micro = [d for d in dec if 2 < cp(d) <= 10]
    hold_good = [d for d in dec if not d.peeking and cp(d) <= 5 and (d.on_to_shot_ms or -1) >= 0]
    swung = [d for d in dec if (getattr(d, "enemy_speed", None) or 0) >= 150]
    p = dict(
        n_duels=len(duels), n_dec=len(dec),
        cp_med=_med([d.cp_error_deg for d in duels]),
        within5=(sum(cp(d) <= 5 for d in duels) / len(duels)) if duels else None,
        small_n=len(small), small_win=_rate(small), big_n=len(big), big_win=_rate(big),
        big_on_ms=_med([d.seen_to_on_ms for d in big]),
        micro_n=len(micro), micro_on_ms=_med([d.seen_to_on_ms for d in micro]),
        click_n=len(hold_good), click_ms=_med([d.on_to_shot_ms for d in hold_good]),
        peek_n=sum(d.peeking for d in dec), peek_win=_rate([d for d in dec if d.peeking]),
        hold_n=sum(not d.peeking for d in dec), hold_win=_rate([d for d in dec if not d.peeking]),
        close_n=sum(d.distance < 500 for d in dec), close_win=_rate([d for d in dec if d.distance < 500]),
        long_n=sum(d.distance >= 1000 for d in dec), long_win=_rate([d for d in dec if d.distance >= 1000]),
        multi_n=sum((d.other_enemies_visible or 0) > 0 for d in dec),
        multi_win=_rate([d for d in dec if (d.other_enemies_visible or 0) > 0]),
        swung_moving_n=sum(d.my_speed >= 100 for d in swung), swung_moving_win=_rate([d for d in swung if d.my_speed >= 100]),
        swung_still_n=sum(d.my_speed < 40 for d in swung), swung_still_win=_rate([d for d in swung if d.my_speed < 40]),
    )
    # shooting, weighted by shots across matches
    acc = [(s.get("accuracy") or {}) for s in stats_list]
    def wavg(k, w):
        pairs = [(a.get(k), a.get(w) or 0) for a in acc if a.get(k) is not None and (a.get(w) or 0) > 0]
        tot = sum(n for _, n in pairs)
        return sum(v * n for v, n in pairs) / tot if tot else None
    p.update(first_acc=wavg("first_bullet_acc", "first_bullets"), moving_first=wavg("moving_first_bullet_rate", "first_bullets"),
             burst_acc=wavg("burst_acc", "shots"), spray_acc=wavg("spray_acc", "spray_shots"),
             head_share=wavg("head_hit_share", "hits"))
    return p


def _pct(v):
    return "—" if v is None else f"{v * 100:.0f}%"


def findings(p: dict) -> list[dict]:
    """What is clearly holding you back (needs enough duels and a clear gap)."""
    out = []
    add = lambda key, title, evidence, guide, drill: out.append(dict(key=key, title=title, evidence=evidence,
                                                                    guide=guide, drill=drill))
    if p["n_duels"] >= 40 and ((p["cp_med"] or 0) > 5 or (p["within5"] or 1) < .5):
        add("placement", "Crosshair placement: build the walls first",
            f"Your crosshair starts a median {p['cp_med']:.1f}° off the opponent's head; {_pct(p['within5'])} of duels start within 5°.",
            "Raw aim is the roof; placement, positioning and movement are the walls. With good placement most duels "
            "happen near the centre of the screen and need only a small correction.",
            "In deathmatch, walk with the crosshair at head height on the next corner; prefire maps for common spots.")
    if p["swung_moving_n"] >= 10 and p["swung_still_n"] >= 10 and \
            (p["swung_moving_win"] or 0) <= (p["swung_still_win"] or 0) - .15:
        add("setup", "Fight setup: caught mid-strafe",
            f"When an opponent swings you while you're moving you win {_pct(p['swung_moving_win'])} ({p['swung_moving_n']} duels), "
            f"standing still {_pct(p['swung_still_win'])}.",
            "How you set up the fight decides it before your aim does. Know when to hold and when to peek: "
            "don't be half-way through a strafe on the angle the opponent is about to swing.",
            "Before a timing (smoke fading, rotate time), stop and hold; peek on your own timing, not the opponent's.")
    if p["micro_n"] >= 30 and (p["micro_on_ms"] or 0) > 220:
        add("micro", "Micro-corrections are slow",
            f"From 2-10° off, it takes a median {p['micro_on_ms']:.0f} ms (incl. reaction) to get on the opponent.",
            "Most duels are a few degrees from the centre: winning them is small, precise wrist and finger corrections.",
            "Aim trainer micro-adjustment scenarios (wrist and fingertips), 10-20% of your play time.")
    if p["click_n"] >= 20 and (p["click_ms"] or 0) > 100:
        add("click", "Click timing when holding",
            f"Holding with good placement, you fire a median {p['click_ms']:.0f} ms after the opponent is on your crosshair.",
            "With good placement you rarely need to micro when an opponent wide-swings you: click as they cross the crosshair.",
            "Hold an angle in deathmatch or a bot map and only click, no mouse movement; click-timing scenarios.")
    if p["big_n"] >= 25 and p["small_n"] >= 25 and (p["big_win"] or 0) <= (p["small_win"] or 0) - .12:
        add("flick", "Big flicks lose",
            f"Duels starting over 10° off: you win {_pct(p['big_win'])} ({p['big_n']}), vs {_pct(p['small_win'])} within 5°; "
            f"getting on target takes {p['big_on_ms']:.0f} ms there." if p["big_on_ms"] else "",
            "Train the whole arm for flicks, but the bigger win is not needing them: fix placement and positions so "
            "fewer fights start far off-centre.",
            "Flick scenarios with the arm; in game, clear one angle at a time so the next enemy is near your crosshair.")
    if (p["moving_first"] or 0) > .3:
        add("strafe", "First bullet while moving",
            f"{_pct(p['moving_first'])} of your first bullets leave while moving.",
            "Counter-strafing is part of the fight setup: DM is where it gets trained.",
            "Deathmatch, 500 kills: every kill counter-strafed.")
    if p["multi_n"] >= 25 and (p["multi_win"] or 0) <= .42:
        add("multi", "Fights against two at once",
            f"With another enemy in view you win {_pct(p['multi_win'])} ({p['multi_n']} duels).",
            "Isolate angles: take one enemy at a time.", "Slice angles with short peeks; use utility to cut one off.")
    return out


def strengths(p: dict) -> list[str]:
    s = []
    if p["cp_med"] is not None and p["cp_med"] <= 3.5 and p["n_duels"] >= 40:
        s.append(f"Crosshair placement: median {p['cp_med']:.1f}° off the head when an opponent appears.")
    if p["click_ms"] is not None and p["click_ms"] <= 70 and p["click_n"] >= 20:
        s.append(f"Click timing: {p['click_ms']:.0f} ms from on target to the shot when holding.")
    if p["long_win"] is not None and p["long_win"] >= .58 and p["long_n"] >= 25:
        s.append(f"Long fights (25 m+): {_pct(p['long_win'])} won.")
    if p["small_win"] is not None and p["small_win"] >= .56 and p["small_n"] >= 40:
        s.append(f"Fights that start near your crosshair: {_pct(p['small_win'])} won.")
    if p["big_win"] is not None and p["big_win"] >= .52 and p["big_n"] >= 25:
        s.append(f"Big flicks: {_pct(p['big_win'])} won when the opponent appears 10°+ away.")
    if p["peek_win"] is not None and p["peek_win"] >= .55 and p["peek_n"] >= 40:
        s.append(f"Peeking: {_pct(p['peek_win'])} won.")
    return s


STYLES = {
    "smooth": ("Smooth placement style",
               "Let your crosshair do the work: hold or pre-aim the spot the opponent will appear, small calm corrections, "
               "one tap or a short burst. Take mid-long fights and anchor angles; peek with short strafes that keep the "
               "angle pre-aimed instead of wide swings that need a flick."),
    "snappy": ("Snappy, aggressive style",
               "Lean on fast flicks and take first contact: wide swings, entries, fast peeks. Your big flicks hold up, "
               "so you can afford fights that start off-centre."),
    "movement": ("Movement-heavy style",
                 "Win with peeks and movement: jiggles, short and wide strafes, counter-strafe and shoot. "
                 "Close fights and active peeking suit you more than holding."),
}


def aim_style(p: dict) -> dict | None:
    """Which style your own numbers fit best (play to strengths), with the evidence."""
    if p["n_dec"] < 60 or p["small_win"] is None or p["big_win"] is None:
        return None
    g = lambda k: p[k] if p[k] is not None else .5
    flick_gap = g("small_win") - g("big_win")                    # + = fights near the crosshair go better
    hold_gap = g("hold_win") - g("peek_win")                     # + = holding goes better
    range_gap = g("long_win") - g("close_win")                   # + = long fights go better
    click = 1 if (p["click_ms"] or 999) <= 70 else 0
    place = 1 if (p["cp_med"] or 99) <= 3.5 else 0
    score = dict(
        smooth=2 * flick_gap + hold_gap + .5 * range_gap + .1 * (click + place),
        snappy=-2 * flick_gap - .5 * hold_gap + (.1 if (p["big_on_ms"] or 999) < 250 else 0),
        movement=-hold_gap - .5 * range_gap + (.1 if (p["moving_first"] or 1) < .2 else 0),
    )
    best = max(score, key=score.get)
    ev = [f"Fights starting within 5° of your crosshair: {_pct(p['small_win'])} won; 10°+ away: {_pct(p['big_win'])}.",
          f"Holding: {_pct(p['hold_win'])} won; peeking: {_pct(p['peek_win'])}.",
          f"Close (under 13 m): {_pct(p['close_win'])}; long (25 m+): {_pct(p['long_win'])}."]
    if p["click_ms"] is not None:
        ev.append(f"Click timing when holding: {p['click_ms']:.0f} ms; crosshair placement median {p['cp_med']:.1f}°.")
    if p["burst_acc"] is not None and p["spray_acc"] is not None:
        ev.append(f"Bursts hit {_pct(p['burst_acc'])} of bullets, sprays {_pct(p['spray_acc'])}.")
    title, how = STYLES[best]
    ranked = sorted(score, key=score.get, reverse=True)
    return dict(key=best, title=title, how=how, evidence=ev, margin=score[ranked[0]] - score[ranked[1]],
                work_on=[STYLES[k][0] for k in ranked[1:]])
