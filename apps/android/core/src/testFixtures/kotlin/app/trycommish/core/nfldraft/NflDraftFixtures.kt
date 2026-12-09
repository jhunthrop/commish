package app.trycommish.core.nfldraft

import app.trycommish.api.ApiFailure
import app.trycommish.api.CommishJson
import app.trycommish.api.NflDraftTeams
import app.trycommish.api.decodeEnvelope
import app.trycommish.api.models.NFLDraftAdvanceInput
import app.trycommish.api.models.NFLDraftGrades
import app.trycommish.api.models.NFLDraftOffer
import app.trycommish.api.models.NFLDraftOrder
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftSessionCreate
import app.trycommish.api.models.NFLDraftSessionResult
import app.trycommish.api.models.NFLDraftStep
import app.trycommish.api.models.NFLDraftTeamSheet
import app.trycommish.api.models.NFLDraftTradeAnswer
import app.trycommish.api.models.NFLDraftTradePreview
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File

/**
 * The NFL mock draft's recorded answers (shared/fixtures/nfl-draft/api, Lane 313 stage B, contracts §4): one
 * two-round draft over the small pack, the member running Tennessee and Chicago, every route answered as the API
 * answered it, `index.json` naming each file's request.
 */
object NflDraftFixtures {
    /** The recorded draft's id in every answer. */
    const val ID = "6e000000-0000-4000-8000-000000000001"

    private val folder = File(System.getProperty("fixtures"), "nfl-draft/api")

    fun body(file: String): String = File(folder, "$file.json").readText()

    fun order(): NFLDraftOrder = decodeEnvelope(body("order"))

    /** The account's two saved drafts: this one done, a second not begun. */
    fun sessions(): List<NFLDraftSession> = decodeEnvelope(body("sessions"))

    /** Started for Tennessee and Chicago: Tennessee on the clock at 1, the Giants' offer to move up pending. */
    fun created(): NFLDraftSession = decodeEnvelope(body("session-create"))

    /** One computer pick in: the Giants on the clock at 3. */
    fun computerOnClock(): NFLDraftSession = step("advance-next").session

    /** Chicago on the clock at 6 with five picks in. */
    fun atMember(): NFLDraftSession = decodeEnvelope(body("session"))

    /** Every pick in. */
    fun done(): NFLDraftSession = step("advance-7").session

    fun step(file: String): NFLDraftStep = decodeEnvelope(body(file))

    /** The Giants' offer turned down. */
    fun offerDeclined(): NFLDraftSession = decodeEnvelope<NFLDraftSessionResult>(body("offer-declined")).session

    fun sheet(team: String): NFLDraftTeamSheet = decodeEnvelope(body("team-$team"))

    /** The clubs the recording read a sheet for. */
    val sheetTeams: List<String> = listOf("CHI", "DAL", "TEN")

    /** Chicago's 2028 2nd for Dallas's 2028 1st, read: legal. */
    fun preview(): NFLDraftTradePreview = decodeEnvelope(body("trade-preview"))

    /** Tennessee's pick 1, already made, for Dallas's 2028 2nd: not legal. */
    fun illegalPreview(): NFLDraftTradePreview = decodeEnvelope(body("trade-preview-illegal"))

    /** Dallas says no to [preview]'s offer and counters with Chicago's 2029 2nd added. */
    fun declined(): NFLDraftTradeAnswer = decodeEnvelope(body("trade-declined"))

    fun accepted(): NFLDraftTradeAnswer = decodeEnvelope(body("trade-accepted"))

    fun grades(): NFLDraftGrades = decodeEnvelope(body("grades"))

    /** The offer a recorded request sent, from the index. */
    fun sent(file: String): NFLDraftOffer {
        val entry =
            index().first {
                it
                    .getValue("file")
                    .jsonPrimitive.content == "$file.json"
            }
        return CommishJson.decodeFromJsonElement(NFLDraftOffer.serializer(), entry.getValue("body"))
    }

    /** The recording's index: each file with the request that drew it. */
    fun index(): List<JsonObject> =
        CommishJson
            .parseToJsonElement(File(folder, "index.json").readText())
            .jsonArray
            .map { it.jsonObject }

    /** [sent]'s offer as the sheet would hold it, drafted from Chicago. */
    fun tradeDraft(file: String = "trade-preview"): NflTradeDraft {
        val offer = sent(file)
        val gives = offer.give.fold(NflTradeDraft(offer.fromTeam, offer.withTeam)) { d, a -> d.toggle(a, giving = true) }
        return offer.get.fold(gives) { d, a -> d.toggle(a, giving = false) }
    }
}

/**
 * The draft's reads over the recorded answers: the draft read answers `opened`, an advance the draft at
 * Chicago's turn, a pick the recorded first Chicago pick, a preview `preview`, a proposal `answer`, an offer
 * answered the declined one, a sheet the recorded one (404 for a club the recording has none of). With `offline`
 * every call fails with no connection. Records what was sent.
 */
class StubNflDraft(
    var opened: NFLDraftSession = NflDraftFixtures.computerOnClock(),
) : NflDraftReads {
    val calls = mutableListOf<String>()
    val created = mutableListOf<Triple<NflDraftTeams, Int, NFLDraftSessionCreate.Speed>>()
    val previews = mutableListOf<NFLDraftOffer>()
    val proposals = mutableListOf<NFLDraftOffer>()
    val answers = mutableListOf<Pair<String, Boolean>>()
    var offline = false
    var orderClosed = false
    var preview: NFLDraftTradePreview = NflDraftFixtures.preview()
    var answer: NFLDraftTradeAnswer = NflDraftFixtures.declined()
    var saved: List<NFLDraftSession> = emptyList()

    private fun pass(name: String) {
        calls += name
        if (offline) throw ApiFailure(0, "offline", "")
    }

    override suspend fun order(): NFLDraftOrder {
        pass("order")
        if (orderClosed) throw ApiFailure(HTTP_NOT_IMPLEMENTED, "not_implemented", "Not yet.")
        return NflDraftFixtures.order()
    }

    override suspend fun create(
        teams: NflDraftTeams,
        rounds: Int,
        speed: NFLDraftSessionCreate.Speed,
    ): NFLDraftSession {
        pass("create")
        created += Triple(teams, rounds, speed)
        return opened
    }

    override suspend fun sessions(): List<NFLDraftSession> = saved.also { pass("sessions") }

    override suspend fun session(id: String): NFLDraftSession = opened.also { pass("session") }

    override suspend fun advance(
        id: String,
        until: NFLDraftAdvanceInput.Until,
    ): NFLDraftStep {
        pass("advance")
        return NflDraftFixtures.step("advance-to-member").also { opened = it.session }
    }

    override suspend fun pick(
        id: String,
        prospect: String,
    ): NFLDraftStep {
        pass("pick:$prospect")
        return NflDraftFixtures.step("pick-1").also { opened = it.session }
    }

    override suspend fun preview(
        id: String,
        offer: NFLDraftOffer,
    ): NFLDraftTradePreview {
        pass("preview")
        previews += offer
        return preview
    }

    override suspend fun propose(
        id: String,
        offer: NFLDraftOffer,
    ): NFLDraftTradeAnswer {
        pass("propose")
        proposals += offer
        return answer
    }

    override suspend fun answer(
        id: String,
        offer: String,
        accept: Boolean,
    ): NFLDraftSession {
        pass("answer")
        answers += offer to accept
        opened = NflDraftFixtures.offerDeclined()
        return opened
    }

    override suspend fun grades(id: String): NFLDraftGrades = NflDraftFixtures.grades().also { pass("grades") }

    override suspend fun teamSheet(
        id: String,
        team: String,
    ): NFLDraftTeamSheet {
        pass("sheet:$team")
        if (team !in NflDraftFixtures.sheetTeams) throw ApiFailure(HTTP_NOT_FOUND, "not_found", "No such team.")
        return NflDraftFixtures.sheet(team)
    }

    private companion object {
        const val HTTP_NOT_FOUND = 404
        const val HTTP_NOT_IMPLEMENTED = 501
    }
}
