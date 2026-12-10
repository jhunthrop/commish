# NFL draft values: the QB premium at the founder's prices, sellers, fifth-year options (results, Lane 333)

Preregistration: `docs/research/2026-12-10-nfl-draft-qb-prices-preregistration.md` (commit 03eeee98d, before any fit
or gate number; amendments A1 and A2). Numbers in `2026-12-10-nfl-draft-qb-prices-results.json`. Dev packs
2027-20261210T1817Z: one built from trade terms v2 (no seller rule), one from v3 (the corrected harness's seller
rule). Both are in the lane's scratch folder.

**Verdict as preregistered: does not ship.** Gate 2 fails under both harnesses. Gate 6 fails: first-round QBs are
3.98 a draft against a 3.92 bound, and Herbert's neutral value is -21.1. Gates 1, 3, 4 and 5 pass.

**After the founder's rulings (amendment A3, the last section): gates 3 to 6 pass and gate 2's receivers count is
waived.** That is the founder's call, not this preregistration's result. Everything above the last section is the
preregistered read and is unchanged.

## Fifth-year options (section 2)

A first-round pick's original five-year term now reads as a rookie deal: model worth and no premium. In this pack
that is the 2027 season of the 2023 first-rounders. For example, Jalen Carter's 2027 trade worth is 24.7 (his model
worth). Under Lane 332 it was 38.9. His seasons from 2028 on still read his extension ($38M a year), so Carter (61.3)
and Darnell Wright (39.8) remain in the top 20 by neutral value. The fix moves the option season only, as the brief
asked.

## `p[QB]` (section 3)

The fit used the dev pack built with Lane 332's terms (v1). It searched every 0.001 from 0.001 to 10 and minimised
the squared log error to the two targets.

- **`p[QB]` = 1.380** (the loss is 0.0085).
- Herbert to the Jets: **2.374 firsts** against a target of 2.5. The residual is -0.126 firsts, or -0.052 in log.
  One Jets first is worth 29.8 points in their own frame.
- The median of Allen, Burrow and Mahomes to Indianapolis: **4.859** against a target of 4.5. The residual is
  +0.359 firsts, or +0.077 in log. The three are Allen 4.86, Burrow 5.29 and Mahomes 4.15. One Indianapolis first is
  worth 30.7 points.

Every other position keeps Lane 332's `p`: OT 1.6502, IDL 1.1106, EDGE 1.0347, WR 0.7834, and 1 elsewhere.

## Sellers (section 4)

There are 40 priced trades, 7 of them QB trades. The grid is QB senders over all senders accepting, with rows by
`rebuild_discount` and columns by `rebuild_age` from 26 to 31.

**Preregistered harness.** No point reaches 5 of 7 (the best is 4 of 7, at 0.30 with age 26 to 28), so **nothing of
this part ships**. With no discount, the senders accept 2 of 7 QB trades and 12 of 40 overall.

**Corrected harness (A2).**

| discount | 26 | 27 | 28 | 29 | 30 | 31 |
|---|---|---|---|---|---|---|
| 0.30, 0.35 | 5/18 | 5/17 | 5/16 | 4/15 | 4/15 | 4/15 |
| 0.40 to 0.70 | 4/17 | 4/16 | 4/15 | 3/14 | 3/14 | 3/14 |
| 0.75 to 0.90 | 4/16 | 4/16 | 4/15 | 3/14 | 3/14 | 3/14 |
| 0.95, 1.00 | 3/13 | 3/13 | 3/13 | 3/13 | 3/13 | 3/13 |

Chosen: **rebuild_discount 0.35, rebuild_age 26**. It ties with 0.30 at 26 and wins on the discount nearer 1. At
their trade dates, the rebuild senders were Philadelphia (Bradford, Wentz), Detroit (Stafford), Seattle (Wilson),
Houston (Watson) and Green Bay (Rodgers). Indianapolis was a middle club when it sent Wentz in 2022.

## Gates

1. **PASS (fallback rule).** Both real rates are under 0.80. The rule's real both-accept rate is 0.0118, the same as
   the current reference's. Lopsided offers are declined 0.955 of the time, and m0 is 2.75. The result is the same
   with the seller rule off and on.
2. **FAIL under both harnesses.**
   - Preregistered harness: receivers accept 0 of 7 and senders 2 of 7.
   - Corrected harness, with seller 0.35 at age 26: receivers accept 3 of 7 (4 needed) and senders 5 of 7.
     - The receivers that accept are Denver (Wilson), Cleveland (Watson) and the Jets (Rodgers).
     - Minnesota declines Bradford at -14.5, Indianapolis declines Wentz at 0.7 against a 3.0 margin, the Rams
       decline Stafford at -73.0 and Washington declines Wentz at -12.7.
     - Watson's and Rodgers's senders decline.
   - In both, the reference gets receivers 1 and senders 6.
3. **PASS** on both packs. Herbert to the Jets is 2.37 firsts, and the median of the three is 4.86. Their own
   firsts are not capped by the picks they hold.
4. **PASS** on both packs.
   - Buffalo, Cincinnati and Kansas City each decline Indianapolis's 5-first offer. Their gains are -78.4, -75.5
     and -83.0.
   - The rebuild clubs holding a veteran starting QB are the Chargers (Herbert), Miami (Malik Willis) and
     Philadelphia (Hurts). Each accepts a package from Indianapolis worth its own reservation plus one of its
     firsts.
5. **PASS, on reservations.** The top edge by trade worth is Aidan Hutchinson (DET). Neither trade clears in 8
   picks. In neutral firsts, Houston (the strong club) reads -0.27 and the Chargers (the weak club) read 1.42.
6. **FAIL.**
   - The engine suite on the real pack runs 83 tests and passes all but two, on both packs:
     - `TestFirstRoundQuarterbacksMatchHistory`: 3.98 first-round QBs a draft against the 2.35 to 3.92 band.
       Lane 332 read 3.89.
     - `TestVeteranNeutralValuesAreSane`: Herbert's neutral value is **-21.1**. No veteran is below minus his
       remaining cap.
   - The rest passes:
     - Smith at No. 1 in 91.3% of drafts.
     - Crosby for a sixth: Las Vegas wants 17.9 more. Collins for a sixth: Houston wants 10.8 more.
     - Offers at No. 1, specialists (K 2.00, P 2.00), need parity, the grades panel, and every position count in
       band.
   - On pack-small: `go test ./...` passes, golangci-lint reports 0 issues, the recorded answers are unchanged
     (they carry no trade terms), and the 53 web draft tests pass.

## Anchor cases in firsts (a 2028 first is 25.49 neutral points)

| Case | Neutral value | Holder loss | Receiver's gain | Cost (8 picks) | Own-first reservation |
|---|---:|---:|---:|---|---:|
| Herbert to NYJ | -21.1 | 121.9 (-1.7 with the seller rule) | 70.7 | none (1.04 firsts with the seller rule) | 2.37 |
| Herbert to SF (top-8 club) | -21.1 | 121.9 | -147.2 | none | |
| Allen to IND | 38.9 | 197.8 | 149.1 | none | 4.86 |
| Burrow to IND | 57.7 | 194.9 | 162.5 | none | 5.29 |
| Mahomes to IND | 14.1 | 202.4 | 127.4 | none | 4.15 |
| Hutchinson to HOU (strong edge) | | | -6.8 | none | -0.27 (neutral firsts) |
| Hutchinson to LAC (weak edge) | | | 36.1 | none | 1.42 (neutral firsts) |

## Top 20 and bottom 10 by neutral value (the with-seller pack; neutral is the same in both)

- **Top 20:** Lawrence 75.3, Love 68.4, Jalen Carter 61.3, Purdy 60.5, Prescott 60.2, Burrow 57.7, Sewell 55.4,
  Goff 52.5, Trent Williams 48.3, Cross 41.8, Andrew Thomas 39.9, Darnell Wright 39.8, Allen 38.9, Quinnen Williams
  37.5, Wirfs 37.2, Matthews 36.0, Bolles 35.8, Tyler Smith 31.3, Will Anderson Jr. 31.1, Hutchinson 30.0.
- **Bottom 10:** Darnold -41.2, Lane Johnson -40.7, Willis -40.7, A.J. Brown -38.0, Pierce -36.5, Mayfield -36.3,
  Metcalf -32.2, Hines-Allen -32.1, Sutton -31.6, McLaurin -30.2.
- **Herbert's neutral value: -21.1.**

## After the founder's rulings (amendment A3)

The founder approved three rulings after every gate was read: a player's neutral value is his going rate; a rebuild
club's seller floor at 0.8 of the going rate; the first-round QB band's upper bound 4.0. Trade terms v4 on dev are
p[QB] 1.38 and the seller rule 0.35 at age 26 with a floor of 0.8. Dev pack 2027-20261210T1842Z was built from
them. The engine suite on that pack runs 91 tests and passes them all.

**The founder's trades.** The Chargers are the member and the Jets answer. No. 4 is the Jets' pick from
Indianapolis.

| Offer | Jets' answer | Jets' gain (margin 0) | Chargers' neutral balance |
|---|---|---:|---:|
| No. 1 and Herbert for No. 4 | **accepted** | 93.4 | -93.8 |
| Herbert for No. 4 | **accepted** | 33.0 | -38.1 |
| Herbert for No. 4 and No. 11 (reported only) | declined, wants 3.2 more | -3.2 | -4.9 |

For the last offer the Jets counter: Herbert and the Chargers' 2028 sixth for No. 4 and No. 11.

**Herbert's going rate: 70.0 points, 2.75 mean 2028 firsts** (the band is 2 to 3).

**Gates.**

- **Gate 2.**
  - The receivers count is waived by the rulings. On v4 the receivers accept 3 of 7 (Denver, Cleveland and the
    Jets).
  - The senders accept 4 of 7. Under the floor, Seattle no longer sends Wilson (gain -21.7). It was 5 of 7
    without the floor.
  - Gate 1 is unchanged: the rule's real rate is 0.012, the same as the current reference's, and lopsided
    offers are declined 0.955 of the time.
  - The Python gate harness still reads the old neutral frame in its neutral columns. It reads the floor through
    the going rates.
- **Gate 3: PASS.** Herbert to the Jets is 2.37 firsts and the elite median is 4.86.
- **Gate 4: PASS.**
  - Buffalo, Cincinnati and Kansas City decline 5 firsts from Indianapolis. Their gains are -78.4, -75.5 and
    -83.0.
  - The rebuild clubs still sell their veteran starting QBs to Indianapolis: the Chargers (Herbert) at a gain
    of 41.4, Miami (Willis) at 54.7 and Philadelphia (Hurts) at 44.6.
- **Gate 5: PASS, on reservations.** Neither of the top edge rusher's trades clears in 8 picks. The reservations
  are -0.27 (Houston) and 1.42 (the Chargers).
- **Gate 6: PASS.**
  - First-round QBs come to 3.86 a draft, inside both the old 3.92 bound and the new 4.0 one.
  - Herbert's neutral value is 70.0, and no veteran is below minus his remaining cap.
  - Smith goes No. 1 in 90.1% of drafts.
  - The Chargers get an offer at No. 1 in 198 of 200 sessions.
  - Specialists: K 2.00, P 2.00.
  - Crosby for a sixth: Las Vegas wants 17.9 more. Collins for a sixth: Houston wants 10.8 more.

**Reported cases.**

| Case | Going rate | Holder loss | Receiver's gain | Cost (8 picks) |
|---|---:|---:|---:|---|
| Herbert to the Jets (the Chargers a computer club) | 70.0 | 58.6 | 70.7 | none fits |
| Herbert to San Francisco | 70.0 | 58.6 | -147.2 | none |
| Allen to Indianapolis | 140.0 | 197.8 | 149.1 | none |
| Burrow to Indianapolis | 151.1 | 194.9 | 162.5 | none |
| Mahomes to Indianapolis | 115.1 | 202.4 | 127.4 | none |

**Top 20 by neutral value (the going rate):** Lawrence 176.4, Love 163.9, Purdy 161.6, Prescott 151.4, Burrow
151.1, Goff 147.4, Allen 140.0, Mahomes 115.1, Stafford 106.8, Hurts 87.4, Jalen Carter 71.9, Sewell 71.1,
Herbert 70.0, Trent Williams 63.1, Cross 58.9, Darnell Wright 56.9, Andrew Thomas 55.1, Mayfield 54.2, Wirfs 52.6,
Bolles 51.3.

**Bottom 10:** Lane Johnson -40.7, A.J. Brown -26.7, Pierce -26.4, Metcalf -21.4, McLaurin -20.8, Sutton -20.8,
Hines-Allen -20.2, Collins -18.9, D.J. Moore -17.8, Jeudy -17.1.
