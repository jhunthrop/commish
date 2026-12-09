package app.trycommish.core.nfldraft

import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.api.models.NFLDraftOffer
import app.trycommish.api.models.NFLDraftRosterPlayer
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftTeamSheet
import app.trycommish.api.models.NFLDraftTradeAnswer
import app.trycommish.api.models.NFLDraftTradePreview

/** An asset as an offer names it: an answer's pick carries its overall, an offer's is ignored (contracts §3), so
 * two of the same pick compare equal without it. */
fun NFLDraftAsset.key(): NFLDraftAsset = copy(overall = null)

/** One side of an offer as a club sees it: what it sends and what it receives. */
data class NflOfferSides(
    val team: String,
    val other: String,
    val sends: List<NFLDraftAsset>,
    val receives: List<NFLDraftAsset>,
)

/** An offer seen from [team]'s side, whichever side the answer wrote it from. */
fun NFLDraftOffer.sidesOf(team: String): NflOfferSides =
    if (fromTeam == team) NflOfferSides(fromTeam, withTeam, give, get) else NflOfferSides(withTeam, fromTeam, get, give)

/** An offer seen from the member's side: the side that is one of [members], else the from side. */
fun NFLDraftOffer.memberSides(members: Collection<String>): NflOfferSides =
    sidesOf(
        if (withTeam in members &&
            fromTeam !in members
        ) {
            withTeam
        } else {
            fromTeam
        },
    )

/**
 * A trade being drafted (design §10): the member's club, the club it is with, what each side sends, the live read
 * of legality and the neutral balance, and once sent, their answer. The read never carries their verdict, which
 * comes only on send (design §10, the probing exploit §7.3 forbids). Assets are held by [key].
 */
data class NflTradeDraft(
    val from: String,
    val with: String,
    val give: Set<NFLDraftAsset> = emptySet(),
    val get: Set<NFLDraftAsset> = emptySet(),
    val preview: NFLDraftTradePreview? = null,
    val answer: NFLDraftTradeAnswer? = null,
    val busy: Boolean = false,
) {
    val offer: NFLDraftOffer get() = NFLDraftOffer(withTeam = with, fromTeam = from, give = give.toList(), get = get.toList())

    val empty: Boolean get() = give.isEmpty() && get.isEmpty()

    /** The draft with an asset added to or taken from one side, its read and answer let go. */
    fun toggle(
        asset: NFLDraftAsset,
        giving: Boolean,
    ): NflTradeDraft {
        val key = asset.key()
        val side = if (giving) give else get
        val next = if (key in side) side - key else side + key
        return if (giving) copy(give = next, preview = null, answer = null) else copy(get = next, preview = null, answer = null)
    }

    /** The draft set to the counter's assets, to send as they asked. */
    fun taking(counter: NFLDraftOffer): NflTradeDraft {
        val sides = counter.sidesOf(from)
        return copy(
            give = sides.sends.map { it.key() }.toSet(),
            get = sides.receives.map { it.key() }.toSet(),
            preview = null,
            answer = null,
        )
    }
}

/** One asset as the sheet lists it: its words, its cap number in each season shown, the bonus a trade leaves
 * behind as dead money, and whether it is in the offer. */
data class NflAssetLine(
    val asset: NFLDraftAsset,
    val label: String,
    val caps: List<String>,
    val note: String?,
    val chosen: Boolean,
)

/** One club's side of the sheet: "Bears send", its cap space this league year, its assets. */
data class NflTradeSide(
    val team: String,
    val head: String,
    val capSpace: String?,
    val lines: List<NflAssetLine>,
)

/** Their answer as the sheet says it: the word, the reasons, the counter's two sides from the member's. */
data class NflAnswerLines(
    val accepted: Boolean,
    val reasons: List<String>,
    val counterGive: List<String>,
    val counterGet: List<String>,
) {
    val hasCounter: Boolean get() = counterGive.isNotEmpty() || counterGet.isNotEmpty()
}

/** The trade sheet as it draws: the clubs, the seasons the cap cells run over, the two sides, the live read,
 * their answer and the verb. */
data class NflTradeSheetModel(
    val from: String,
    val fromChoices: List<String>,
    val with: String,
    val partners: List<String>,
    val seasons: List<String>,
    val give: NflTradeSide,
    val get: NflTradeSide,
    val status: List<String>,
    val legal: Boolean?,
    val answer: NflAnswerLines?,
    val send: String,
    val canSend: Boolean,
    val busy: Boolean,
) {
    companion object {
        /** The seasons a row's cap cells show, the league year first. */
        const val CAP_SEASONS = 2

        fun of(
            draft: NflTradeDraft,
            session: NFLDraftSession,
            names: NflDraftNames,
            sheets: Map<String, NFLDraftTeamSheet>,
        ): NflTradeSheetModel {
            val preview = draft.preview
            val status =
                when {
                    draft.empty -> listOf(NflDraftWords.nothingChosen)
                    draft.answer != null -> emptyList()
                    preview == null -> listOf(NflDraftWords.answerOnSend)
                    !preview.legal -> preview.problems.map { it.text }
                    else -> listOf(NflDraftWords.legal, NflDraftWords.balance(preview.neutralBalance))
                }
            return NflTradeSheetModel(
                from = draft.from,
                fromChoices = session.memberTeams,
                with = draft.with,
                partners = session.teams.map { it.team }.filter { it !in session.memberTeams },
                seasons = session.seasons.take(CAP_SEASONS).map(Int::toString),
                give = side(session, sheets[draft.from], draft.from, draft.give, names),
                get = side(session, sheets[draft.with], draft.with, draft.get, names),
                status = status,
                legal = preview?.legal,
                answer = draft.answer?.let { answerLines(it, draft.from, names) },
                send = "${NflDraftWords.sendTo} ${NflDraftClubs.nickname(draft.with)}",
                canSend = !draft.empty && !draft.busy && preview?.legal != false && draft.answer == null,
                busy = draft.busy,
            )
        }

        /** A club's side: from its sheet (its picks, then its roster best first), else from the session's picks
         * until the sheet is read. */
        private fun side(
            session: NFLDraftSession,
            sheet: NFLDraftTeamSheet?,
            team: String,
            chosen: Set<NFLDraftAsset>,
            names: NflDraftNames,
        ): NflTradeSide {
            val picks =
                (
                    sheet?.picks ?: session.teams
                        .firstOrNull { it.team == team }
                        ?.picks
                        .orEmpty()
                ).sortedWith(compareBy({ it.season ?: 0 }, { names.overall(it) ?: Int.MAX_VALUE }, { it.round ?: 0 }))
                    .map { NflAssetLine(it, names.asset(it, team), emptyList(), null, it.key() in chosen) }
            val players = sheet?.roster.orEmpty().map { player(it, chosen) }
            return NflTradeSide(
                team = team,
                head = "${NflDraftClubs.nickname(team)} ${NflDraftWords.sends}",
                capSpace =
                    sheet
                        ?.cap
                        ?.firstOrNull()
                        ?.space
                        ?.let { "${NflDraftWords.capSpace} ${NflDraftWords.money(it)}" },
                lines = picks + players,
            )
        }

        private fun player(
            player: NFLDraftRosterPlayer,
            chosen: Set<NFLDraftAsset>,
        ): NflAssetLine {
            val asset = NFLDraftAsset(kind = NFLDraftAsset.Kind.player, playerId = player.playerId)
            return NflAssetLine(
                asset = asset,
                label = "${player.name}, ${player.position.value}",
                caps = player.capBySeason.take(CAP_SEASONS).map { if (it == 0L) "" else NflDraftWords.money(it) },
                note = player.proratedBonusRemaining.takeIf { it > 0 }?.let(NflDraftWords::deadIfTraded),
                chosen = asset in chosen,
            )
        }

        private fun answerLines(
            answer: NFLDraftTradeAnswer,
            from: String,
            names: NflDraftNames,
        ): NflAnswerLines {
            val sides = answer.counter?.sidesOf(from)
            return NflAnswerLines(
                answer.accepted,
                answer.reasons.map { it.text },
                sides?.sends?.map { names.asset(it, sides.team) }.orEmpty(),
                sides?.receives?.map { names.asset(it, sides.other) }.orEmpty(),
            )
        }
    }
}
