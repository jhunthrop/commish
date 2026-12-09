# NFL mock draft: design

Date: 2026-12-09. Status: approved to build by the founder 2026-12-09.

## 1. Intent

The founder wants a real-NFL mock draft for the April draft, inside Commish. A member runs the draft for one or more NFL teams; the computer runs the rest. The member can trade (picks this year and in future years, and veteran players, several assets a side), the computer teams accept or decline as real front offices would, and at the end the member gets grades on how well they served each team's needs and how much value they gained.

The founder's stated gap in existing simulators: **they do not value trades properly.** They price picks off a fixed chart and ignore what a trade does to a team: the veteran's contract, the cap, the future picks, the team's timeline. This design is built around closing that gap. Everything else (the order, the board, the pick-by-pick sim) is table stakes and should be good, but the trade and grading engine is where Commish has to be clearly better.

Founder decisions in this conversation:
- Real draft order from current records (2026-12-09).
- Trades of any mix of players and picks, this year and two or more years out, several assets per side; computer teams accept or decline realistically.
- Grades on needs and value, including what trades gained (players and future picks).
- Player value from our own models; the founder added that we need models for defensive players too.
- Trades respect each team's current and projected cap, including dead money.
- Prospects are valued from **public sources and consensus big boards**, not our own college grades.
- Contract and cap data from public sources or our existing ones.
- It ships when Commish comes back from hibernation (infra/HIBERNATION.md).
- Founder 2026-12-09: "I want to build it now". Target: the April 2027 draft. Research and build start now and run locally and in CI; the paused jobs restart by early January so the order tracks the season's last weeks.
- "Make the best decisions that get to the outcome I want": the how is delegated. Every call below not listed above is the coordinator's and is marked **(call)**.

## 2. Goals, non-goals, anti-goals

Goals
- G1. The current draft order, recomputed weekly through the season from the standings with the NFL's tie-breakers, final after the Super Bowl, with every already-traded pick and (once announced in March) compensatory picks.
- G2. Computer picks that look like a real draft: a team takes the best value for its needs, with variety between runs.
- G3. A trade engine that values every asset in one currency from each team's own frame, enforces the cap and the trade rules, and explains every decline.
- G4. Grades that count trades exactly: a trade-down that adds a 2028 second and clears cap space is credited for both.
- G5. Calibration against history: the engine is tuned so real trades of the last ten drafts mostly pass and lopsided offers fail (section 9).

Non-goals (this release)
- Our own grades of college players. The consensus board is the prospect source.
- PFF data as an input (no feed; personal-subscription terms bar product use). The coordinator may read PFF by hand to sanity-check our models, never ingest it.
- Three-team trades. Two teams, any number of assets per side. **(call)**
- Multiplayer drafts (several members in one draft). Solo sessions only. **(call)**
- Free agency, cuts or restructures as member actions. The cap ledger models them only where a trade forces them (dead money on the trading team).
- Picks more than three drafts out (the NFL itself trades no further).

Anti-goals (failure even if it works)
- A computer team that accepts a deal a real front office would laugh at, or a repeatable exploit (offer the same lopsided deal ten times until it lands).
- Grades that ignore what trades did, or that grade a trade only by a pick chart.
- Values the member cannot see the reason for. A decline names its reason ("over the 2027 cap by $4.1M", "Chicago values its 2028 first more than this package").
- Copy that names a competitor, or uses market, price, buy or sell (memory: no-competitor-names, fantasy-words-not-trading-words). "Trade", "value", "cap" are fine.

## 3. Constraints

- Every source is automated and ingested into tables; nothing is pulled by hand and nothing is read from a file at runtime (memory: pfr-account-for-model-inputs, no-file-sourced-data-at-runtime). Fitted tables live in the versioned `model_artifacts` store.
- The Go API is the one contract for the web and both apps (memory: native-mobile-apps). Research (Python) computes; the API serves and simulates.
- No team logos or NFL marks in the product or store art; team names as plain text only. **(call; counsel list)**
- No em dashes in copy; the persona panel reviews every screen (memory: ux-copy-and-persona-review).
- Infra is hibernating. The build can run locally and in CI; anything live waits on the restart in infra/HIBERNATION.md.

## 4. Approaches considered (for valuing trades)

1. **Draft-value chart plus a needs bonus.** Fixed points per pick slot; a team accepts if it gains points. What most simulators do. Cannot price a veteran's contract, cap room, a team's timeline or a pick three years out. Rejected: it is the gap.
2. **One currency from each team's own frame (chosen).** Every asset (a pick this year or later, a prospect, a veteran with his contract) becomes expected value above cost, year by year. Each team weighs those years by its window, its needs and its cap, and accepts when the deal comes out ahead in its own count past a margin. Grades use the same currency. Explainable, cap-aware, and the same math values a 2026 pick, a 2028 pick and a veteran.
3. **A classifier learned from real trades.** A few hundred trades a year, and declined offers are never observed, so it cannot be the engine. Its data tunes approach 2 instead (section 9).

The founder delegated the choice; the coordinator chose 2, calibrated with 3's data.

## 5. Data (research ingests, all automated)

| Need | Source **(call)** | Table(s) |
|---|---|---|
| Play-by-play, participation, snap counts, rosters, depth charts | nflverse (already ingested in part) | `research.nfl_pbp`, `nfl_participation`, `nfl_snaps`, existing roster and depth tables |
| Contracts (APY, cap hits by year, guarantees, signing bonus, void years) | nflverse contracts (OverTheCap-sourced) | `research.nfl_contracts`, `nfl_contract_years` |
| League cap by year, rookie wage scale by slot | nflverse or OTC public pages; the scale is a CBA table | `research.nfl_cap_league`, `nfl_rookie_scale` |
| Games and results (for standings and SOS) | nflverse schedules, Tank01 scores already captured | existing game tables |
| Pick ownership this year and the next two (traded, forfeited, comp) | nflverse draft picks for history; current ownership from a public pick-ownership source, checked weekly against reported trades | `research.nfl_pick_ownership` |
| Past drafts with outcomes (w_av, car_av, snaps, second contracts) | nflverse draft_picks, combine | `research.nfl_draft_history`, `nfl_combine` |
| Past trades (for calibration) | nflverse trades | `research.nfl_trades` |
| Prospects: names, school, position, measurables | College Football Data API, nflverse combine | `research.prospects` |
| Consensus big board ranks | Public consensus boards, ingested daily with source and date; the builder picks the source(s) whose terms allow automated use, and the counsel list carries the question | `research.prospect_board_ranks` |

A source that cannot be automated or whose terms bar use is skipped, not worked around.

## 6. Value model (research)

All values are in one unit, **value points**, where 1 point = $1M of on-field value in the current league year **(call)**: it ties value to the cap directly. The UI shows points and dollars only where the cap is meant.

6.1 **Veteran on-field value, every position.** A per-player, per-season value from play-by-play and participation: EPA-style contribution for offense (QB, skill, offensive line via pressure and run-block outcomes on their snaps), and for defense the snaps-weighted outcomes the player is on the field for plus his direct plays (pressures, sacks, tackles for loss, targets allowed where charted in nflverse, coverage via participation). Fit per position with shrinkage toward position means; age curves per position from history. The builder chooses the exact model; it must pass section 9's gates.

6.2 **Value to dollars.** Each position's value maps to the dollars teams actually pay for it, from veteran contracts signed in the last three years (APY against value, per position). This gives a player's **worth** per future season.

6.3 **Surplus.** For each player and each contract year: worth minus cap hit. Projected through the contract and, past it, to zero (he leaves or is re-signed at worth).

6.4 **Prospects.** Expected career value by consensus rank and position from history: map past consensus ranks (or, before consensus data exists, actual draft slot) to realised value curves (w_av by year, second contracts), then to worth by year. Cost is the rookie scale at the slot he is drafted, so the same prospect has more surplus at 20 than at 5.

6.5 **Picks.** A pick's value is the expected surplus of the player taken there: the value curve at that slot. A future pick's slot is uncertain: a distribution from the owning team's projected strength (its roster value), widening each year out, then discounted (section 7).

6.6 **Team needs.** Per team and position: starters' and depth's projected value for the next three seasons against the league's typical value at that position, less what's leaving (contract end, age). Need is a multiplier on value at that position, above 1 where thin, below 1 where stacked (a fourth good corner adds little). Bounded so need cannot turn a bad deal into a great one. **(call)**

6.7 **Team window.** Each team is contending, middle or rebuilding, from its projected roster value now and over three seasons. The window sets how a team discounts future years: a contender weighs this season most, a rebuilding team the later years.

Research publishes all of this nightly as one **draft pack**: versioned, dated, per team and per player, in `model_artifacts` and to the API's store. The API never refits.

## 7. Trade engine (API, Go)

7.1 **Team frame.** A team's value of any asset set = sum over seasons s of (surplus in s × need multiplier for the position × window weight for s). Cap is a hard constraint, not a value term, except that dead money a trade creates is a cost in the year it lands.

7.2 **Legality checks** (a trade that fails one is refused with the reason, before any valuation):
- Each team stays under the cap in the current league year after the trade (the draft is in the new league year, which begins in March), including rookie pool commitments for picks it now holds, with a working allowance for in-season needs **(call: the top-51 rule applies in the offseason, so the check uses top-51)**.
- Dead money: the trading team takes the remaining prorated signing bonus, accelerated per the CBA's pre/post June 1 rules; the receiving team takes the remaining base salary and future cap hits.
- Picks: only picks the team owns, up to three drafts out; compensatory picks are tradeable.
- Roster limit of 90 in the offseason.

7.3 **Decision.** The computer team accepts when its frame gains more than its margin. The margin is per team, from a "general manager" profile fitted from that team's past trades (how often it trades, up or down, how much it pays). Decisions are deterministic per offer within a session: the same offer twice gets the same answer, so it cannot be farmed. Variety comes from the profile and from a per-session seed, not from re-rolling.

7.4 **Counters.** On a decline the engine may counter with the smallest addition from the member's assets that clears the margin, preferring the asset the computer team values most relative to the member, and says what it wants ("add your 2028 third").

7.5 **Computer-made offers.** When the member is on the clock, teams behind them whose top target is likely to go before their own pick offer to trade up, at the frequency history shows for that slot. Computer teams also trade with each other during the sim at the historical rate.

7.6 **Explanations.** Every answer carries the top two reasons in plain words from the frame's largest terms or the failed check.

## 8. Picks and grades

8.1 **Computer picks.** Each computer team takes the prospect with the highest value in its frame (prospect worth at that slot × need), with noise scaled to how close the top few are and an availability prior from the consensus board so runs vary like real drafts. **(call)**

8.2 **Grades** for each team the member ran:
- **Per pick:** value of the player at that slot (vs the slot's expected value) and fit to need.
- **Per trade:** the gain in that team's frame, and the gain in a neutral frame (no needs, league-average window) so a trade that only works through need is visible as such.
- **Overall:** the team's roster value over three seasons and its cap position, after the draft against before it. This is where trades for veterans and future picks count, in the same units as the picks.
- Letters come from where the result sits among the computer's own drafts for that team from the same order (many simulated runs per draft pack), so a B means better than most realistic drafts for that team. **(call)**
- Every grade shows its parts: what the picks added, what the trades added, what it cost in cap.

## 9. Calibration and gates (research, preregistered before fitting)

- **Value model:** player values predict next-season value better than last season's value alone, per position, out of sample (2015 to 2025, leave-one-season-out).
- **Picks:** on the last five drafts, computer picks with the real order and the board as it stood the day before hit the real pick as often as the consensus board alone, or better.
- **Trades:** on every real draft-window trade of the last ten years, both teams' frames (with the values as of that day) accept at least 80% of them; on randomly generated lopsided offers (one side 25% ahead in a neutral frame), the losing team declines at least 95%.
- **A failed gate (call, founder delegated):** the feature ships on time; the failing piece runs on a labeled fallback (a position's value from the dollar mapping of its contracts alone, or the trade margin widened until the lopsided gate passes) and the product says so where that value shows. The research round on that piece continues after release.
- The thresholds are the coordinator's opening numbers; the preregistration doc may tighten them, never loosen them after a fit.
- **Point-in-time data (call).** Calibration reconstructs each date's contracts and cap from the contract year tables (signing year, cap hits by year), accepting that restructures between snapshots are approximate. Where no archived consensus board exists for a past draft, the actual draft slot stands in for the board rank, and the pick gate runs only on drafts where a dated board was captured. Rebuilding history by hand is out (automation rule).

## 10. Product (web first for the draft; both apps follow through the same API, the API contract is frozen before the web room is built so the apps need no API change) **(call)**

- Entry: pick one or more teams, or "all 32", rounds 1 to 7 or fewer, the computer's speed.
- The room: on the clock team, the board (consensus rank, position, school, the team's need badge), the team's needs and cap room, a pick timer the member can turn off.
- The trade screen: two columns, any assets per side (this year's picks, future picks, players with their cap hits by year), a live read of legality and of the deal's balance in the neutral frame before sending; the other team's answer comes only on send, with its reasons and any counter. **(call: a live read of the other team's own verdict would let a member probe its hidden margin for free, the exploit 7.3 forbids)**
- The results: grades per team and overall, each trade's gain, the team's cap before and after, shareable.
- Saved drafts on the member's account. Free during the free season like everything else (memory: launch-2026-free). **(call)**

## 11. What is left to the builder

- The exact form of the on-field value models per position, within section 9's gates.
- Which public consensus boards and pick-ownership source, within the terms constraint.
- Session storage shape, API routes and the room UI details (mock first, persona gate, per house rules).
- Performance: a trade evaluation must answer in under 300 ms at the API.

## 12. Counsel list additions

- Automated ingest of public consensus boards and pick-ownership data: terms of each chosen source.
- NFL team names in plain text (no logos, no marks) in a free simulator and in store listings.
