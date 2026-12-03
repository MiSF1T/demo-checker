"""Standard approaches per map, used to suggest what a squad could try instead.

Well-established pro patterns for the active duty pool (Ancient, Anubis, Cache, Dust II, Inferno,
Mirage, Nuke). They are starting points, not exact lineups: learn the smokes for your own setups.
`pro` notes come from the pro playbook (scripts/pro_playbook.bat, Dec 2026 sample: 34 demos).
"""

GENERIC = dict(
    execute="Full execute: smoke the CT rotation and the main angle, flash just before the entry, molly the "
            "closest corner, plant with two players watching the entrances.",
    contact="Contact play: no utility, the whole team shift-walks into a site and opens fire together. Works against "
            "passive setups that wait for utility; mix it in after a few loud executes.",
    fake="Fake one site with a smoke + a few shots, wait for a rotation call, hit the other site 15–20 s later.",
    slow="Default first: take map control with one or two players per lane, look for a pick, hit late with utility "
         "you kept.",
    post_plant="After the plant, play crossfires covering the bomb from two angles and keep a molly/HE for the "
               "defuse. Don't peek to look for kills; let them come to you.",
    ct_stack="Stack the site that keeps falling: an extra player plus a smoke/molly on its main choke at ~0:20.",
    ct_retake="Retake together: wait for teammates, throw a smoke and two flashes, then go in at once. "
              "One-by-one retakes lose. Down a player after the plant? Pros win that under 10% of the time (14 of 213): save.",
    ct_aggr="Take early info aggressively once or twice a half (with a teammate and a flash) to break their "
            "default and get a pick.",
    anti_rush="Against rushes: molly or HE the choke at the start of the round, hold off-angles and fall back "
              "for the trade instead of fighting all five alone.",
)

MAPS = {
    "de_mirage": dict(
        A="Smokes CT, Jungle and Stairs, flash over Ramp, enter from A Ramp and Palace together.",
        B="Smokes Market window and door (and short), molly Bench, enter from Apartments with a flash.",
        mid="Smoke Window, take Connector/Short and split A (Connector + Ramp) or B (Short + Apps).",
        ct="2 A (Stairs/Ticket + Jungle), 1 Window/Short, 2 B (Van/Bench + Market).",
        retake_A="From CT and Jungle together, smoke Palace/Ramp exits.",
        retake_B="From Market and Short at the same time, flash over Bench.",
        pro="T: Window smoke from T Spawn in about half the rounds. A hits flash from Palace Alley and T Ramp over Stairs; "
            "B hits flash from Apartments onto the site (won 9 of 12). CT: molly Apartments from B and Top of Mid "
            "from Window early; smoke Mid from A site (78% won) and Palace from Jungle or CT Spawn (~80%)."),
    "de_inferno": dict(
        A="Take Apartments and Mid together, smoke Library and Arch/CT side, flash over Apartments balcony.",
        B="Win Banana first, then smoke CT and Coffins, molly New Box and Dark, enter Banana with flashes.",
        mid="Banana control early (molly Car/Coffins) gives the B threat and lets you hit A later.",
        ct="2 B (Banana control with molly/HE early), 1 Arch/Mid, 2 A (Pit + Apartments/Short).",
        retake_A="From Arch and Library together.",
        retake_B="From CT and Banana if you still hold it; smoke Coffins.",
        pro="CT: smoke and HE/molly Banana in the first 20 s in about half the rounds; pop-flash from B site blinds "
            "Banana (46 blinded in 22 throws). T: B executes won 14 of 23 (molly onto B from Banana: 11 of 13); flash "
            "Banana from T Ramp before taking it."),
    "de_nuke": dict(
        A="Smoke Mini/Heaven angles, flash Hut/Main, hit through Hut and Main together; Heaven is the key.",
        B="Take Ramp or Outside (Secret), smoke the Outside cross, hit B through Ramp + Secret together.",
        mid="Outside control (smokes cross + garage) splits CTs between A and B Secret.",
        ct="Outside player early (Garage/Mini), Ramp anchor, A Heaven + Hut, B Site.",
        retake_A="Drop from Heaven with flashes, one from Vent/Mini.",
        retake_B="Through Vents and Ramp at the same time.",
        pro="T: Outside smokes in most rounds; A hits smoke the site from Outside and flash it from Lobby. CT: molly "
            "Outside early, smoke Control from Ramp and Squeaky from A site or Rafters (~68% won)."),
    "de_dust2": dict(
        A="Long A with a smoke on Cross/CT and a flash, or Short (Catwalk) with a smoke on CT; plant default.",
        B="Tunnels execute: smoke Door and Window, flash over, molly Back Plat.",
        mid="Mid to B split (smoke Mid doors) or Catwalk to A with Long players.",
        ct="2 Long/A site, 1 Mid/Short, 2 B (Window + Site/Car).",
        retake_A="From CT and Short together.",
        retake_B="From Window and Door at the same time, flash through Door.",
        pro="CT: smoke Upper Tunnel from B and Long Doors from Long early; most CTs sit B/Mid at 0:15. T: utility "
            "executes won 11 of 20, contact plays and late hits 25 of 35; B hits flash from Upper Tunnel onto the site."),
    "de_ancient": dict(
        A="Hit A from A Main and Donut together: smoke the CT side and the Temple angle, flash Main.",
        B="Hit B from B Ramp and Cave together, smoke the CT side of B, molly the close corners.",
        mid="Mid is the key: take it with a smoke on the CT side and split to A (Donut) or B (Cave).",
        ct="2 A, 1 Mid (Donut/Cave info), 2 B; fight for Mid early with utility.",
        retake_A="From CT and Donut together.",
        retake_B="From CT and Cave together.",
        pro="T: executes onto A won 7 of 7, default B hits 7 of 8; contact plays into A only 5 of 12. CT: early "
            "flash and molly from House into Mid; smoke T Side Lower from CT Spawn (11 of 13 won)."),
    "de_anubis": dict(
        A="Split A from A Main and the Canals/Connector, smoke the CT side and the heaven angle.",
        B="Hit B from B Main with a smoke on the CT side and a flash; Canals/water players split.",
        mid="Mid/Canals control lets you split either site; it's where most rounds are decided.",
        ct="2 A, 1 Mid/Canals, 2 B; contest Canals with utility early.",
        retake_A="From CT and Connector together.",
        retake_B="From CT and Canals together.",
        pro="Small sample (2 demos): T won most hits; Mid smoke from Ruins won 7 of 7. CT stacks of 3 on A won "
            "1 of 8."),
    "de_cache": dict(
        A="A Main with smokes on the CT side (Highway/Forklift), flash and enter together; Squeaky splits.",
        B="B Main with a smoke on Heaven/CT side, or Mid into B; HE/molly the B site corners.",
        mid="Mid control (smoke the CT side) splits A (Squeaky) and B (Mid).",
        ct="2 A, 1 Mid, 2 B; one player can take Mid info early with a flash.",
        retake_A="From CT and Highway together.",
        retake_B="From Heaven and CT together.",
        pro="T: contact plays into A won 9 of 12, A executes 8 of 21; flashes from Long A over A Main blind the "
            "site. CT: smoke B Main from B site (80% won), Garage from Connector or Mid, A Main from A site or Truck."),
}


def for_map(name: str) -> dict:
    return MAPS.get(name, {})
