package app.trycommish.feature.nfldraft

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.trycommish.core.nfldraft.NflDraftResultsModel
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.core.nfldraft.NflTeamResult
import app.trycommish.core.nfldraft.NflTradeGradeLine
import app.trycommish.design.CommishTheme
import app.trycommish.design.Faces
import app.trycommish.design.NumWeight
import app.trycommish.design.Tokens
import app.trycommish.feature.companion.NoteText

/**
 * The results (design §8.2, §10): per club the letter big and where it sits among the computer's drafts, the parts
 * it is made of (picks, trades, cap, roster value, cap change), each pick against its slot and its need, and each
 * trade's gain in the club's own count and a neutral one.
 */
@Composable
fun NflDraftResults(
    model: NflDraftResultsModel,
    modifier: Modifier = Modifier,
) {
    Column(modifier.padding(vertical = Tokens.Space.s4.dp), verticalArrangement = Arrangement.spacedBy(Tokens.Space.s5.dp)) {
        PageTitle(NflDraftWords.gradesTitle)
        model.teams.forEach { TeamResult(it) }
    }
}

private val pickCols = listOf(Col(44.dp), Col(null), Col(44.dp), Col(64.dp, number = true), Col(52.dp), Col(56.dp, number = true))

@Composable
private fun TeamResult(team: NflTeamResult) {
    val c = CommishTheme.colors
    Column(verticalArrangement = Arrangement.spacedBy(Tokens.Space.s3.dp)) {
        Row(
            Modifier.padding(horizontal = Tokens.Space.s3.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(Tokens.Space.s3.dp),
        ) {
            Text(team.letter, style = Faces.number(NumWeight.Bold, Faces.head.fontSize * LETTER_SCALE), color = c.accentText)
            Column {
                Text(team.nickname, style = Faces.section, color = c.ink, modifier = Modifier.semantics { heading() })
                Text(team.percentile, style = Faces.small, color = c.ink2)
            }
        }
        FigureCells(team.parts)
        Column {
            TableRow(
                pickCols,
                listOf(
                    NflDraftWords.pick,
                    NflDraftWords.prospect,
                    NflDraftWords.position,
                    NflDraftWords.vsSlot,
                    NflDraftWords.fit,
                    NflDraftWords.grade,
                ),
                head = true,
            )
            team.picks.forEach { TableRow(pickCols, listOf(it.slot, it.name, it.position, it.vsSlot, it.fit, it.letter)) }
        }
        Column(verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp)) {
            SectionHead(NflDraftWords.partsTrades)
            if (team.trades.isEmpty()) NoteText(NflDraftWords.noTrades, Modifier.padding(horizontal = Tokens.Space.s3.dp))
            team.trades.forEach { TradeResult(it) }
        }
    }
}

/** A trade's grade: what went and came, the two gains, the letter. */
@Composable
private fun TradeResult(trade: NflTradeGradeLine) {
    val c = CommishTheme.colors
    Column(Modifier.fillMaxWidth()) {
        Spread(
            start = {
                Column(Modifier.fillMaxWidth(TRADE_WORDS)) {
                    Text("${NflDraftWords.youGive}: ${trade.gave}", style = Faces.small, color = c.ink2)
                    Text(trade.got, style = Faces.small, color = c.ink2)
                }
            },
            end = { Text(trade.letter, style = Faces.figure, color = c.accentText) },
        )
        Row(
            Modifier.padding(horizontal = Tokens.Space.s3.dp, vertical = Tokens.Space.s1.dp),
            horizontalArrangement = Arrangement.spacedBy(Tokens.Space.s4.dp),
        ) {
            listOf(NflDraftWords.tradeGain to trade.frameGain, NflDraftWords.neutralGain to trade.neutralGain).forEach { (label, value) ->
                Text("${label.uppercase()} ", style = Faces.label, color = c.ink3)
                Text(value, style = Faces.cell, color = c.ink)
            }
        }
        HorizontalDivider(color = c.line)
    }
}

private const val LETTER_SCALE = 1.6f
private const val TRADE_WORDS = 0.85f
