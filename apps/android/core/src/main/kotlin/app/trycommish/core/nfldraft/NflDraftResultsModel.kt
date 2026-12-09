package app.trycommish.core.nfldraft

import app.trycommish.api.models.NFLDraftGrades
import app.trycommish.api.models.NFLDraftTeamGrade
import app.trycommish.api.models.NFLDraftTradeGrade

/** A pick's grade row: overall, prospect, position, value against the slot, need fit, letter. */
data class NflPickGradeLine(
    val slot: String,
    val name: String,
    val position: String,
    val vsSlot: String,
    val fit: String,
    val letter: String,
)

/** A trade's grade row: what went and came, the gain in the club's own count and in a neutral one, the letter. */
data class NflTradeGradeLine(
    val gave: String,
    val got: String,
    val frameGain: String,
    val neutralGain: String,
    val letter: String,
)

/** A club's grades: the letter big, where it sits, the parts it is made of, the picks and trades under it. */
data class NflTeamResult(
    val team: String,
    val nickname: String,
    val letter: String,
    val percentile: String,
    val parts: List<Pair<String, String>>,
    val picks: List<NflPickGradeLine>,
    val trades: List<NflTradeGradeLine>,
)

/** The results page, one block per club the member ran. */
data class NflDraftResultsModel(
    val teams: List<NflTeamResult>,
) {
    companion object {
        fun of(
            grades: NFLDraftGrades,
            names: NflDraftNames,
        ): NflDraftResultsModel = NflDraftResultsModel(grades.teams.map { team(it, names) })

        private fun team(
            grade: NFLDraftTeamGrade,
            names: NflDraftNames,
        ): NflTeamResult =
            NflTeamResult(
                team = grade.team,
                nickname = NflDraftClubs.nickname(grade.team),
                letter = grade.letter.value,
                percentile = "${NflDraftWords.percentile} ${NflDraftWords.whole(grade.percentile)}% ${NflDraftWords.ofDrafts}",
                parts =
                    listOf(
                        NflDraftWords.partsPicks to NflDraftWords.points(grade.parts.picks),
                        NflDraftWords.partsTrades to NflDraftWords.points(grade.parts.trades),
                        NflDraftWords.partsCap to NflDraftWords.points(grade.parts.cap),
                        NflDraftWords.rosterValue to NflDraftWords.points(grade.rosterValueChange),
                        NflDraftWords.capChange to NflDraftWords.moneyChange(grade.capChange),
                    ),
                picks =
                    grade.picks.sortedBy { it.overall }.map {
                        val prospect = names.prospect(it.prospectId)
                        NflPickGradeLine(
                            it.overall.toString(),
                            prospect.name,
                            prospect.position,
                            NflDraftWords.points(it.valueVsSlot),
                            NflDraftWords.level(it.needFit),
                            it.letter.value,
                        )
                    },
                trades = grade.trades.map { trade(it, grade.team, names) },
            )

        private fun trade(
            trade: NFLDraftTradeGrade,
            team: String,
            names: NflDraftNames,
        ): NflTradeGradeLine {
            val sides = trade.offer.sidesOf(team)
            return NflTradeGradeLine(
                gave = sides.sends.joinToString(", ") { names.asset(it, team) },
                got =
                    "${NflDraftWords.fromClub} ${NflDraftClubs.nickname(sides.other)}: " +
                        sides.receives.joinToString(", ") { names.asset(it, sides.other) },
                frameGain = NflDraftWords.points(trade.frameGain),
                neutralGain = NflDraftWords.points(trade.neutralGain),
                letter = trade.letter.value,
            )
        }
    }
}
