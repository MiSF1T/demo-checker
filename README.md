# 🎯 CS2 Demo Checker

[![tests](https://github.com/MiSF1T/demo-checker/actions/workflows/tests.yml/badge.svg)](https://github.com/MiSF1T/demo-checker/actions/workflows/tests.yml)
![platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-blue)
![python](https://img.shields.io/badge/python-3.10–3.13-blue)
![license](https://img.shields.io/badge/license-MIT-green)

**Your CS2 demos → a clear report on aim, reactions, utility, teamplay and impact, and how you improve over time.**
Runs 100% on your PC. Nothing is uploaded.

```
 Download match in CS2  ──►  Demo Checker.bat  ──►  Analyse  ──►  📊 Report in your browser
```

![Match report: overview tab](docs/report.png)

> 📖 Curious how this was built? [DEV_STORY.md](docs/DEV_STORY.md) tells how the tool grew from one question
> about hesitating before the click into what it is now, iteration by iteration.

---

## 📦 Installation

**Needs:** Windows 10/11 · Python 3.10–3.13 · *(optional)* Node.js LTS for automatic demo download

**1. Install Python 3.13** (once)

| Option | How |
|---|---|
| ✅ Recommended | Microsoft Store → **Python Install Manager** → in a command prompt: `py install 3.13` |
| Alternative | [python.org/downloads](https://www.python.org/downloads/) → Windows installer 3.13 → tick **Add python.exe to PATH** |

> Newer Python (3.14+) may not have the demo parser yet. Having it installed too is fine: the tool picks 3.13 by itself.

**2. Get the tool**

| Option | How |
|---|---|
| 📥 Download | Green **Code** button → **Download ZIP** → unzip, e.g. into `Documents\demo-checker` |
| 🐙 Git | `git clone https://github.com/MiSF1T/demo-checker.git` |

**3. Start it**

Double-click **`Demo Checker.bat`**. The first start installs the Python libraries (`demoparser2`, `pandas`, `numpy`, ~2 min), then the app opens in your browser. Keep the black window open while you use it.

**4. Optional: automatic demo download**

Install [Node.js LTS](https://nodejs.org). The app installs the rest the first time you use *Download latest* (see [Getting demos](#-getting-demos)).

### 🔄 Updating

- App → **Tools › Demo Checker version** (or **scripts/update.bat**). Git isn't needed: a git clone updates with `git pull`, a downloaded copy by downloading the latest zip. Then *Restart to finish*.
- The app checks for a new version when it starts (at most every 6 hours) and shows a card on Home when there is one. Turn it off in the Update card.
- Your settings, reports and demos are kept: they're never in the repository, and the updater skips them.
- Report pages rebuild themselves from saved data when the app starts. No demos needed. The console shows how many pages are being rebuilt and the progress.
- Re-analyse only when the app says a newer analysis is available (*Tools › Analysis › Re-analyse all demos*).
- The app's top right shows the current versions in grey (`analysis v6 · render v21 · pro v4`).

<details>
<summary><b>Manual install / command line (any OS with Python)</b></summary>

```bash
python -m pip install -r requirements.txt
python src/app.py               # the app (browser UI)
python src/check_demo.py --latest   # newest demo, no app
python src/progress.py --days 14    # progress report
python -m pytest tests          # run the tests
```

The `.bat` files in `scripts/` are thin wrappers around these. Finding your CS2 demo folders automatically is Windows-only; elsewhere add the folder with `--add-dir`.

Page changes (layout, wording, thresholds, takeaways) bump `RENDER_VERSION` in `src/report_html.py`; reports rebuild from saved data. Bump `ANALYSIS_VERSION` in `src/check_demo.py` only when analysis reads something new from the demo; the app then suggests re-analysing.

</details>

---

## ⚡ What you get

- 📊 **A report for every match**: rating, reactions, aim, duels, utility, teamplay, tactics and a 2D replay of every round.
- 📈 **A progress report for any period**: what improved, what got worse, per map, how your squad plays together, and a coach: the aim style that fits you and a sensitivity check.
- 💾 **Your history stays yours**: everything is stored on your PC, and you can back it up or move it to another PC in one zip.

## 🖼️ Screenshots

| | |
|:-:|:-:|
| [![Shooting](docs/screenshots/match-aim.jpg)](docs/screenshots/match-aim.jpg)<br>**Shooting**: hit rate per bullet, counter-strafing, bullet efficiency | [![Aim](docs/screenshots/match-reaction.jpg)](docs/screenshots/match-reaction.jpg)<br>**Aim**: seen → on target → shot → kill |
| [![Fights](docs/screenshots/match-duels.jpg)](docs/screenshots/match-duels.jpg)<br>**Fights**: tilt check, win % by situation, when you die | [![Utility](docs/screenshots/match-utility.jpg)](docs/screenshots/match-utility.jpg)<br>**Utility**: what each grenade did, grenades unthrown at death |
| [![Squad](docs/screenshots/match-squad.jpg)](docs/screenshots/match-squad.jpg)<br>**Squad**: trading, spacing, habits, team performance matrix | [![Tactics](docs/screenshots/match-tactics.jpg)](docs/screenshots/match-tactics.jpg)<br>**Tactics**: fix next and what worked, with the rounds behind them; round plans* |
| [![Fights](docs/screenshots/match-fights.jpg)](docs/screenshots/match-fights.jpg)<br>**Fights**: flashed vs dry, fights that work, grenades to learn next, wins by buy* | [![2D review](docs/screenshots/match-2d-review.jpg)](docs/screenshots/match-2d-review.jpg)<br>**2D review**: round replay with everyone's buy and the round scorecard |
| [![Progress trends](docs/screenshots/progress-trends.jpg)](docs/screenshots/progress-trends.jpg)<br>**Progress · Trends**: one bar per match vs a reference* | [![Progress squad](docs/screenshots/progress-squad.jpg)](docs/screenshots/progress-squad.jpg)<br>**Progress · Squad**: leaderboard, you vs your squad* |
| [![Progress tactics](docs/screenshots/progress-tactics.jpg)](docs/screenshots/progress-tactics.jpg)<br>**Progress · Tactics**: a sub-tab per map: fix next, plans and holds over time* |  |

<sub>Names anonymised. *Sample data: the tactics pages and pro grenades are illustrative, and the progress pages are built from one real match varied into 14.</sub>

---

## 🚀 Quick start

| # | Step | How |
|:-:|---|---|
| 1 | **Download a match in CS2** | *Watch › Your Matches* → pick a match → **Download** |
| 2 | **Start the app** | Double-click **`Demo Checker.bat`** |
| 3 | **Pick yourself** (first time) | *Settings* → **Pick from my latest demo** |
| 4 | **Optional: your squad** | *Settings › Your squad* → **+ Add to squad** next to players who were on your team in 3+ matches |
| 5 | **Analyse** | *Demos* → **Analyse all new** → the report opens 🎉 |

---

## 📊 The match report

| Tab | What it shows |
|---|---|
| 🏠 **Overview** | Rating 3.0≈ · K/D/A, ADR, KAST · **Coach: this match** (fix next / keep doing, vs your usual) · **micro · meso · macro**: which layer each death broke at, plus what the team did mid-round from the 2D replay (man-advantage rounds thrown, retakes together or one by one, post-plant crossfires, trades taken, spacing, T entry timing, anti-eco discipline, mixed buys, CT rotations, repeated T plays), every death and moment with where it happened and a jump to the 2D review. Distances are on foot: each map's walkable area is learned from where players walked in your replays (walls and floors count), and a missed trade only counts if the killer was in your view or close on foot and you weren't in your own fight · highlights · rounds |
| 🎯 **Aim** | *Before the fight:* crosshair placement · flicks · *In the fight:* seen → aim → shot → damage → kill · trigger discipline · consistency |
| 🔫 **Shooting** | Counter-strafing · hit rate per bullet · spray · bullet efficiency · weapons |
| ⚔️ **Fights** | *Duels:* win % · **duels to rewatch** · **opening duels** · tilt check · **under pressure** · *Peeks* · *Deaths:* **how you died** · *Rounds:* damage, trades & clutches |
| 💣 **Utility** | Every grenade judged on a map · flashes that worked · grenades unthrown at death |
| 🤝 **Squad** | **You vs your squad** side by side · trading, spacing · **team performance matrix** · optional full report for each friend |
| ♟️ **Tactics** | Round plans · **Fix next / Worked** with the rounds behind them · grenades to learn next |
| 🎯 **Suggested plays** | This match's opponents, from the 2D replay: which site their T side hits and when, who plays which spot or pushes early (in-game clock), AWP spots, repeated grenades, stacks, force-buys and saves, each with how to counter it and ▶ jumps to the rounds |
| 🗺️ **2D review** | Replay of every round with **health** (how full each dot is, and a bar in the buy panel; reports analysed from v7) (click the map to play / pause, hold it to play at 1.5×; speeds 1–2×) · **kill feed** (weapon, headshot, rows with you outlined) · **bomb**: plant spot with seconds left, defuse, explosion, marked on the timeline · **buy panel** · **round scorecard** · flashed players |
| 📋 **Scoreboard** | All 10 players · Rating 2.0≈ / 3.0≈ · Premier CS Rating and its change · **Make report** for any player (teammate or opponent) from the match demo, opened from the app |

🟢 good · 🟡 average · 🔴 needs work (rough matchmaking guide values)

★ **Gold** = standout: MVP, Rating 3.0≈ 1.30+, trigger ≤ 60 ms, 3K+ rounds, 3+ clutches won or a 1v3+ clutch, 3 of 4+ opening duels won, exceptional highlights. Dials and rings turn gold too.

<details>
<summary><b>Every stat, tab by tab</b></summary>

- **Overview:** Rating 3.0≈ gauge (+ 2.0≈, Swing) · K/D/A, ADR, Impact, multi-kills · KAST, HS kills, opening duels, deaths traded · **Coach: this match**: up to 3 things to fix and 2 to keep, each with this match's number vs your usual (median of your previous 15 matches), whether it's a habit or a one-off, what to do, and **▶** jumps into the 2D review; only points with enough events and a clear gap show (dying without a fight, first of your team to die, first bullet while moving, grenades unthrown, losing held angles, slow click, crosshair off the head, lost openings, peek checks) · all observations folded underneath · highlights: time to kill, time to damage, enemies flashed, kills on flashed enemies, utility damage, bullets that did damage · round strip · six Rating 3.0 sub-ratings · best weapon
- **Aim:** crosshair distance to the head when an enemy appears (too high/low, left/right) · **flicks** this match: clean, overshot, stopped short · duel timeline of a typical won duel (seen → on target → first shot → first damage → kill) · each step's median with the middle half of duels as a range · trigger discipline (on target → shot) · hesitation rate · hit-first rate · freezes
- **Shooting:** % of first bullets fired while moving, hit rate stopped vs moving · hit rate for first bullet, bullets 2–3, 4+, enemy in sight, head, all shots · hit % per bullet in a spray · bullets that did damage, damage per bullet / per hit, bullets & hits per kill, bullets before first hit, single-hit kills, where every bullet went, and what bullets with no enemy in sight earned (hits, damage, kills) · per weapon: kills, shots, hit %, head hits, HS kills, damage
- **Fights:** duel win % overall, peeking vs holding, close/mid/long, per weapon type · **duels to rewatch**: every lost or badly gone duel, tagged with what went wrong (never fired, slow click, shot moving, crosshair far off, slow to target, opponent hit first, 2+ enemies, peek checks), most mistakes first, with **▶ 2D** and `demo_gototick` · **opening duels** in one box: how many you took (share of your team's), won (by side), round won after your opening kill / death, your opening deaths traded, team opening duels won, and a pill per opening (green won · grey died but traded · red died untraded) that jumps into the 2D review · **under pressure**: duels won, peeks won, sprays of 8+ bullets, bullets hit, first bullet hit and fired while moving when outnumbered, last alive, or late & close (round 18+ within 2, or match point), vs normal, with plain notes where the gap is clear · **tilt check** (*chasing results to feel confident*): after a lost duel, do you hesitate or lose more · after a lost round, do you take more forced peeks · in losing streaks, are your deaths earlier and untraded · each lit only when your numbers show it · **your peeks**: every fight you peeked into, by type (short strafe, wide swing, crouch peek, Donk slide, crab walk, jiggle, jump peek, or hold), with win %, stopped before shooting and trade/utility backing · **peek support**: dry, duo, behind utility, last alive (1vX), and peeks that caught the opponent looking elsewhere · **peeks to fix**: shot before stopping, wide swing into 2+, short peek into an AWP, shooting in the air, dry peek with no trade; lost fights first, each with **▶ 2D** · **how you died**: in a duel vs without a fight (no duel in the 5 s before), how many of those you were looking toward the opponent, traded, first of your team to die · deaths by time into the round · damage dealt/taken per round and ratio · trade kills, deaths traded, every clutch (round, 1vN, won/lost; 1v3+ wins in gold) · damage per round chart
- **Utility:** grenades thrown and per round, rounds without utility · utility damage · enemies flashed (1 s+), blind time · what each flash did (blinded an enemy / only teammates / nobody) · kills on flashed enemies, flash assists · team flashes, team damage · HE vs molotov damage · per-round strip · by side · radar map: every grenade with a ✅/❌ verdict, filter by type · "worked best / didn't work" rewatch list · utility economy: money thrown vs grenades unthrown at death · all 10 players compared
- **Squad:** who's in your squad and why · **you vs your squad**: overall (incl. clutches won and the hardest one), aim, shooting and utility side by side, best per row in gold (works without full reports for them) · good / bad as a squad · **team performance matrix** (Amy Edmondson's 2×2, read from play: trade rate vs whether it holds after a lost round) · deaths traded, opening deaths traded, fights won after a mate's flash · spacing when someone died (close / trade range / far / alone / last alive, in metres and run time) · caught together and how often each got traded · win rate after a mate's flash, own flash, dry · per member: traded, trade kills, died alone, distance to nearest mate, opening K/D, flash assists, team flashes · where each member died (callouts) · who trades whom, who flashes for whom, team flashes, each with **▶ R#** buttons into the 2D review · every squad death with **▶ 2D** · *Open report →* for each friend (when full squad reports are on)
- **2D review:** all 10 players, your view cone, kills, your shots · grenades fly along their real path with the game icon per type, smokes as grey clouds, fires burning · flashed players glow, with a ring for the blind time left · flagged hesitations/freezes · **buy this round**: each player's weapon, grenades, kevlar/helmet, kit and equipment value, T/CT buy type, dead players greyed as the round plays · **round scorecard**: winner side and how (elimination / bomb / defuse / time) for every round, your wins highlighted, half-time and live score, click to jump · plays on into the next round · click the map or Space = play/pause, ←/→ = 2 s · round picker, speed, timeline markers
- **Tactics:** every round classified: buy, T plan (rush / execute / contact / default / late hit, which site, utility), CT setup and what the enemy did, result · **Fix next / Worked**: only things that cost or won 2+ rounds, each with the rounds, the pattern behind them, who it was and a fix from your pro playbook · fights flashed for vs dry, fights that work, **grenades to learn next**, wins by buy · holds / retakes / post-plants per player · best spots and a suggested CT setup · what pros do here (with a pro playbook)
- **Scoreboard:** K, D, A, +/−, K/D, ADR, KAST, Impact, Swing, Rating 2.0≈, Rating 3.0≈

</details>

---

## 📈 The progress report

App → **Progress** → pick last 3 days · 1 week · 1 month · all time · custom dates.

| Tab | What it shows |
|---|---|
| 🏠 **Overview** | **Premier rating chart**: rating after every match in its tier colour, wins and losses, peak and low, change per match (hover for map, score and change) · **micro · meso · macro**: where your deaths broke this period, per match, and the leaks that keep coming back · **rounds won by side**: T vs CT win %, overall and per map · rating · focus next · improved vs worse |
| 📉 **Trends** | Grouped: ratings & results · aim · reaction · duels (close / mid / long) · utility · squad. One bar per match against a reference line · 3-match average |
| 📋 **All metrics** | Every stat: before → now · *Improved / Worse / Steady* |
| 🗺️ **Maps** | Win % and rating per map · heatmaps of kills, deaths and grenades |
| ♟️ **Tactics** | One sub-tab per map: plans, Fix next / Worked, fights, grenades to learn next |
| 🤝 **Squad** | Leaderboard · **you vs your squad: aim, shooting, utility** averaged over matches together · who leads each stat · benchmark team · per map · positions |
| 🧑‍🏫 **Coach** | The aim style your numbers fit · sensitivity check · **every sensitivity you've used compared** · **under pressure** · what's clearly holding you back, with a drill · strengths |
| 🎯 **Suggested plays** | Per map, across your opponents there this period: their site hits and timings, stacks, round-start and mid-round utility (in-game clock times), rushes and economy habits, each with a counter |
| 🧑‍🚀 **Pro** | You vs one pro player you pick (below): every stat side by side, on the same map and overall · where the pro is clearly ahead · where you're level · **their CT and T spots vs yours** on the radar, per site: survival, first fights (distance, timing), utility before contact, moving after a kill, trades, with what to change and which of their rounds to rewatch |
| 🗂️ **Matches** | Every match with a link to its report |

**Compare with a pro.** Download a pro match demo (e.g. from HLTV), unzip it and put the `.dem` in the `proDemo` folder. App → **Progress** → *Compare with a pro* → pick the demo, then one of its 10 players. The tool analyses that player the same way as your matches, including where they stand each round, (about as long as one of your demos) and new progress reports get the **Pro** tab. Match reports on the same map get a **Pro** tab too: that match vs the pro, and your spots that match with buttons to jump to each round in the 2D review. Saved pros stay in the list to switch between. The pro's numbers come from one match, so small differences are noise. Command line: `python src/pro_compare.py --list` · `--demo NAME.dem --player NAME`.

<details>
<summary><b>More on Tactics, Squad and Coach</b></summary>

- **Tactics:** T plans and CT site results · Fix next / Worked over the period, with dates and rounds · squad strategy (CT setup from your results, where each player wins on T, plans that work) · holds / retakes / post-plants per squad member · fights and grenades to learn next, 3 at a time (one you already throw regularly is marked and the next comes up) · what wins by buy · collapsible: what pros do here, deeper breakdowns that sharpen with more matches
- **Squad:** friends in your squad list only (randoms never appear) · you vs your squad · Rating 3.0≈ sub-ratings · **who leads each stat**, with Steam avatars · squad vs a benchmark team: **FACEIT Level 10** (default) or **Premier 20k–25k** · what to work on together · problems that keep coming back · per map: what goes right and wrong · **where each player wins and loses fights** (strong spot / dies alone here / losing this spot) · win rate solo / duo / stack · per friend: trades each way, flash help
- **Coach:** needs 30+ decided duels in the period; each point shows only when the gap is clear over many duels.
  - **Aim style that fits you**, picked from your own numbers, not the best style in general. *Smooth placement*: pre-aim, small corrections, taps and bursts, mid-long fights. *Snappy*: fast flicks, first contact. *Movement-heavy*: peeks and strafes, close fights. Shown with the numbers behind it.
  - **Sensitivity check**: from 15+ flicks of 5°+ at your current setting. *Probably too high / low* only for a big, lopsided gap; a smaller gap is a *slight lean* with no change suggested (tension and tiredness cause overshoots too). A value to try (3–8%, with eDPI and cm/360) needs 40+ flicks and your DPI and sens in *Settings › Mouse*; if you already played that value and it went the other way, it suggests half the step, or staying.
  - **Sensitivity settings compared**: when you change sens or DPI in *Settings › Mouse*, the date is kept (set *Changed on*, or add earlier changes under *Setting history*). All your matches are grouped by the setting they were played with: W–D–L, Premier change, rating, ADR, crosshair placement, time to target / damage / kill, accuracy, flicks over / short.
  - **What's holding you back**: crosshair placement · caught mid-strafe when an opponent swings · slow micro-corrections · slow click timing · big flicks losing · first bullet while moving · fights against two. Each comes with a guide and a drill, then a routine: deathmatch as the core (500 clean kills a day), aim trainer at most 10–20% of play time.
  - **Strengths**: what your numbers show you do well.

</details>

---

## 🧰 Everyday tasks

| I want to… | Do this |
|---|---|
| ✅ Check my newest match | App → *Analyse new demos* · or **scripts/check_latest.bat** |
| 🗂️ Open an older report | App → *Match reports*: newest first, grouped by day |
| 📈 See my progress | App → *Progress* · or **scripts/progress.bat** |
| 🗑️ Delete old progress reports | App → *Progress › Saved reports*: trash icon, or *Delete all but the latest* |
| 🖱️ Get a sensitivity suggestion | App → *Settings › Mouse*: mouse DPI and in-game sens, then a new progress report (*Coach* tab) |
| ⬇️ Get demos automatically | App → *Download latest* · or **scripts/get_latest.bat** (setup below) |
| 🔄 Update the tool | App → *Tools › Demo Checker version* · or **scripts/update.bat** (no git needed; settings, reports and demos are kept) |
| 🤝 Compare with friends | Add them under *Settings › Your squad*: every match then has *You vs your squad* (Squad tab), no full reports needed |
| 💾 Back up or move reports | App → *Tools → Export all reports* / *Import reports…* · or **scripts/export_reports.bat** / **scripts/import_reports.bat** `zip` |
| 🤝 Share the tool | Send the GitHub link · or **scripts/export_tool.bat** for a zip without your settings and reports |
| 👤 Switch player | App → *Settings* |
| ⚡ Analyse faster / lighter | App → *Settings › Analysis*: demos analysed at once, squad analysis on/off, full reports for squad mates on/off (the comparison works without them) |

Good to know:

- ⚡ **Several demos are analysed at once**: half your CPU cores, about 1 per 3 GB of memory, max 4, at lower priority so the PC stays usable.
- 🛡️ **Re-analysing never loses history**: reports whose demo is gone are kept and still count in your progress.
- 💾 **Reports exports** hold your match data only; pages are rebuilt on import. Importing adds what's missing and never removes your reports.

---

## 📥 Getting demos

| Source | What to do |
|---|---|
| 🎮 **CS2** (*Watch › Your Matches*) | Nothing. The tool finds them automatically. |
| 🌐 **Steam match page** (`.dem.bz2`) | Leave them in **Downloads**. The tool unpacks them by itself. |
| 📁 **Any other folder** | App → *Settings → Demo folders* |
| 🤖 **Automatic download** | App → *Download latest* (needs the one-time setup below) |

<details>
<summary><b>Automatic download setup</b></summary>

The app asks for these once and links to where each one is:

| Item | Where |
|---|---|
| Steam Web API key | https://steamcommunity.com/dev/apikey |
| SteamID64 | your Steam profile |
| Match history authentication code | https://help.steampowered.com/en/wizard/HelpWithGameIssue/?appid=730&issueid=128 |
| Share code of your latest match | CS2 → *Watch › Your Matches* → copy share code |
| Steam login for the lookup | ⚠️ use a **second account** if you can: logging in with your main account kicks you out of a running game |

Also needs **Node.js** (LTS, nodejs.org). Valve deletes demos after a while, so download soon after playing.

</details>

---

## 🧪 How it measures

| Term | Meaning |
|---|---|
| **Seen** | Enemy alive, in your view, and the demo says you have line of sight |
| **On target** | Your crosshair is on the opponent's upper body |
| **Hesitation** | On target → first shot. 🟢 < 120 ms · 🟡 120–200 ms · 🔴 > 200 ms |
| **Freeze** | You aimed at the opponent, never fired, and died |
| **Flash worked** | Blinded an enemy for 1 s or more |
| **Traded** | A teammate killed your killer within 5 s |

<details>
<summary><b>More terms</b></summary>

| Term | Meaning |
|---|---|
| **Hit** | A bullet that damaged an enemy (bursts = shots < 0.2 s apart) |
| **Moving** | Faster than 34% of your gun's top speed when you fire (73 u/s with an AK, 77 with an M4, 82 with a pistol). Below that the first shot is fully accurate even while still sliding, which is what a good counter-strafe hits. Shots fired crouched on the ground count as stopped |
| **Peek** | You were moving into the fight when the opponent appeared (otherwise *hold*). *Short strafe*: stopped within ¼ s · *wide swing*: still running ¼ s later · *crouch peek*: crouched at the shot · *Donk slide*: crouched and still moving while spraying · *crab walk*: crouch-walking in · *jiggle*: back the way you came, no shot · *jump peek*: in the air |
| **Peek support** | *Duo*: a teammate within ~15 m · *utility*: the opponent was flashed or hit by an HE just before · *last alive*: no teammate alive (1vX) · *dry*: none of these |
| **Dry peek, no trade** | Flagged only with teammates alive but none close, no utility, and the opponent's crosshair within 40° of you. Peeks that catch the opponent looking elsewhere (a timing) aren't flagged |
| **Flick** | Duels where the opponent appeared 5°+ from your crosshair. *Overshoot*: went past the opponent's head before the shot · *undershoot*: stopped short and needed a second movement · *clean*: one movement. Skipped when he moved a lot on your screen |
| **HE / fire worked well** | 40+ / 30+ damage to enemies |
| **Squad** | The friends in *Settings › Your squad*. Only while that list is empty, a guess: teammates who were on your team in other matches you checked · randoms excluded |
| **Spacing** | Distance to the nearest living teammate when you die, in metres and rifle run time: under 8 m (<1.5 s) close · 8–23 m (1.5–4 s) trade range · 23–38 m (4–7 s) far · more = alone. 1 game unit ≈ 1 inch; a rifle runs ~220 units/s |
| **Round plans** | From positions and bomb events: *rush* = 2+ Ts on a site within 25 s, *execute* = 3+ grenades on the site just before, *contact* = no utility, walking in, *late hit* = after 60 s. Sites come from the map's callouts. Heuristics: check the ▶ 2D replay when a label looks off |
| **Caught together** | Two squad members dead within 3 s, under 8 m apart, to the same enemy or a grenade. Only this is flagged; standing close in a choke or for an instant trade is not |
| **Flash-supported fight** | A teammate's flash went off within 2.5 s and 30 m before the kill/death (Squad tab) |
| **Flashed for / dry** | Tactics tab: the enemy in the duel was blinded (0.7 s+) by your team in the 2 s before, or sat in your team's smoke; otherwise dry. Spots are callouts |
| **Learn next** | Enemy spots your squad died to dry 2+ times in a match (3+ in a progress period), matched to the pro flash that blinds that spot and the pro smoke onto it, preferring ones thrown from where your player stood |
| **Buy** | Average gear value of your team 20 s in: eco < $1,500 · half buy < $3,800 · full buy. Pistol = first round of each half |
| **Tilt check** | Compares your fights after a setback with those after a success: next duel after a lost duel, fights in the round after a lost round, rounds inside a losing streak of 3+. A stage lights up only with 4+ cases and a gap of 10–15 points |
| **Team matrix** | *Standards* = share of squad deaths traded (30%+ is high). *Safety* = whether trades and spacing hold in the round after a lost round (a drop of 10+ points = it cracks) |
| **CS Rating** | Read from the demo (the rating each player had going in + what the server predicted for a win/loss). Premier matches show the CS Rating, Competitive the skill group |
| **Benchmarks** | FACEIT Level 10 (default) or Premier 20,000–24,999. ADR and K/D are the published averages for each (metabot.gg); teamplay targets are coaching rules of thumb (edit `BENCHMARKS` in `src/squad_progress.py`) |

</details>

<details>
<summary><b>Details and limitations</b></summary>

- Duels where you were already spraying, several enemies were visible, or you held a knife/grenade are left out of the headline numbers (still in `duels.csv`).
- Line of sight is the game's own approximation; smokes and flashes don't block it in duel detection.
- Eye height is fixed at standing height (crouch duels are a degree or two off).
- Peeks: shadows, perspective and the right-eye advantage aren't in the demo. *Duo* is distance only: a teammate 15 m away behind a wall still counts.
- Sensitivity: the demo doesn't store your sensitivity, only how your flicks land; tiredness or a new setup also cause overshoots. Change one thing at a time.
- **First demo ever?** With nothing to compare against, the tool can't tell friends from randoms, so the Squad tab says so. *Settings › Your squad* then lists every teammate from that match: add your friends and analyse the demo again. From 3 analysed matches on, only regular teammates are suggested.
- CS2 doesn't record who queued together: not in the `.dem`, and not in Valve's match file (`.dem.info`: its player list has no party IDs for CS2 matches). So the squad is your list in *Settings › Your squad*; with an empty list it is guessed from your match history (use *never in my squad* for a random who keeps showing up). If Valve ever adds party IDs back, `src/parties.py` picks them up automatically.
- Timing resolution is one server tick (15.6 ms).
- Radar images are downloaded once per map into `maps/`. Offline, the 2D view uses a traced outline.
- Weapon and grenade icons are downloaded once into `cache/icons/`. Offline, simple drawn icons and weapon names are used instead.
- Match dates come from the `.dem.info` file CS2 saves next to each demo. Without it the date is estimated from the match ID between your dated matches (never later than the download date), marked ≈.
- The same match saved under two file names (`match730_<id>_….dem` and `<id>_….dem`) gets one report; the extra one is moved to `results/_duplicates/`.

</details>

---

## 🏆 Rating 3.0 estimate

HLTV publishes the *structure* of Rating 3.0 but not the formula. The tool rebuilds it from the demo and calibrates it on real HLTV ratings from pro matches.

| Rating | Typical error vs HLTV |
|---|---|
| **3.0≈** (main) | ±0.08 |
| 2.0≈ (community formula) | ±0.12 |

<details>
<summary><b>Recalibrate with more pro matches (optional)</b></summary>

1. From an HLTV match page, download the demos → extract the `.dem` files into a **`proDemo`** folder next to the tool.
2. On the same page press **Ctrl+S** → save into `proDemo` (*Webpage, HTML only*).
3. Repeat for more series (10+ maps), delete `rating3_params.json`, run **scripts/rating3_calibrate.bat**.
4. Run **scripts/rerun_all.bat** so every report uses the new calibration.

Results: `proDemo/calibration_report.txt`. To compare 2.0≈ and 3.0≈ on your own matches: **scripts/compare_ratings.bat**.

</details>

---

## ♟️ Pro playbook (optional)

Learn from pro matches on your maps:

1. Download pro demos (HLTV match pages → *GOTV Demo*), unzip the `.dem` files into **`proDemo/`**.
2. Run **scripts/pro_playbook.bat**. New demos are parsed once and cached in `cache/pro/`; the playbook is built from everything cached, so you can **delete the .dem files afterwards** and add new ones later: they add to it. Keep `cache/pro/` (delete one file there to drop that demo; `--only-present` builds from the demos in `proDemo/` only).
3. The Tactics tabs then suggest pro flashes and smokes for the fights your squad keeps taking dry (with the demo and tick to watch them), and show **What pros do here**: their plans per site, the grenades thrown in their hits (from → lands at), flashes that blinded CTs, post-plant spots, CT setups and early utility.

The readable summary is `proDemo/pro_playbook.md` (plans, grenades per site, flashes by the spot they blind, smokes by the spot they cover, CT setups): share it to refine the standard approaches in `src/tactics/playbook.py`. Same `proDemo/` folder as the Rating 3.0 calibration; adding demos later only parses the new ones.

---

## 📁 Files

| Where | What |
|---|---|
| **`Demo Checker.bat`** | Start here |
| `config.example.json` · `rating3_params.json` | Steam details template · Rating 3.0 calibration |
| `scripts/` | Command-line shortcuts (`check.bat`, `progress.bat`, `get_latest.bat`, …) |
| `src/` | The tool's code · `src/tactics/` = the optional Tactics add-on (the tool works without it) |
| `docs/` · `tests/` | Dev story, screenshots (`docs/screenshots/`) · automated tests |
| `results/<date>_<map>/` | One folder per match: `report.html`, `stats.json`, `duels.csv`, `shots.csv`, `replay.json` (the page is rebuilt from these) · `players/<friend>/` for each squad mate when full squad reports are on |
| `results/_progress/` | Progress reports |
| `demos/` · `maps/` | Downloaded/unpacked demos · radar images |
| `checker_settings.json` · `config.json` · `cache/` | 🔒 Your settings (player, squad, mouse DPI/sens) and Steam details (never shared) |
| `.installed_commit` | Which version a downloaded (non-git) copy was updated to, so the app can tell if a newer one is out |

<details>
<summary><b>Command-line options</b></summary>

```text
scripts\check.bat [demo|folder] [--latest] [--player NAME|STEAMID64] [--add-dir FOLDER]
          [--no-open] [--no-2d] [--offline] [--hesitation-ms 150]
scripts\progress.bat [--days 14 | --from 2026-11-01 --to 2026-11-30 | --all]
scripts\get_latest.bat [--all] [--setup]
scripts\rerun_all.bat [--yes]
scripts\rerender.bat [--force]
scripts\update.bat
scripts\export_reports.bat [zip]
scripts\import_reports.bat zip
scripts\rating3_calibrate.bat [--dry-run] [--no-swing-tune]
scripts\compare_ratings.bat [--limit 20] [--dir FOLDER]
scripts\pro_playbook.bat [--only-present]
```

</details>

<details>
<summary><b>🛠️ Troubleshooting</b></summary>

| Problem | Fix |
|---|---|
| "No supported Python found" | Install Python 3.13 (Quick start, step 1) |
| Dates look wrong | Keep the `.dem.info` file next to each demo (without it, dates are estimated from the match ID, marked ≈) |
| No radar image in 2D review | Go online once, or put `<map>.png` + `<map>.txt` into `maps/` |
| Old report looks out of date | Run **scripts/rerender.bat** (rebuilds pages from saved data, demo not needed) |
| A section is empty in an old report | Run **scripts/rerun_all.bat** (needs the demos) |
| A demo shows **failed** | The reason is under its file name on *Demos* (e.g. your player isn't in that match). It's skipped by *Analyse all new*; select it and *Analyse selected* to retry |

</details>

---

## 🔒 Privacy

- Everything runs locally. Nothing is uploaded.
- Your Steam API key and logins live in `config.json` / `cache/`. They're git-ignored and never included in any export.
- A **reports export** contains your match data, including players' names and Steam IDs from the scoreboard. Share it only with people you'd show your reports to.
- The update check asks GitHub (api.github.com) which version is latest; nothing about you is sent. Turn it off in *Tools › Demo Checker version*.
- Steam profiles are fetched with your own API key. Radar images come from Valve's game files; weapon icons from a public GitHub mirror of the game's icons.

## 🙏 Credits

- [demoparser2](https://github.com/LaihoE/demoparser) by LaihoE: the demo parser everything is built on
- [counter-strike-icons](https://github.com/Juknum/counter-strike-icons) by Juknum: weapon, gear and grenade icons for the 2D review (downloaded on your PC, not stored in this repo; the icons are Valve's)
- [node-globaloffensive](https://github.com/DoctorMcKay/node-globaloffensive) and [node-steam-user](https://github.com/DoctorMcKay/node-steam-user): match-history lookup
- Rating 2.0≈ follows the community reverse-engineering of HLTV Rating 2.0; Rating 3.0≈ uses HLTV's published Rating 3.0 description. Not affiliated with HLTV or Valve.

## 📄 License

[MIT](LICENSE)
