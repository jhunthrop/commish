package app.trycommish.core.nfldraft

import app.trycommish.api.models.NFLDraftOrder
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.format.DateTimeParseException
import java.util.Locale

/** A pick of the order: its slot and overall, the club holding it, where it came from, comp, a tie broken. */
data class NflOrderLine(
    val slot: String,
    val overall: Int,
    val team: String,
    val nickname: String,
    val note: String?,
)

/** The order page (design §10, the web's /nfl-draft/order): the year, as of when, final or not, each fallback's
 * label, then the picks round by round. */
data class NflDraftOrderModel(
    val title: String,
    val asOf: String?,
    val state: String,
    val fallbacks: List<String>,
    val rounds: List<Pair<String, List<NflOrderLine>>>,
) {
    companion object {
        private val stamp = DateTimeFormatter.ofPattern("yyyyMMdd", Locale.US)
        private val shown = DateTimeFormatter.ofPattern("MMM d, yyyy", Locale.US)
        private const val STAMP_DIGITS = 8

        fun of(order: NFLDraftOrder): NflDraftOrderModel =
            NflDraftOrderModel(
                title = "${order.draftYear} ${NflDraftWords.orderTitle}",
                asOf = asOf(order.version)?.let { "${NflDraftWords.asOf} $it" },
                state = if (order.`final`) NflDraftWords.orderFinal else NflDraftWords.orderNotFinal,
                fallbacks = order.fallbacks.map { it.label },
                rounds =
                    order.picks
                        .sortedBy { it.overall }
                        .groupBy { it.round }
                        .map { (round, picks) ->
                            "${NflDraftWords.roundOf} $round" to
                                picks.map { p ->
                                    NflOrderLine(
                                        NflDraftWords.slot(p.round, p.pickInRound),
                                        p.overall,
                                        p.ownerTeam,
                                        NflDraftClubs.nickname(p.ownerTeam),
                                        note(p.originalTeam, p.ownerTeam, p.comp, p.tieBrokenBy),
                                    )
                                }
                        },
            )

        /** The pack's build date from its version ("2027-20261209T0500Z"): "Dec 9, 2026"; null when it does not read. */
        fun asOf(version: String): String? {
            val digits = version.substringAfter('-', "").take(STAMP_DIGITS)
            return try {
                LocalDate.parse(digits, stamp).format(shown)
            } catch (e: DateTimeParseException) {
                null
            }
        }

        private fun note(
            original: String,
            owner: String,
            comp: Boolean,
            tie: String?,
        ): String? =
            listOfNotNull(
                "${NflDraftWords.from} ${NflDraftClubs.nickname(original)}".takeIf { original != owner },
                NflDraftWords.comp.takeIf { comp },
                tie?.let { "${NflDraftWords.tieBroken} $it" },
            ).joinToString(", ").takeIf { it.isNotEmpty() }
    }
}
