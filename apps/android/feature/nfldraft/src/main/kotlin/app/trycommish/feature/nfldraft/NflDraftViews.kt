package app.trycommish.feature.nfldraft

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.trycommish.api.models.NFLDraftAdvanceInput
import app.trycommish.core.nfldraft.NflDraftOrderViewModel
import app.trycommish.core.nfldraft.NflDraftRoomState
import app.trycommish.core.nfldraft.NflDraftRoomViewModel
import app.trycommish.core.nfldraft.NflDraftSetupViewModel
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.design.CommishTheme
import app.trycommish.design.Tokens
import app.trycommish.feature.companion.NoteText

/** The setup with its view model: read on appear; a start, a saved draft and the order are the shell's to open. */
@Composable
fun NflDraftSetupView(
    vm: NflDraftSetupViewModel,
    open: (String) -> Unit,
    order: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val form by vm.form.collectAsStateWithLifecycle()
    LaunchedEffect(vm) { vm.load() }
    LaunchedEffect(form.started) {
        form.started?.let {
            vm.opened()
            open(it)
        }
    }
    NflDraftSetupScreen(
        form,
        NflDraftSetupActions(
            club = vm::toggle,
            all = vm::toggleAll,
            rounds = vm::rounds,
            speed = vm::speed,
            order = order,
            saved = open,
            start = { vm.start() },
        ),
        modifier.fillMaxSize(),
    )
}

/** The order page with its view model, read on appear. */
@Composable
fun NflDraftOrderView(
    vm: NflDraftOrderViewModel,
    modifier: Modifier = Modifier,
) {
    val state by vm.state.collectAsStateWithLifecycle()
    LaunchedEffect(vm) { vm.load() }
    val c = CommishTheme.colors
    Column(modifier.fillMaxSize().background(c.bg).verticalScroll(rememberScrollState())) {
        state.problem?.let { NoteText(it, Modifier.padding(Tokens.Space.s3.dp), ink = c.lossInk) }
        state.order?.let { NflDraftOrderScreen(it) }
    }
}

/**
 * The draft full screen over the shell: its top bar with the close, then the trade sheet when open, the results
 * once the grades are read, else the room with its bar at the foot. Back closes the sheet first.
 */
@Composable
fun NflDraftRoomView(
    vm: NflDraftRoomViewModel,
    close: () -> Unit,
) {
    val state by vm.state.collectAsStateWithLifecycle()
    LaunchedEffect(vm) { vm.load() }
    BackHandler(enabled = state.trade != null) { vm.closeTrade() }
    BackHandler(enabled = state.trade == null, onBack = close)
    val c = CommishTheme.colors
    Column(Modifier.fillMaxSize().background(c.bg).systemBarsPadding()) {
        val sheet = state.tradeSheet
        if (sheet != null) {
            NflTradeSheet(
                sheet,
                NflTradeActions(
                    from = vm::tradeFrom,
                    with = vm::tradeWith,
                    toggle = vm::toggle,
                    send = { vm.send() },
                    counter = { vm.takeCounter() },
                    close = vm::closeTrade,
                ),
                Modifier.fillMaxSize(),
            )
            return@Column
        }
        DraftTop(NflDraftWords.title, close)
        RoomBody(state, vm, Modifier.weight(1f).fillMaxWidth())
    }
}

@Composable
private fun RoomBody(
    state: NflDraftRoomState,
    vm: NflDraftRoomViewModel,
    modifier: Modifier,
) {
    val results = state.results
    val room = state.room
    val actions =
        NflDraftRoomActions(
            select = vm::select,
            draft = { vm.draft() },
            sim = { vm.advance(NFLDraftAdvanceInput.Until.member) },
            next = { vm.advance(NFLDraftAdvanceInput.Until.next) },
            trade = { vm.openTrade() },
            results = { vm.loadGrades() },
            answer = { offer, accept -> vm.answer(offer, accept) },
        )
    when {
        results != null -> NflDraftResults(results, modifier.verticalScroll(rememberScrollState()))
        room != null ->
            Column(modifier) {
                NflDraftRoom(room, state.problem, !state.busy, actions, Modifier.weight(1f).verticalScroll(rememberScrollState()))
                NflDraftBar(room, !state.busy, actions)
            }
        else ->
            Box(modifier, contentAlignment = Alignment.Center) {
                state.problem?.let { NoteText(it, Modifier.padding(Tokens.Space.s3.dp)) }
                    ?: CircularProgressIndicator(Modifier.padding(PROGRESS_PAD))
            }
    }
}

private val PROGRESS_PAD = 24.dp
