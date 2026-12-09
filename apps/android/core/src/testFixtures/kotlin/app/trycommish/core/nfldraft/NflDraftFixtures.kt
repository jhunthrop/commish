package app.trycommish.core.nfldraft

import app.trycommish.api.ApiFailure
import app.trycommish.api.NflDraftTeams
import app.trycommish.api.models.NFLDraftAdvanceInput
import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.api.models.NFLDraftFallback
import app.trycommish.api.models.NFLDraftGradeParts
import app.trycommish.api.models.NFLDraftGrades
import app.trycommish.api.models.NFLDraftLetter
import app.trycommish.api.models.NFLDraftNeedLevel
import app.trycommish.api.models.NFLDraftOffer
import app.trycommish.api.models.NFLDraftOnClock
import app.trycommish.api.models.NFLDraftOrder
import app.trycommish.api.models.NFLDraftOrderPick
import app.trycommish.api.models.NFLDraftPendingOffer
import app.trycommish.api.models.NFLDraftPickGrade
import app.trycommish.api.models.NFLDraftPosition
import app.trycommish.api.models.NFLDraftProspect
import app.trycommish.api.models.NFLDraftReason
import app.trycommish.api.models.NFLDraftSession
import app.trycommish.api.models.NFLDraftSessionCreate
import app.trycommish.api.models.NFLDraftSessionPick
import app.trycommish.api.models.NFLDraftSessionTeam
import app.trycommish.api.models.NFLDraftStep
import app.trycommish.api.models.NFLDraftTeamGrade
import app.trycommish.api.models.NFLDraftTeamNeed
import app.trycommish.api.models.NFLDraftTradeAnswer
import app.trycommish.api.models.NFLDraftTradeGrade
import app.trycommish.api.models.NFLDraftTradePreview
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.double
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import java.io.File
import java.math.BigDecimal
import java.util.UUID

/**
 * The NFL mock draft's answers built from the shared fixture pack (shared/fixtures/nfl-draft/pack-small.json,
 * contracts §4): its order, clubs, picks and prospects, the computer taking the board in rank order. Lane 313's
 * recorded answers (shared/fixtures/nfl-draft/api/) were not on main when this was written; once they are, the
 * scenes read those instead. The member runs Chicago (6th, 14th and the 15th from Dallas).
 */
object NflDraftFixtures {
    const val ID = "7d1f9a3e-2c55-4b8a-9e61-000000000316"
    const val MEMBER = "CHI"
    private const val NEED_HIGH = 1.3
    private const val NEED_MEDIUM = 1.1
    private const val NEED_LOW = 0.9

    /** The computer's picks before Chicago is first on the clock. */
    const val BEFORE_MEMBER = 5

    val pack: JsonObject by lazy {
        Json.parseToJsonElement(File(System.getProperty("fixtures"), "nfl-draft/pack-small.json").readText()).jsonObject
    }

    private val draftYear: Int get() = pack.getValue("draft_year").jsonPrimitive.int

    fun order(): NFLDraftOrder {
        val order = pack.getValue("order").jsonObject
        return NFLDraftOrder(
            version = pack.getValue("version").jsonPrimitive.content,
            draftYear = draftYear,
            `final` = order.getValue("final").jsonPrimitive.boolean,
            fallbacks =
                pack.getValue("fallbacks").jsonArray.map {
                    val f = it.jsonObject
                    NFLDraftFallback(f.getValue("piece").jsonPrimitive.content, f.getValue("label").jsonPrimitive.content)
                },
            picks =
                order.getValue("picks").jsonArray.map {
                    val p = it.jsonObject
                    NFLDraftOrderPick(
                        overall = p.int("overall"),
                        round = p.int("round"),
                        pickInRound = p.int("pick_in_round"),
                        originalTeam = p.str("original_team"),
                        ownerTeam = p.str("owner_team"),
                        comp = p.getValue("comp").jsonPrimitive.boolean,
                        tieBrokenBy = p["tie_broken_by"]?.jsonPrimitive?.takeIf { it.isString }?.content,
                    )
                },
        )
    }

    fun prospects(): List<NFLDraftProspect> =
        pack.getValue("prospects").jsonArray.map {
            val p = it.jsonObject
            NFLDraftProspect(
                prospectId = p.str("prospect_id"),
                name = p.str("name"),
                position = NFLDraftPosition.valueOf(p.str("position")),
                school = p.str("school"),
                boardRank = p.int("board_rank"),
            )
        }

    /** A draft with `made` picks in, the computer having taken the board in rank order. */
    fun session(
        made: Int,
        offers: List<NFLDraftPendingOffer> = emptyList(),
    ): NFLDraftSession {
        val order = order().picks.sortedBy { it.overall }
        val board = prospects().sortedBy { it.boardRank }
        val picks =
            order.take(made).mapIndexed { i, p ->
                NFLDraftSessionPick(p.overall, p.ownerTeam, board[i].prospectId, NFLDraftSessionPick.Via.pick)
            }
        val next = order.getOrNull(made)
        val usedOveralls = picks.map { it.overall }.toSet()
        return NFLDraftSession(
            id = UUID.fromString(ID),
            packVersion = pack.getValue("version").jsonPrimitive.content,
            draftYear = draftYear,
            memberTeams = listOf(MEMBER),
            rounds = order.maxOf { it.round },
            onClock = next?.let { NFLDraftOnClock(it.overall, it.ownerTeam, it.ownerTeam == MEMBER) },
            picks = picks,
            pendingOffers = offers,
            teams = teams(order.filter { it.overall !in usedOveralls }),
            board = board.drop(made),
            done = next == null,
        )
    }

    private fun teams(left: List<NFLDraftOrderPick>): List<NFLDraftSessionTeam> =
        pack.getValue("teams").jsonArray.map {
            val t = it.jsonObject
            val code = t.str("team")
            val now = left.filter { p -> p.ownerTeam == code }.map { p -> pick(draftYear, p.round, p.originalTeam) }
            val future =
                pack.getValue("future_picks").jsonArray.map { f -> f.jsonObject }.filter { f -> f.str("owner_team") == code }.map { f ->
                    pick(f.int("season"), f.int("round"), f.str("original_team"))
                }
            NFLDraftSessionTeam(
                team = code,
                capSpace =
                    t
                        .getValue("cap")
                        .jsonArray
                        .first()
                        .jsonObject
                        .getValue("space")
                        .jsonPrimitive.long,
                needs = needs(t.getValue("need").jsonObject),
                picks = now + future,
            )
        }

    private fun needs(need: JsonObject): List<NFLDraftTeamNeed> =
        need.entries.mapNotNull { (position, value) ->
            val m = value.jsonPrimitive.double
            val level =
                when {
                    m >= NEED_HIGH -> NFLDraftNeedLevel.high
                    m >= NEED_MEDIUM -> NFLDraftNeedLevel.medium
                    m <= NEED_LOW -> NFLDraftNeedLevel.low
                    else -> null
                }
            level?.let { NFLDraftTeamNeed(NFLDraftPosition.valueOf(position), it) }
        }

    fun pick(
        season: Int,
        round: Int,
        original: String,
    ): NFLDraftAsset = NFLDraftAsset(kind = NFLDraftAsset.Kind.pick, season = season, round = round, originalTeam = original, compSeq = 0)

    /** Dallas, two behind, asks to move up to Chicago's 6th for its 7th and its 2028 2nd. */
    fun dallasOffer(): NFLDraftPendingOffer =
        NFLDraftPendingOffer(
            offerId = "offer-dal-6",
            offer =
                NFLDraftOffer(
                    withTeam = MEMBER,
                    fromTeam = "DAL",
                    give = listOf(pick(draftYear, 1, "DAL"), pick(draftYear + 1, 2, "DAL")),
                    get = listOf(pick(draftYear, 1, "CHI")),
                ),
            reasons = listOf(reason(NFLDraftReason.Code.frame_gain, "The Cowboys want the edge rusher they think goes 6th.", "DAL", "4.2")),
        )

    /** Chicago on the clock at 6 with Dallas's offer pending. */
    fun atMember(): NFLDraftSession = session(BEFORE_MEMBER, listOf(dallasOffer()))

    /** Every pick in. */
    fun done(): NFLDraftSession = session(order().picks.size)

    /** Chicago's 6th for the Raiders' 2nd (12th) and their 2028 1st, being drafted. */
    fun tradeDraft(): NflTradeDraft =
        NflTradeDraft(MEMBER, "LV")
            .toggle(pick(draftYear, 1, "CHI"), giving = true)
            .toggle(pick(draftYear, 2, "LV"), giving = false)
            .toggle(pick(draftYear + 1, 1, "LV"), giving = false)

    fun legalPreview(): NFLDraftTradePreview =
        NFLDraftTradePreview(legal = true, problems = emptyList(), neutralBalance = BigDecimal("1.8"))

    fun overCapPreview(): NFLDraftTradePreview =
        NFLDraftTradePreview(
            legal = false,
            problems = listOf(reason(NFLDraftReason.Code.over_cap, "The Chiefs would be over the 2027 cap by \$4.1M.", "KC", "4100000")),
            neutralBalance = BigDecimal("-0.6"),
        )

    /** Declined, with a counter asking for Chicago's 2028 2nd as well. */
    fun declined(session: NFLDraftSession = atMember()): NFLDraftTradeAnswer =
        NFLDraftTradeAnswer(
            accepted = false,
            reasons =
                listOf(
                    reason(NFLDraftReason.Code.value_short, "The Raiders value their 2028 1st more than this package.", "LV", "2.4"),
                    reason(NFLDraftReason.Code.frame_gain, "Their window weighs next season heavily.", "LV", null),
                ),
            counter =
                NFLDraftOffer(
                    withTeam = "LV",
                    fromTeam = MEMBER,
                    give = listOf(pick(draftYear, 1, "CHI"), pick(draftYear + 1, 2, "CHI")),
                    get = listOf(pick(draftYear, 2, "LV"), pick(draftYear + 1, 1, "LV")),
                ),
            session = session,
        )

    /** Chicago's grades over the finished draft: three picks, the trade down with Dallas. */
    fun grades(): NFLDraftGrades {
        val done = done()
        val mine = done.picks.filter { it.team == MEMBER }
        val letters = listOf(NFLDraftLetter.A, NFLDraftLetter.BPlus, NFLDraftLetter.CPlus)
        val values = listOf("3.4", "1.1", "-0.8")
        val fits = listOf(NFLDraftNeedLevel.high, NFLDraftNeedLevel.medium, NFLDraftNeedLevel.low)
        return NFLDraftGrades(
            teams =
                listOf(
                    NFLDraftTeamGrade(
                        team = MEMBER,
                        letter = NFLDraftLetter.BPlus,
                        percentile = BigDecimal("78"),
                        picks =
                            mine.mapIndexed { i, p ->
                                NFLDraftPickGrade(p.overall, p.prospectId, BigDecimal(values[i]), fits[i], letters[i])
                            },
                        trades = listOf(NFLDraftTradeGrade(dallasOffer().offer, BigDecimal("4.6"), BigDecimal("2.1"), NFLDraftLetter.A)),
                        rosterValueChange = BigDecimal("12.7"),
                        capChange = -3_200_000,
                        parts = NFLDraftGradeParts(BigDecimal("3.7"), BigDecimal("4.6"), BigDecimal("-0.9")),
                    ),
                ),
        )
    }

    private fun reason(
        code: NFLDraftReason.Code,
        text: String,
        team: String,
        amount: String?,
    ): NFLDraftReason = NFLDraftReason(code, text, team, amount?.let(::BigDecimal))

    private fun JsonObject.str(key: String): String = getValue(key).jsonPrimitive.content

    private fun JsonObject.int(key: String): Int = getValue(key).jsonPrimitive.int
}

/**
 * The draft's reads over the fixture pack: the draft read answers `opened`, an advance the draft at Chicago's
 * turn, a pick the draft one further, a preview `preview`, a proposal `answer`, the grades the fixture's. With
 * `offline` every call fails with no connection. Records what was sent.
 */
class StubNflDraft(
    var opened: NFLDraftSession = NflDraftFixtures.session(0),
) : NflDraftReads {
    val calls = mutableListOf<String>()
    val created = mutableListOf<Triple<NflDraftTeams, Int, NFLDraftSessionCreate.Speed>>()
    val previews = mutableListOf<NFLDraftOffer>()
    val proposals = mutableListOf<NFLDraftOffer>()
    val answers = mutableListOf<Pair<String, Boolean>>()
    var offline = false
    var preview: NFLDraftTradePreview = NflDraftFixtures.legalPreview()
    var answer: NFLDraftTradeAnswer = NflDraftFixtures.declined()
    var saved: List<NFLDraftSession> = emptyList()

    private fun pass(name: String) {
        calls += name
        if (offline) throw ApiFailure(0, "offline", "")
    }

    override suspend fun order(): NFLDraftOrder = NflDraftFixtures.order().also { pass("order") }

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
        opened = NflDraftFixtures.atMember()
        return NFLDraftStep(emptyList(), opened)
    }

    override suspend fun pick(
        id: String,
        prospect: String,
    ): NFLDraftStep {
        pass("pick:$prospect")
        opened = NflDraftFixtures.session(opened.picks.size + 1)
        return NFLDraftStep(emptyList(), opened)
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
        opened = opened.copy(pendingOffers = emptyList())
        return opened
    }

    override suspend fun grades(id: String): NFLDraftGrades = NflDraftFixtures.grades().also { pass("grades") }
}
