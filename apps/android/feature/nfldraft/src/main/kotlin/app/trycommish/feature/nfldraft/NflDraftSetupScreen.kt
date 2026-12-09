package app.trycommish.feature.nfldraft

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.trycommish.api.models.NFLDraftSessionCreate
import app.trycommish.core.nfldraft.NflDraftClubs
import app.trycommish.core.nfldraft.NflDraftSetupForm
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.core.nfldraft.NflSavedLine
import app.trycommish.design.CommishTheme
import app.trycommish.design.Faces
import app.trycommish.design.QuietButton
import app.trycommish.design.Tokens
import app.trycommish.design.Verb
import app.trycommish.feature.boxscore.ChipRow
import app.trycommish.feature.boxscore.ChoiceChip
import app.trycommish.feature.companion.NoteText

/** What the setup's controls do: a club, All 32, the rounds, the speed, the order page, a saved draft, the verb. */
class NflDraftSetupActions(
    val club: (String) -> Unit = {},
    val all: () -> Unit = {},
    val rounds: (Int) -> Unit = {},
    val speed: (NFLDraftSessionCreate.Speed) -> Unit = {},
    val order: () -> Unit = {},
    val saved: (String) -> Unit = {},
    val start: () -> Unit = {},
)

/**
 * The setup (design §10 Entry): the title and the order it starts from, the clubs to run or All 32, the rounds,
 * how the computer picks, the saved drafts when signed in, and the one verb pinned at the foot. `still` lays the
 * chip rows at rest (a snapshot's).
 */
@Composable
fun NflDraftSetupScreen(
    form: NflDraftSetupForm,
    actions: NflDraftSetupActions,
    modifier: Modifier = Modifier,
    still: Boolean = false,
) {
    val c = CommishTheme.colors
    Column(modifier.background(c.bg)) {
        val scroll = Modifier.weight(1f).then(if (still) Modifier else Modifier.verticalScroll(rememberScrollState()))
        Column(
            scroll.fillMaxWidth().padding(vertical = Tokens.Space.s4.dp),
            verticalArrangement = Arrangement.spacedBy(Tokens.Space.s4.dp),
        ) {
            PageTitle(NflDraftWords.title)
            Column(Modifier.padding(horizontal = Tokens.Space.s3.dp)) {
                NoteText(NflDraftWords.entryNote)
                form.orderLine?.let { NoteText(it, ink = c.ink3) }
                QuietButton(NflDraftWords.theOrder, onClick = actions.order)
            }
            Clubs(form, actions)
            Column(verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp)) {
                SectionHead(NflDraftWords.rounds)
                Column(Modifier.padding(horizontal = Tokens.Space.s3.dp)) {
                    ChipRow(
                        form.roundChoices.map { it.toString() to it },
                        form.rounds,
                        actions.rounds,
                        still = still,
                        label = NflDraftWords.rounds,
                    )
                }
            }
            Column(verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp)) {
                SectionHead(NflDraftWords.speed)
                Column(Modifier.padding(horizontal = Tokens.Space.s3.dp)) {
                    ChipRow(
                        listOf(
                            NflDraftWords.instant to NFLDraftSessionCreate.Speed.instant,
                            NflDraftWords.paced to NFLDraftSessionCreate.Speed.paced,
                        ),
                        form.speed,
                        actions.speed,
                        still = still,
                        label = NflDraftWords.speed,
                    )
                }
            }
            if (form.signedIn) Saved(form.saved, actions.saved)
        }
        Pin(form, actions.start)
    }
}

/** The clubs to run, All 32 first, each a chip that holds when pressed. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Clubs(
    form: NflDraftSetupForm,
    actions: NflDraftSetupActions,
) {
    Column(verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp)) {
        SectionHead(NflDraftWords.teams)
        FlowRow(
            Modifier.padding(horizontal = Tokens.Space.s3.dp),
            horizontalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp),
            verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp),
        ) {
            ChoiceChip(NflDraftWords.allTeams, form.all, actions.all)
            form.clubs.forEach { club -> ChoiceChip(NflDraftClubs.nickname(club), !form.all && club in form.chosen) { actions.club(club) } }
        }
    }
}

/** The account's saved drafts, newest first; a tap opens one. */
@Composable
private fun Saved(
    saved: List<NflSavedLine>,
    open: (String) -> Unit,
) {
    val c = CommishTheme.colors
    Column(verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp)) {
        SectionHead(NflDraftWords.saved)
        if (saved.isEmpty()) {
            NoteText(NflDraftWords.savedNone, Modifier.padding(horizontal = Tokens.Space.s3.dp))
        }
        Column {
            saved.forEach { line ->
                Column(
                    Modifier
                        .fillMaxWidth()
                        .clickable(role = Role.Button) { open(line.id) }
                        .padding(horizontal = Tokens.Space.s3.dp, vertical = Tokens.Space.s2.dp),
                ) {
                    Text(line.clubs, style = Faces.body.copy(fontWeight = FontWeight.Medium), color = c.ink)
                    Text(line.state, style = Faces.small, color = c.ink3)
                }
                HorizontalDivider(color = c.line)
            }
        }
    }
}

/** The one verb pinned at the foot, the reason over it when a start did not go. */
@Composable
private fun Pin(
    form: NflDraftSetupForm,
    start: () -> Unit,
) {
    val c = CommishTheme.colors
    Column(
        Modifier
            .fillMaxWidth()
            .background(c.bg)
            .drawBehind { drawRect(c.line, Offset.Zero, Size(size.width, 1.dp.toPx())) }
            .padding(horizontal = Tokens.Space.s3.dp, vertical = Tokens.Space.s2.dp),
        verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp),
    ) {
        form.problem?.let { NoteText(it, ink = c.lossInk) }
        Verb(NflDraftWords.start, enabled = !form.busy, onClick = start)
    }
}
