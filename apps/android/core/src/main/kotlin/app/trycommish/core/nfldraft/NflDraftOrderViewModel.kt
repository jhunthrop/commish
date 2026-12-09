package app.trycommish.core.nfldraft

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.trycommish.core.SessionEnd
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** The order page's state: the order as read, or the problem. */
data class NflDraftOrderState(
    val order: NflDraftOrderModel? = null,
    val problem: String? = null,
)

/** The order page: GET /nfl-draft/order, read on appear and on a pull. */
class NflDraftOrderViewModel(
    private val reads: NflDraftReads,
    private val sessionEnd: SessionEnd = SessionEnd {},
) : ViewModel() {
    private val mutableState = MutableStateFlow(NflDraftOrderState())
    val state: StateFlow<NflDraftOrderState> = mutableState.asStateFlow()

    fun load(): Job =
        viewModelScope.launch {
            val order = nflDraftCall(sessionEnd, { p -> mutableState.update { it.copy(problem = p) } }) { reads.order() }
            order?.let { o -> mutableState.update { NflDraftOrderState(NflDraftOrderModel.of(o)) } }
        }
}
