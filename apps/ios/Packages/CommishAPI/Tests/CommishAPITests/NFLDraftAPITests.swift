import CommishAPI
import Foundation
import HTTPTypes
import OpenAPIRuntime
import RunFixtures
import Testing

/// The NFL mock draft's ten calls through the generated client: each sends its method, path and body as
/// contracts §3 writes them, and reads its answer from the fixture draft; a refusal throws the API's
/// own sentence.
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
        withTeam: "KC", fromTeam: "CHI",
        give: [.init(kind: .init(value1: .pick), season: 2027, round: 1, originalTeam: "CHI", compSeq: 0)],
        get: [.init(kind: .init(value1: .pick), season: 2027, round: 1, originalTeam: "KC", compSeq: 0)]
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
        let transport = try Self.recording("create", .created)
        let session = try await Self.client(transport)
            .createNFLDraft(NFLDraftStart(teams: ["CHI"], rounds: 2, speed: .instant))
        #expect(session.id == Self.id)
        #expect(session.board.count == 60)
        let body = try await Self.posted(transport)
        #expect(body["teams"] as? [String] == ["CHI"])
        #expect(body["rounds"] as? Int == 2)
        #expect(body["speed"] as? String == "instant")
    }

    @Test func allThirtyTwoIsSentAsAll() async throws {
        let transport = try Self.recording("create", .created)
        _ = try await Self.client(transport).createNFLDraft(NFLDraftStart(teams: nil, rounds: 7, speed: .paced))
        let body = try await Self.posted(transport)
        #expect(body["teams"] as? String == "all")
        #expect(body["speed"] as? String == "paced")
    }

    @Test func theSavedDraftsAndOneDraftAreRead() async throws {
        let list = try Self.recording("sessions")
        #expect(try await Self.client(list).nflDrafts().count == 2)
        let one = try Self.recording("session-on-clock")
        let session = try await Self.client(one).nflDraft(id: Self.id)
        #expect(session.onClock?.value1.isMember == true)
        #expect(session.pendingOffers.first?.offerId == NFLDraftFixture.offerID)
        #expect(await one.sent.first?.path == "/nfl-draft/sessions/\(Self.id)")
    }

    @Test func advancingSaysHowFar() async throws {
        let transport = try Self.recording("advance-member")
        let step = try await Self.client(transport).advanceNFLDraft(id: Self.id, toMember: true)
        #expect(step.events.count == 6)
        #expect(step.events.last?.kind.value1 == .offer)
        #expect(try await Self.posted(transport)["until"] as? String == "member")
        #expect(await transport.sent.first?.path == "/nfl-draft/sessions/\(Self.id)/advance")
    }

    @Test func aPickPostsItsProspect() async throws {
        let transport = try Self.recording("pick")
        let step = try await Self.client(transport).pickNFLDraft(id: Self.id, prospect: "cfbd:9900005")
        #expect(step.session.onClock?.value1.team == "DAL")
        #expect(try await Self.posted(transport)["prospect_id"] as? String == "cfbd:9900005")
    }

    @Test func aPickOutOfTurnThrowsTheAPIsSentence() async throws {
        let transport = try Self.recording("not-your-turn", .conflict)
        await #expect(throws: APIError.envelope(code: "conflict", message: "It is not your turn.")) {
            try await Self.client(transport).pickNFLDraft(id: Self.id, prospect: "cfbd:9900005")
        }
    }

    @Test func aPreviewAndAProposalPostTheOffer() async throws {
        let preview = try Self.recording("preview-over-cap")
        let read = try await Self.client(preview).previewNFLDraftTrade(id: Self.id, offer: Self.offer)
        #expect(!read.legal && read.problems.first?.code.value1 == .overCap)
        #expect(await preview.sent.first?.path == "/nfl-draft/sessions/\(Self.id)/trades/preview")
        let body = try await Self.posted(preview)
        #expect(body["with_team"] as? String == "KC" && body["from_team"] as? String == "CHI")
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
        #expect(grades.teams.first?.letter.value1 == .aMinus)
        #expect(grades.teams.first?.picks.map(\.letter.value1) == [.a, .bPlus, .c])
    }

    @Test func aDraftNotOpenIsAnUndocumentedStatus() async throws {
        let transport = try Self.recording("not-open", .notImplemented)
        await #expect(throws: APIError.status(501)) {
            try await Self.client(transport).nflDraftOrder()
        }
    }
}
