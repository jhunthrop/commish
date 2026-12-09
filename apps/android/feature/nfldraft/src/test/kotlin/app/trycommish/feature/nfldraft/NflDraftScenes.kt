package app.trycommish.feature.nfldraft

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.core.nfldraft.NflDraftFixtures
import app.trycommish.core.nfldraft.NflDraftNames
import app.trycommish.core.nfldraft.NflDraftOrderModel
import app.trycommish.core.nfldraft.NflDraftResultsModel
import app.trycommish.core.nfldraft.NflDraftRoomModel
import app.trycommish.core.nfldraft.NflDraftSetupForm
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.core.nfldraft.NflSavedLine
import app.trycommish.core.nfldraft.NflTradeSheetModel

/** A scene's screen: its body drawn under the draft's top bar where it has one, and its bar at the foot. */
class SceneScreen(
    val top: Boolean,
    val bar: (@Composable () -> Unit)?,
    val body: @Composable () -> Unit,
)

/** The draft's scenes over the fixture pack, each the screen a member sees at that moment. */
enum class NflDraftScene(
    val id: String,
) {
    /** The setup with the order read, Chicago chosen, signed in with one saved draft. */
    Setup("setup"),

    /** The draft started, Tennessee on the clock. */
    Start("start"),

    /** Chicago on the clock at 1.06, Dallas's offer to move up pending, the top prospect chosen. */
    Member("member"),

    /** The trade sheet: Chicago's 6th for the Raiders' 2nd and 2028 1st, read legal and leaning to Chicago. */
    Trade("trade"),

    /** The same offer sent and declined, with their counter. */
    Declined("declined"),

    /** An offer the Chiefs' cap refuses, the send held. */
    OverCap("over-cap"),

    /** Chicago's grades over the finished draft. */
    Results("results"),

    /** The order page. */
    Order("order"),
}

/** Every name the draft's answers carry: the full board of the first answer, and the order's slots. */
private val names: NflDraftNames = NflDraftNames().with(NflDraftFixtures.session(0)).with(NflDraftFixtures.order())

private fun room(
    session: NFLDraftSession,
    selected: String? = null,
): SceneScreen {
    val model = NflDraftRoomModel.of(session, names.with(session), selected)
    return SceneScreen(top = true, bar = { NflDraftBar(model, true, NflDraftRoomActions()) }) {
        NflDraftRoom(model, null, true, NflDraftRoomActions())
    }
}

private fun trade(model: NflTradeSheetModel): SceneScreen =
    SceneScreen(top = false, bar = null) {
        NflTradeSheet(model, NflTradeActions(), Modifier.fillMaxSize(), still = true)
    }

fun screenOf(scene: NflDraftScene): SceneScreen =
    when (scene) {
        NflDraftScene.Setup -> {
            val form =
                NflDraftSetupForm(
                    order = NflDraftFixtures.order(),
                    chosen = setOf(NflDraftFixtures.MEMBER),
                    rounds = 2,
                    signedIn = true,
                    saved = listOf(NflSavedLine(NflDraftFixtures.ID, "Bears", NflDraftWords.done)),
                )
            SceneScreen(top = false, bar = null) { NflDraftSetupScreen(form, NflDraftSetupActions(), Modifier.fillMaxSize(), still = true) }
        }
        NflDraftScene.Start -> room(NflDraftFixtures.session(0))
        NflDraftScene.Member -> {
            val session = NflDraftFixtures.atMember()
            room(session, session.board.first().prospectId)
        }
        NflDraftScene.Trade ->
            trade(
                NflTradeSheetModel.of(
                    NflDraftFixtures.tradeDraft().copy(preview = NflDraftFixtures.legalPreview()),
                    NflDraftFixtures.atMember(),
                    names,
                ),
            )
        NflDraftScene.Declined ->
            trade(
                NflTradeSheetModel.of(
                    NflDraftFixtures.tradeDraft().copy(answer = NflDraftFixtures.declined()),
                    NflDraftFixtures.atMember(),
                    names,
                ),
            )
        NflDraftScene.OverCap -> {
            val draft =
                app.trycommish.core.nfldraft
                    .NflTradeDraft(NflDraftFixtures.MEMBER, "KC")
                    .toggle(NflDraftFixtures.pick(2027, 1, "CHI"), giving = true)
                    .copy(preview = NflDraftFixtures.overCapPreview())
            trade(NflTradeSheetModel.of(draft, NflDraftFixtures.atMember(), names))
        }
        NflDraftScene.Results -> {
            val model = NflDraftResultsModel.of(NflDraftFixtures.grades(), names)
            SceneScreen(top = true, bar = null) { NflDraftResults(model) }
        }
        NflDraftScene.Order -> {
            val model = NflDraftOrderModel.of(NflDraftFixtures.order())
            SceneScreen(top = false, bar = null) { Column { NflDraftOrderScreen(model) } }
        }
    }
