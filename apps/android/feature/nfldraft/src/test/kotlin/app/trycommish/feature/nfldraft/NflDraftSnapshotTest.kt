package app.trycommish.feature.nfldraft

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import app.cash.paparazzi.DeviceConfig
import app.cash.paparazzi.Paparazzi
import app.trycommish.core.nfldraft.NflDraftWords
import app.trycommish.design.CommishTheme
import app.trycommish.design.Faces
import com.android.ide.common.rendering.api.SessionParams.RenderingMode
import com.android.resources.Density
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * The NFL mock draft's screens (design §10) over the fixture pack: the setup, the room at the start and at the
 * member's pick with an offer pending, the trade sheet read legal, declined with a counter and refused by a cap,
 * the results and the order. Both themes, a Pixel 9 and a small phone, framed to the room a full-screen page has.
 */
@RunWith(Parameterized::class)
class NflDraftSnapshotTest(
    private val scene: NflDraftScene,
    private val dark: Boolean,
    private val phone: Phone,
) {
    enum class Phone(
        val id: String,
        val config: DeviceConfig,
        val room: Dp,
    ) {
        /** A Pixel 9's 411 by 923 dp at 2x. */
        Pixel9("pixel9", twoX(DeviceConfig.PIXEL_6, 411, 923), 875.dp),

        /** The Nexus 5's 360 by 640 dp at 2x. */
        Small("small", twoX(DeviceConfig.NEXUS_5, 360, 640), 592.dp),
    }

    @get:Rule
    val paparazzi = Paparazzi(deviceConfig = phone.config, maxPercentDifference = 0.0, useDeviceResolution = true)

    @Test
    fun draft() {
        paparazzi.unsafeUpdateConfig(deviceConfig = phone.config, renderingMode = RenderingMode.SHRINK)
        val screen = screenOf(scene)
        paparazzi.snapshot(name = "nfl-draft-${scene.id}-${phone.id}-${if (dark) "dark" else "light"}") {
            CommishTheme(dark = dark) { Framed(screen, phone.room) }
        }
    }

    companion object {
        @JvmStatic
        @Parameterized.Parameters(name = "{0}-{2}-dark={1}")
        fun cases(): List<Array<Any>> =
            NflDraftScene.entries.flatMap { scene ->
                listOf(false, true).flatMap { dark -> Phone.entries.map { arrayOf(scene, dark, it) } }
            }
    }
}

/** The screen on its phone: the top bar where it has one, the body clipped to the room, the bar at the foot. */
@Composable
private fun Framed(
    screen: SceneScreen,
    room: Dp,
) {
    Column(Modifier.background(CommishTheme.colors.bg).fillMaxWidth().height(room)) {
        NumberFaceWarmUp()
        if (screen.top) DraftTop(NflDraftWords.title) {}
        Box(Modifier.weight(1f).fillMaxWidth().clipToBounds()) { screen.body() }
        screen.bar?.invoke()
    }
}

/** The number face's semibold cut resolved first, unseen (B191), as the mock room's snapshots do. */
@Composable
private fun NumberFaceWarmUp() {
    Box(Modifier.size(0.dp)) { Text("0", style = Faces.cell) }
}

private fun twoX(
    base: DeviceConfig,
    width: Int,
    height: Int,
): DeviceConfig =
    base.copy(
        screenWidth = width * 2,
        screenHeight = height * 2,
        xdpi = Density.XHIGH.dpiValue,
        ydpi = Density.XHIGH.dpiValue,
        density = Density.XHIGH,
    )
