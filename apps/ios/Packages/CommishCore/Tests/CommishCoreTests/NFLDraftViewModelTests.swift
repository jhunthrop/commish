import CommishAPI
@testable import CommishCore
import Foundation
import RunFixtures
import Testing

/// The NFL draft's view models over the fixture draft (Chicago, 8 teams, 2 rounds): the door opens only
/// once the order answers, the setup sends what was chosen, the room runs to the pick, drafts, answers
/// an offer and names every pick, the trade sheet previews each change and sends only a legal offer,
/// and the grades read with their parts.
@MainActor
struct NFLDraftViewModelTests {
    static func started() throws -> NFLDraftSession {
        try NFLDraftFixture.session(.create)
    }

    @Test func theDoorOpensOnlyWhenTheOrderAnswers() async {
        let open = NFLDraftGate(api: NFLDraftFixtureAPI())
        await open.load()
        #expect(open.open)
        let closed = NFLDraftGate(api: NFLDraftFixtureAPI(failure: APIError.status(501)))
        await closed.load()
        #expect(!closed.open)
    }

    @Test func theSetupSendsTheTeamsRoundsAndSpeedChosen() async throws {
        let api = NFLDraftFixtureAPI()
        let setup = NFLDraftSetupViewModel(api: api)
        await setup.load()
        #expect(setup.teamChips.map(\.label) == ["CHI", "CLE", "DAL", "KC", "LV", "NYG", "NYJ", "TEN", "All 32"])
        #expect(setup.roundChips.map(\.label) == ["1", "2"])
        #expect(setup.rounds == 2)
        #expect(setup.savedRows.map(\.line) == ["CHI, 2 rounds, done", "CHI, 2 rounds, at pick 6"])
        #expect(await setup.start() == nil)
        #expect(setup.problem == NFLDraftWords.chooseATeam)
        setup.choose(team: "CHI")
        setup.choose(speed: "paced")
        let session = try #require(await setup.start())
        #expect(session.id == NFLDraftFixture.id)
        #expect(await api.calls.last == .create(NFLDraftStart(teams: ["CHI"], rounds: 2, speed: .paced)))
        setup.choose(team: "all")
        _ = await setup.start()
        #expect(await api.calls.last == .create(NFLDraftStart(teams: nil, rounds: 2, speed: .paced)))
    }

    @Test func theRoomRunsToThePickAndNamesTheTakenPlayers() async throws {
        let api = NFLDraftFixtureAPI()
        let room = try NFLDraftRoomViewModel(id: NFLDraftFixture.id, api: api, session: Self.started())
        #expect(room.verb == .runToYourPick)
        await room.advance()
        guard case let .room(model) = room.state else {
            Issue.record("no room")
            return
        }
        #expect(model.memberTurn && model.team == "CHI")
        #expect(model.headline == "Pick 6, your pick for CHI")
        #expect(model.capRoom == "$49.0M")
        #expect(model.needs.map(\.text) == ["IDL High", "EDGE Medium", "QB Low"])
        #expect(model.picks.first?.name == "Xavier Hightower" && model.picks.first?.overall == 5)
        #expect(model.picks.count == 5)
        #expect(model.offers.first?.head == "DAL offers")
        #expect(model.offers.first?.theyGive == ["2027 1st, DAL", "2028 2nd, DAL"])
        #expect(model.board.first { $0.position == "IDL" }?.need == "High")
        #expect(room.verb == .chooseFirst)
        room.choose("cfbd:9900005")
        #expect(room.verb == .draft(name: "Cole Easterly"))
        await room.draftChosen()
        #expect(await api.calls.last == .pick("cfbd:9900005"))
        #expect(room.chosen == nil)
        #expect(room.verb == .runToYourPick)
        await room.advance()
        #expect(room.verb == .grades)
    }

    @Test func anOfferIsAnsweredAndARefusalSaysWhy() async {
        let api = NFLDraftFixtureAPI()
        let room = NFLDraftRoomViewModel(id: NFLDraftFixture.id, api: api)
        await room.load()
        await room.answer(offer: NFLDraftFixture.offerID, accept: false)
        #expect(room.session?.pendingOffers.isEmpty == true)
        await api.fail(with: APIError.envelope(code: "conflict", message: "It is not your turn."))
        room.choose("cfbd:9900005")
        await room.draftChosen()
        #expect(room.problem == "It is not your turn.")
    }

    @Test func aRoomThatCannotBeReadSaysSo() async {
        let room = NFLDraftRoomViewModel(
            id: NFLDraftFixture.id, api: NFLDraftFixtureAPI(failure: URLError(.notConnectedToInternet))
        )
        await room.load()
        #expect(room.state == .failed(NFLDraftWords.unreachable))
    }

    @Test func theTradeSheetPreviewsEachChangeAndSendsOnlyALegalOffer() async throws {
        let session = try NFLDraftFixture.session(.sessionOnClock)
        let names = try NFLDraftNames().merged(with: Self.started().board)
        let api = NFLDraftFixtureAPI(preview: "over-cap")
        let trade = NFLDraftTradeViewModel(session: session, names: names, from: "CHI", api: api)
        #expect(trade.teams == ["TEN", "CLE", "NYG", "LV", "NYJ", "DAL", "KC"])
        #expect(trade.previewLines == [NFLDraftWords.chooseBothSides])
        #expect(trade.mine.map(\.label).prefix(2) == ["2027 1st, CHI", "2027 2nd, CHI"])
        await trade.choose(team: "KC")
        try await trade.toggle(give: #require(trade.mine.first?.id))
        try await trade.toggle(get: #require(trade.theirs.first?.id))
        #expect(trade.previewLines == ["Kansas City would be over the 2027 cap by $4.1M.", "Neutral balance +4.6"])
        #expect(!trade.canSend)
        #expect(await trade.send() == nil)
        let previews = await api.calls.filter {
            if case .preview = $0 {
                true
            } else {
                false
            }
        }
        #expect(previews.count == 1)
    }

    @Test func aDeclineCarriesItsReasonsAndTheCounterSendsInOneTap() async throws {
        let session = try NFLDraftFixture.session(.sessionOnClock)
        let api = NFLDraftFixtureAPI(preview: "legal", trade: "declined")
        let trade = NFLDraftTradeViewModel(session: session, names: NFLDraftNames(), from: "CHI", api: api)
        await trade.choose(team: "KC")
        try await trade.toggle(give: #require(trade.mine.first?.id))
        try await trade.toggle(get: #require(trade.theirs.first?.id))
        #expect(trade.previewLines == [NFLDraftWords.legal, "Neutral balance +4.6"])
        #expect(await trade.send() == nil)
        #expect(trade.answer?.accepted == false)
        #expect(!trade.canSend)
        #expect(trade.counter?.give == ["2027 1st, CHI", "2028 2nd, CHI"])
        _ = await trade.takeCounter()
        let counter = try NFLDraftFixture.trade("declined").counter?.value1
        #expect(try await api.calls.last == .propose(#require(counter)))
    }

    @Test func theGradesReadWithTheirParts() async throws {
        let names = try NFLDraftNames().merged(with: Self.started().board)
        let results = NFLDraftResultsViewModel(id: NFLDraftFixture.id, names: names, api: NFLDraftFixtureAPI())
        await results.load()
        guard case let .grades(teams) = results.state, let grade = teams.first else {
            Issue.record("no grades")
            return
        }
        #expect(grade.letter == "A-")
        #expect(grade.percentile == "Better than 89 of 100 computer drafts of CHI")
        #expect(grade.parts.map(\.value) == ["+4.4", "+6.4", "\u{2212}2.6", "+21.7", "\u{2212}$2.6M"])
        #expect(grade.picks.first?.name == "Cole Easterly")
        #expect(grade.picks.map(\.letter) == ["A", "B+", "C"])
        #expect(grade.trades.first?.gave == ["2027 1st, CHI", "2028 2nd, CHI"])
    }

    @Test func gradesAskedTooSoonSayWhen() async {
        let api = NFLDraftFixtureAPI(failure: APIError.envelope(code: "conflict", message: "Not yet"))
        let results = NFLDraftResultsViewModel(id: NFLDraftFixture.id, names: NFLDraftNames(), api: api)
        await results.load()
        #expect(results.state == .failed(NFLDraftWords.gradesNotYet))
    }

    @Test func theOrderSaysWhatSetEachPlace() throws {
        let model = try NFLDraftOrderModel(order: NFLDraftFixture.order())
        #expect(model.title == "2027 draft order")
        #expect(model.status == NFLDraftWords.notFinal)
        #expect(model.rows[1].note == "Tie broken by strength of schedule")
        #expect(model.rows[14].team == "CHI" && model.rows[14].from == "DAL")
        #expect(model.fallbacks == ["Long snapper values use contracts only this week"])
    }

    @Test func capRoomReadsInMillions() {
        #expect(NFLDraftWords.millions(81_000_000) == "$81.0M")
        #expect(NFLDraftWords.millions(-3_000_000) == "\u{2212}$3.0M")
        #expect(NFLDraftWords.signedMillions(2_600_000) == "+$2.6M")
    }
}
