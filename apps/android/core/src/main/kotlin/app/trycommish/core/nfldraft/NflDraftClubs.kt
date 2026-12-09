package app.trycommish.core.nfldraft

/**
 * The 32 clubs by the NFL mock draft's codes (nflverse's: LA, LAC, LV, WAS), named in plain text by nickname as
 * the web's clubs.ts names a club in words. The nickname, never the city: one city's name is a word the copy guard
 * refuses, and a nickname is the shorter cell. No mark and no logo, ever.
 */
object NflDraftClubs {
    private val nicknames: Map<String, String> =
        mapOf(
            "ARI" to "Cardinals",
            "ATL" to "Falcons",
            "BAL" to "Ravens",
            "BUF" to "Bills",
            "CAR" to "Panthers",
            "CHI" to "Bears",
            "CIN" to "Bengals",
            "CLE" to "Browns",
            "DAL" to "Cowboys",
            "DEN" to "Broncos",
            "DET" to "Lions",
            "GB" to "Packers",
            "HOU" to "Texans",
            "IND" to "Colts",
            "JAX" to "Jaguars",
            "KC" to "Chiefs",
            "LA" to "Rams",
            "LAC" to "Chargers",
            "LV" to "Raiders",
            "MIA" to "Dolphins",
            "MIN" to "Vikings",
            "NE" to "Patriots",
            "NO" to "Saints",
            "NYG" to "Giants",
            "NYJ" to "Jets",
            "PHI" to "Eagles",
            "PIT" to "Steelers",
            "SEA" to "Seahawks",
            "SF" to "49ers",
            "TB" to "Buccaneers",
            "TEN" to "Titans",
            "WAS" to "Commanders",
        )

    /** Every code, in alphabetical order. */
    val codes: List<String> = nicknames.keys.sorted()

    /** A club's nickname, "Titans"; the code itself for one this build does not know. */
    fun nickname(code: String): String = nicknames[code] ?: code
}
