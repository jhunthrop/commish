package app.trycommish.core.nfldraft

import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.api.models.NFLDraftOrder
import app.trycommish.api.models.NFLDraftProspect
import app.trycommish.api.models.NFLDraftSession

/** The prefix a drafted prospect's player id carries (contracts §3). */
const val PROSPECT_PREFIX = "prospect:"

/**
 * What the screens name things by, gathered from every answer the draft has had: each prospect ever on the board
 * (the board lists only those left, so a drafted prospect is named from an earlier answer), and the round and pick
 * of each overall pick from the order of the same pack. Immutable: [with] answers a new one.
 */
data class NflDraftNames(
    val prospects: Map<String, NFLDraftProspect> = emptyMap(),
    /** Overall pick to its round and pick in the round, from the order. */
    val slots: Map<Int, Pair<Int, Int>> = emptyMap(),
    /** The order's picks of the draft year by (round, original club) to their overall. */
    val overallOf: Map<Pair<Int, String>, Int> = emptyMap(),
    val draftYear: Int? = null,
) {
    /** These names and the board of a new answer. */
    fun with(session: NFLDraftSession): NflDraftNames =
        copy(prospects = prospects + session.board.associateBy { it.prospectId }, draftYear = session.draftYear)

    /** These names and the order's slots, when the order is of the draft's year. */
    fun with(order: NFLDraftOrder): NflDraftNames {
        if (draftYear != null && order.draftYear != draftYear) return this
        return copy(
            slots = order.picks.associate { it.overall to (it.round to it.pickInRound) },
            overallOf = order.picks.associate { (it.round to it.originalTeam) to it.overall },
        )
    }

    /** "1.06", or "Pick 6" before the order is read. */
    fun slot(overall: Int): String =
        slots[overall]?.let { (round, pick) -> NflDraftWords.slot(round, pick) } ?: "${NflDraftWords.pick} $overall"

    /** A prospect's name, or his id when no answer has named him. */
    fun prospectName(id: String): String = prospects[id]?.name ?: id

    /** A prospect's position, or blank. */
    fun prospectPosition(id: String): String = prospects[id]?.position?.value.orEmpty()

    /** An asset as the trade screens list it: "2027 1st (6)", "2028 2nd, Jets'", "Trent Abernathy, S". */
    fun asset(
        asset: NFLDraftAsset,
        holder: String,
    ): String =
        when (asset.kind) {
            NFLDraftAsset.Kind.pick -> pick(asset, holder)
            else -> player(asset.playerId.orEmpty())
        }

    private fun pick(
        asset: NFLDraftAsset,
        holder: String,
    ): String {
        val words = NflDraftWords.pickAsset(asset, holder)
        val round = asset.round
        val original = asset.originalTeam
        val overall = if (asset.season == draftYear && round != null && original != null) overallOf[round to original] else null
        return overall?.let { "$words ($it)" } ?: words
    }

    private fun player(id: String): String {
        val prospect = id.removePrefix(PROSPECT_PREFIX).takeIf { it != id } ?: return id
        val position = prospectPosition(prospect)
        return if (position.isEmpty()) prospectName(prospect) else "${prospectName(prospect)}, $position"
    }
}
