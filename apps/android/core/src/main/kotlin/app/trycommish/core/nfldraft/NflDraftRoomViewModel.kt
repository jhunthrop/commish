package app.trycommish.core.nfldraft

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.trycommish.api.models.NFLDraftAdvanceInput
import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.api.models.NFLDraftGrades
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftTeamSheet
import app.trycommish.core.SessionEnd
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** The room's state: the draft as the last answer said it, its names, the prospect chosen, a call on its way, the
 * problem, the trade being drafted with the sheets of its two clubs, and the grades once read. */
data class NflDraftRoomState(
    val session: NFLDraftSession? = null,
    val names: NflDraftNames = NflDraftNames(),
    val selected: String? = null,
    val busy: Boolean = false,
    val problem: String? = null,
    val trade: NflTradeDraft? = null,
    /** Team sheets by club, read for the trade sheet and let go whenever the draft moves. */
    val sheets: Map<String, NFLDraftTeamSheet> = emptyMap(),
    val grades: NFLDraftGrades? = null,
) {
    val room: NflDraftRoomModel? get() = session?.let { NflDraftRoomModel.of(it, names, selected) }

    val tradeSheet: NflTradeSheetModel? get() = session?.let { s -> trade?.let { NflTradeSheetModel.of(it, s, names, sheets) } }

    val results: NflDraftResultsModel? get() = grades?.let { NflDraftResultsModel.of(it, names) }
}

/**
 * The room (design §10): the draft read, the computer's picks run to the member's turn or
 * one at a time, the member's pick, computer offers answered, the trade sheet (both clubs' sheets, picks and veterans with
 * their cap hits; a live read of legality and the neutral balance as assets change; their answer only on send; a
 * counter taken in one tap), and the grades.
 */
class NflDraftRoomViewModel(
    private val reads: NflDraftReads,
    private val id: String,
    private val sessionEnd: SessionEnd = SessionEnd {},
) : ViewModel() {
    private val mutableState = MutableStateFlow(NflDraftRoomState())
    val state: StateFlow<NflDraftRoomState> = mutableState.asStateFlow()
    private var previewJob: Job? = null

    /** The draft, then the grades when it is done. */
    fun load(): Job =
        viewModelScope.launch {
            call { reads.session(id) }?.let(::show)
            if (mutableState.value.session?.done == true) loadGrades()
        }

    /** A prospect chosen on the board (again, let go). */
    fun select(prospect: String) = mutableState.update { it.copy(selected = prospect.takeIf { p -> p != it.selected }) }

    /** The computer's picks to the member's next turn ([NFLDraftAdvanceInput.Until.member]) or one pick. */
    fun advance(until: NFLDraftAdvanceInput.Until): Job? =
        write {
            call { reads.advance(id, until) }?.let { show(it.session) }
        }

    /** The member's pick: the prospect chosen. */
    fun draft(): Job? {
        val prospect = mutableState.value.selected ?: return null
        return write {
            call { reads.pick(id, prospect) }?.let { step ->
                mutableState.update { it.copy(selected = null) }
                show(step.session)
            }
        }
    }

    /** A computer club's offer taken or turned down. */
    fun answer(
        offer: String,
        accept: Boolean,
    ): Job? = write { call { reads.answer(id, offer, accept) }?.let(::show) }

    /** The trade sheet opened with a club, from the member's club on the clock (else his first). */
    fun openTrade(with: String? = null) {
        val session = mutableState.value.session ?: return
        val from = session.onClock?.takeIf { it.isMember }?.team ?: session.memberTeams.firstOrNull() ?: return
        val partner = with ?: session.teams.map { it.team }.firstOrNull { it !in session.memberTeams } ?: return
        mutableState.update { it.copy(trade = NflTradeDraft(from, partner)) }
        loadSheets()
    }

    fun closeTrade() = mutableState.update { it.copy(trade = null) }

    /** The sheet's club to trade with changed: the offer starts again. */
    fun tradeWith(team: String) {
        mutableState.update { s -> s.copy(trade = s.trade?.let { NflTradeDraft(it.from, team) }) }
        loadSheets()
    }

    /** The member's club sending the offer changed: the offer starts again. */
    fun tradeFrom(team: String) {
        mutableState.update { s -> s.copy(trade = s.trade?.let { NflTradeDraft(team, it.with) }) }
        loadSheets()
    }

    /** An asset added to or taken from a side, then the live read. */
    fun toggle(
        asset: NFLDraftAsset,
        giving: Boolean,
    ) {
        mutableState.update { s -> s.copy(trade = s.trade?.toggle(asset, giving)) }
        preview()
    }

    /** Send the offer: their answer, its reasons and counter, the draft as it stands after it. */
    fun send(): Job? {
        val trade = mutableState.value.trade?.takeIf { !it.empty && !it.busy } ?: return null
        mutableState.update { it.copy(trade = trade.copy(busy = true)) }
        return viewModelScope.launch {
            val answer = call { reads.propose(id, trade.offer) }
            mutableState.update { s -> s.copy(trade = s.trade?.copy(busy = false, answer = answer ?: s.trade.answer)) }
            answer?.session?.let(::show)
        }
    }

    /** Their counter taken as they asked, sent at once. */
    fun takeCounter(): Job? {
        val counter =
            mutableState.value.trade
                ?.answer
                ?.counter ?: return null
        mutableState.update { s -> s.copy(trade = s.trade?.taking(counter)) }
        return send()
    }

    /** The grades, read once the member's last pick is in. */
    fun loadGrades(): Job =
        viewModelScope.launch {
            call { reads.grades(id) }?.let { grades -> mutableState.update { it.copy(grades = grades) } }
        }

    private fun preview() {
        val trade = mutableState.value.trade ?: return
        previewJob?.cancel()
        if (trade.empty) return
        val offer = trade.offer
        previewJob =
            viewModelScope.launch {
                val preview = call { reads.preview(id, offer) } ?: return@launch
                mutableState.update { s -> s.copy(trade = s.trade?.takeIf { it.offer == offer }?.copy(preview = preview) ?: s.trade) }
            }
    }

    /** A new answer: its names, the choice kept while he is still on the board, the sheets read again when the
     * draft moved under an open trade. */
    private fun show(session: NFLDraftSession) {
        val moved = mutableState.value.session != session
        mutableState.update { s ->
            s.copy(
                session = session,
                names = NflDraftNames.of(session, s.names),
                selected = s.selected?.takeIf { sel -> session.board.any { it.prospectId == sel } },
                problem = null,
                sheets = if (moved) emptyMap() else s.sheets,
            )
        }
        if (moved) loadSheets()
    }

    /** The open trade's two clubs' sheets, each read once for the draft as it stands. */
    private fun loadSheets() {
        val state = mutableState.value
        val trade = state.trade ?: return
        listOf(trade.from, trade.with).filter { it !in state.sheets }.forEach { team ->
            viewModelScope.launch {
                val sheet = call { reads.teamSheet(id, team) } ?: return@launch
                mutableState.update { s ->
                    // A sheet read before the draft moved again is let go.
                    if (s.session != state.session) s else s.copy(sheets = s.sheets + (team to sheet), names = s.names.with(sheet))
                }
            }
        }
    }

    /** A write: one at a time, the busy flag held while it runs. */
    private fun write(block: suspend () -> Unit): Job? {
        if (mutableState.value.busy) return null
        mutableState.update { it.copy(busy = true, problem = null) }
        return viewModelScope.launch {
            try {
                block()
            } finally {
                mutableState.update { it.copy(busy = false) }
            }
        }
    }

    private suspend fun <T> call(block: suspend () -> T): T? =
        nflDraftCall(sessionEnd, { sentence -> mutableState.update { it.copy(problem = sentence) } }, block)
}
