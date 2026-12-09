package app.trycommish.core.nfldraft

import app.trycommish.api.ApiFailure
import app.trycommish.api.decodeEnvelope
import app.trycommish.api.models.NFLDraftGrades
import app.trycommish.api.models.NFLDraftOrder
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftSessionResult
import app.trycommish.api.models.NFLDraftStep
import app.trycommish.api.models.NFLDraftTeamSheet
import app.trycommish.api.models.NFLDraftTradeAnswer
import app.trycommish.api.models.NFLDraftTradePreview
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonPrimitive
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

/** Every answer Lane 313 recorded reads through the generated models: a success as its route's type, a refusal as
 * the API's failure with its status. A contract change that breaks the phone shows here first. */
class NflDraftRecordedAnswersTest {
    @Test
    fun `every recorded answer decodes as its route answers`() {
        val index = NflDraftFixtures.index()
        assertTrue(index.size > MIN_ANSWERS)
        index.forEach { entry ->
            val file =
                entry
                    .getValue("file")
                    .jsonPrimitive.content
                    .removeSuffix(".json")
            val status = entry.getValue("status").jsonPrimitive.int
            val method = entry.getValue("method").jsonPrimitive.content
            val path = entry.getValue("path").jsonPrimitive.content
            val body = NflDraftFixtures.body(file)
            if (status >= HTTP_ERRORS) {
                val failure = assertThrows(ApiFailure::class.java) { decodeEnvelope<NFLDraftSession>(body, status) }
                assertEquals(status, failure.status, file)
            } else {
                decode(method, path, body)
            }
        }
    }

    /** The route's answer type by its method and path. */
    private fun decode(
        method: String,
        path: String,
        body: String,
    ) {
        val tail = path.substringAfterLast('/')
        when {
            path == "/nfl-draft/order" -> decodeEnvelope<NFLDraftOrder>(body)
            path == "/nfl-draft/sessions" && method == "GET" -> decodeEnvelope<List<NFLDraftSession>>(body)
            path.endsWith("/advance") || path.endsWith("/pick") -> decodeEnvelope<NFLDraftStep>(body)
            path.endsWith("/trades/preview") -> decodeEnvelope<NFLDraftTradePreview>(body)
            path.endsWith("/trades") -> decodeEnvelope<NFLDraftTradeAnswer>(body)
            "/offers/" in path -> decodeEnvelope<NFLDraftSessionResult>(body)
            tail == "grades" -> decodeEnvelope<NFLDraftGrades>(body)
            "/teams/" in path -> decodeEnvelope<NFLDraftTeamSheet>(body)
            else -> decodeEnvelope<NFLDraftSession>(body)
        }
    }

    private companion object {
        const val HTTP_ERRORS = 400
        const val MIN_ANSWERS = 30
    }
}
