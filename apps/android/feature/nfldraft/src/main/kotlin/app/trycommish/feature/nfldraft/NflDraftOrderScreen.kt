package app.trycommish.feature.nfldraft

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.trycommish.core.nfldraft.NflDraftOrderModel
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.design.CommishTheme
import app.trycommish.design.Tokens
import app.trycommish.feature.companion.Edge
import app.trycommish.feature.companion.NoteText
import app.trycommish.feature.companion.Panel

private val orderCols = listOf(Col(48.dp), Col(null), Col(40.dp, number = true))

/**
 * The order page (the web's /nfl-draft/order): the year's order, as of the pack's build, whether it is final,
 * each piece on a fallback by its label, then every pick round by round with where it came from, a comp pick
 * and a tie broken said under the club.
 */
@Composable
fun NflDraftOrderScreen(
    model: NflDraftOrderModel,
    modifier: Modifier = Modifier,
) {
    val c = CommishTheme.colors
    Column(modifier.padding(vertical = Tokens.Space.s4.dp), verticalArrangement = Arrangement.spacedBy(Tokens.Space.s4.dp)) {
        PageTitle(model.title)
        Column(Modifier.padding(horizontal = Tokens.Space.s3.dp)) {
            model.asOf?.let { NoteText(it) }
            NoteText(model.state, ink = c.ink3)
        }
        if (model.fallbacks.isNotEmpty()) {
            Panel(Edge.Quiet) { model.fallbacks.forEach { NoteText(it) } }
        }
        model.rounds.forEach { (round, picks) ->
            Column {
                SectionHead(round)
                TableRow(orderCols, listOf(NflDraftWords.pick, NflDraftWords.club, "#"), head = true)
                picks.forEach { line ->
                    TableRow(orderCols, listOf(line.slot, line.nickname, line.overall.toString()), note = line.note)
                }
            }
        }
    }
}
