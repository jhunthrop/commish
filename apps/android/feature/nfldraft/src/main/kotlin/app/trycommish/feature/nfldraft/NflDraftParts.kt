package app.trycommish.feature.nfldraft

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import app.trycommish.api.models.NFLDraftNeedLevel
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.design.CommishTheme
import app.trycommish.design.Faces
import app.trycommish.design.Pill
import app.trycommish.design.PillTone
import app.trycommish.design.R
import app.trycommish.design.Tokens
import app.trycommish.feature.companion.HeadText

/** The page's title in the display face, as the mock setup's. */
@Composable
internal fun PageTitle(
    text: String,
    modifier: Modifier = Modifier,
) {
    Text(
        text.uppercase(),
        style = Faces.head.copy(fontSize = Faces.head.fontSize * DISPLAY_SCALE),
        color = CommishTheme.colors.ink,
        modifier = modifier.padding(horizontal = Tokens.Space.s3.dp).semantics { heading() },
    )
}

private const val DISPLAY_SCALE = Tokens.Type.display / Tokens.Type.head

/** A section's head in the room's small caps, inset as every block is. */
@Composable
internal fun SectionHead(text: String) {
    HeadText(text, Modifier.padding(horizontal = Tokens.Space.s3.dp), end = false, lines = 1)
}

/** The full-screen draft's top bar: the close, the page's name. */
@Composable
internal fun DraftTop(
    title: String,
    close: () -> Unit,
) {
    val c = CommishTheme.colors
    Row(
        Modifier
            .fillMaxWidth()
            .background(c.bg)
            .drawBehind { drawRect(c.line, Offset(0f, size.height - 1.dp.toPx()), Size(size.width, 1.dp.toPx())) }
            .padding(horizontal = Tokens.Space.s2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            painterResource(R.drawable.icon_close),
            contentDescription = NflDraftWords.close,
            tint = c.ink,
            modifier = Modifier.clickable(role = Role.Button, onClick = close).padding(Tokens.Space.s3.dp).size(CLOSE_SIDE),
        )
        Text(title, style = Faces.body.copy(fontWeight = FontWeight.SemiBold), color = c.ink)
    }
}

private val CLOSE_SIDE = 20.dp

/** A need as its pill: a high need on the accent, the rest plain, the position and the level's word. */
@Composable
internal fun NeedPill(
    position: String,
    level: NFLDraftNeedLevel,
) {
    Pill("$position ${NflDraftWords.level(level)}", if (level == NFLDraftNeedLevel.high) PillTone.Accent else PillTone.Plain)
}

/** Labelled figures in a row, a box score's cells: the label small over the figure. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun FigureCells(
    cells: List<Pair<String, String>>,
    modifier: Modifier = Modifier,
) {
    val c = CommishTheme.colors
    FlowRow(
        modifier.fillMaxWidth().padding(horizontal = Tokens.Space.s3.dp),
        horizontalArrangement = Arrangement.spacedBy(Tokens.Space.s4.dp),
        verticalArrangement = Arrangement.spacedBy(Tokens.Space.s2.dp),
    ) {
        cells.forEach { (label, figure) ->
            Column {
                Text(label.uppercase(), style = Faces.label, color = c.ink3)
                Text(figure, style = Faces.figure, color = c.ink)
            }
        }
    }
}

/** A column of a hand-laid table: its width (null takes the room left) and whether it holds figures. */
internal data class Col(
    val width: Dp?,
    val number: Boolean = false,
)

/** A table row in the box score's measure: its cells in the columns' order, a short note under the name, tappable
 * when [onClick] is given, the accent wash when [lit]. */
@Composable
internal fun TableRow(
    cols: List<Col>,
    cells: List<String>,
    lit: Boolean = false,
    head: Boolean = false,
    note: String? = null,
    onClick: (() -> Unit)? = null,
) {
    val c = CommishTheme.colors
    val tap = if (onClick != null) Modifier.clickable(role = Role.Button, onClick = onClick) else Modifier
    Row(
        Modifier
            .fillMaxWidth()
            .then(if (lit) Modifier.background(c.accentWash) else Modifier)
            .then(tap)
            .heightIn(min = if (head) HEAD_HEIGHT else ROW_HEIGHT)
            .padding(horizontal = Tokens.Space.s3.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        cols.forEachIndexed { i, col ->
            val style =
                when {
                    head -> Faces.label.copy(color = c.ink3)
                    col.number -> Faces.cell.copy(color = c.ink)
                    i == NAME_COLUMN -> Faces.body.copy(color = c.ink, fontWeight = FontWeight.Medium)
                    else -> Faces.small.copy(color = c.ink2)
                }
            val sized = if (col.width != null) Modifier.width(col.width) else Modifier.weight(1f)
            Column(sized.padding(horizontal = 2.dp)) {
                Text(
                    cells.getOrElse(i) { "" }.let { if (head) it.uppercase() else it },
                    style = style,
                    textAlign = if (col.number) TextAlign.End else TextAlign.Start,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.fillMaxWidth(),
                )
                if (i == NAME_COLUMN &&
                    note != null
                ) {
                    Text(note, style = Faces.small, color = c.ink3, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
    }
    HorizontalDivider(color = if (head) c.lineStrong else c.line)
}

/** The column a table's name sits in: the second, after the slot or rank. */
private const val NAME_COLUMN = 1
private val ROW_HEIGHT = 40.dp
private val HEAD_HEIGHT = 28.dp

/** A row that pushes its content apart: the label at the start, the rest at the end. */
@Composable
internal fun Spread(
    start: @Composable () -> Unit,
    end: @Composable () -> Unit,
) {
    Row(Modifier.fillMaxWidth().padding(horizontal = Tokens.Space.s3.dp), verticalAlignment = Alignment.CenterVertically) {
        start()
        Spacer(Modifier.weight(1f))
        end()
    }
}
