import CommishAPI
@testable import CommishCore
import Foundation
import RunFixtures
import Testing

/// The NFL draft's view models over the API's recorded draft (shared/fixtures/nfl-draft/api: the member
/// runs Tennessee and Chicago, 8 teams, 2 rounds): the door opens only once the order answers, the setup
/// sends what was chosen, the room drafts, runs to the next pick and names every pick from the session,
/// an offer reads from the member's side, the trade sheet offers both teams' picks and veterans with
/// their cap hits and dead money, previews each change and sends only a legal offer, and the grades read.
@MainActor
struct NFLDraftViewModelTests {
    static func started() throws -> NFLDraftSession {
        try NFLDraftFixture.session("session-create")
    }

    static func model(_ room: NFLDraftRoomViewModel) throws -> NFLDraftRoomModel {
        guard case let .room(model) = room.state else {
            throw APIError.emptyEnvelope
        }
        return model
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
        #expect(setup.savedRows.map(\.line) == ["TEN CHI, 2 rounds, done", "TEN CHI, 2 rounds, at pick 1"])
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

    @Test func theRoomDraftsAndRunsToTheNextPick() async throws {
        let api = NFLDraftFixtureAPI()
        let room = try NFLDraftRoomViewModel(id: NFLDraftFixture.id, api: api, session: Self.started())
        var model = try Self.model(room)
        #expect(model.memberTurn && model.team == "TEN")
        #expect(model.headline == "Pick 1, your pick for TEN")
        #expect(model.capRoom == "$69.4M")
        #expect(model.needs.map(\.text) == ["QB High", "OT High", "CB Medium", "WR Low"])
        #expect(model.board.first { $0.position == "OT" }?.need == "High")
        #expect(room.verb == .chooseFirst)
        room.choose("cfbd:9900001")
        #expect(room.verb == .draft(name: "Trent Abernathy"))
        await room.draftChosen()
        #expect(await api.calls.last == .pick("cfbd:9900001"))
        #expect(room.chosen == nil)
        #expect(room.verb == .runToYourPick)
        await room.advance()
        model = try Self.model(room)
        #expect(model.headline == "Pick 6, your pick for CHI")
        #expect(model.picks.count == 5)
        #expect(model.picks.first?.name == "Cole Easterly" && model.picks.first?.position == "IDL")
        #expect(model.picks.last?.name == "Trent Abernathy" && model.picks.last?.mine == true)
    }

    @Test func picksLeftAreCountedFromTheSessionsOrder() throws {
        let late = try NFLDraftFixture.step("pick-6").session
        let room = NFLDraftRoomViewModel(id: NFLDraftFixture.id, api: NFLDraftFixtureAPI(), session: late)
        #expect(NFLDraftAssets.picksLeft(by: "CHI", in: late) == 0)
        #expect(room.verb == .runToTheEnd)
        let early = try Self.started()
        #expect(NFLDraftAssets.picksLeft(by: "CHI", in: early) == 3)
        let done = try NFLDraftFixture.step("advance-7").session
        #expect(NFLDraftRoomViewModel(id: NFLDraftFixture.id, api: NFLDraftFixtureAPI(), session: done).verb == .grades)
    }

    @Test func aComputersOfferReadsFromTheMembersSide() throws {
        let model = try NFLDraftRoomModel(session: Self.started())
        let offer = try #require(model.offers.first)
        #expect(offer.head == "NYG offers")
        #expect(offer.theyGive == ["2027 1st, NYG, No. 3", "2029 2nd, NYG"])
        #expect(offer.theyGet == ["2027 1st, TEN, No. 1"])
        #expect(offer.reasons.first == "New York Giants wants to move up to No. 1 for Devin Blackwood")
    }

    @Test func anOfferIsAnsweredAndARefusalSaysWhy() async throws {
        let api = NFLDraftFixtureAPI()
        let room = try NFLDraftRoomViewModel(id: NFLDraftFixture.id, api: api, session: Self.started())
        await room.answer(offer: NFLDraftFixture.offerID, accept: false)
        #expect(room.session?.pendingOffers.isEmpty == true)
        #expect(await api.calls.last == .answer(offer: "o1", accept: false))
        await api.fail(with: APIError.envelope(code: "conflict", message: "That prospect is not on the board"))
        room.choose("cfbd:9900001")
        await room.draftChosen()
        #expect(room.problem == "That prospect is not on the board")
    }

    @Test func aRoomThatCannotBeReadSaysSo() async {
        let room = NFLDraftRoomViewModel(
            id: NFLDraftFixture.id, api: NFLDraftFixtureAPI(failure: URLError(.notConnectedToInternet))
        )
        await room.load()
        #expect(room.state == .failed(NFLDraftWords.unreachable))
    }

    @Test func aPickThisDraftIsNumberedFromTheSessionsOrder() throws {
        let names = try NFLDraftNames(session: Self.started())
        let traded = NFLDraftAsset(
            kind: .init(value1: .pick), season: 2027, round: 2, originalTeam: "DAL", compSeq: 0
        )
        #expect(names.label(traded, draftYear: 2027) == "2027 2nd, DAL, No. 15")
        let later = NFLDraftAsset(kind: .init(value1: .pick), season: 2028, round: 1, originalTeam: "DAL", compSeq: 0)
        #expect(names.label(later, draftYear: 2027) == "2028 1st, DAL")
        #expect(names.name("prospect:cfbd:9900002") == "Devin Blackwood")
    }

    @Test func theTradeSheetOffersBothTeamsPicksAndVeterans() async throws {
        let api = NFLDraftFixtureAPI(preview: "trade-preview-illegal")
        let trade = try NFLDraftTradeViewModel(session: NFLDraftFixture.session("session"), from: "CHI", api: api)
        await trade.load()
        #expect(trade.teams == ["CLE", "NYG", "LV", "NYJ", "DAL", "KC"])
        #expect(trade.previewLines == [NFLDraftWords.chooseBothSides])
        let mine = try #require(trade.mine)
        #expect(mine.capRoom == "Cap room 2027 $42.5M")
        #expect(mine.picks.map(\.label).prefix(2) == ["2027 1st, CHI, No. 6", "2027 2nd, CHI, No. 14"])
        #expect(mine.players.first?.label == "Rafael Ashdown")
        #expect(mine.players.first?.lines == [
            "QB, 25", "Cap hit 2027 $15.0M, 2028 $15.0M, 2029 $15.0M", "$18.0M dead money if traded",
        ])
        await trade.choose(team: "DAL")
        let theirs = try #require(trade.theirs)
        let grail = try #require(theirs.players.first { $0.label == "Beaumont Grail" })
        #expect(grail.lines[1] == "Cap hit 2027 $55.0M, 2028 $55.0M, 2029 $55.0M, 2030 $55.0M, 2031 $15.0M")
        #expect(grail.lines[2] == "$75.0M dead money if traded")
        try await trade.toggle(give: #require(mine.picks.first?.id))
        try await trade.toggle(get: #require(theirs.picks.first?.id))
        #expect(trade.previewLines == ["Pick 1 has already been made", "Neutral balance \u{2212}18.3"])
        #expect(!trade.canSend)
        #expect(await trade.send() == nil)
        let calls = await api.calls
        #expect(calls.contains(.team("CHI")) && calls.contains(.team("DAL")))
        #expect(calls.count {
            if case .preview = $0 {
                true
            } else {
                false
            }
        } == 1)
    }

    @Test func playersAreTradedByTheirIDAndTheCounterSendsInOneTap() async throws {
        let api = NFLDraftFixtureAPI()
        let trade = try NFLDraftTradeViewModel(session: NFLDraftFixture.session("session"), from: "CHI", api: api)
        await trade.load()
        await trade.choose(team: "DAL")
        await trade.toggle(give: "player:00-0099018")
        await trade.toggle(get: "player:00-0099021")
        #expect(trade.offer?.give.map(\.playerId) == ["00-0099018"])
        #expect(trade.offer?.get.map(\.playerId) == ["00-0099021"])
        #expect(trade.previewLines == [NFLDraftWords.legal, "Neutral balance +10.8"])
        #expect(await trade.send() == nil)
        #expect(trade.answer?.accepted == false)
        #expect(!trade.canSend)
        #expect(trade.counter?.give == ["2028 2nd, CHI", "2029 2nd, CHI"])
        #expect(trade.counter?.get == ["2028 1st, DAL"])
        _ = await trade.takeCounter()
        let counter = try NFLDraftFixture.trade("trade-declined").counter?.value1
        #expect(try await api.calls.last == .propose(#require(counter)))
    }

    @Test func aTeamSheetThatCannotBeReadSaysWhy() async throws {
        let api = NFLDraftFixtureAPI()
        let trade = try NFLDraftTradeViewModel(session: NFLDraftFixture.session("session"), from: "CHI", api: api)
        await trade.choose(team: "SEA")
        #expect(trade.theirs == nil)
        #expect(trade.problem == "Nothing here by that id")
    }

    @Test func theGradesNameEachPickFromTheSession() async throws {
        let done = try NFLDraftFixture.step("advance-7").session
        let results = NFLDraftResultsViewModel(session: done, api: NFLDraftFixtureAPI())
        await results.load()
        guard case let .grades(teams) = results.state, teams.count == 2 else {
            Issue.record("no grades")
            return
        }
        #expect(teams[0].letter == "B-")
        #expect(teams[0].percentile == "Better than 56 of 100 computer drafts of TEN")
        #expect(teams[0].parts.map(\.value) == ["+86.0", "+0.0", "+0.0", "+57.8", "+$0.0M"])
        let chicago = teams[1]
        #expect(chicago.picks.map(\.name) == ["Keon Fairbanks", "Malik Northcutt", "Garrett Okonkwo-Hale"])
        #expect(chicago.picks.map(\.letter) == ["A+", "D-", "A+"])
        #expect(chicago.trades.first?.gave == ["2028 2nd, CHI", "2029 2nd, CHI"])
        #expect(chicago.trades.first?.got == ["2028 1st, DAL"])
    }

    @Test func gradesAskedTooSoonSayWhen() async throws {
        let api = NFLDraftFixtureAPI(failure: APIError.envelope(code: "conflict", message: "Not yet"))
        let results = try NFLDraftResultsViewModel(session: Self.started(), api: api)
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

    @Test func capReadsInMillions() {
        #expect(NFLDraftWords.millions(81_000_000) == "$81.0M")
        #expect(NFLDraftWords.millions(-3_000_000) == "\u{2212}$3.0M")
        #expect(NFLDraftWords.signedMillions(2_600_000) == "+$2.6M")
        #expect(NFLDraftWords.capHits([(2027, 0), (2028, 0)]) == NFLDraftWords.noCapHit)
        #expect(NFLDraftWords.playerLine(position: "WR", age: 27.5) == "WR, 27")
        #expect(NFLDraftWords.playerLine(position: "WR", age: nil) == "WR")
    }
}
