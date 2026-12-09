package app.trycommish.feature.nfldraft

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.core.nfldraft.NflAnswerLines
import app.trycommish.core.nfldraft.NflAssetLine
import app.trycommish.core.nfldraft.NflDraftClubs
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.core.nfldraft.NflTradeSheetModel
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
 * The trade sheet (design §10): the club to trade with, two columns of assets (picks this year and the next two,
 * the prospects each side has drafted), the live read of legality and the neutral balance, the one verb, and once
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
            Row(Modifier.padding(horizontal = Tokens.Space.s3.dp), horizontalArrangement = Arrangement.spacedBy(Tokens.Space.s3.dp)) {
                AssetColumn("${NflDraftWords.youGive}, ${NflDraftClubs.nickname(model.from)}", model.give, Modifier.weight(1f)) {
                    actions.toggle(it, true)
                }
                AssetColumn("${NflDraftWords.youGet}, ${NflDraftClubs.nickname(model.with)}", model.get, Modifier.weight(1f)) {
                    actions.toggle(it, false)
                }
            }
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
                Verb(NflDraftWords.send, enabled = model.canSend, onClick = actions.send)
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

/** One side's assets, each a tile that is in the offer when lit. */
@Composable
private fun AssetColumn(
    head: String,
    assets: List<NflAssetLine>,
    modifier: Modifier,
    toggle: (NFLDraftAsset) -> Unit,
) {
    val c = CommishTheme.colors
    Column(modifier, verticalArrangement = Arrangement.spacedBy(Tokens.Space.s1.dp)) {
        Text(head.uppercase(), style = Faces.label, color = c.ink3, maxLines = 1)
        assets.forEach { line ->
            val shape = RoundedCornerShape(Tokens.Radius.sm.dp)
            val ground =
                if (line.chosen) {
                    Modifier
                        .background(
                            c.accentWash,
                            shape,
                        ).border(1.dp, c.accent, shape)
                } else {
                    Modifier.border(1.dp, c.line, shape)
                }
            Text(
                line.label,
                style = Faces.small,
                color = if (line.chosen) c.ink else c.ink2,
                modifier =
                    Modifier
                        .fillMaxWidth()
                        .then(ground)
                        .semantics { selected = line.chosen }
                        .clickable(role = Role.Checkbox) { toggle(line.asset) }
                        .heightIn(min = TILE_HEIGHT)
                        .padding(horizontal = Tokens.Space.s2.dp, vertical = Tokens.Space.s2.dp),
            )
        }
    }
}

private val TILE_HEIGHT = 36.dp
