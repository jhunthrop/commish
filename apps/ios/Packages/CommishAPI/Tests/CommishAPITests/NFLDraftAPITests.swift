import CommishAPI
import Foundation
import HTTPTypes
import OpenAPIRuntime
import RunFixtures
import Testing

/// The NFL mock draft's eleven calls through the generated client: each sends its method, path and body as
/// contracts §3 writes them (shared/fixtures/nfl-draft/api/index.json), and reads the API's recorded
/// answer; a refusal throws the API's own sentence.
struct NFLDraftAPITests {
    private static let base = URL(string: "http://localhost:8080")!
    private static let id = NFLDraftFixture.id

    private static func recording(_ file: String, _ status: HTTPResponse.Status = .ok) throws -> RecordingTransport {
        try RecordingTransport(status: status, body: NFLDraftFixture.data(file))
    }

    private static func client(_ transport: some ClientTransport) -> APIClient {
        APIClient(client: Client(
            serverURL: base, configuration: Configuration(dateTranscoder: APIDateTranscoder()), transport: transport
        ))
    }

    private static func posted(_ transport: RecordingTransport) async throws -> [String: Any] {
        let data = try #require(await transport.sent.first?.body)
        return try #require(JSONSerialization.jsonObject(with: data) as? [String: Any])
    }

    private static let offer = NFLDraftOffer(
        withTeam: "DAL", fromTeam: "CHI",
        give: [.init(kind: .init(value1: .pick), season: 2028, round: 2, originalTeam: "CHI", compSeq: 0)],
        get: [.init(kind: .init(value1: .pick), season: 2028, round: 1, originalTeam: "DAL", compSeq: 0)]
    )

    @Test func theOrderIsReadWithItsFallbacks() async throws {
        let transport = try Self.recording("order")
        let order = try await Self.client(transport).nflDraftOrder()
        #expect(order.picks.count == 16)
        #expect(order.picks[14].ownerTeam == "CHI" && order.picks[14].originalTeam == "DAL")
        #expect(order.fallbacks.first?.label == "Long snapper values use contracts only this week")
        #expect(await transport.sent.first?.path == "/nfl-draft/order")
    }

    @Test func aDraftStartsForTheMembersTeams() async throws {
        let transport = try Self.recording("session-create", .created)
        let session = try await Self.client(transport)
            .createNFLDraft(NFLDraftStart(teams: ["TEN", "CHI"], rounds: 2, speed: .paced))
        #expect(session.id == Self.id)
        #expect(session.board.count == 60)
        #expect(session.seasons == [2027, 2028, 2029, 2030, 2031])
        #expect(session.order.count == 16 && session.order[5].ownerTeam == "CHI")
        let body = try await Self.posted(transport)
        #expect(body["teams"] as? [String] == ["TEN", "CHI"])
        #expect(body["rounds"] as? Int == 2)
        #expect(body["speed"] as? String == "paced")
    }

    @Test func allThirtyTwoIsSentAsAll() async throws {
        let transport = try Self.recording("session-create-signed-out-all", .created)
        let session = try await Self.client(transport)
            .createNFLDraft(NFLDraftStart(teams: nil, rounds: 1, speed: .instant))
        #expect(session.memberTeams.count == 8)
        let body = try await Self.posted(transport)
        #expect(body["teams"] as? String == "all")
        #expect(body["speed"] as? String == "instant")
    }

    @Test func theSavedDraftsAndOneDraftAreRead() async throws {
        let list = try Self.recording("sessions")
        #expect(try await Self.client(list).nflDrafts().count == 2)
        let one = try Self.recording("session")
        let session = try await Self.client(one).nflDraft(id: Self.id)
        #expect(session.onClock?.value1.isMember == true && session.onClock?.value1.team == "CHI")
        #expect(session.picks.first?.name == "Trent Abernathy" && session.picks.first?.position.value1 == .s)
        #expect(await one.sent.first?.path == "/nfl-draft/sessions/\(Self.id)")
    }

    @Test func advancingSaysHowFar() async throws {
        let transport = try Self.recording("advance-to-member")
        let step = try await Self.client(transport).advanceNFLDraft(id: Self.id, toMember: true)
        #expect(step.events.count == 3)
        #expect(step.session.onClock?.value1.overall == 6)
        #expect(try await Self.posted(transport)["until"] as? String == "member")
        #expect(await transport.sent.first?.path == "/nfl-draft/sessions/\(Self.id)/advance")
    }

    @Test func aPickPostsItsProspect() async throws {
        let transport = try Self.recording("pick-first")
        let step = try await Self.client(transport).pickNFLDraft(id: Self.id, prospect: "cfbd:9900001")
        #expect(step.session.onClock?.value1.team == "CLE")
        #expect(try await Self.posted(transport)["prospect_id"] as? String == "cfbd:9900001")
    }

    @Test func aTakenProspectThrowsTheAPIsSentence() async throws {
        let transport = try Self.recording("pick-taken", .conflict)
        await #expect(throws: APIError.envelope(code: "conflict", message: "That prospect is not on the board")) {
            try await Self.client(transport).pickNFLDraft(id: Self.id, prospect: "cfbd:9900001")
        }
    }

    @Test func aPreviewAndAProposalPostTheOffer() async throws {
        let preview = try Self.recording("trade-preview-illegal")
        let read = try await Self.client(preview).previewNFLDraftTrade(id: Self.id, offer: Self.offer)
        #expect(!read.legal && read.problems.first?.code.value1 == .pickUsed)
        #expect(await preview.sent.first?.path == "/nfl-draft/sessions/\(Self.id)/trades/preview")
        let body = try await Self.posted(preview)
        #expect(body["with_team"] as? String == "DAL" && body["from_team"] as? String == "CHI")
        let proposal = try Self.recording("trade-declined")
        let answer = try await Self.client(proposal).proposeNFLDraftTrade(id: Self.id, offer: Self.offer)
        #expect(!answer.accepted && answer.counter?.value1.give.count == 2)
        #expect(await proposal.sent.first?.path == "/nfl-draft/sessions/\(Self.id)/trades")
    }

    @Test func anOfferIsAnsweredByItsID() async throws {
        let transport = try Self.recording("offer-declined")
        let session = try await Self.client(transport)
            .answerNFLDraftOffer(id: Self.id, offer: NFLDraftFixture.offerID, accept: false)
        #expect(session.pendingOffers.isEmpty)
        #expect(await transport.sent.first?.path == "/nfl-draft/sessions/\(Self.id)/offers/\(NFLDraftFixture.offerID)")
        #expect(try await Self.posted(transport)["accept"] as? Bool == false)
    }

    @Test func theGradesReadEveryLetter() async throws {
        let transport = try Self.recording("grades")
        let grades = try await Self.client(transport).nflDraftGrades(id: Self.id)
        #expect(grades.teams.first?.letter.value1 == .bMinus)
        #expect(grades.teams.first?.picks.map(\.letter.value1) == [.f, .aMinus])
    }

    @Test func aDraftNotOpenIsAnUndocumentedStatus() async throws {
        let transport = RecordingTransport(status: .notImplemented, body: Data("{}".utf8))
        await #expect(throws: APIError.status(501)) {
            try await Self.client(transport).nflDraftOrder()
        }
    }

    @Test func aTeamSheetCarriesItsRosterCapBySeason() async throws {
        let transport = try Self.recording("team-DAL")
        let sheet = try await Self.client(transport).nflDraftTeam(id: Self.id, team: "DAL")
        #expect(sheet.team == "DAL" && sheet.roster.count == 3)
        let grail = try #require(sheet.roster.first { $0.name == "Beaumont Grail" })
        #expect(grail.capBySeason == [55_000_000, 55_000_000, 55_000_000, 55_000_000, 15_000_000])
        #expect(grail.proratedBonusRemaining == 75_000_000)
        #expect(sheet.picks.first?.overall == 7)
        #expect(await transport.sent.first?.path == "/nfl-draft/sessions/\(Self.id)/teams/DAL")
    }

    @Test func aTeamOutsideThePackIsNotFound() async throws {
        let transport = try Self.recording("team-not-in-pack", .notFound)
        await #expect(throws: APIError.envelope(code: "not_found", message: "Nothing here by that id")) {
            try await Self.client(transport).nflDraftTeam(id: Self.id, team: "SEA")
        }
    }
}
