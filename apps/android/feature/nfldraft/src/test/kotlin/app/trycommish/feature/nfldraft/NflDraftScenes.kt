package app.trycommish.feature.nfldraft

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.core.nfldraft.NflDraftFixtures
import app.trycommish.core.nfldraft.NflDraftNames
import app.trycommish.core.nfldraft.NflDraftOrderModel
import app.trycommish.core.nfldraft.NflDraftResultsModel
import app.trycommish.core.nfldraft.NflDraftRoomModel
import app.trycommish.core.nfldraft.NflDraftSetupForm
import app.trycommish.core.nfldraft.NflSavedLine
import app.trycommish.core.nfldraft.NflTradeDraft
import app.trycommish.core.nfldraft.NflTradeSheetModel

/** A scene's screen: its body drawn under the draft's top bar where it has one, and its bar at the foot. */
class SceneScreen(
    val top: Boolean,
    val bar: (@Composable () -> Unit)?,
    val body: @Composable () -> Unit,
)

/** The draft's scenes over the recorded answers (shared/fixtures/nfl-draft/api), each the screen a member sees
 * at that moment. */
enum class NflDraftScene(
    val id: String,
) {
    /** The setup with the order read, Tennessee and Chicago chosen, signed in with the two saved drafts. */
    Setup("setup"),

    /** The draft started, Tennessee on the clock at 1, the Giants' offer to move up pending. */
    Start("start"),

    /** Chicago on the clock at 6, the top prospect chosen. */
    Member("member"),

    /** The trade sheet with Dallas: both clubs' picks and veterans with cap hits, an offer read legal. */
    Trade("trade"),

    /** The recorded offer to Dallas sent and declined, with their counter. */
    Declined("declined"),

    /** An offer with a pick already made, read not legal, the send held. */
    Illegal("illegal"),

    /** The grades over the finished draft. */
    Results("results"),

    /** The order page. */
    Order("order"),
}

private fun room(
    session: NFLDraftSession,
    selected: String? = null,
): SceneScreen {
    val model = NflDraftRoomModel.of(session, NflDraftNames.of(session), selected)
    return SceneScreen(top = true, bar = { NflDraftBar(model, true, NflDraftRoomActions()) }) {
        NflDraftRoom(model, null, true, NflDraftRoomActions())
    }
}

/** The trade sheet with Dallas at Chicago's pick, both sheets read. */
private fun trade(draft: NflTradeDraft): SceneScreen {
    val session = NflDraftFixtures.atMember()
    val sheets = listOf("CHI", "DAL").associateWith(NflDraftFixtures::sheet)
    val names = sheets.values.fold(NflDraftNames.of(session)) { n, sheet -> n.with(sheet) }
    val model = NflTradeSheetModel.of(draft, session, names, sheets)
    return SceneScreen(top = false, bar = null) {
        NflTradeSheet(model, NflTradeActions(), Modifier.fillMaxSize(), still = true)
    }
}

/** Chicago's receiver and pick 14 for Dallas's pick 7, chosen from the two sheets. */
private fun chosenFromSheets(): NflTradeDraft {
    val chicago = NflDraftFixtures.sheet("CHI")
    val dallas = NflDraftFixtures.sheet("DAL")
    val receiver = chicago.roster.first { it.position.value == "WR" }
    return NflTradeDraft("CHI", "DAL")
        .toggle(NFLDraftAsset(kind = NFLDraftAsset.Kind.player, playerId = receiver.playerId), giving = true)
        .toggle(chicago.picks.first { it.overall == PICK_14 }, giving = true)
        .toggle(dallas.picks.first { it.overall == PICK_7 }, giving = false)
}

private const val PICK_7 = 7
private const val PICK_14 = 14

fun screenOf(scene: NflDraftScene): SceneScreen =
    when (scene) {
        NflDraftScene.Setup -> {
            val form =
                NflDraftSetupForm(
                    order = NflDraftFixtures.order(),
                    chosen = setOf("TEN", "CHI"),
                    rounds = 2,
                    signedIn = true,
                    saved = NflDraftFixtures.sessions().map(NflSavedLine::of),
                )
            SceneScreen(top = false, bar = null) { NflDraftSetupScreen(form, NflDraftSetupActions(), Modifier.fillMaxSize(), still = true) }
        }
        NflDraftScene.Start -> room(NflDraftFixtures.created())
        NflDraftScene.Member -> {
            val session = NflDraftFixtures.atMember()
            room(session, session.board.first().prospectId)
        }
        NflDraftScene.Trade -> trade(chosenFromSheets().copy(preview = NflDraftFixtures.preview()))
        NflDraftScene.Declined -> trade(NflDraftFixtures.tradeDraft("trade-declined").copy(answer = NflDraftFixtures.declined()))
        NflDraftScene.Illegal ->
            trade(NflDraftFixtures.tradeDraft("trade-preview-illegal").copy(preview = NflDraftFixtures.illegalPreview()))
        NflDraftScene.Results -> {
            val model = NflDraftResultsModel.of(NflDraftFixtures.grades(), NflDraftNames.of(NflDraftFixtures.done()))
            SceneScreen(top = true, bar = null) { NflDraftResults(model) }
        }
        NflDraftScene.Order -> {
            val model = NflDraftOrderModel.of(NflDraftFixtures.order())
            SceneScreen(top = false, bar = null) { Column { NflDraftOrderScreen(model) } }
        }
    }
