# NFL draft: who each team re-signs, round 4 (preregistration, Lane 326)

Committed 2026-12-10 (UTC), before any round 4 model was fitted on the store. Round 3 is
[2026-12-09-nfl-draft-resign-round3-preregistration.md](2026-12-09-nfl-draft-resign-round3-preregistration.md)
and its [results](2026-12-09-nfl-draft-resign-round3-results.md): the cross-fit isotonic trees passed on the third
look at the 2022 to 2025 holdout (skill 0.138, slope 1.163) and ship in the pack.

## 0. The holdout: a fresh one, and why it cannot be judged today

The brief asks for round 4 to be judged on "contracts that expired after the 2025 season (re-signed or gone by the
2026 season), never used in any earlier round". **That set was used.** Rounds 1, 2 and 3 all held out expiries
2022 to 2025, and the 2025 expiries are 702 of round 3's 2,820 holdout events (round 3 results JSON,
`events_by_end`). No expiry season up to 2025 is unseen, and the season inputs start in 2013, so there is none
earlier either.

The only expiries never used are those ending after the **2026** season. They are labeled by a deal with the same
club signed by league year 2027, so most of their labels do not exist yet (free agency opens in March 2027). This
preregistration therefore fixes:

- **The gate's holdout:** round 4 events (section 2) ending after the 2026 season. If they are fewer than 300,
  the results say so and the gate is judged on them anyway, with a bootstrap 90% interval on skill and slope
  (1,000 resamples of events, seed 0).
- **When it runs:** once, on or after **2027-09-10** (the 2027 season's opening week), when the 2027 league
  year's re-signings are in the source. The task refuses to run before then.
- **Training for the gate:** round 4 events ending 2013 to 2025.
- **Until then round 3 stays in the pack.** Round 4's numbers on 2022 to 2025 (section 6) are descriptive only
  and cannot pass anything.

The lane reports this as a wrong premise in its brief. If the coordinator rules a different holdout, that ruling
is an amendment to this section, committed before the gate runs.

## 1. Why

The founder asked why the Chargers show no need at wide receiver. Every Chargers receiver reads about the same
chance to re-sign, 0.297 to 0.311, from Ladd McConkey (worth 14.6) to KeAndre Lambert-Smith (1.9). Clubs extend
good young players at far higher rates and let weak ones walk. Lane 321 saw the same for young quarterbacks: a
fifth-year option not yet decided reads like a declined one, because in training a first-round rookie deal that
ends in its fourth season means the option was declined, while in the pack an undecided option also makes the deal
end in its fourth season.

## 2. Events: round 3's, plus the option-window events

Round 3's events (round 1, section 2) are unchanged. Round 4 adds one event per first-round rookie deal at its
option decision, so that an undecided option has a training analog with the right label:

- **An option-window event** is a `Drafted` deal with a draft overall of 32 or better, not practice, whose
  non-void lines reach its fourth season `S + 3` (`S` the year signed), any status. Its expiry season is
  `E = S + 3`; every feature reads `E` as round 3's events do, except the option status, which reads
  "not yet decided" (section 3.4).
- **Its label** is held: the same deal has a non-void line in `S + 4` with the club of `S + 3` (the option was
  exercised), or he has another non-practice deal with that club signed by league year `S + 4` (round 1's
  re-sign label).
- A declined deal also keeps its ordinary event at `S + 3`, and an exercised one its ordinary event at its
  end. The window event is the extra row an undecided option reads from.

## 3. Features: round 3's, plus five

Round 3's features stay, with one replaced (item 4). Each is read the same way in training and in the pack.

1. **On a rookie deal** (`rookie_deal`): the deal's type is `Drafted` or `UDFA`.
2. **Draft round** (`draft_round`): his round in the draft picks (`nfl_draft_picks`, by player); 8 when he was
   not drafted or the picks do not name him.
3. **Seasons since his draft** (`seasons_since_draft`): `E` minus his draft year (the contract's `draft_year`;
   for a player with none, the earliest year he signed a non-practice deal).
4. **Fifth-year option status**, one-hot over four levels, replacing round 2's exercised flag (`option`):
   - *not eligible*: not a `Drafted` deal with a draft overall of 32 or better;
   - *exercised*: the deal's non-void lines reach `S + 4`; and, by call, a deal that ends at `S + 3` with the
     source status `Extended` (an extension signed in the option season follows an exercised option in nearly
     every case, and the source cannot show the option once the extension's lines replace year five);
   - *not yet decided*: the season the read knows (`known_by`) is before `S + 3`, the season whose spring the
     option is decided in. In training `known_by` is `E` (so a deal extended after its third season reads
     undecided), and `S + 2` on an option-window event. In the pack it is `min(E, draft year - 1)`, round 2's
     `o`: on a 2027 pack the 2024 and 2025 first-rounders read undecided;
   - *declined*: every other first-round rookie deal.
5. **Worth relative to the position** (`worth_rel`): his `V` in the last observed season (`E` in training, `o`
   in the pack) over the median `V` of the `32 x starters` best at his season position in that season (the
   league's starters by worth). 0 when he has no row in that season. Monotone increasing in the trees.

The round 3 columns `first_round` and the rest stay as they are. No other feature changes.

## 4. The model

Round 3's calibrated trees, unchanged in every setting (round 2's amendment A1 trees; 5 contiguous blocks of the
training expiry seasons; out-of-fold scores; `IsotonicRegression(increasing=True, out_of_bounds="clip", y_min=0,
y_max=1)`; trees refitted on all of training; clip to [0.01, 0.99]), on section 3's inputs. The monotone
constraints are round 3's plus `worth_rel` (increasing). The option status enters as four 0/1 columns, like the
position group and the deal kind.

**Descriptive only, never gated:** round 3's calibrated trees on round 3's events, for comparison.

## 5. The gate

On the primary model only, on section 0's holdout, after training on round 4 events ending 2013 to 2025:

- Brier skill against each position's training re-sign rate: **at least 0.10**;
- calibration slope: **0.8 to 1.2**;
- **the rookie-deal subgroup** (holdout events on a rookie deal, `rookie_deal` true): the Spearman correlation
  between worth `v` and the predicted chance **above 0.3**, and the mean predicted chance of the top quartile by
  `v` **at least 0.2 above** that of the bottom quartile (quartiles by rank, ties broken by event order).

All four must pass. The 10-bin reliability table is reported, as in round 3.

## 6. Descriptive numbers today (not a gate)

`python -m research.draftsim.value --task resign-round4-describe --results PATH` runs on dev and reports, training
on 2013 to 2021 and describing 2022 to 2025: round 4's skill, slope and the subgroup measures on round 4's events
and on round 3's events alone, round 3's model on round 3's events, the reliability table, and the named cases of
the brief (McConkey, Tre Harris, Quentin Johnston, KeAndre Lambert-Smith, Brenen Thompson, and five young
quarterbacks finishing rookie deals: the 2024 first-rounders Caleb Williams, Jayden Daniels, Drake Maye, Michael
Penix Jr. and Bo Nix) read the way a 2027 pack reads them, by round 3 and by round 4, each fitted
on every event a 2027 pack can label. It records nothing in `draftsim/gates`.

## 7. Ship rule

Pass: the next `draftsim/gates` version carries `resign_round: 4` and the pack fits round 4 by round 3's pack
recipe (round 3, section 5) on round 4's events. Fail: nothing is recorded, round 3 stays, and the results say
what the subgroup shows.

## 8. Results

`python -m research.draftsim.value --task resign-gate-round4 --results PATH` runs once, on or after 2027-09-10,
records the verdict on a pass and writes `docs/research/<date>-nfl-draft-resign-round4-results.md` and its JSON.
Today's descriptive run writes `docs/research/2026-12-09-nfl-draft-resign-round4-describe.md` and its JSON.

## Amendment A1 (2026-12-10, before the gate runs; motivated by the descriptive run)

Committed after section 6's descriptive run and before any gate run. Section 0's holdout has no labels yet, so
the gate still judges unseen events. The descriptive run is the reason for this amendment, and the results say
so.

**What the descriptive run showed.** Round 4 as preregistered moved the young first-round quarterbacks (Daniels
0.34 to 0.67, Williams 0.45 to 0.77, Nix 0.41 to 0.72), but not the Chargers receivers drafted after round 1:
McConkey 0.32, Harris 0.33, Lambert-Smith 0.33, Thompson 0.30, against Puka Nacua's 0.36. The cause is the
selection that section 2 fixed only for first-rounders. A good rookie is usually extended in the league year
before his deal's last season. His extension's lines then replace that season, so his rookie deal's event ends a
season early, labeled re-signed. The rookie deals whose events end in their last season are mostly the ones
the club did not extend. In the pack, every young player's deal ends in its last season, read a season or more
before it.

**A1.1. Window events for every rookie deal.** Section 2's option-window events extend to every `Drafted` or
`UDFA` deal (not practice). The window season `W` is `S + 3` for a first-round deal, as before, and the deal's
nominal last season `S + years - 1` for any other. A deal qualifies when its non-void lines reach `W - 1`, so
a deal extended before its last season counts. A first-round deal extended after its third season now counts
too. Features read `W` as before. The option status reads `known_by = W - 1`: *not yet decided* for a
first-round deal, *not eligible* for the others. The label is held in `W + 1`: the deal runs on with the club,
or he has another deal with the club signed by league year `W + 1`.

**A1.2. One added feature, `rookie_window`.** It is 1 when the deal is a rookie deal and the read's `known_by`
is before its window season `W`, and 0 otherwise. It is 1 on every window event and 0 on every ordinary event
that ends at or after `W`. In the pack it is 1 for a rookie deal whose window season is after
`min(E, draft year - 1)`. It has no monotone constraint.

Everything else is unchanged: the model, the thresholds, the subgroup check, the holdout and the ship rule. The
descriptive run is repeated under A1 and both runs are reported.

## Amendment A2 (2026-12-10, coordinator ruling; before the confirmatory gate runs)

The coordinator ruled that the brief's premise was wrong, and replaced section 0's timing and section 7's ship rule
as follows. Everything else stands, A1 included.

**A2.1. Interim adoption on a declared fourth look.** The descriptive run under A1 (2013 to 2021 against 2022 to
2025, [the describe results](2026-12-09-nfl-draft-resign-round4-describe.md)) is the fourth look at that holdout.
Round 4 (A1) goes into the pack as an interim when all of these hold on that run:

- on round 3's own events, its Brier skill beats round 3's by **at least 0.02** (0.160 against 0.131);
- on round 3's own events, its slope stays in **0.8 to 1.2** (1.182);
- the rookie-deal subgroup checks of section 5 pass, on round 3's events and on all of round 4's.

`python -m research.draftsim.value --task resign-adopt-round4-interim` reruns that computation. When the checks
pass, it records the next `draftsim/gates` version with `resign_round: 4` and `resign_status: "interim, fourth
look"`. That version also carries a `resign:interim` fallback piece, which tells the reader in plain words that
the chance to re-sign comes from a newer model adopted early and checked again in March. The `resign` fallback
piece keeps its meaning, the past rates, and is not used for this. When any check fails, nothing is recorded.

**A2.2. The confirmatory gate, before the draft.** Free agency and most extensions land in March 2027, before the
April draft. `--task resign-gate-round4` now refuses to run before **2027-03-25** instead of 2027-09-10. It still
trains on round 4 events ending 2013 to 2025. It judges the events ending after the 2026 season whose outcome is
known by the run. An outcome is known when he is re-signed or held, when he has signed with another club by
league year 2027, or when the source marks the deal `Retired`. Events with unknown outcomes are excluded and
counted in the results. The thresholds are section 5's, unchanged.

- Pass: the next `draftsim/gates` version keeps `resign_round: 4` with `resign_status: "confirmed"`, and the
  interim piece drops.
- Fail: the next version returns `resign_round` to 3 with `resign_status: "round 4 failed its confirmatory
  gate"`, and the interim piece drops. Round 3 returns to the pack through the gate artifact.
