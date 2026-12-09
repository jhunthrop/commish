package app.trycommish.api

import app.trycommish.api.apis.NflDraftApi
import app.trycommish.api.infrastructure.HttpResponse
import app.trycommish.api.infrastructure.RequestConfig
import app.trycommish.api.infrastructure.RequestMethod
import app.trycommish.api.infrastructure.wrap
import app.trycommish.api.models.CreateNFLDraftSession201Response
import app.trycommish.api.models.NFLDraftSessionCreate
import io.ktor.client.HttpClientConfig
import io.ktor.client.engine.HttpClientEngine
import io.ktor.http.ContentType
import io.ktor.http.content.TextContent
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** Who a new NFL mock draft is run for: the clubs named, or all 32 (the schema's `teams` oneOf). */
sealed interface NflDraftTeams {
    data class Clubs(
        val codes: List<String>,
    ) : NflDraftTeams

    data object All : NflDraftTeams
}

/**
 * The NFL mock draft's client with the start sent as the spec writes it. The generated call types the start's
 * `teams` (an array of club codes or the string "all") as an empty class, so it would send `{}`; [create] writes
 * the body itself. Every other route is the generated one.
 */
class NflDraftClient internal constructor(
    baseUrl: String,
    engine: HttpClientEngine,
    config: (HttpClientConfig<*>) -> Unit,
) : NflDraftApi(baseUrl, engine, config) {
    /** POST /nfl-draft/sessions with `teams` as the codes or "all". */
    suspend fun create(
        teams: NflDraftTeams,
        rounds: Int,
        speed: NFLDraftSessionCreate.Speed,
    ): HttpResponse<CreateNFLDraftSession201Response> {
        val request =
            RequestConfig<Any?>(
                RequestMethod.POST,
                "/nfl-draft/sessions",
                requiresAuthentication = true,
            )
        // Written to text here: content negotiation looks a body's serializer up by its runtime class, and finds
        // none for the JSON tree's own element classes.
        val body =
            TextContent(
                CommishRequestJson.encodeToString(JsonObject.serializer(), createBody(teams, rounds, speed)),
                ContentType.Application.Json,
            )
        return request(request, body, AUTH_NAMES).wrap()
    }

    private companion object {
        val AUTH_NAMES = listOf("session", "device")
    }
}

/** The start's body: `{"teams": [...] or "all", "rounds": n, "speed": "instant" | "paced"}`. */
internal fun createBody(
    teams: NflDraftTeams,
    rounds: Int,
    speed: NFLDraftSessionCreate.Speed,
): JsonObject {
    val chosen: JsonElement =
        when (teams) {
            NflDraftTeams.All -> JsonPrimitive(ALL_TEAMS)
            is NflDraftTeams.Clubs -> JsonArray(teams.codes.map(::JsonPrimitive))
        }
    return JsonObject(mapOf("teams" to chosen, "rounds" to JsonPrimitive(rounds), "speed" to JsonPrimitive(speed.value)))
}

private const val ALL_TEAMS = "all"
