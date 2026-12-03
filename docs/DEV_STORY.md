# 📖 Dev story: how CS2 Demo Checker grew

There is no commit history for the first versions of this tool. It was built in one long, iterative
conversation between a player and an AI assistant (Claude), one feature request at a time, and tested on
the player's own matches after every step. This file records those iterations: what came first, what was
added, and what was fixed or rethought along the way.

---

## 0 · The question that started it

The goal was personal: *"Why do I lose duels I should win?"* The suspicion was **hesitation**:
consciously thinking before the click, with the crosshair already on the enemy.

Gameplay recordings were also cut into frame sheets and inspected burst by burst, to see when the
crosshair arrived on target and when the first shot came. That helped confirm the idea but doesn't
scale: every clip has to be recorded, cut and judged by eye. A CS2 demo already contains every tick of
every player, so the demo became the source of truth.

## 1 · The first checker: duels and hesitation

- **`demoparser2`** reads the `.dem`: positions, view angles, alive/team state, the game's own
  line-of-sight flag ("spotted"), and `weapon_fire` / `player_hurt` / `player_death` events.
- **`analysis.py`** finds **duels**: an enemy becomes visible → your crosshair reaches him → first shot →
  first damage → kill or death. Out of that came the core timings:
  *seen → on target*, *on target → shot* (**hesitation**), *seen → damage*, *seen → kill*.
- **Freezes** (aimed at him, never fired, died) and **prefires** got their own flags, and duels that
  can't be judged fairly (already spraying, several enemies visible, knife/grenade out) are kept out of
  the headline numbers.
- **Accuracy**: first bullet, spray, head, while moving vs stopped; and **crosshair placement**: how
  far from the head your crosshair was when an enemy appeared.
- Output was a console summary plus CSVs (`duels.csv`, `shots.csv`).

## 2 · From numbers to a report

- **`report_html.py`**: one self-contained HTML page per match: gauges, rings, bar charts, a
  "Key takeaways" list written in plain language (strengths, things to watch, problems).
- **Tabs**: Overview, Aim, Reaction, Duels & rounds, Scoreboard.
- **Steam profile** (name, avatar, level, country) via the Steam Web API, so the report looks like
  *your* report.
- **Round strip**: every round won/lost, your kills, whether you died.
- **Duels to rewatch**: the worst duels, each with a `demo_gototick` command to jump there in CS2.

## 3 · The 2D review

- **`replay.py` + `report_replay.py`**: a top-down replay of every round inside the report, on the
  real radar image (downloaded once per map; a traced outline when offline): all 10 players, your view
  cone, kills, shots, flagged hesitations; play/pause, speed, timeline markers.
- **▶ 2D** buttons all over the report jump straight to the moment in question.
- A **kill/death map**: where you get kills and where you die.

## 4 · Getting demos without effort

- **`cs2_paths.py`** finds the CS2 replay folders on Windows automatically (Steam libraries included).
- **`get_latest.py` / `fetch_sharecodes.py` / `gc_demo_urls.js`**: with a Steam Web API key and the
  match-history authentication code, the tool follows your share codes, asks Valve's Game Coordinator
  (through a **secondary** Steam account, so your game session isn't kicked) for the demo URL, and
  downloads + unpacks it.
- Later: `.dem.bz2` files downloaded from the Steam website are unpacked automatically, even from
  *Downloads*.
- **Match dates** were wrong at first (the file date is the *download* date). The fix reads the real
  match time from the `.dem.info` file CS2 saves next to each demo (a small protobuf), or from the
  Game Coordinator for downloaded demos.

## 5 · Progress over time

- **`progress.py`**: any period (7 days, 2 weeks, a month, custom) compared with the period before:
  what **improved**, what got **worse**, what's steady, with small-sample warnings.
- Tabs grew over time: **Overview** (focus next, recurring problems), **Trends**, **All metrics**,
  **Maps** (win rate and rating per map, heatmaps of kills, deaths and grenades), **Squad**,
  **Matches**.
- **Trends** were redrawn after feedback: values on the Y axis, a dotted reference line, bars coloured
  green/red by which side of it they fall and how far, and a 3-match average.

## 6 · A desktop-style app

- **`app.py` + `app_ui.py`**: a local web app (`Demo Checker.bat`) instead of command lines: Home,
  Demos (analyse new / chosen), Download latest, Match reports, Progress, Settings.
- Security from the start: binds to `127.0.0.1` only, a per-session token on every API call, Steam
  details in a private `config.json`, passwords never stored unless you opt in.
- **`pyrun.bat`**: picks a Python version that has (or can install) the demo parser. The newest Python
  had no `demoparser2` wheel yet, which broke a first-time setup.
- **Export a clean copy**: a zip to share without settings, Steam details, reports or demos.
- **Re-analyse everything** after updates. It was later changed to **never delete** a report whose demo
  is gone, so the progress history stays complete even after Valve or you delete old demos.

## 7 · Ratings: 2.0, then 3.0

- **Rating 2.0≈** using the community reverse-engineering of HLTV Rating 2.0 (KPR, DPR, KAST, impact,
  ADR), shown for all 10 players on the scoreboard.
- **Rating 3.0≈** (`rating3.py`): HLTV's published description of Rating 3.0: six sub-ratings
  (kills, damage, multi-kills, **Round Swing**, survival, KAST) plus a win-probability model that credits
  each kill, damage and flash with the change in the round-win chance it caused.
- **Calibrating against reality** (`hltv_import.py`, `rating3_calibrate.py`, `compare_ratings.py`):
  pro demos + HLTV's own ratings for those matches (imported from saved HLTV pages, tolerant of
  Excel-mangled SteamIDs and renamed players). Iterations:
  linear vs exponential mapping → adding an intercept (fixed a +0.08 bias) → tuning how Round Swing is
  shared between killer, damage dealers and flashers, and how much a traded death is refunded, checked
  on held-out matches. Leave-one-demo-out error ended around **0.08** on 250 pro player-maps.
- The Overview shows the six sub-ratings rather than a 2.0-vs-3.0 comparison.

## 8 · Utility

- **`utility.py`**: every grenade judged. Flashes (blinded an enemy ≥ 1 s / only teammates / nobody,
  kills on flashed enemies, flash assists), HE and molotov damage, team damage, utility per round and
  side, rounds with no utility.
- **Utility map**: every grenade on the radar with a ✅/❌ verdict, filter by type, click to rewatch.
- **Utility economy**: money thrown vs **money you died holding** (inventory read the tick before each
  death).
- In the 2D review: grenade **flight paths**, an icon per type, smokes as grey clouds, fires burning.
- Lobby comparison: your utility vs everyone in the match.

## 9 · Aim and clarity passes

- **Bullet efficiency**: bullets that did damage, damage per bullet, bullets per kill, single-hit kills,
  bullets before the first hit, damage dealt vs taken.
- Feedback-driven cleanup: fewer dials, status colours (🟢 good / 🟡 average / 🔴 needs work against rough
  matchmaking guide values), clearer section titles ("Hit rate per bullet in a spray" instead of
  "Hit rate by bullet in a burst"), K/D and +/− on the scoreboard, highlights (time to kill, time to
  damage, enemies flashed).
- Shots fired **after the round ended** were found inflating miss counts (9% of shots in one sample
  match) and are now excluded from aim statistics.

## 10 · Squad: playing together

- First version guessed the "lobby" from teammates seen in several matches; a dedicated **Squad tab**
  followed: **trading** (deaths traded within 5 s, who trades whom), **spacing** at the moment someone
  dies (stacked / trade range / far / alone, later **last alive** split out so the final player isn't
  blamed), **flash-supported vs dry fights**, team flashes inside the squad, opening deaths left
  untraded, and good/bad habits in plain language.
- **Reports for every squad mate** from the same parse (no second read of the demo), linked both ways.
- **Who queued together?** CS:GO's match record had party IDs; we checked a real CS2 `.dem.info`
  and its player list holds **account IDs only**. So the squad is your list in Settings plus the
  match-history guess, and Settings now **suggests** players who were on your team in 3+ matches with
  one-click *Add / Not my squad*. The party reader stays in, in case Valve adds the IDs back.
- **▶ R#** buttons on every trade, flash assist and team flash jump into the 2D review, and deaths
  are tagged with the map's **callout names**.
- **Progress → Squad tab**: squad vs a benchmark team, switchable between **FACEIT Level 10** (default)
  and **Premier 20,000–24,999** (ADR and K/D from published averages; teamplay targets as rules of thumb),
  what to work on together, problems that keep coming back, a card per map (what goes right / wrong),
  and **where each player struggles** (callouts with untraded deaths). The Lobby tab was later
  folded into it: one Squad tab, leaderboard first, and only friends from the saved squad list count
  (a random who happened to be on the team twice was topping the leaderboard).

## 11 · Premier rating

- The demo stores each player's rating going into the match and what the server predicts after a
  win/loss/tie. Reports show the **CS Rating** in Premier's tier colours with this match's change
  (skill group for Competitive), and the progress report tracks it over time.

## 12 · Polish for a public repo

- README rewritten twice: first shorter, then visual (TL;DR, tables, collapsible details), with the
  installation guide at the top.
- `.gitignore` / `.gitattributes` (Windows line endings for `.bat`), MIT licence, GitHub Actions
  running the tests on Windows and Linux.
- A test that fails if anything resembling a real SteamID, API key, auth code or share code ends up
  in the repository.
- The score in the report header was made bigger; a tinted panel was tried and dropped as too busy, so
  now only your team's score turns green or red. A **gold accent** is used sparingly for standout
  performances: an MVP, a Rating 3.0≈ of 1.30+, a 3K+ round, exceptional highlights.
- **Parallel analysis**: several demos at once (half the CPU cores, limited by memory, lower process priority), with settings files written atomically so parallel runs can't corrupt them; squad analysis and squad-mate reports can be switched off. A GPU was considered and rejected: demo parsing is sequential decoding, and the rest is too small to gain from it.
- CS Rating in the progress report = the rating after the latest match (next match's starting rating, or the server's prediction for the last one).
- **Tactics** tab (match and progress): each round classified from positions, grenades and bomb events (rush / execute / default / late hit, CT setup, held / retaken / lost), what worked and what could have been tried, with standard pro approaches per map; per-player site holds, retakes and post-plants with the habits that cost the lost ones; best spots and a suggested CT setup.
- Tactics moved into an optional add-on package (`src/tactics/`) the base tool only calls into; *contact* plays (no utility, walking in) recognised; the progress Tactics tab gained breakdowns that sharpen with more matches; `pro_playbook.bat` turns pro demos into a per-map pro playbook (plans, grenades, flashes, post-plant spots, CT setups).
- Fights: every squad duel tagged with both callouts and whether the enemy was flashed or smoked first; spots lost dry repeatedly are matched to pro flashes/smokes for that spot and served a few at a time, alongside fights that work and what wins per buy.
- README screenshots (`docs/screenshots/`): rendered by the tool itself from an anonymised real match; tactics and progress pages from sample data.
- Repo layout: code in `src/`, shortcuts in `scripts/`, docs in `docs/`; only `Demo Checker.bat`, the config template and the calibration stay in the root.
- First-run squad setup: with a single analysed demo, Settings lists every teammate from it so friends
  can be added straight away (later only players seen in 3+ matches are suggested).

---

### How it was built

Every step followed the same loop: a request or a complaint from actual use → a change → tests on
synthetic matches with known answers (`tests/`) → a rendered screenshot of the report → the player
running it on real demos and sending back what looked wrong. Several features exist because a real
report exposed a wrong assumption: download dates as match dates, post-round shots, the last player
alive counted as "alone", and party IDs that turned out not to exist in CS2.
