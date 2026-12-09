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

/** The setup starts what it shows, and the room runs the draft over the fixture pack: the computer to the
 * member's turn, his pick, a computer offer answered, a trade read live and sent, a counter taken, the grades. */
@OptIn(ExperimentalCoroutinesApi::class)
class NflDraftViewModelTest {
    private val main = StandardTestDispatcher()

    @BeforeEach
    fun setUp() = Dispatchers.setMain(main)

    @AfterEach
    fun tearDown() = Dispatchers.resetMain()

    private fun idle() = main.scheduler.advanceUntilIdle()

    @Test
    fun `the setup starts the clubs chosen, in order, for the rounds and speed chosen`() {
        val stub = StubNflDraft()
        val setup = NflDraftSetupViewModel(stub, signedIn = false)
        setup.load()
        idle()
        assertEquals(listOf("order"), stub.calls)
        assertEquals(listOf("TEN", "CLE", "NYG", "LV", "NYJ", "CHI", "DAL", "KC"), setup.form.value.clubs)
        assertEquals(listOf(1, 2), setup.form.value.roundChoices)
        assertEquals(2, setup.form.value.rounds)
        setup.start()
        assertEquals(NflDraftWords.chooseTeam, setup.form.value.problem)
        setup.toggle("CHI")
        setup.toggle("TEN")
        setup.rounds(1)
        setup.speed(NFLDraftSessionCreate.Speed.paced)
        setup.start()
        idle()
        assertEquals(Triple(NflDraftTeams.Clubs(listOf("TEN", "CHI")), 1, NFLDraftSessionCreate.Speed.paced), stub.created.single())
        assertEquals(NflDraftFixtures.ID, setup.form.value.started)
    }

    @Test
    fun `all 32 sends all, and signed in the saved drafts are read`() {
        val stub = StubNflDraft().apply { saved = listOf(NflDraftFixtures.done()) }
        val setup = NflDraftSetupViewModel(stub, signedIn = true)
        setup.load()
        idle()
        assertEquals(listOf(NflSavedLine(NflDraftFixtures.ID, "Bears", NflDraftWords.done)), setup.form.value.saved)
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
    fun `the room sims to the member, drafts the prospect chosen, and answers an offer`() {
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
        assertEquals(NflClock("1.06", "CHI", "Bears", mine = true), atMember.clock)
        assertEquals("Bears", atMember.teams.single().nickname)
        assertEquals(listOf("2027 1st (7)", "2028 2nd"), atMember.offers.single().theyGive)
        val first = atMember.board.first().id
        room.select(first)
        assertEquals(
            NflRoomVerb.Draft(atMember.board.first().name),
            room.state.value.room
                ?.verb,
        )
        room.draft()
        idle()
        assertTrue("pick:$first" in stub.calls)
        assertNull(room.state.value.selected)
        val recent = requireNotNull(room.state.value.room).recent.first()
        assertEquals("1.06", recent.slot)
        assertTrue(recent.mine)
        room.answer("offer-dal-6", accept = false)
        idle()
        assertEquals(listOf("offer-dal-6" to false), stub.answers)
    }

    @Test
    fun `the trade sheet reads legality and balance live, and takes a counter in one tap`() {
        val stub = StubNflDraft(NflDraftFixtures.atMember())
        val room = NflDraftRoomViewModel(stub, NflDraftFixtures.ID)
        room.load()
        idle()
        room.openTrade("LV")
        val start = requireNotNull(room.state.value.tradeSheet)
        assertEquals(listOf(NflDraftWords.nothingChosen), start.status)
        assertFalse(start.canSend)
        room.toggle(NflDraftFixtures.pick(2027, 1, "CHI"), giving = true)
        room.toggle(NflDraftFixtures.pick(2028, 1, "LV"), giving = false)
        idle()
        val read = requireNotNull(room.state.value.tradeSheet)
        assertEquals(listOf(NflDraftWords.legal, "1.8 ${NflDraftWords.forYou}"), read.status)
        assertTrue(read.canSend)
        room.send()
        idle()
        val answer =
            requireNotNull(
                room.state.value.tradeSheet
                    ?.answer,
            )
        assertFalse(answer.accepted)
        assertEquals(listOf("2027 1st (6)", "2028 2nd"), answer.counterGive)
        room.takeCounter()
        idle()
        assertEquals(2, stub.proposals.size)
        assertEquals(
            NflDraftFixtures
                .declined()
                .counter
                ?.give
                ?.toSet(),
            stub.proposals
                .last()
                .give
                .toSet(),
        )
    }

    @Test
    fun `an illegal read names its problem and holds the send`() {
        val stub = StubNflDraft(NflDraftFixtures.atMember()).apply { preview = NflDraftFixtures.overCapPreview() }
        val room = NflDraftRoomViewModel(stub, NflDraftFixtures.ID)
        room.load()
        idle()
        room.openTrade("KC")
        room.toggle(NflDraftFixtures.pick(2027, 1, "CHI"), giving = true)
        idle()
        val sheet = requireNotNull(room.state.value.tradeSheet)
        assertEquals(listOf("The Chiefs would be over the 2027 cap by \$4.1M."), sheet.status)
        assertFalse(sheet.canSend)
    }

    @Test
    fun `a finished draft reads its grades`() {
        val stub = StubNflDraft(NflDraftFixtures.done())
        val room = NflDraftRoomViewModel(stub, NflDraftFixtures.ID)
        room.load()
        idle()
        assertEquals(
            NflRoomVerb.Results,
            room.state.value.room
                ?.verb,
        )
        val results = requireNotNull(room.state.value.results).teams.single()
        assertEquals("B+", results.letter)
        assertEquals("Better than 78% of computer drafts for this club", results.percentile)
        assertEquals(listOf("1.06", "2.06", "2.07"), results.picks.map { it.slot })
        assertEquals("2027 1st (6)", results.trades.single().gave)
        assertEquals(NflDraftWords.capChange to "-$3.2M", results.parts.last())
    }

    @Test
    fun `the order page says the year, as of when, whether final, the fallbacks and each pick`() {
        val model = NflDraftOrderModel.of(NflDraftFixtures.order())
        assertEquals("2027 Draft order", model.title)
        assertEquals("As of Dec 9, 2026", model.asOf)
        assertEquals(NflDraftWords.orderNotFinal, model.state)
        assertEquals(listOf("Long snapper values use contracts only this week"), model.fallbacks)
        val second = model.rounds[1].second
        assertEquals(NflOrderLine("2.07", 15, "CHI", "Bears", "from Cowboys"), second[6])
        assertEquals("tie broken by strength of schedule", model.rounds[0].second[1].note)
        assertNotNull(NflDraftOrderModel.asOf("2027-20261209T0500Z"))
        assertNull(NflDraftOrderModel.asOf("nope"))
    }

    @Test
    fun `money and points read as the screens print them`() {
        assertEquals("$81.0M", NflDraftWords.money(81_000_000))
        assertEquals("-$3.0M", NflDraftWords.money(-3_000_000))
        assertEquals("+$4.1M", NflDraftWords.moneyChange(4_100_000))
        assertEquals("+3.2", NflDraftWords.points(java.math.BigDecimal("3.24")))
        assertEquals(NflDraftWords.even, NflDraftWords.balance(java.math.BigDecimal("0.02")))
        assertEquals("2.5 ${NflDraftWords.forThem}", NflDraftWords.balance(java.math.BigDecimal("-2.5")))
        assertEquals("Raiders", NflDraftClubs.nickname("LV"))
        assertEquals(32, NflDraftClubs.codes.size)
    }
}
