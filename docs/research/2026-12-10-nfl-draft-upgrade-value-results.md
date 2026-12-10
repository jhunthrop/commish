# NFL draft values: trade value is the upgrade over the starters (results, Lane 329)

**Preregistration:** `2026-12-10-nfl-draft-upgrade-value-preregistration.md` (locked at afc016cc1, amendment 6 is
a clarification written before any gate was read).
**Pack:** `2027-20261210T1632Z` built on dev with the fitted rates (written to dev `model_artifacts` only).
**Machine-readable copy:** `2026-12-10-nfl-draft-upgrade-value-results.json`.

**Verdict: do not ship.** Gates 1 and 4 pass. Gates 2, 3a, 3c and 5 fail. The rule stays on the branch.

## The fitted price per point, `r[pos]`

League cost per point is 2.844. The shrink is `exp(H/(H+20) ln raw)`.

| Pos | Hits | Raw | Rate |
|---|---:|---:|---:|
| QB | 24 | 0.628 | 0.776 |
| RB | 44 | 1.449 | 1.291 |
| WR | 90 | 0.907 | 0.924 |
| TE | 32 | 1.326 | 1.190 |
| OT | 62 | 0.781 | 0.829 |
| IOL | 95 | 0.888 | 0.906 |
| EDGE | 75 | 0.985 | 0.988 |
| IDL | 67 | 0.955 | 0.965 |
| LB | 54 | 1.957 | 1.632 |
| CB | 132 | 1.116 | 1.100 |
| S | 53 | 0.982 | 0.987 |
| K | 12 | 0.606 | 0.829 |
| P | 11 | 1.047 | 1.016 |
| LS | 4 | 0.769 | 0.957 |

QB is not the steepest position. It is the second cheapest per point, because a QB hit carries 45.8 points and
18 of 34 first-round QBs hit. The bands per round are in the JSON copy.

## Gates

| Gate | Result | Reading |
|---|---|---|
| 1, draft-window trades | PASS (fallback rule) | Both real rates are under 0.80: rule 0.0118, current 0.0118. The rule's real rate is at least the current one, and the lopsided decline rate is 0.955 (at least 0.95). m0 is 2.75. |
| 2, seven real QB trades | FAIL | Receivers accept 0 of 7 under the rule (1 of 7 under the current reference). Senders accept 6 of 7. |
| 3a, QB to a QB-needy club | FAIL | Allen, Burrow and Mahomes to IND all cost none. The holder's loss is below zero or under the receiver's gain, so no picks clear. |
| 3b, top-8 club costs more | PASS (trivially) | GB costs none for all three. |
| 3c, top edge to strong and weak clubs | FAIL | Karlaftis (KC) costs none to CHI and none to BAL. The weak club's cost must exist. Before the rule, BAL cost 4.75 firsts. |
| 4, position counts | PASS | Parity 0.0005, second QB 3.5% live, all position counts in band. |
| 5, engine suite | FAIL | `TestStartersAreNotGivenAway` fails on the real pack: LV gives Crosby away for a sixth (+13.9) and HOU gives Collins away (+28.7). On pack-small the suite, the re-recorded fixtures, lint, `check-gen` and the 53 web draft tests pass. |

### Gate 2, the seven trades (picks given in firsts, rule gains)

| Trade | Picks given | Receiver gain | Sender gain |
|---|---:|---:|---:|
| Bradford, PHI to MIN (2016) | 1.18 | -32.4 | 24.6 |
| Wentz, PHI to IND (2021) | 1.57 | -61.3 | 63.9 |
| Stafford, DET to LA (2021) | 2.15 | -14.3 | -9.7 |
| Wilson, SEA to DEN (2022) | 4.06 | -68.5 | 55.0 |
| Wentz, IND to WAS (2022) | 2.13 | -48.1 | 45.9 |
| Watson, HOU to CLE (2022) | 3.95 | -59.0 | 8.6 |
| Rodgers, GB to NYJ (2023) | 3.06 | -32.1 | 8.4 |

## Cases, before (main's engine) and after (this rule), same pack

The cost is the gate-3 search in firsts. The reservation is the most the receiver's own frame would give.

| Case | Neutral before | Neutral after | Cost / reservation before | Cost / reservation after | Holder loss before | Holder loss after |
|---|---:|---:|---|---|---:|---:|
| Herbert, LAC to NYJ | -117.2 | -154.8 | none / 0 | none / 0 | 51.3 | -139.2 |
| Herbert, LAC to HOU (top 8) | -117.2 | -154.8 | none / 0 | none / 0 | 51.3 | -139.2 |
| Allen, BUF to IND | 9.6 | -80.8 | none / 4.08 | none / 0 | 233.2 | -12.0 |
| Burrow, CIN to IND | 22.0 | -73.3 | none / 4.20 | none / 0 | 162.7 | -25.4 |
| Mahomes, KC to IND | -45.6 | -133.8 | none / 2.01 | none / 0 | 248.3 | -57.2 |
| Prescott, DAL to IND | 92.8 | -31.2 | none / 5.39 | none / 0 | 258.9 | 18.3 |
| Love, GB to IND | 25.3 | -43.7 | none / 3.45 | none / 0 | 152.3 | 2.6 |
| Lawrence, JAX to IND | 23.0 | -69.5 | none / 4.78 | none / 0 | 172.9 | -19.4 |
| Jackson, BAL to IND | -47.7 | -83.9 | none / 0 | none / 0 | 56.0 | -78.4 |
| Hurts, PHI to IND | -102.0 | -145.4 | none / 0 | none / 0 | 45.1 | -136.3 |
| Karlaftis (EDGE), KC to CHI (strong) | 60.0 | 37.4 | none / 1.80 | none / 0.85 | 108.2 | 47.2 |
| Karlaftis (EDGE), KC to BAL (weak) | 60.0 | 37.4 | 4.75 / 5.08 | none / 1.95 | 108.2 | 47.2 |
| Smith-Njigba (WR), SEA to IND | 22.9 | 0.8 | none / 3.32 | none / 0 | 142.3 | 16.9 |
| Lassiter (CB), HOU to MIA | 18.5 | 15.2 | none / 0.74 | none / 0.65 | 21.3 | 21.0 |

A diagnostic sweep of `r_QB` from 0.78 to 4 (not shipped) found no value at which Allen, Burrow or Mahomes clears
IND. IND's reservation tops out at 5.39 firsts, and the holder's loss stays at or above the receiver's value.

## Why it fails

1. **Worth is the cap number.** The dollar line prices a starter's worth near his cap hit, so `r U - cap` is at or
   below zero for most stars. The receiving side therefore reads most stars as a loss, and the holding side reads
   letting them go as saved cap. That is what gives Crosby and Collins away for late picks (gate 5).
2. **The rule is symmetric.** The holder's loss is about the receiver's upgrade. Margins on both sides leave no
   zone of agreement, so real QB trades (gate 2) and the anchors (gate 3) do not clear.
3. **The fitted `r_QB` is below 1.** The draft history says a QB point costs less than average, which is the
   opposite of the premium the anchors need.

A next round would need a worth that is not the cap number (a surplus line, or worth above the replacement
starter), or an asymmetric holder term. Both are new rules and need their own preregistration.
