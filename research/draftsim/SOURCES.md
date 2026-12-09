# Mock draft data sources (read 2026-12-09)

Every source below is read by an automated ingest into the `research` schema. Nothing is pulled by hand and
nothing is read from a file at runtime. Fixtures under `research/tests/testdata/nflverse/` and
`research/tests/testdata/draftsim/` are real rows cut from these assets on 2026-12-09 (the filter is in each
section).

## nflverse contracts (OverTheCap-sourced)

- URL: `https://github.com/nflverse/nflverse-data/releases/download/contracts/historical_contracts.parquet`
  (11.4 MB, asset updated 2026-12-09 07:14Z, `nflverse_timestamp` 2026-12-09 02:14:29 EST).
- 54,178 rows, one per contract, 12,887 players (`otc_id`).
- Columns: `player, position, team, is_active, year_signed, years, value, apy, guaranteed, apy_cap_pct,
  inflated_value, inflated_apy, inflated_guaranteed, player_page, otc_id, gsis_id, height, weight, college,
  draft_year, draft_round, draft_overall, draft_team, date_of_birth, season_history, contract_history`.
- Money is in millions of dollars (doubles). The ingest stores whole dollars to the cent.
- The per-year column is **`season_history`**, not `cols` as the plan expected:
  `list<struct<year, team, base_salary, prorated_bonus, option_bonus, roster_bonus, guaranteed_salary,
  cap_number, cap_percent, cash_paid, workout_bonus, per_game_roster_bonus, other_bonus>>`.
  It is the **player's** whole history, identical on every one of his contract rows (checked: 8,165 of 8,165
  players with several rows), with a trailing `Total` line. The ingest assigns each season line to the
  contract in force that season (the latest signed at or before it, the same team first, the longest first).
- `contract_history` carries each contract's `contract_type` (Drafted, UDFA, Extension, Franchise, ...) and
  `status` (Active, Expired, Extended, Traded, Terminated, June 1 Terminated, ...). The ingest keeps both.
- `team` is a nickname (`Bengals`), or two codes for a contract that changed hands (`SEA/DEN`, the holder
  last). Season lines carry historical nicknames (`Redskins`, `Washington`, `Oilers`).
- `(otc_id, year_signed, team)` is not unique: 8,125 groups repeat (a franchise tag and an extension signed
  the same year, tenders). 754 groups are exact duplicate rows and collapse. The contract id carries an
  ordinal within the group, longest and largest first.
- 3,555 rows have no `gsis_id` (undrafted, practice squad, older players). Kept with a null `player_id`.
- Void years are not marked. A season line with a cap charge, prorated bonus and no cash paid is a void year
  (Dak Prescott 2029 and 2030 on the 2024 extension).
- Dead money after a release is **not** in the file: a cut player's history moves to his next team
  (Russell Wilson's 2024 line is the Steelers', the Broncos' dead charge is absent). Phase 2 derives dead money
  from the released contract's remaining prorated bonus.
- Placeholder lines past a contract with no cap charge and no cash (Prescott 2031 and 2032, base 60M, cap 0)
  are skipped and counted.
- Fixture `contracts_sample.parquet`: every row of Joe Burrow (rookie deal and extension), Dak Prescott (void
  years), Russell Wilson (cut, traded `SEA/DEN`), Lamar Jackson (franchise tag and extension in one year),
  Micah Bernard (no gsis id), Cam Ward, Travis Hunter and Abdul Carter (2025 rookie deals), Derek Carr (Raiders
  in the Oakland years) and Ryan Kerrigan (`Redskins` lines). 45 rows.

## nflverse draft picks

- URL: `https://github.com/nflverse/nflverse-data/releases/download/draft_picks/draft_picks.csv`
  (1.7 MB, updated 2026-12-03). 12,927 rows, drafts 1980 to 2026.
- Columns: `season, round, pick, team, gsis_id, pfr_player_id, cfb_player_id, pfr_player_name, hof, position,
  category, side, college, age, to, allpro, probowls, seasons_started, w_av, car_av, dr_av, games,
  pass_completions, pass_attempts, pass_yards, pass_tds, pass_ints, rush_atts, rush_yards, rush_tds, receptions,
  rec_yards, rec_tds, def_solo_tackles, def_ints, def_sacks`.
- `team` is Pro Football Reference's spelling (`GNB`, `KAN`, `NWE`, `NOR`, `SFO`, `TAM`, `SDG`, `RAI`, `RAM`,
  `PHO`, `OAK`, `STL`, `LAR`, `LVR`). The ingest folds each to today's nflverse code.
- 1,830 picks have no `gsis_id`. Kept with a null `player_id`.
- Fixture `draft_picks_outcomes_sample.csv`: 32 picks from 1990 to 2026, including SD, STL, OAK and RAI picks
  and two 1990 picks without a gsis id.

## nflverse combine

- URL: `https://github.com/nflverse/nflverse-data/releases/download/combine/combine.csv`
  (0.9 MB, updated 2026-03-12). 8,968 rows, combines 2000 to 2026.
- Columns: `season, draft_year, draft_team, draft_round, draft_ovr, pfr_id, cfb_id, player_name, pos, school,
  ht, wt, forty, bench, vertical, broad_jump, cone, shuttle`.
- `draft_team` is a full name (`St. Louis Rams`, `Washington Football Team`); blank when undrafted. `ht` is
  feet-inches (`6-2`). Blank drills are blank, never zero.
- 595 rows carry neither a pfr nor a cfb id; their id is the season, name and school.
- Fixture `combine_sample.csv`: the first 5 rows of 2000, 2010, 2020 and 2026 and 10 of 2025 (30 rows).

## nflverse trades

- URL: `https://github.com/nflverse/nflverse-data/releases/download/trades/trades.csv` (287 KB, asset
  updated 2026-05-19). 4,975 rows, trades 2002-03-04 to **2026-04-17**. The same file is in
  `nflverse/nfldata` `data/trades.csv` (last commit 2026-04-19); nflreadr's `load_trades` reads the release.
- Columns: `trade_id, season, trade_date, gave, received, pick_season, pick_round, pick_number, conditional,
  pfr_id, pfr_name`. Codes are nflverse's (`OAK`, `SD`, `STL` in their years).
- **Stale:** no trade after 2026-04-17, so the 2026 draft's trades and the 2026 season's (the deadline) are
  absent. Ownership of 2027 and 2028 picks computed from it misses them. Recorded as a concern for the
  coordinator; spec section 5 names a public pick-ownership source as the check.
- A future pick has no `pick_number` and no original team. The ownership pass takes the giving team's own
  pick of that round when it still holds it, else the earliest acquired one it holds.
- Fixture `trades_sample.csv`: trades 701, 703 and 706 (2002, STL and conditional future picks), 1623 and
  1792 (the 2024 seventh, 239th, traded LA to DEN, then DEN to NO), 1901, 1918, 1953 and 1955 (2027 picks
  without numbers). 28 rows.

## Prospects and boards

### College Football Data API (usable)

- `https://api.collegefootballdata.com/draft/picks?year=<y>`, bearer key `CFBD_API_KEY` (the founder's free
  account). The free tier's call limit header read 73,965 calls remaining on 2026-12-09; the ingest makes one
  call per draft year.
- Each pick carries `collegeAthleteId, nflAthleteId, collegeId, collegeTeam, collegeConference, nflTeamId,
  nflTeam, year, overall, round, pick, name, position, height, weight, preDraftRanking,
  preDraftPositionRanking, preDraftGrade, hometownInfo`. `nflTeam` is a city (`New York` for both clubs), so
  the ingest keys the club on `nflTeamId`.
- Pre-draft ranks are present back to at least 2005 (2005: 216 of 255 picks ranked; 2025: 255 of 257).
  These become `prospect_board_ranks` rows with source `cfbd_predraft`, read on the eve of each draft. They
  cover drafted players only.
- **The coming class is not listed:** `year=2027` returns `[]` on 2026-12-09. CFBD has no pre-draft board
  endpoint, so it is not a current board source.
- Fixture `testdata/draftsim/cfbd_draft_picks_2025.json`: 15 picks of the 2025 draft, `hometownInfo` dropped.

### NFL Mock Draft Database consensus big board (skip)

- `https://www.nflmockdraftdatabase.com/big-boards/2027/consensus-big-board-2027`. On 2026-12-09 the board
  page and the terms page answer HTTP 403 to an automated client. Its robots.txt disallows `/api/v1/` and
  lists `/api-checkout` (data access is sold) and blocks named AI and scraper agents. Fetching through the
  403 would be working around the site, so: **skip**. A paid API licence is a spend decision for the
  founder.

### The boards in use: founder rulings of 2026-12-09

On 2026-12-09 the founder named the coming class's boards: "we use ESPN for everything", "I pay for pff so we
can get the full board", and "let's use https://www.profootballnetwork.com/nfl-draft-hq/big-board as well and
take the average position on each board to build our board". These rulings supersede the PFF "skip" recorded
here earlier the same day and the PFF non-goal in the spec (section 2). The founder took the terms question on
for all three boards. The NFL Mock Draft Database entry above stays a skip.

The `boards` task reads each board whole once a day into `prospect_board_ranks` (one row per source,
prospect and day). Entries match prospects by name and school, schools compared as College Football Data
spells them (`Miami (FL)` and `Miami`, `Mississippi` and `Ole Miss`, `USF` and `South Florida` were the
spellings the boards disagreed on), and a name and position at a different school matches as a transfer
(Brendan Sorsby is Cincinnati on PFF and Texas Tech on PFN). Read 2026-12-09: the three boards hold 498
different names.

### PFF big board (in use, `pff_board`)

- `GET https://www.pff.com/api/college/big_board?season=2027&version=5`, no sign-in, one request.
- Top level: `groups, players, teams, last_updated_at, nfl_teams, needs, nfl_draft_season` (`last_updated_at`
  2026-12-08T19:40:57, `nfl_draft_season` 2027).
- 328 players, `pff_rank` 1 to 328. Per player: `name`, `position` (PFF codes `QB HB WR TE T G C ED DI LB CB S
  K P`; on 2026-12-08 ED 41, WR 41, CB 39, T 29, S 28, DI 26, QB 26, LB 24, HB 22, TE 19, K 12, C 7, P 7, G 7),
  `pff_rank`, `college` and `team` (`team.city` equals `college` on all 328). The adapter takes `college`.
- No position rank: the adapter places each player within his position group in rank order.
- Fixture `testdata/draftsim/pff_big_board_2027.json`: nine players (ED, DI, T, HB, QB, C, two from
  Mississippi, one from Miami (FL)), the other top-level keys cut to one or two items.

### ESPN draft board (in use, `espn_board`)

- List: `GET https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/seasons/2027/draft/athletes?limit=1000`,
  `{count, pageIndex, pageSize, pageCount, items: [{"$ref"}]}`: 100 athletes, one page. A second page fails
  the read.
- Each `$ref` (served `http://`, read over `https://`) is an athlete: `fullName`, `position.abbreviation`
  (`QB RB WR TE OT OG C EDGE DT LB CB S`), `college.$ref` and `attributes`, where `overall` is the board rank
  (1 to 100) and `rank` the position rank. Values are whole floats (`12.0`).
- `college.$ref` (`https://sports.core.api.espn.com/v2/colleges/<id>`) has `name` ("Ohio State"). 38 colleges
  for 100 athletes, each read once per read. One athlete (Brendan Sorsby) has no college and no school.
- 139 requests a read.
- Fixture `testdata/draftsim/espn_draft_board_2027.json`: the list cut to three refs, those three athletes
  (Leonard Moore and CJ Carr of Notre Dame, Darian Mensah of Miami) without `analysis` and with one link each,
  and their two colleges, keyed by the URL the adapter reads.

### PFN big board (in use, `pfn_board`)

- `GET https://www.profootballnetwork.com/nfl-draft-hq/big-board`, a Next.js page; a plain request answers 200
  and robots.txt does not block the path.
- The board is in the React flight data, the `self.__next_f.push([1,"..."])` script strings (one on
  2026-12-09). Each is a JSON string literal; decoded, they are lines of `<id>:<json>`. The object holding
  `analystNames` (Ian Cummings, Jacob Infante) has `rows` (every prospect: `id, slug, name, rank, position,
  positionRank, school, conference, height, weight, classYear, ranks, avg, adp, ...`) and `year` (`"2027"`).
  `boardTop` (50) and the JSON-LD list (50) are ignored.
- 388 rows, rank 1 to 388. Positions on 2026-12-09: CB 46, WR 44, EDGE 35, DT 34, SAF 34, LB 32, OT 32, QB 28,
  RB 28, TE 25, OG 22, OC 13, NB 6, OL 5 and the pairs DT/EDGE, SAF/NB, OG/OC, CB/NB. `OC` is a center, `NB`
  a nickel back (a corner), and a pair is its first position.
- A page whose year is not the draft's, or with no board object, fails the read.
- Fixture `testdata/draftsim/pfn_big_board_2027.html`: a page holding the real push with the board line cut to
  five prospects (WR, OC, DT/EDGE, SAF, OG/OC) and the line after it.

### The averaging rule (`research.draftsim.pack.read_board`)

Each prospect's board place is the mean of his rank on every board in use, each board's latest read on or
before the pack's instant. The boards differ in depth (ESPN 100, PFF 328, PFN 388), so a board he is absent
from counts as `max(depth + 1, mean of his listed ranks)`, depth being that read's entry count. A short board
he would have made counts against him, and a short board he was too deep to make says nothing. The class is
ranked again by that mean; ties go to the best single rank, then the name. A past class read only from College
Football Data's pre-draft ranks is one board, so its order is that board's.
