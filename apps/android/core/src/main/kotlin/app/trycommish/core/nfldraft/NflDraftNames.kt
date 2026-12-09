package app.trycommish.core.nfldraft

import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftSessionOrderPick
import app.trycommish.api.models.NFLDraftTeamSheet

/** The prefix a drafted prospect's player id carries (contracts §3). */
const val PROSPECT_PREFIX = "prospect:"

/** A name and position, as a row says them. */
data class NflNamed(
    val name: String,
    val position: String,
)

/**
 * What the screens name things by, all from the draft's own answers (contracts §3): picks numbered from the
 * session's pinned order, never GET /nfl-draft/order, which may be a newer pack; prospects named from the board
 * and the session's picks; veterans from the team sheets read. Immutable: [with] answers a new one.
 */
data class NflDraftNames(
    val draftYear: Int? = null,
    val rounds: Int = 0,
    /** The session's order by overall. */
    val order: Map<Int, NFLDraftSessionOrderPick> = emptyMap(),
    /** Prospects by prospect id, those left and those drafted. */
    val prospects: Map<String, NflNamed> = emptyMap(),
    /** Players by the id an offer names them by, from the team sheets. */
    val players: Map<String, NflNamed> = emptyMap(),
) {
    /** These names with a team sheet's roster. */
    fun with(sheet: NFLDraftTeamSheet): NflDraftNames =
        copy(players = players + sheet.roster.associate { it.playerId to NflNamed(it.name, it.position.value) })

    /** "Pick 6". */
    fun pickNumber(overall: Int): String = "${NflDraftWords.pick} $overall"

    /** "Round 1 of 2", from the session's order; "Done" for none. */
    fun roundOf(overall: Int?): String {
        val round = overall?.let { order[it]?.round } ?: return NflDraftWords.drafted
        return "${NflDraftWords.roundOf} $round ${NflDraftWords.of} $rounds"
    }

    /** A prospect's name and position, or his id when no answer has named him. */
    fun prospect(id: String): NflNamed = prospects[id] ?: NflNamed(id, "")

    /** An asset as the trade screens list it: "Pick 6", "2028 round 2, Jets'", "Trent Abernathy, S". */
    fun asset(
        asset: NFLDraftAsset,
        holder: String,
    ): String =
        when (asset.kind) {
            NFLDraftAsset.Kind.pick -> overall(asset)?.let(::pickNumber) ?: NflDraftWords.pickAsset(asset, holder)
            else -> player(asset.playerId.orEmpty()).let { if (it.position.isEmpty()) it.name else "${it.name}, ${it.position}" }
        }

    /** The overall of a pick in this draft: the answer's own, else the session's order by round, original club
     * and the compensatory pick's place among that club's in the round. */
    fun overall(asset: NFLDraftAsset): Int? {
        asset.overall?.let { return it }
        if (asset.season != draftYear) return null
        val round = asset.round ?: return null
        val original = asset.originalTeam ?: return null
        return order.values
            .filter { it.round == round && it.originalTeam == original }
            .sortedBy { it.overall }
            .getOrNull(asset.compSeq ?: 0)
            ?.overall
    }

    /** A player by an offer's id: a prospect drafted in the session, else a veteran from a sheet. */
    fun player(id: String): NflNamed {
        val prospect = id.removePrefix(PROSPECT_PREFIX)
        return if (prospect != id) prospect(prospect) else players[id] ?: NflNamed(id, "")
    }

    companion object {
        /** The names of one answer, the sheets' players kept from [before]. */
        fun of(
            session: NFLDraftSession,
            before: NflDraftNames = NflDraftNames(),
        ): NflDraftNames =
            NflDraftNames(
                draftYear = session.draftYear,
                rounds = session.rounds,
                order = session.order.associateBy { it.overall },
                prospects =
                    session.board.associate { it.prospectId to NflNamed(it.name, it.position.value) } +
                        session.picks.associate { it.prospectId to NflNamed(it.name, it.position.value) },
                players = before.players,
            )
    }
}
