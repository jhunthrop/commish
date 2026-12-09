package app.trycommish.api

import app.trycommish.api.models.NFLDraftOrder
import app.trycommish.api.models.NFLDraftSessionCreate
import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.content.TextContent
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

/** The NFL mock draft's start as the phone sends it: `teams` the codes or "all" (the generated call would send
 * `{}` for the schema's oneOf), and the order read from the API's envelope. */
class NflDraftRoutesTest {
    private val json = headersOf(HttpHeaders.ContentType, "application/json")

    private suspend fun sentBy(teams: NflDraftTeams): String {
        var sent = ""
        val engine =
            MockEngine { request ->
                sent = (request.body as TextContent).text
                respond(
                    """{"ok":false,"data":null,"error":{"code":"unavailable","message":"Not yet."}}""",
                    HttpStatusCode.NotImplemented,
                    json,
                )
            }
        Transport("http://api.test", engine, token = { null }).nflDraft().create(teams, 2, NFLDraftSessionCreate.Speed.paced).bodyText()
        return sent
    }

    @Test
    fun `a start sends the clubs as codes`() =
        runTest {
            assertEquals("""{"teams":["TEN","CHI"],"rounds":2,"speed":"paced"}""", sentBy(NflDraftTeams.Clubs(listOf("TEN", "CHI"))))
        }

    @Test
    fun `a start for every club sends all`() =
        runTest {
            assertEquals("""{"teams":"all","rounds":2,"speed":"paced"}""", sentBy(NflDraftTeams.All))
        }

    @Test
    fun `the order reads from its envelope`() =
        runTest {
            val body =
                """{"ok":true,"data":{"version":"2027-20261209T0500Z","draft_year":2027,"final":false,"fallbacks":[],""" +
                    """"picks":[{"overall":1,"round":1,"pick_in_round":1,"original_team":"TEN","owner_team":"TEN","comp":false,""" +
                    """"tie_broken_by":null}]},"error":null}"""
            val engine = MockEngine { respond(body, HttpStatusCode.OK, json) }
            val order: NFLDraftOrder = Transport("http://api.test", engine, token = { null }).nflDraft().nflDraftOrder().data()
            assertEquals("TEN", order.picks.single().ownerTeam)
        }
}
