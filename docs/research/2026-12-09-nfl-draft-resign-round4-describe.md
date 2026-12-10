# NFL draft: who each team re-signs, round 4, the descriptive run (Lane 326)

Run on 2026-12-10 (UTC) under [the round 4 preregistration](2026-12-09-nfl-draft-resign-round4-preregistration.md)
and its amendment A1, using `python -m research.draftsim.value --task resign-round4-describe` on the dev store
(`localhost:5432/commish`). The numbers are copied from
[2026-12-09-nfl-draft-resign-round4-describe.json](2026-12-09-nfl-draft-resign-round4-describe.json), the run under
A1. **Nothing here is a gate.** Every expiry year from 2022 to 2025 was already used three times, and the
expiries after the 2026 season, round 4's holdout, have no labels until the 2027 league year. Round 3 stays in the
pack and `draftsim/gates` is unchanged.

The run trains on expiries 2013 to 2021 and describes expiries 2022 to 2025, as rounds 1 to 3 did. The cases are
read the way a 2027 pack reads them, with each round fitted on every event a 2027 pack can label (2013 to 2025).

## Two runs, and why there is an amendment

The first run used the preregistration as committed, with window events for first-round deals only. It moved the
young first-round quarterbacks but left the Chargers receivers flat: McConkey 0.32, Harris 0.33, Lambert-Smith
0.33, Thompson 0.30, with Puka Nacua at 0.36. The cause is a selection in the events. A good rookie is usually
extended the league year before his deal's last season, so his rookie deal's event ends a season early, labeled
re-signed. Rookie deals that reach their last season are mostly the ones the club let run out. Amendment A1 gives
every rookie deal a window event and adds the `rookie_window` read. It was committed before any gate run.

## On 2022 to 2025 (descriptive)

| Model | Events described | Brier | Skill | Slope | Rookie-deal Spearman | Top minus bottom quartile |
|---|---:|---:|---:|---:|---:|---:|
| Round 4 (A1), all round 4 events | 4,206 (1,386 window) | 0.1857 | 0.207 | 1.031 | 0.865 (1,903 events) | 0.522 |
| Round 4 (A1), round 3's events only | 2,820 | 0.2048 | 0.160 | 1.182 | 0.622 (517) | 0.291 |
| Round 3, round 3's events | 2,820 | 0.2104 | 0.131 | 1.129 | 0.602 (517) | 0.270 |
| Round 4 as first preregistered, all its events | 2,909 (89 window) | 0.2064 | 0.150 | 1.067 | 0.618 (606) | 0.309 |

Round 3's row is the descriptive re-check of Lane 321's corrected events (skill 0.131, slope 1.129), reproduced.
On round 3's own events, round 4 improves the Brier score from 0.2104 to 0.2048. Its slope, 1.182, sits close to
the 1.2 ceiling. The rookie-deal check holds on every row. It is weakest on round 3's events, where the selection
above has already removed the extended players.

Reliability of round 4 (A1) on all its described events (bins, events, mean predicted, observed): 0.0-0.1 565,
0.046, 0.058 | 0.1-0.2 68, 0.155, 0.221 | 0.2-0.3 588, 0.238, 0.226 | 0.3-0.4 1,624, 0.339, 0.344 | 0.4-0.5 431,
0.439, 0.448 | 0.5-0.6 241, 0.549, 0.568 | 0.6-0.7 260, 0.653, 0.750 | 0.7-0.8 115, 0.783, 0.765 | 0.8-0.9 297,
0.852, 0.872 | 0.9-1.0 17, 0.954, 0.882.

By option status, among the described events: not eligible 3,986 events re-signed at 0.375, not yet decided 150
at 0.653, exercised 44 at 0.568, declined 26 at 0.308.

## The cases, as a 2027 pack reads them

| Player | Club | Worth (2027) | Round 3 | Round 4 as first preregistered | Round 4 (A1) |
|---|---|---:|---:|---:|---:|
| Ladd McConkey | LAC | 14.6 | 0.297 | 0.322 | 0.456 |
| Tre Harris | LAC | 12.9 | 0.297 | 0.335 | 0.456 |
| Quentin Johnston | LAC | 12.6 | 0.297 | 0.302 | 0.318 |
| KeAndre Lambert-Smith | LAC | 1.9 | 0.297 | 0.335 | 0.342 |
| Brenen Thompson | LAC | 0.3 | 0.311 | 0.302 | 0.143 |
| Caleb Williams | CHI | 45.0 | 0.453 | 0.772 | 0.771 |
| Jayden Daniels | WAS | 25.8 | 0.343 | 0.672 | 0.672 |
| Drake Maye | NE | 51.5 | 0.614 | 0.772 | 0.881 |
| Michael Penix Jr. | ATL | 19.9 | 0.320 | 0.490 | 0.619 |
| Bo Nix | DEN | 37.4 | 0.405 | 0.716 | 0.714 |

Quentin Johnston's option was exercised (his deal runs through 2027), so the read is of his option year, and
exercised options lead to re-signing at about the base rate. Lambert-Smith is a 2025 fifth-rounder, read two
seasons before his deal's last season.

Needs in the same reads: the Chargers' wide receiver need is 1.095 under round 3 and 1.080 under round 4 (A1).
The Jets' quarterback need is 1.599 and 1.600. A receiver's chance to re-sign counts only after his deal ends.
McConkey's deal runs through 2027 and Harris's through 2028, so the first need season, 2027, holds all four of
the Chargers' young receivers at full worth under either round. Their need stays close to the league median.

## What happens next

Round 3 ships. Round 4's gate (`--task resign-gate-round4`) runs once on or after 2027-09-10, on the expiries
after the 2026 season, trained on 2013 to 2025. A pass records `resign_round: 4` and the pack switches. If the
coordinator rules a different holdout, that ruling is an amendment committed before the run.

## Amendment A2: adopted as an interim (2026-12-10)

The coordinator ruled that this run is a declared fourth look and that round 4 (A1) goes into the pack as an
interim if it passes three checks.

- Skill gain over round 3 on round 3's events: 0.029, against the required 0.02.
- Slope on round 3's events: 1.182, inside 0.8 to 1.2.
- Rookie-deal checks: passed, on round 3's events and on all of round 4's.

`--task resign-adopt-round4-interim` reran the same computation on dev and recorded `draftsim/gates` version 6
with `resign_round: 4` and `resign_status: "interim, fourth look"`. It also recorded the `resign:interim`
fallback piece: "The chance to re-sign comes from a newer model, adopted early and checked again in March before
the draft".

The dev pack rebuilt on that record (`2027-20261210T0544Z`) reads the A1 column of the case table above. Its
Chargers wide receiver need is 1.080 and its Jets quarterback need is 1.600.

The confirmatory gate (`--task resign-gate-round4`) runs on or after 2027-03-25. It judges the expiries after the
2026 season whose outcome is known by then, and reports how many it excludes. A failure returns the pack to
round 3 through the gate artifact.
