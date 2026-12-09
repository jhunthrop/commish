package app.trycommish.core.nfldraft

import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.api.models.NFLDraftOffer
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftTradeAnswer
import app.trycommish.api.models.NFLDraftTradePreview

/**
 * A trade being drafted (design §10): the member's club, the club it is with, what each side sends, the live read
 * of legality and the neutral balance, and once sent, their answer. The read never carries their verdict, which
 * comes only on send (design §10, the probing exploit §7.3 forbids).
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
        val side = if (giving) give else get
        val next = if (asset in side) side - asset else side + asset
        return if (giving) copy(give = next, preview = null, answer = null) else copy(get = next, preview = null, answer = null)
    }

    /** The draft set to the counter's assets, to send as they asked. */
    fun taking(counter: NFLDraftOffer): NflTradeDraft =
        copy(give = counter.give.toSet(), get = counter.get.toSet(), preview = null, answer = null)

    companion object {
        /** A club's assets: the picks it holds, then the prospects it has drafted in this session. */
        fun assets(
            session: NFLDraftSession,
            team: String,
        ): List<NFLDraftAsset> {
            val picks =
                session.teams
                    .firstOrNull { it.team == team }
                    ?.picks
                    .orEmpty()
            val drafted =
                session.picks
                    .filter { it.team == team }
                    .map { NFLDraftAsset(kind = NFLDraftAsset.Kind.player, playerId = PROSPECT_PREFIX + it.prospectId) }
            return picks.sortedWith(compareBy({ it.season ?: 0 }, { it.round ?: 0 })) + drafted
        }
    }
}

/** One asset as the sheet lists it, with whether it is in the offer. */
data class NflAssetLine(
    val asset: NFLDraftAsset,
    val label: String,
    val chosen: Boolean,
)

/** Their answer as the sheet says it: the word, the reasons, the counter's two sides. */
data class NflAnswerLines(
    val accepted: Boolean,
    val reasons: List<String>,
    val counterGive: List<String>,
    val counterGet: List<String>,
) {
    val hasCounter: Boolean get() = counterGive.isNotEmpty() || counterGet.isNotEmpty()
}

/** The trade sheet as it draws: the clubs to trade with, the two columns, the live read, their answer. */
data class NflTradeSheetModel(
    val from: String,
    val fromChoices: List<String>,
    val with: String,
    val partners: List<String>,
    val give: List<NflAssetLine>,
    val get: List<NflAssetLine>,
    val status: List<String>,
    val legal: Boolean?,
    val answer: NflAnswerLines?,
    val canSend: Boolean,
    val busy: Boolean,
) {
    companion object {
        fun of(
            draft: NflTradeDraft,
            session: NFLDraftSession,
            names: NflDraftNames,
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
                give = lines(session, draft.from, draft.give, names),
                get = lines(session, draft.with, draft.get, names),
                status = status,
                legal = preview?.legal,
                answer = draft.answer?.let { answerLines(it, names) },
                canSend = !draft.empty && !draft.busy && preview?.legal != false && draft.answer == null,
                busy = draft.busy,
            )
        }

        private fun lines(
            session: NFLDraftSession,
            team: String,
            chosen: Set<NFLDraftAsset>,
            names: NflDraftNames,
        ): List<NflAssetLine> = NflTradeDraft.assets(session, team).map { NflAssetLine(it, names.asset(it, team), it in chosen) }

        private fun answerLines(
            answer: NFLDraftTradeAnswer,
            names: NflDraftNames,
        ): NflAnswerLines {
            val counter = answer.counter
            return NflAnswerLines(
                answer.accepted,
                answer.reasons.map { it.text },
                counter?.give?.map { names.asset(it, counter.fromTeam) }.orEmpty(),
                counter?.get?.map { names.asset(it, counter.withTeam) }.orEmpty(),
            )
        }
    }
}
