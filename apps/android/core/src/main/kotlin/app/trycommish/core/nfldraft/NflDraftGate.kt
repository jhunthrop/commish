package app.trycommish.core.nfldraft

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/**
 * The NFL draft's door, iOS's NFLDraftGate: open once the API answers the order, which it does only when the
 * draft is on and a pack has loaded (501 before the engine, 503 before a pack). Any failure keeps it shut and
 * says nothing, since a closed door is the answer, not a problem to show.
 */
class NflDraftGate(
    private val reads: NflDraftReads,
) : ViewModel() {
    private val mutableOpen = MutableStateFlow(false)
    val open: StateFlow<Boolean> = mutableOpen.asStateFlow()

    fun load(): Job =
        viewModelScope.launch {
            mutableOpen.value =
                try {
                    reads.order()
                    true
                } catch (e: CancellationException) {
                    throw e
                } catch (
                    @Suppress("TooGenericExceptionCaught", "SwallowedException") e: Exception,
                ) {
                    false
                }
        }
}
