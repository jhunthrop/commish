# NFL draft: who each team re-signs, round 3 (preregistration, Lane 321)

Committed 2026-12-09, before any round 3 model was fitted on the store. Round 1 is
[2026-12-09-nfl-draft-resign-preregistration.md](2026-12-09-nfl-draft-resign-preregistration.md) and its
[results](2026-12-09-nfl-draft-resign-results.md); round 2 is
[2026-12-09-nfl-draft-resign-round2-preregistration.md](2026-12-09-nfl-draft-resign-round2-preregistration.md)
and its [results](2026-12-09-nfl-draft-resign-round2-results.md). Round 2's trees passed on skill (0.137) and
failed on calibration slope (1.235, too timid); its fallback shipped.

## 0. This is the third look at the same holdout

Round 3 is judged on the same events, the same training years (expiries 2013 to 2021) and the same holdout
(expiries 2022 to 2025) as rounds 1 and 2. The holdout has now been seen twice, and both the feature change and
the recalibration below were chosen knowing round 2's result on it. A pass here is weaker evidence than a pass
in round 2 would have been, and much weaker than one in round 1. To keep it as honest as a third look can be:

- the thresholds are unchanged: Brier skill against the position base rate of **at least 0.10**, calibration
  slope **between 0.8 and 1.2**, both on the holdout;
- one model is primary and only it is judged. Everything else below is description and cannot pass the gate;
- the trees' hyperparameters are round 2's amendment A1, unchanged. The calibrator, its folds and its clip are
  fixed here. There is no tuning, no feature selection and no fourth attempt today.

Everything in round 1's sections 2 (events and labels), 7 (the new deal's cost) and 8 (into the pack), and
round 2's sections 2.3 to 2.6, is unchanged.

## 1. Why

Round 2's trees rank re-signings well but their probabilities are too timid: the holdout outcomes swing about a
quarter more than the trees predict. A calibrator fitted on out-of-fold scores corrects exactly that kind of
error without touching the ranking.

Separately, the pack read the starter flag and snap share from the partial 2026 season, so established
quarterbacks who missed games read as depth (Hurts 0.47, Lamar Jackson 0.39, Daniels 0.47 against Goff, Burrow
and Love at 0.84). One season is a thin read of a starting role in training too: a starter hurt in his last
season looks like a backup.

## 2. Features: round 2's, with the two-season read

Round 2's features, with two changes, read the same way in training and in the pack:

1. **Starter flag (changed).** He started by snaps (round 2, 2.2: his depth slot at his club inside the
   position's starters) in **either** of the last two observed seasons. In training those are E and E-1. In
   the pack they are `o` and `o - 1`, with `o = min(E, draft year - 1)` as in round 2, section 7. No row in a
   season means he did not start in it.
2. **Snap share (added column).** `share_max`, the larger of his share in the two seasons. The per-season shares
   (`share`, his share in E or `o`; `share_prev`, in E-1 or `o - 1`) stay as they are.

No other feature changes. The trees' monotone constraints gain `share_max` (increasing); the rest are round
2's (increasing in `V`, `share`, `share_prev`; decreasing in the scaled worth rank).

Worth `V` and the worth rank are not changed: in the pack a deal ending in the draft year or later reads
projected worth (round 2, section 7), and only a deal ending the season before the draft reads the partial
season's `V`. This is named, not changed.

## 3. The model: calibrated trees

**Primary: round 2's trees, recalibrated by cross-fit isotonic regression.**

1. **Trees.** scikit-learn `HistGradientBoostingClassifier` with round 2's amendment A1 settings
   (`loss = log_loss`, `learning_rate = 0.05`, `max_iter = 100`, `max_leaf_nodes = 8`, `min_samples_leaf = 80`,
   `l2_regularization = 1.0`, `early_stopping = False`, `random_state = 0`), on round 2's inputs plus
   `share_max`.
2. **Folds.** The training expiry seasons in order, split into 5 contiguous blocks
   (`numpy.array_split`): 2013 and 2014, 2015 and 2016, 2017 and 2018, 2019 and 2020, 2021.
3. **Out-of-fold scores.** For each block, trees fitted on the other four blocks score that block's events.
4. **Calibrator.** scikit-learn `IsotonicRegression(increasing=True, out_of_bounds="clip", y_min=0, y_max=1)`,
   fitted on the out-of-fold scores against the labels.
5. **Final model.** The trees refitted on all of 2013 to 2021. A probability is the calibrator applied to their
   score, clipped to **[0.01, 0.99]**. The clip is fixed here because isotonic regression's end blocks can be
   exactly 0 or 1: no club re-signs anyone with certainty, and a certainty would put an infinite logit in the
   slope.

**Descriptive only, never gated:**

- the uncalibrated trees on round 3's features (what the calibrator changes);
- **Platt scaling** as the named alternative calibrator: an unpenalized logistic regression of the label on the
  logit of the same out-of-fold scores, applied to the refitted trees' scores. It is a comparison, not a
  second try: it cannot pass the gate and does not ship whatever it scores;
- the fallback of section 6, on the holdout.

## 4. The gate

On the primary model only, the holdout 2022 to 2025 after training on 2013 to 2021, as in rounds 1 and 2:

- Brier skill `1 - Brier(model) / Brier(base)`, the base being each of the 14 positions' training re-sign rate:
  **at least 0.10**;
- calibration slope, the unpenalized logistic regression of the holdout label on the model's logit: **0.8 to
  1.2**.

Both must pass. A **reliability table** is reported for the primary model and for the fallback on the holdout:
10 equal-width bins of the predicted probability (`[0, 0.1)` to `[0.9, 1.0]`), each with its events, mean
prediction and observed rate. It is a description, not a gate.

The verdict is recorded as the next `draftsim/gates` version (`resign_model` true on a pass).

## 5. On a pass

The pack uses the calibrated trees and the `resign` fallback label drops. The pack fits them on every event it
can label (round 1, section 8: expiries 2013 through the draft year minus 2) by the same recipe: 5 contiguous
blocks of those expiry seasons, out-of-fold scores, isotonic calibrator, trees refitted on all of them, the clip.
For a 2027 pack that is 2013 to 2025 in blocks 2013 to 2015, 2016 to 2018, 2019 to 2021, 2022 and 2023, 2024 and
2025.

## 6. On a failure: the fallback, defined with the two-season read

Round 2's fallback stays: empirical rates by position group (QB, RB, WR, TE, OL, DL, LB, DB, ST) x starter flag x
worth rank band, shrunk toward his position's training rate with 3 pseudo events, a position with no training
events reading the overall rate. Its **starter flag is section 2's two-season flag**, in its training cells and
in every read. The rank bands are round 2's. It ships with the label "Re-signing odds use past rates by
position, starting role and play".

## 7. Not gated, also in this lane

- **A data check.** Round 2 saw a second "Justin Jefferson" (a Cleveland linebacker) and Maxx Crosby on
  Baltimore. Both are traced through `nfl_contracts` and the roster build and called source data or our join;
  only a join of ours is fixed, with a test. No model input changes because of it unless it is ours.
- **Spot checks** of round 2's 15 players and the distribution of the pack's odds, the rebuilt dev pack's top 5
  expiring players per team, and the overlap with PFF's needs as Lane 320 measured it.

## 8. Results

`python -m research.draftsim.value --task resign-gate-round3 --results PATH` runs once on dev, records the
verdict and writes `docs/research/2026-12-09-nfl-draft-resign-round3-results.md` and its JSON. It replaces
`resign-gate-round2`.
