package app.trycommish.android

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import app.trycommish.core.nfldraft.NflDraftGate
import app.trycommish.core.nfldraft.NflDraftOrderViewModel
import app.trycommish.core.nfldraft.NflDraftRoomViewModel
import app.trycommish.core.nfldraft.NflDraftSetupViewModel
import app.trycommish.feature.mock.FullScreenCover
import app.trycommish.feature.nfldraft.NflDraftOrderView
import app.trycommish.feature.nfldraft.NflDraftRoomView
import app.trycommish.feature.nfldraft.NflDraftSetupView

/** The NFL mock draft's way in from the Mock draft page: [open] once the API answers the order (iOS's
 * NFLDraftGate), null while it has not or when this build has the draft switched off. */
@Composable
fun nflDraftDoor(
    graph: AppGraph,
    open: () -> Unit,
): (() -> Unit)? {
    if (!graph.nflDraftOn) return null
    val gate: NflDraftGate = viewModel(key = "nfl-draft-gate") { graph.nflDraftGate() }
    LaunchedEffect(gate) { gate.load() }
    val isOpen by gate.open.collectAsStateWithLifecycle()
    return open.takeIf { isOpen }
}

/** The NFL mock draft's setup pushed from the Mock draft page: starting, or a saved draft, opens the draft full
 * screen; the order is pushed. A sign-in or sign-out lets the page go with every stack (ShellChrome.follow). */
@Composable
fun NflDraftSetupTab(
    graph: AppGraph,
    open: (String) -> Unit,
    order: () -> Unit,
) {
    val vm: NflDraftSetupViewModel = viewModel(key = "nfl-draft-setup") { graph.nflDraftSetupViewModel() }
    NflDraftSetupView(vm, open, order)
}

/** The NFL draft order pushed. */
@Composable
fun NflDraftOrderTab(graph: AppGraph) {
    val vm: NflDraftOrderViewModel = viewModel(key = "nfl-draft-order") { graph.nflDraftOrderViewModel() }
    NflDraftOrderView(vm)
}

/** An NFL mock draft full screen over the shell, its own view model for the draft it shows. */
@Composable
fun NflDraftCover(
    graph: AppGraph,
    id: String,
    close: () -> Unit,
) {
    val vm: NflDraftRoomViewModel = viewModel(key = "nfl-draft-room-$id") { graph.nflDraftRoomViewModel(id) }
    FullScreenCover { NflDraftRoomView(vm, close) }
}
