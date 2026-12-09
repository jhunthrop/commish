package app.trycommish.core.nfldraft

import app.trycommish.api.NflDraftTeams
import app.trycommish.api.models.NFLDraftAdvanceInput
import app.trycommish.api.models.NFLDraftSessionCreate
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNotNull
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test

/** The setup starts what it shows, and the room runs the recorded draft: the computer to the member's turn, his
 * pick, a computer offer answered, a trade over both clubs' sheets read live and sent, a counter taken, the grades. */
@OptIn(ExperimentalCoroutinesApi::class)
class NflDraftViewModelTest {
    private val main = StandardTestDispatcher()

    @BeforeEach
    fun setUp() = Dispatchers.setMain(main)

    @AfterEach
    fun tearDown() = Dispatchers.resetMain()

    private fun idle() = main.scheduler.advanceUntilIdle()

    @Test
    fun `the door opens when the API answers the order and stays shut otherwise`() {
        val open = NflDraftGate(StubNflDraft())
        open.load()
        idle()
        assertTrue(open.open.value)
        val shut = NflDraftGate(StubNflDraft().apply { orderClosed = true })
        shut.load()
        idle()
        assertFalse(shut.open.value)
    }

    @Test
    fun `the setup starts the clubs chosen, in order, for the rounds and speed chosen`() {
        val stub = StubNflDraft()
        val setup = NflDraftSetupViewModel(stub, signedIn = false)
        setup.load()
        idle()
        assertEquals(listOf("order"), stub.calls)
        assertEquals(listOf("TEN", "CLE", "NYG", "LV", "NYJ", "CHI", "DAL", "KC"), setup.form.value.clubs)
        assertEquals(listOf(1, 2), setup.form.value.roundChoices)
        setup.start()
        assertEquals(NflDraftWords.chooseTeam, setup.form.value.problem)
        setup.toggle("CHI")
        setup.toggle("TEN")
        setup.rounds(2)
        setup.speed(NFLDraftSessionCreate.Speed.paced)
        setup.start()
        idle()
        assertEquals(Triple(NflDraftTeams.Clubs(listOf("TEN", "CHI")), 2, NFLDraftSessionCreate.Speed.paced), stub.created.single())
        assertEquals(NflDraftFixtures.ID, setup.form.value.started)
    }

    @Test
    fun `all 32 sends all, and signed in the saved drafts are read`() {
        val stub = StubNflDraft().apply { saved = NflDraftFixtures.sessions() }
        val setup = NflDraftSetupViewModel(stub, signedIn = true)
        setup.load()
        idle()
        assertEquals(
            NflDraftFixtures.ID,
            setup.form.value.saved
                .first()
                .id,
        )
        assertEquals(2, setup.form.value.saved.size)
        setup.toggleAll()
        setup.start()
        idle()
        assertEquals(NflDraftTeams.All, stub.created.single().first)
    }

    @Test
    fun `a failed read says so`() {
        val stub = StubNflDraft().apply { offline = true }
        val setup = NflDraftSetupViewModel(stub, signedIn = false)
        setup.load()
        idle()
        assertEquals(NflDraftWords.unreachable, setup.form.value.problem)
    }

    @Test
    fun `the room sims to the member and drafts the prospect chosen, numbered from the session's order`() {
        val stub = StubNflDraft()
        val room = NflDraftRoomViewModel(stub, NflDraftFixtures.ID)
        room.load()
        idle()
        assertEquals(
            NflRoomVerb.Sim,
            room.state.value.room
                ?.verb,
        )
        room.advance(NFLDraftAdvanceInput.Until.member)
        idle()
        val atMember = requireNotNull(room.state.value.room)
        assertEquals(NflClock("Pick 6", "CHI", "Bears", mine = true), atMember.clock)
        assertEquals("Round 1 of 2", atMember.round)
        assertEquals(listOf("Bears", "Titans"), atMember.teams.map { it.nickname })
        val first = atMember.board.first()
        room.select(first.id)
        assertEquals(
            NflRoomVerb.Draft(first.name),
            room.state.value.room
                ?.verb,
        )
        room.draft()
        idle()
        assertTrue("pick:${first.id}" in stub.calls)
        assertNull(room.state.value.selected)
        val recent = requireNotNull(room.state.value.room).recent.first()
        assertEquals(NflPickLine("6", "Bears", "Keon Fairbanks", "EDGE", viaTrade = false, mine = true), recent)
    }

    @Test
    fun `a computer offer is said from the member's side and answered`() {
        val stub = StubNflDraft(NflDraftFixtures.created())
        val room = NflDraftRoomViewModel(stub, NflDraftFixtures.ID)
        room.load()
        idle()
        val offer = requireNotNull(room.state.value.room).offers.single()
        assertEquals("Giants", offer.from)
        assertEquals(listOf("Pick 3", "2029 round 2"), offer.theyGive)
        assertEquals(listOf("Pick 1"), offer.theyGet)
        room.answer(offer.id, accept = false)
        idle()
        assertEquals(listOf("o1" to false), stub.answers)
        assertTrue(requireNotNull(room.state.value.room).offers.isEmpty())
    }

    @Test
    fun `the trade sheet lists both clubs' picks and veterans with cap hits and the bonus left behind`() {
        val stub = StubNflDraft(NflDraftFixtures.atMember())
        val room = NflDraftRoomViewModel(stub, NflDraftFixtures.ID)
        room.load()
        idle()
        room.openTrade("DAL")
        idle()
        assertTrue("sheet:CHI" in stub.calls && "sheet:DAL" in stub.calls)
        val sheet = requireNotNull(room.state.value.tradeSheet)
        assertEquals(listOf("2027", "2028"), sheet.seasons)
        assertEquals("Bears send", sheet.give.head)
        assertEquals("Cap space $42.5M", sheet.give.capSpace)
        assertEquals(
            listOf("Pick 6", "Pick 14", "Pick 15", "2028 round 1", "2028 round 1, Cowboys'", "2029 round 1"),
            sheet.give.lines
                .take(6)
                .map { it.label },
        )
        val ashdown = sheet.give.lines.first { it.label == "Rafael Ashdown, QB" }
        assertEquals(listOf("$15.0M", "$15.0M"), ashdown.caps)
        assertEquals("$18.0M dead money if traded", ashdown.note)
        assertEquals("Cowboys send", sheet.get.head)
        assertEquals("Send to Cowboys", sheet.send)
        room.toggle(ashdown.asset, giving = true)
        idle()
        assertTrue(
            requireNotNull(room.state.value.tradeSheet)
                .give.lines
                .first { it.label == ashdown.label }
                .chosen,
        )
        assertEquals(
            "Rafael Ashdown",
            room.state.value.names
                .player(ashdown.asset.playerId.orEmpty())
                .name,
        )
    }

    @Test
    fun `the trade sheet reads legality and balance live, and takes a counter in one tap`() {
        val stub = StubNflDraft(NflDraftFixtures.atMember())
        val room = NflDraftRoomViewModel(stub, NflDraftFixtures.ID)
        room.load()
        idle()
        room.openTrade("DAL")
        idle()
        val start = requireNotNull(room.state.value.tradeSheet)
        assertEquals(listOf(NflDraftWords.nothingChosen), start.status)
        assertFalse(start.canSend)
        val offer = NflDraftFixtures.sent("trade-preview")
        offer.give.forEach { room.toggle(it, giving = true) }
        offer.get.forEach { room.toggle(it, giving = false) }
        idle()
        val read = requireNotNull(room.state.value.tradeSheet)
        assertEquals(listOf(NflDraftWords.legal, "10.8 ${NflDraftWords.forYou}"), read.status)
        assertTrue(read.canSend)
        room.send()
        idle()
        val answer =
            requireNotNull(
                room.state.value.tradeSheet
                    ?.answer,
            )
        assertFalse(answer.accepted)
        assertEquals(
            listOf("Dallas wants 13.3 more points of value", "Giving up Dallas's 2028 first-round pick costs Dallas 35.8 points"),
            answer.reasons,
        )
        assertEquals(listOf("2028 round 2", "2029 round 2"), answer.counterGive)
        assertEquals(listOf("2028 round 1"), answer.counterGet)
        room.takeCounter()
        idle()
        assertEquals(2, stub.proposals.size)
        val counter = requireNotNull(NflDraftFixtures.declined().counter)
        assertEquals(
            counter.give.map { it.key() }.toSet(),
            stub.proposals
                .last()
                .give
                .toSet(),
        )
        assertEquals(
            counter.get.map { it.key() }.toSet(),
            stub.proposals
                .last()
                .get
                .toSet(),
        )
    }

    @Test
    fun `an illegal read names its problem and holds the send`() {
        val stub = StubNflDraft(NflDraftFixtures.atMember()).apply { preview = NflDraftFixtures.illegalPreview() }
        val room = NflDraftRoomViewModel(stub, NflDraftFixtures.ID)
        room.load()
        idle()
        room.openTrade("DAL")
        NflDraftFixtures.sent("trade-preview-illegal").give.forEach { room.toggle(it, giving = true) }
        idle()
        val sheet = requireNotNull(room.state.value.tradeSheet)
        assertEquals(listOf("Pick 1 has already been made"), sheet.status)
        assertFalse(sheet.canSend)
    }

    @Test
    fun `a finished draft reads its grades, the picks named from the session`() {
        val stub = StubNflDraft(NflDraftFixtures.done())
        val room = NflDraftRoomViewModel(stub, NflDraftFixtures.ID)
        room.load()
        idle()
        assertEquals(
            NflRoomVerb.Results,
            room.state.value.room
                ?.verb,
        )
        val results = requireNotNull(room.state.value.results).teams
        assertEquals(listOf("TEN", "CHI"), results.map { it.team })
        val bears = results.last()
        assertEquals("Better than 42% of computer drafts for this club", bears.percentile)
        assertEquals(listOf("6", "14", "15"), bears.picks.map { it.slot })
        assertEquals("Keon Fairbanks", bears.picks.first().name)
        assertEquals(1, bears.trades.size)
    }

    @Test
    fun `the order page says the year, as of when, whether final, the fallbacks and each pick`() {
        val model = NflDraftOrderModel.of(NflDraftFixtures.order())
        assertEquals("2027 Draft order", model.title)
        assertEquals("As of Dec 9, 2026", model.asOf)
        assertEquals(NflDraftWords.orderNotFinal, model.state)
        assertEquals(listOf("Long snapper values use contracts only this week"), model.fallbacks)
        assertEquals(NflOrderLine("2.07", 15, "CHI", "Bears", "from Cowboys"), model.rounds[1].second[6])
        assertNotNull(NflDraftOrderModel.asOf("2027-20261209T0500Z"))
        assertNull(NflDraftOrderModel.asOf("nope"))
    }

    @Test
    fun `money and points read as the screens print them`() {
        assertEquals("$81.0M", NflDraftWords.money(81_000_000))
        assertEquals("-$3.0M", NflDraftWords.money(-3_000_000))
        assertEquals("+$4.1M", NflDraftWords.moneyChange(4_100_000))
        assertEquals("+3.3", NflDraftWords.points(3.25))
        assertEquals(NflDraftWords.even, NflDraftWords.balance(0.02))
        assertEquals("2.5 ${NflDraftWords.forThem}", NflDraftWords.balance(-2.5))
        assertEquals("Raiders", NflDraftClubs.nickname("LV"))
        assertEquals(32, NflDraftClubs.codes.size)
    }
}
