# NFL draft: who each team re-signs, round 3 results (Lane 321)

Run once on 2026-12-10 (UTC) under [the round 3 preregistration](2026-12-09-nfl-draft-resign-round3-preregistration.md),
`python -m research.draftsim.value --task resign-gate-round3`, on the dev store (`localhost:5432/commish`). The
numbers are copied from [2026-12-09-nfl-draft-resign-round3-results.json](2026-12-09-nfl-draft-resign-round3-results.json).
The verdict went into dev's `draftsim/gates` version 4. Production gets it when the coordinator runs the same task
there.

This is the **third look** at the holdout (expiries 2022 to 2025, 2,820 events), trained on expiries 2013 to 2021
(4,636 events), with the thresholds unchanged. Read the pass with that in mind.

## Verdict: pass. The calibrated trees ship and the re-sign label drops

| Model | Role | Brier | Skill (needs at least 0.10) | Slope (needs 0.8 to 1.2) | Verdict |
|---|---|---:|---:|---:|---|
| Trees, cross-fit isotonic, clipped | primary, gated | 0.2085 | 0.138 pass | 1.163 pass | **pass** |
| Trees, uncalibrated (round 3 features) | descriptive | 0.2088 | 0.137 | 1.223 | not gated |
| Trees, Platt on the same out-of-fold scores | descriptive | 0.2086 | 0.138 | 1.203 | not gated |
| Fallback: group x two-season starter x rank band | descriptive | 0.2354 | 0.027 | 0.883 | not gated |
| Position base rate | the reference | 0.2419 | 0 | | |

Round 2 for comparison: trees skill 0.137, slope 1.235; fallback skill 0.024, slope 0.885.

The pass is narrow. The two-season starter read moved the uncalibrated trees' slope only from 1.235 to 1.223. The
isotonic calibrator brought it to 1.163, inside the band with 0.037 to spare. Platt's out-of-fold fit is close to
the identity (coefficient 1.017, intercept 0.012): inside the training years the trees were already calibrated, so
most of the holdout's remaining timidity is a shift between the training years and 2022 to 2025 that no
calibrator fitted on training years can see. The isotonic map's flat steps help the slope; they also make the
odds coarse (59 steps in the gate's calibrator).

## Reliability on the holdout (10 equal-width bins)

| Predicted | Calibrated trees: events | mean predicted | observed | Fallback: events | mean predicted | observed |
|---|---:|---:|---:|---:|---:|---:|
| 0.0 to 0.1 | 33 | 0.055 | 0.091 | 0 | | |
| 0.1 to 0.2 | 72 | 0.165 | 0.222 | 0 | | |
| 0.2 to 0.3 | 732 | 0.275 | 0.276 | 182 | 0.295 | 0.302 |
| 0.3 to 0.4 | 892 | 0.333 | 0.343 | 645 | 0.373 | 0.372 |
| 0.4 to 0.5 | 328 | 0.449 | 0.421 | 1,605 | 0.435 | 0.420 |
| 0.5 to 0.6 | 392 | 0.557 | 0.648 | 185 | 0.567 | 0.638 |
| 0.6 to 0.7 | 103 | 0.667 | 0.806 | 33 | 0.626 | 0.636 |
| 0.7 to 0.8 | 114 | 0.744 | 0.842 | 114 | 0.736 | 0.702 |
| 0.8 to 0.9 | 147 | 0.836 | 0.864 | 32 | 0.898 | 0.719 |
| 0.9 to 1.0 | 7 | 0.933 | 0.857 | 24 | 0.906 | 0.833 |

The trees still read the likely re-signings low on the holdout: from 0.5 to 0.8 the observed rate runs 0.09 to
0.14 above the prediction.

## What the two-season read says (descriptive)

On the holdout, players who started in either of the last two seasons were re-signed at 0.451 (1,383 events),
the rest at 0.422 (1,437). Round 2's one-season flag split them 0.51 and 0.40: the two-season flag is broader and,
on its own, separates less. Its purpose is the pack's read of players hurt in the partial season.

## The new deal's cost (an input, no gate)

Unchanged: holdout mean absolute error 0.0109 of the cap on 1,231 holdout re-signings.

## A data fix found after the run: the source's pairs of clubs

A contract the source lists under two clubs (`LV/BAL`) was put on the last of them. The pair has no fixed order:
in one dev trade both players read `LAR/CLE`, one who left Cleveland and one who joined it. Maxx Crosby's 2025
deal reads `LV/BAL` while he played every 2026 game for Las Vegas, so the pack had him on Baltimore. From this
lane on, `load_inputs` puts a pair contract on the club the player's seasons put him with (the pair's one club he
played for in the latest season of the deal), and keeps the source's club without that evidence. 666 of 1,719
pair contracts move.

The fix changes 88 of the 7,456 gate events (their club and so their label). It was found after the one run, so
the recorded verdict stands on the data as it was. Measured afterwards on the corrected events, descriptively and
not recorded: the calibrated trees give skill 0.131 and slope 1.129, still inside both thresholds.

See the lane report for the rebuilt pack's expiring players, the spot checks and the overlap with PFF's needs.
