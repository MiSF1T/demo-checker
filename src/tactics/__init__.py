"""Tactics add-on: round plans, site holds, post-plants, ideas and the pro playbook.

Optional: the base tool runs without this package and only calls the functions below.
  analyse_match(...)      -> stored as stats.json["tactics"]
  match_tab(m, replay)    -> Tactics tab of the match report
  squad_card(m, ...)      -> holds/post-plants card on the Squad tab
  progress_tab(cur, ...)  -> Tactics tab of the progress report
Pro playbook: python src/tactics/pro.py  (reads proDemo/*.dem)
"""
from .rounds import (Frames, PlaceGrid, analyse, approach_speed, best_spots, grenade_list, insights,  # noqa: F401
                     site_centres, suggest_setup, summarise, _blank)
from . import fights  # noqa: F401
from .report import fights_cards, holds_table, match_tab, squad_card  # noqa: F401
from .progress_tab import tab as progress_tab  # noqa: F401


def analyse_match(ticks, deaths, events, rounds, player, team_of, members, names, tickrate, mapname) -> dict:
    tac = analyse(ticks, deaths, events, rounds, str(player), team_of, members, names, tickrate, mapname)
    spots = best_spots(events, deaths, rounds, team_of, [str(m) for m in members], events.get("place_track"))
    tac["spots"] = spots
    tac["ct_setup"] = suggest_setup(spots, names)
    tac["duels"] = fights.duels(events, deaths, tac["rounds"], team_of, [str(m) for m in members], float(tickrate))
    return tac
