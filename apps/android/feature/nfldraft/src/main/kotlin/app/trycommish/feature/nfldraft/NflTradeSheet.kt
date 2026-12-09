package app.trycommish.feature.nfldraft

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.unit.dp
import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.core.nfldraft.NflAnswerLines
import app.trycommish.core.nfldraft.NflDraftClubs
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.core.nfldraft.NflTradeSheetModel
import app.trycommish.core.nfldraft.NflTradeSide
import app.trycommish.design.CommishTheme
import app.trycommish.design.Faces
import app.trycommish.design.Tokens
import app.trycommish.design.Verb
import app.trycommish.feature.boxscore.ChipRow
import app.trycommish.feature.companion.Edge
import app.trycommish.feature.companion.NoteText
import app.trycommish.feature.companion.Panel

/** What the trade sheet's controls do: the clubs on each side, an asset, the send, the counter, the close. */
class NflTradeActions(
    val from: (String) -> Unit = {},
    val with: (String) -> Unit = {},
    val toggle: (NFLDraftAsset, Boolean) -> Unit = { _, _ -> },
    val send: () -> Unit = {},
    val counter: () -> Unit = {},
    val close: () -> Unit = {},
)

/**
 * The trade sheet (design §10): the club to trade with, each side's table (its picks this year and the next two,
 * then its roster best first, each with its cap hits by season and a veteran's bonus left behind), the live read of legality and the neutral balance, the one verb, and once
 * sent their answer with its reasons and any counter as a one-tap take. Their own verdict is never read before
 * the send. `still` lays it out with no scroll (a snapshot's).
 */
@Composable
fun NflTradeSheet(
    model: NflTradeSheetModel,
    actions: NflTradeActions,
    modifier: Modifier = Modifier,
    still: Boolean = false,
) {
    val c = CommishTheme.colors
    Column(modifier.background(c.bg)) {
        DraftTop(NflDraftWords.trade, actions.close)
        val scroll = Modifier.weight(1f).then(if (still) Modifier else Modifier.verticalScroll(rememberScrollState()))
        Column(
            scroll.fillMaxWidth().padding(vertical = Tokens.Space.s3.dp),
            verticalArrangement = Arrangement.spacedBy(Tokens.Space.s3.dp),
        ) {
            if (model.fromChoices.size > 1) ClubChips(NflDraftWords.teams, model.fromChoices, model.from, actions.from, still)
            ClubChips(NflDraftWords.tradeWith, model.partners, model.with, actions.with, still)
            model.answer?.let { Answer(it) }
            if (model.status.isNotEmpty()) {
                Panel(if (model.legal == false) Edge.Loss else Edge.Quiet) {
                    model.status.forEach { NoteText(it, ink = if (model.legal == false) c.lossInk else c.ink2) }
                }
            }
            SideTable(model.give, model.seasons) { actions.toggle(it, true) }
            SideTable(model.get, model.seasons) { actions.toggle(it, false) }
        }
        Column(
            Modifier
                .fillMaxWidth()
                .drawBehind { drawRect(c.line, Offset.Zero, Size(size.width, 1.dp.toPx())) }
                .padding(horizontal = Tokens.Space.s3.dp, vertical = Tokens.Space.s2.dp),
        ) {
            if (model.answer?.hasCounter == true) {
                Verb(NflDraftWords.acceptCounter, enabled = !model.busy, onClick = actions.counter)
            } else {
                Verb(model.send, enabled = model.canSend, onClick = actions.send)
            }
        }
    }
}

/** Their answer: the word, the reasons, and a counter's two sides (the pinned verb takes it). */
@Composable
private fun Answer(answer: NflAnswerLines) {
    val c = CommishTheme.colors
    Panel(if (answer.accepted) Edge.Accent else Edge.Plain) {
        Text(
            if (answer.accepted) NflDraftWords.accepted else NflDraftWords.declined,
            style = Faces.section,
            color = if (answer.accepted) c.gainInk else c.ink,
        )
        answer.reasons.forEach { NoteText(it) }
        if (answer.hasCounter) {
            Text(
                NflDraftWords.counter.uppercase(),
                style = Faces.label,
                color = c.ink3,
                modifier = Modifier.padding(top = Tokens.Space.s2.dp),
            )
            Sides(NflDraftWords.youGive, answer.counterGive, NflDraftWords.youGet, answer.counterGet)
        }
    }
}

/** A row of club chips under its head, sideways, the one pressed held. */
@Composable
private fun ClubChips(
    head: String,
    clubs: List<String>,
    pressed: String,
    choose: (String) -> Unit,
    still: Boolean,
) {
    Column(verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp)) {
        SectionHead(head)
        Column(Modifier.padding(horizontal = Tokens.Space.s3.dp)) {
            ChipRow(clubs.map { NflDraftClubs.nickname(it) to it }, pressed, choose, still = still, label = head, keepChosen = true)
        }
    }
}

/** One club's side as a table: its head and cap space, then its picks and players, each with its cap hit in the
 * seasons shown and, for a veteran, the bonus a trade leaves behind; a tap puts it in the offer or takes it out. */
@Composable
private fun SideTable(
    side: NflTradeSide,
    seasons: List<String>,
    toggle: (NFLDraftAsset) -> Unit,
) {
    val c = CommishTheme.colors
    val cols = listOf(Col(CHECK_WIDTH)) + Col(null) + seasons.map { Col(CAP_WIDTH, number = true) }
    Column {
        Spread(
            start = { Text(side.head, style = Faces.section, color = c.ink) },
            end = { side.capSpace?.let { Text(it, style = Faces.small, color = c.ink3) } },
        )
        TableRow(cols, listOf("", NflDraftWords.asset) + seasons, head = true)
        side.lines.forEach { line ->
            TableRow(
                cols,
                listOf(if (line.chosen) CHECK else "", line.label) + line.caps,
                lit = line.chosen,
                note = line.note,
                onClick = { toggle(line.asset) },
            )
        }
    }
}

private const val CHECK = "\u2713"
private val CHECK_WIDTH = 24.dp
private val CAP_WIDTH = 64.dp
