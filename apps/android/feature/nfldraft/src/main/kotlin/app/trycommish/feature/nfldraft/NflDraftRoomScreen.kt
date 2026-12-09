package app.trycommish.feature.nfldraft

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.trycommish.core.nfldraft.NflDraftRoomModel
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.core.nfldraft.NflOfferCard
import app.trycommish.core.nfldraft.NflRoomVerb
import app.trycommish.core.nfldraft.NflTeamPanel
import app.trycommish.design.CommishTheme
import app.trycommish.design.Faces
import app.trycommish.design.QuietButton
import app.trycommish.design.Tokens
import app.trycommish.design.Verb
import app.trycommish.feature.companion.Edge
import app.trycommish.feature.companion.NoteText
import app.trycommish.feature.companion.Panel

/** What the room's controls do: a board row, the bar's verbs, an offer answered. */
class NflDraftRoomActions(
    val select: (String) -> Unit = {},
    val draft: () -> Unit = {},
    val sim: () -> Unit = {},
    val next: () -> Unit = {},
    val trade: () -> Unit = {},
    val results: () -> Unit = {},
    val answer: (String, Boolean) -> Unit = { _, _ -> },
)

/**
 * The room (design §10): the pick on the clock as the lit bug, a problem, the computer's offers to the member,
 * his clubs' cap space and needs, the latest picks, and the board with the need of the club in focus. Pure of
 * state, so a snapshot draws it from the fixture.
 */
@Composable
fun NflDraftRoom(
    model: NflDraftRoomModel,
    problem: String?,
    enabled: Boolean,
    actions: NflDraftRoomActions,
    modifier: Modifier = Modifier,
) {
    Column(modifier.padding(vertical = Tokens.Space.s3.dp), verticalArrangement = Arrangement.spacedBy(Tokens.Space.s4.dp)) {
        Bug(model)
        problem?.let { Panel(Edge.Loss) { NoteText(it) } }
        model.offers.forEach { OfferPanel(it, enabled, actions.answer) }
        model.teams.forEach { TeamBlock(it) }
        Board(model, actions.select)
        if (model.recent.isNotEmpty()) Recent(model)
    }
}

/** The pick on the clock on the lit board: the slot and the club big, the round, "Your pick" when it is his. */
@Composable
private fun Bug(model: NflDraftRoomModel) {
    val c = CommishTheme.colors
    Column(
        Modifier
            .padding(horizontal = Tokens.Space.s3.dp)
            .fillMaxWidth()
            .background(c.scoreboard, RoundedCornerShape(Tokens.Radius.md.dp))
            .padding(Tokens.Space.s3.dp),
        verticalArrangement = Arrangement.spacedBy(Tokens.Space.s1.dp),
    ) {
        val clock = model.clock
        Text(
            (if (clock?.mine == true) NflDraftWords.yourPick else NflDraftWords.onClock).uppercase(),
            style = Faces.label,
            color = if (clock?.mine == true) c.scoreboardNum else c.scoreboardInk2,
        )
        Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(Tokens.Space.s3.dp)) {
            Text(
                clock?.slot ?: NflDraftWords.done,
                style = Faces.head,
                color = c.scoreboardNum,
                modifier = Modifier.semantics { heading() },
            )
            clock?.let { Text(it.nickname, style = Faces.head, color = c.scoreboardInk) }
        }
        Text(model.round, style = Faces.small, color = c.scoreboardInk2)
    }
}

/** A computer club's offer: who, what each side sends, why they ask, and the two answers. */
@Composable
private fun OfferPanel(
    offer: NflOfferCard,
    enabled: Boolean,
    answer: (String, Boolean) -> Unit,
) {
    val c = CommishTheme.colors
    Panel(Edge.Accent) {
        Text("${NflDraftWords.offerFrom} ${offer.from}", style = Faces.section, color = c.ink)
        Sides(NflDraftWords.theyGive, offer.theyGive, NflDraftWords.theyGet, offer.theyGet)
        offer.reasons.forEach { NoteText(it) }
        Row(horizontalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp)) {
            QuietButton(NflDraftWords.accept, enabled = enabled) { answer(offer.id, true) }
            QuietButton(NflDraftWords.decline, enabled = enabled) { answer(offer.id, false) }
        }
    }
}

/** Two sides of a trade side by side: each a head and its assets. */
@Composable
internal fun Sides(
    leftHead: String,
    left: List<String>,
    rightHead: String,
    right: List<String>,
) {
    val c = CommishTheme.colors
    Row(Modifier.fillMaxWidth().padding(vertical = Tokens.Space.s2.dp), horizontalArrangement = Arrangement.spacedBy(Tokens.Space.s3.dp)) {
        listOf(leftHead to left, rightHead to right).forEach { (head, items) ->
            Column(Modifier.weight(1f)) {
                Text(head.uppercase(), style = Faces.label, color = c.ink3)
                items.forEach { Text(it, style = Faces.body, color = c.ink) }
            }
        }
    }
}

/** A club the member runs: its name, its cap space as a figure, its needs as pills. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun TeamBlock(team: NflTeamPanel) {
    val c = CommishTheme.colors
    Column(verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp)) {
        Spread(
            start = { Text(team.nickname, style = Faces.section, color = c.ink) },
            end = {
                Column(horizontalAlignment = Alignment.End) {
                    Text(NflDraftWords.capSpace.uppercase(), style = Faces.label, color = c.ink3)
                    Text(team.capSpace, style = Faces.figure, color = c.ink)
                }
            },
        )
        FlowRow(
            Modifier.padding(horizontal = Tokens.Space.s3.dp),
            horizontalArrangement = Arrangement.spacedBy(Tokens.Space.s1.dp),
            verticalArrangement = Arrangement.spacedBy(Tokens.Space.s1.dp),
        ) {
            Text(
                NflDraftWords.needs.uppercase(),
                style = Faces.label,
                color = c.ink3,
                modifier = Modifier.padding(end = Tokens.Space.s1.dp),
            )
            team.needs.forEach { (position, level) -> NeedPill(position, level) }
        }
    }
}

private val recentCols = listOf(Col(48.dp), Col(null), Col(44.dp), Col(96.dp))

/** The latest picks, newest first: slot, prospect, position, club; his own on the wash, a trade said. */
@Composable
private fun Recent(model: NflDraftRoomModel) {
    Column {
        SectionHead(NflDraftWords.recent)
        model.recent.forEach { pick ->
            val club = if (pick.viaTrade) "${pick.nickname} (${NflDraftWords.trade.lowercase()})" else pick.nickname
            TableRow(recentCols, listOf(pick.slot, pick.prospect, pick.position, club), lit = pick.mine)
        }
    }
}

private val boardCols = listOf(Col(32.dp), Col(null), Col(44.dp), Col(88.dp), Col(44.dp))

/** The board: rank, prospect, position, school and the need of the club in focus; a tap chooses a prospect. */
@Composable
private fun Board(
    model: NflDraftRoomModel,
    select: (String) -> Unit,
) {
    Column {
        SectionHead(NflDraftWords.board)
        TableRow(
            boardCols,
            listOf(NflDraftWords.boardRank, NflDraftWords.prospect, NflDraftWords.position, NflDraftWords.school, NflDraftWords.need),
            head = true,
        )
        model.board.forEach { line ->
            TableRow(
                boardCols,
                listOf(
                    line.rank.toString(),
                    line.name,
                    line.position,
                    line.school,
                    line.need,
                ),
                lit = line.selected,
                onClick = {
                    select(line.id)
                },
            )
        }
    }
}

/**
 * The room's bar at the foot: the one verb (draft the prospect chosen, sim to the member's pick, or the grades)
 * with the next pick and the trade sheet beside it as quiet verbs. Under a draft with no prospect chosen, the line
 * says how to choose.
 */
@Composable
fun NflDraftBar(
    model: NflDraftRoomModel,
    enabled: Boolean,
    actions: NflDraftRoomActions,
) {
    val c = CommishTheme.colors
    Column(
        Modifier
            .fillMaxWidth()
            .background(c.bg)
            .drawBehind { drawRect(c.line, Offset.Zero, Size(size.width, 1.dp.toPx())) }
            .padding(horizontal = Tokens.Space.s3.dp, vertical = Tokens.Space.s2.dp),
        verticalArrangement = Arrangement.spacedBy(Tokens.Space.s1.dp),
    ) {
        when (val verb = model.verb) {
            is NflRoomVerb.Draft -> {
                if (verb.name == null) NoteText(NflDraftWords.chooseProspect)
                Verb(
                    verb.name?.let {
                        "${NflDraftWords.draft} $it"
                    } ?: NflDraftWords.draft,
                    enabled = enabled && verb.name != null,
                    onClick = actions.draft,
                )
            }
            NflRoomVerb.Sim -> Verb(NflDraftWords.simToYou, enabled = enabled, onClick = actions.sim)
            NflRoomVerb.Results -> Verb(NflDraftWords.results, enabled = enabled, onClick = actions.results)
        }
        if (model.verb !is NflRoomVerb.Results) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (model.verb == NflRoomVerb.Sim) QuietButton(NflDraftWords.simNext, enabled = enabled, onClick = actions.next)
                if (model.canTrade) QuietButton(NflDraftWords.trade, enabled = enabled, onClick = actions.trade)
            }
        }
    }
}
