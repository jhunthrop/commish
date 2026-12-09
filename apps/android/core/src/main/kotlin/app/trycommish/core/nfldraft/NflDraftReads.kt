package app.trycommish.core.nfldraft

import app.trycommish.api.ApiFailure
import app.trycommish.api.NflDraftTeams
import app.trycommish.api.Transport
import app.trycommish.api.data
import app.trycommish.api.models.NFLDraftAdvanceInput
import app.trycommish.api.models.NFLDraftGrades
import app.trycommish.api.models.NFLDraftOffer
import app.trycommish.api.models.NFLDraftOfferAnswerInput
import app.trycommish.api.models.NFLDraftOrder
import app.trycommish.api.models.NFLDraftPickInput
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftSessionCreate
import app.trycommish.api.models.NFLDraftSessionResult
import app.trycommish.api.models.NFLDraftStep
import app.trycommish.api.models.NFLDraftTeamSheet
import app.trycommish.api.models.NFLDraftTradeAnswer
import app.trycommish.api.models.NFLDraftTradePreview
import java.util.UUID

/**
 * The NFL mock draft's calls (contracts §3), every route once: the order, a draft started, the saved drafts, a
 * draft read, advanced and picked in, a trade previewed and sent, a computer club's offer answered, the grades,
 * and a club's sheet. Every write answers the draft as it stands after it, so the screen is rebuilt from the
 * answer. A 401 throws [app.trycommish.api.Unauthorized], any other refusal [ApiFailure] with the API's sentence.
 * The seam the view models' tests replace with a stub.
 */
interface NflDraftReads {
    /** GET /nfl-draft/order. */
    suspend fun order(): NFLDraftOrder

    /** POST /nfl-draft/sessions. */
    suspend fun create(
        teams: NflDraftTeams,
        rounds: Int,
        speed: NFLDraftSessionCreate.Speed,
    ): NFLDraftSession

    /** GET /nfl-draft/sessions: the account's saved drafts, newest first. */
    suspend fun sessions(): List<NFLDraftSession>

    /** GET /nfl-draft/sessions/{id}. */
    suspend fun session(id: String): NFLDraftSession

    /** POST /nfl-draft/sessions/{id}/advance. */
    suspend fun advance(
        id: String,
        until: NFLDraftAdvanceInput.Until,
    ): NFLDraftStep

    /** POST /nfl-draft/sessions/{id}/pick. */
    suspend fun pick(
        id: String,
        prospect: String,
    ): NFLDraftStep

    /** POST /nfl-draft/sessions/{id}/trades/preview: legality and the neutral balance, never their verdict. */
    suspend fun preview(
        id: String,
        offer: NFLDraftOffer,
    ): NFLDraftTradePreview

    /** POST /nfl-draft/sessions/{id}/trades: their answer, its reasons and any counter. */
    suspend fun propose(
        id: String,
        offer: NFLDraftOffer,
    ): NFLDraftTradeAnswer

    /** POST /nfl-draft/sessions/{id}/offers/{offer_id}. */
    suspend fun answer(
        id: String,
        offer: String,
        accept: Boolean,
    ): NFLDraftSession

    /** GET /nfl-draft/sessions/{id}/grades. */
    suspend fun grades(id: String): NFLDraftGrades

    /** GET /nfl-draft/sessions/{id}/teams/{team}: a club as the session has it now, its roster with cap hits. */
    suspend fun teamSheet(
        id: String,
        team: String,
    ): NFLDraftTeamSheet
}

/** The calls through the generated client (the start through [app.trycommish.api.NflDraftClient.create]). */
class ApiNflDraftReads(
    private val transport: Transport,
) : NflDraftReads {
    private val api get() = transport.nflDraft()

    override suspend fun order(): NFLDraftOrder = api.nflDraftOrder().data()

    override suspend fun create(
        teams: NflDraftTeams,
        rounds: Int,
        speed: NFLDraftSessionCreate.Speed,
    ): NFLDraftSession = api.create(teams, rounds, speed).data()

    override suspend fun sessions(): List<NFLDraftSession> = api.listNFLDraftSessions(null, null).data()

    override suspend fun session(id: String): NFLDraftSession = api.getNFLDraftSession(uuid(id)).data()

    override suspend fun advance(
        id: String,
        until: NFLDraftAdvanceInput.Until,
    ): NFLDraftStep = api.advanceNFLDraftSession(uuid(id), NFLDraftAdvanceInput(until)).data()

    override suspend fun pick(
        id: String,
        prospect: String,
    ): NFLDraftStep = api.pickNFLDraftSession(uuid(id), NFLDraftPickInput(prospect)).data()

    override suspend fun preview(
        id: String,
        offer: NFLDraftOffer,
    ): NFLDraftTradePreview = api.previewNFLDraftTrade(uuid(id), offer).data()

    override suspend fun propose(
        id: String,
        offer: NFLDraftOffer,
    ): NFLDraftTradeAnswer = api.proposeNFLDraftTrade(uuid(id), offer).data()

    override suspend fun answer(
        id: String,
        offer: String,
        accept: Boolean,
    ): NFLDraftSession = api.answerNFLDraftOffer(uuid(id), offer, NFLDraftOfferAnswerInput(accept)).data<NFLDraftSessionResult>().session

    override suspend fun grades(id: String): NFLDraftGrades = api.nflDraftGrades(uuid(id)).data()

    override suspend fun teamSheet(
        id: String,
        team: String,
    ): NFLDraftTeamSheet = api.nflDraftTeamSheet(uuid(id), team).data()

    /** A draft's id; one that is no uuid is a draft the API does not hold. */
    private fun uuid(id: String): UUID =
        try {
            UUID.fromString(id)
        } catch (e: IllegalArgumentException) {
            throw ApiFailure(HTTP_NOT_FOUND, "not_found", e.message.orEmpty())
        }

    private companion object {
        const val HTTP_NOT_FOUND = 404
    }
}
