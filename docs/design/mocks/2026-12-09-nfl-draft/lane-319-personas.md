# Lane 319 persona gate: contracts, re-signs and the full need profile

Panel run by the lane on the room mock (`room.html`, shots `room-*.png`) and then on the built room and order page from the room spec (`web/screenshots/nfl-draft/room-*.png`, `order-*.png`), both themes, 390 and 1280. Same four NFL draft fans as Lane 314.

| Persona                                           | First pass | Line                                                                                                                                    | Fix                                                                                                                                                                      |
| ------------------------------------------------- | ---------- | --------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Veteran (runs a dozen mocks every April)          | PASS       | "Five years of space with what re-signing my own guys will eat, and who is up when. I can see Whitcombe's 82% and why 2030 room drops." | None.                                                                                                                                                                    |
| Casual (picks for his own team)                   | FAIL       | "Room after what? And the Re-signs head breaks as RE- SIGNS."                                                                           | Head reads "Room after re-signs"; column heads keep their hyphens whole (non-breaking). Basis: "Room after re-signs is the space left once they are paid." Re-run: PASS. |
| Commissioner (runs every team for his group chat) | FAIL       | "With Tennessee and Chicago both mine, whose contracts are these?"                                                                      | The panel is titled with the club on the clock: "Tennessee contracts". It follows the acting club. Re-run: PASS.                                                         |
| First-timer (first mock ever)                     | FAIL       | "New $M, new what?"                                                                                                                     | Head reads "New salary, $M", and the basis says re-signs are each chance times the new salary a year. Re-run: PASS.                                                      |

Second pass: all four PASS.

Order page (coordinator addition): the tiebreak column printed the raw code `strength_of_schedule` on every row. It now prints words ("Strength of schedule"), only on round one picks a tiebreak set (later rounds rotate the same clubs), and the column is hidden when no row has one. Veteran: "Round one tells me who won the coin toss, later rounds do not repeat it." PASS.

Copy check: no em dashes, no semicolons, "chance to re-sign" everywhere, never "odds". The pack's re-sign fallback label says "odds", so the site shows its own words for that piece.
