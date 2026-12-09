package app.trycommish.core.nfldraft

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.trycommish.api.ApiFailure
import app.trycommish.api.NflDraftTeams
import app.trycommish.api.Unauthorized
import app.trycommish.api.models.NFLDraftOrder
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftSessionCreate
import app.trycommish.core.SessionEnd
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** A call's failure said as the screen says it: the API's sentence, else the draft could not be reached. */
fun nflDraftSentence(error: Exception): String = (error as? ApiFailure)?.message?.takeIf { it.isNotEmpty() } ?: NflDraftWords.unreachable

/**
 * Runs a call for a view model: a 401 ends the session, any other failure is said by [problem]. Cancellation
 * passes through.
 */
internal suspend fun <T> nflDraftCall(
    sessionEnd: SessionEnd,
    problem: (String) -> Unit,
    call: suspend () -> T,
): T? =
    try {
        call()
    } catch (e: CancellationException) {
        throw e
    } catch (e: Unauthorized) {
        sessionEnd.signedOut()
        null
    } catch (
        @Suppress("TooGenericExceptionCaught") e: Exception,
    ) {
        problem(nflDraftSentence(e))
        null
    }

/** A saved draft as its row says it: the clubs run, how far it went. */
data class NflSavedLine(
    val id: String,
    val clubs: String,
    val state: String,
) {
    companion object {
        fun of(session: NFLDraftSession): NflSavedLine =
            NflSavedLine(
                session.id.toString(),
                session.memberTeams.joinToString(", ") { NflDraftClubs.nickname(it) },
                if (session.done) {
                    NflDraftWords.done
                } else {
                    "${session.draftYear}, ${session.picks.size} ${NflDraftWords.picksMade}"
                },
            )
    }
}

/** The setup's form (design §10 Entry): the clubs chosen or all 32, the rounds, the computer's speed, the
 * order it starts from, the saved drafts, a start on its way and the draft it opened. */
data class NflDraftSetupForm(
    val order: NFLDraftOrder? = null,
    val chosen: Set<String> = emptySet(),
    val all: Boolean = false,
    val rounds: Int = MAX_ROUNDS,
    val speed: NFLDraftSessionCreate.Speed = NFLDraftSessionCreate.Speed.instant,
    val saved: List<NflSavedLine> = emptyList(),
    val signedIn: Boolean = false,
    val busy: Boolean = false,
    val problem: String? = null,
    val started: String? = null,
) {
    /** The clubs to choose from: the order's, in the order they first pick, else all 32 by code. */
    val clubs: List<String>
        get() =
            order
                ?.picks
                ?.sortedBy { it.overall }
                ?.map { it.ownerTeam }
                ?.distinct() ?: NflDraftClubs.codes

    /** The rounds to choose from: one to the order's last, seven at most. */
    val roundChoices: List<Int> get() = (1..(order?.picks?.maxOfOrNull { it.round } ?: MAX_ROUNDS).coerceAtMost(MAX_ROUNDS)).toList()

    val canStart: Boolean get() = !busy && (all || chosen.isNotEmpty())

    /** "2027 Draft order as of Dec 9, 2026. Not final. ..." */
    val orderLine: String?
        get() =
            order?.let { o ->
                val model = NflDraftOrderModel.of(o)
                val asOf = NflDraftOrderModel.asOf(o.version)?.let { " ${NflDraftWords.asOfLower} $it" }.orEmpty()
                "${model.title}$asOf. ${model.state}"
            }

    companion object {
        const val MAX_ROUNDS = 7
    }
}

/**
 * The setup page: reads the order (and the saved drafts when signed in), takes the clubs, rounds and speed, and
 * starts a draft, its id in `started` for the screen to open.
 */
class NflDraftSetupViewModel(
    private val reads: NflDraftReads,
    signedIn: Boolean,
    private val sessionEnd: SessionEnd = SessionEnd {},
) : ViewModel() {
    private val mutableForm = MutableStateFlow(NflDraftSetupForm(signedIn = signedIn))
    val form: StateFlow<NflDraftSetupForm> = mutableForm.asStateFlow()

    /** The order, then the saved drafts when signed in. A failed read says so and leaves the form usable. */
    fun load(): Job =
        viewModelScope.launch {
            nflDraftCall(sessionEnd, ::problem) { reads.order() }?.let { order ->
                mutableForm.update { f -> f.copy(order = order, rounds = f.rounds.coerceAtMost(f.copy(order = order).roundChoices.last())) }
            }
            if (!mutableForm.value.signedIn) return@launch
            nflDraftCall(sessionEnd, ::problem) { reads.sessions() }?.let { sessions ->
                mutableForm.update { it.copy(saved = sessions.map(NflSavedLine::of)) }
            }
        }

    /** A club chosen or let go; choosing one leaves All 32. */
    fun toggle(club: String) =
        mutableForm.update { f -> f.copy(all = false, chosen = if (club in f.chosen) f.chosen - club else f.chosen + club, problem = null) }

    /** All 32 on or off. */
    fun toggleAll() = mutableForm.update { it.copy(all = !it.all, problem = null) }

    fun rounds(rounds: Int) = mutableForm.update { it.copy(rounds = rounds) }

    fun speed(speed: NFLDraftSessionCreate.Speed) = mutableForm.update { it.copy(speed = speed) }

    /** The draft a start opened has been opened. */
    fun opened() = mutableForm.update { it.copy(started = null) }

    /** Start the draft: the new draft's id in `started`, or the problem. */
    fun start(): Job? {
        val form = mutableForm.value
        if (!form.canStart) {
            if (!form.busy) problem(NflDraftWords.chooseTeam)
            return null
        }
        mutableForm.update { it.copy(busy = true, problem = null) }
        val teams = if (form.all) NflDraftTeams.All else NflDraftTeams.Clubs(form.clubs.filter { it in form.chosen })
        return viewModelScope.launch {
            val session = nflDraftCall(sessionEnd, ::problem) { reads.create(teams, form.rounds, form.speed) }
            mutableForm.update { it.copy(busy = false, started = session?.id?.toString()) }
        }
    }

    private fun problem(sentence: String) = mutableForm.update { it.copy(problem = sentence) }
}
