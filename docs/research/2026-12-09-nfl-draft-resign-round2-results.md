# NFL draft: who each team re-signs, round 2 results (Lane 320)

Run once on 2026-12-09 under [the round 2 preregistration](2026-12-09-nfl-draft-resign-round2-preregistration.md)
(with its amendment A1, committed before any fit on the store),
`python -m research.draftsim.value --task resign-gate-round2`, on the dev store (`localhost:5432/commish`). The
numbers are copied from [2026-12-09-nfl-draft-resign-round2-results.json](2026-12-09-nfl-draft-resign-round2-results.json).
The verdict went into dev's `draftsim/gates` version 3. Production gets it when the coordinator runs the same task
there.

This is a second look at round 1's holdout (expiries 2022 to 2025, 2,820 events), trained on the same expiries
2013 to 2021 (4,636 events), with round 1's thresholds.

## Verdict: fail on calibration slope. The improved fallback ships, labeled

| Model | Role | Brier | Skill (needs at least 0.10) | Slope (needs 0.8 to 1.2) | Verdict |
|---|---|---:|---:|---:|---|
| Gradient-boosted trees | primary, gated | 0.2088 | 0.137 pass | 1.235 fail | **fail** |
| Round 1's logistic, round 2 features | descriptive | 0.2196 | 0.092 | 1.033 | not gated |
| Fallback: group x starter x rank band | ships | 0.2361 | 0.024 | 0.885 | not gated |
| Position base rate | the reference | 0.2419 | 0 | | |

For comparison, round 1: logistic skill 0.070, slope 0.956; its fallback skill 0.045, slope 0.905.

The trees separate re-signings from departures well enough (skill 0.137, the best of any re-sign model so far) but
their probabilities are too timid: a slope of 1.235 says the holdout outcomes swing about a quarter more than the
trees predict. The preregistered band is 0.8 to 1.2 and it is not loosened. The logistic on the same features is
well calibrated but short of the skill floor. Neither threshold was moved, and there is no third attempt today.

The new fallback, which ships, is coarser than round 1's on the holdout (skill 0.024 against 0.045): position group
x starter x worth band separates starters from depth, but the group cells lose round 1's age signal and the
14-position detail. It is what the preregistration fixed for a failure, so it ships with the label "Re-signing odds
use past rates by position, starting role and play".

## What the new features say (descriptive)

On the holdout, starters at E were re-signed at 0.51 (1,031 events), everyone else at 0.40 (1,789). The logistic's
standardized coefficients on the round 2 features: guarantee at signing +0.51, share in E -0.13, share in E-1 -0.16,
starter +0.06, first-round pick -0.02, option exercised +0.01, worth rank -0.19 (better rank, higher odds), with
worth `V` +0.37 and age -2.23 (its square +1.78) as before. Snap shares and worth overlap heavily, so their separate
signs mean little.

The fallback's starter cells, on the training events (re-signed / events): quarterback starters in the top 10,
17 of 20; 11 to 32, 13 of 29. Specialists who start, 147 of 191. Wide receiver starters in the top 30, 23 of 39;
31 to 96, 57 of 152. Non-starters ranked past the starters, 0.37 to 0.44 in every group but the specialists (1 of 11).

## The new deal's cost (an input, no gate)

Unchanged from round 1: holdout mean absolute error 0.0109 of the cap on 1,231 holdout re-signings.

## Pro Bowl and All-Pro

Skipped, as preregistered: nflverse carries them only as career totals on the draft picks file, which would leak
honors won after the expiry.

## Specialists' needs

A ruling, not a model: K, P and LS needs are bounded to `[0.7, 1.0]` (`SPECIALIST_NEED_FLOOR`,
`SPECIALIST_NEED_CEILING` in `research/draftsim/value/teams.py`). In the rebuilt 2027 dev pack, teams with a
specialist among their top three needs fell from 16 to 3 (Buffalo, Chicago, San Francisco: deep rosters whose third need is at or under 1.0 anyway).

See the lane report for the rebuilt pack's need profiles, the expiring players, the spot checks and the overlap
with PFF's needs.
