package app.trycommish.core.nfldraft

import app.trycommish.api.models.NFLDraftNeedLevel
import app.trycommish.api.models.NFLDraftPendingOffer
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftSessionPick
import app.trycommish.api.models.NFLDraftSessionTeam

/** The pick on the clock: "1.06", the club, and whether it is one the member runs. */
data class NflClock(
    val slot: String,
    val team: String,
    val nickname: String,
    val mine: Boolean,
)

/** A club the member runs, as its panel says it: its cap space and its needs, the high ones first. */
data class NflTeamPanel(
    val team: String,
    val nickname: String,
    val capSpace: String,
    val needs: List<Pair<String, NFLDraftNeedLevel>>,
)

/** A row of the board: the prospect, his rank, and how much the club in focus needs his position. */
data class NflBoardLine(
    val id: String,
    val rank: Int,
    val name: String,
    val position: String,
    val school: String,
    val need: String,
    val needLevel: NFLDraftNeedLevel?,
    val selected: Boolean,
)

/** A pick made: its slot, the club, the prospect, whether it came by trade, whether it is the member's. */
data class NflPickLine(
    val slot: String,
    val nickname: String,
    val prospect: String,
    val position: String,
    val viaTrade: Boolean,
    val mine: Boolean,
)

/** A computer club's offer to the member, waiting for an answer: what each side sends, and why they ask. */
data class NflOfferCard(
    val id: String,
    val from: String,
    val theyGive: List<String>,
    val theyGet: List<String>,
    val reasons: List<String>,
)

/** The room's one verb: draft the prospect chosen, sim to the member's pick, or open the grades. */
sealed interface NflRoomVerb {
    data class Draft(
        val name: String?,
    ) : NflRoomVerb

    data object Sim : NflRoomVerb

    data object Results : NflRoomVerb
}

/** The room as the screen draws it, top to bottom. */
data class NflDraftRoomModel(
    val clock: NflClock?,
    val round: String,
    val teams: List<NflTeamPanel>,
    val offers: List<NflOfferCard>,
    val recent: List<NflPickLine>,
    val board: List<NflBoardLine>,
    val verb: NflRoomVerb,
    val canTrade: Boolean,
) {
    companion object {
        /** The latest picks the room lists. */
        const val RECENT = 5

        /** The board's first rows; the rest are a scroll away. */
        const val BOARD_ROWS = 40

        fun of(
            session: NFLDraftSession,
            names: NflDraftNames,
            selected: String?,
        ): NflDraftRoomModel {
            val clock = session.onClock
            val focus = clock?.team?.takeIf { clock.isMember } ?: session.memberTeams.firstOrNull()
            val focusNeeds =
                session.teams
                    .firstOrNull { it.team == focus }
                    ?.needs
                    .orEmpty()
                    .associate { it.position.value to it.level }
            val members = session.memberTeams.toSet()
            return NflDraftRoomModel(
                clock = clock?.let { NflClock(names.slot(it.overall), it.team, NflDraftClubs.nickname(it.team), it.isMember) },
                round = roundOf(session, names),
                teams = panels(session, focus),
                offers = session.pendingOffers.map { offer(it, names) },
                recent =
                    session.picks
                        .sortedByDescending { it.overall }
                        .take(RECENT)
                        .map { pickLine(it, names, members) },
                board =
                    session.board.sortedBy { it.boardRank }.take(BOARD_ROWS).map { p ->
                        val level = focusNeeds[p.position.value]
                        NflBoardLine(
                            p.prospectId,
                            p.boardRank,
                            p.name,
                            p.position.value,
                            p.school,
                            level?.let(NflDraftWords::level).orEmpty(),
                            level,
                            p.prospectId == selected,
                        )
                    },
                verb =
                    when {
                        session.done || clock == null -> NflRoomVerb.Results
                        clock.isMember -> NflRoomVerb.Draft(selected?.let(names::prospectName))
                        else -> NflRoomVerb.Sim
                    },
                canTrade = !session.done && session.memberTeams.isNotEmpty(),
            )
        }

        /** "Round 1 of 2", or "Done" once the last pick is in. */
        private fun roundOf(
            session: NFLDraftSession,
            names: NflDraftNames,
        ): String {
            val overall = session.onClock?.overall ?: return NflDraftWords.drafted
            val round = names.slots[overall]?.first ?: return "${NflDraftWords.rounds} ${session.rounds}"
            return "${NflDraftWords.roundOf} $round ${NflDraftWords.of} ${session.rounds}"
        }

        /** The member's clubs, the one in focus first. */
        private fun panels(
            session: NFLDraftSession,
            focus: String?,
        ): List<NflTeamPanel> =
            session.teams
                .filter { it.team in session.memberTeams }
                .sortedBy { if (it.team == focus) 0 else 1 }
                .map(::panel)

        fun panel(team: NFLDraftSessionTeam): NflTeamPanel =
            NflTeamPanel(
                team.team,
                NflDraftClubs.nickname(team.team),
                NflDraftWords.money(team.capSpace),
                team.needs.sortedBy { it.level.ordinal }.map { it.position.value to it.level },
            )

        private fun offer(
            pending: NFLDraftPendingOffer,
            names: NflDraftNames,
        ): NflOfferCard {
            val offer = pending.offer
            return NflOfferCard(
                pending.offerId,
                NflDraftClubs.nickname(offer.fromTeam),
                offer.give.map { names.asset(it, offer.fromTeam) },
                offer.get.map { names.asset(it, offer.withTeam) },
                pending.reasons.map { it.text },
            )
        }

        private fun pickLine(
            pick: NFLDraftSessionPick,
            names: NflDraftNames,
            members: Set<String>,
        ): NflPickLine =
            NflPickLine(
                names.slot(pick.overall),
                NflDraftClubs.nickname(pick.team),
                names.prospectName(pick.prospectId),
                names.prospectPosition(pick.prospectId),
                pick.via == NFLDraftSessionPick.Via.trade,
                pick.team in members,
            )
    }
}
