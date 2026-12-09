import CommishAPI
import Foundation

/// The NFL mock draft's recorded answers (shared/fixtures/nfl-draft/api, Lane 313's recorder; its
/// index.json names each file's method, path, body and status), every one the API's envelope: a draft
/// over pack-small (8 teams, 2 rounds) with the member running Tennessee and Chicago.
public enum NFLDraftFixture {
    /// The draft's id in every answer but the second draft's.
    public static let id = "6e000000-0000-4000-8000-000000000001"
    /// The teams the member runs, and the one most screens are drawn for.
    public static let members = ["TEN", "CHI"]
    public static let member = "CHI"
    /// The Giants' offer to move up to 1, pending when the draft starts.
    public static let offerID = "o1"

    static let folder = RunFixture.fixtures.appendingPathComponent("nfl-draft/api")

    public static func data(_ file: String) throws -> Data {
        try Data(contentsOf: folder.appendingPathComponent("\(file).json"))
    }

    /// A file whose payload is the draft itself: `session-create`, `session`, `session-before-pick`.
    public static func session(_ file: String) throws -> NFLDraftSession {
        try APIDecoding.envelopeData(NFLDraftSession.self, from: data(file))
    }

    /// A file whose payload is a step: `pick-first`, `advance-to-member`, `advance-7` (the draft done).
    public static func step(_ file: String) throws -> NFLDraftStep {
        try APIDecoding.envelopeData(NFLDraftStep.self, from: data(file))
    }

    public static func order() throws -> NFLDraftOrder {
        try APIDecoding.envelopeData(NFLDraftOrder.self, from: data("order"))
    }

    public static func sessions() throws -> [NFLDraftSession] {
        try APIDecoding.envelopeData([NFLDraftSession].self, from: data("sessions"))
    }

    /// `offer-declined` or `offer-accepted`: the draft with nothing pending.
    public static func offerAnswered(_ file: String) throws -> NFLDraftSession {
        try APIDecoding.envelopeData(Components.Schemas.NFLDraftSessionResult.self, from: data(file)).session
    }

    /// `trade-preview`, `trade-preview-illegal` or `trade-preview-players`.
    public static func preview(_ file: String) throws -> NFLDraftTradePreview {
        try APIDecoding.envelopeData(NFLDraftTradePreview.self, from: data(file))
    }

    /// `trade-accepted`, or `trade-declined` with its reasons and a counter.
    public static func trade(_ file: String) throws -> NFLDraftTradeAnswer {
        try APIDecoding.envelopeData(NFLDraftTradeAnswer.self, from: data(file))
    }

    /// A team's sheet: `TEN`, `CHI` or `DAL`; any other team throws the API's 404.
    public static func team(_ code: String) throws -> NFLDraftTeamSheet {
        let file = ["TEN", "CHI", "DAL"].contains(code) ? "team-\(code)" : "team-not-in-pack"
        return try APIDecoding.envelopeData(NFLDraftTeamSheet.self, from: data(file))
    }

    public static func grades() throws -> NFLDraftGrades {
        try APIDecoding.envelopeData(NFLDraftGrades.self, from: data("grades"))
    }
}

/// The NFL draft's calls answered from the recorded draft, for every package's tests, in the recorder's
/// own order: the draft starts with Tennessee on the clock, each pick and each run forward answers the
/// next recorded step, and a preview and a proposal answer the named files. Each call is kept in order,
/// so a test can say what the screen sent.
public actor NFLDraftFixtureAPI: NFLDraftAPI {
    public enum Call: Sendable, Equatable {
        case order
        case create(NFLDraftStart)
        case list
        case read(String)
        case advance(toMember: Bool)
        case pick(String)
        case preview(NFLDraftOffer)
        case propose(NFLDraftOffer)
        case answer(offer: String, accept: Bool)
        case grades
        case team(String)
    }

    /// The recorded picks in the order the recorder made them.
    private static let picks = ["pick-first", "pick-1", "pick-3", "pick-5", "pick-6"]
    /// The recorded run forward after each count of picks, to the member's turn.
    private static let advances = [
        "advance-member-on-clock",
        "advance-to-member",
        "advance-2",
        "advance-4",
        "advance-7",
    ]

    public private(set) var calls: [Call] = []
    /// The preview's file.
    private let preview: String
    /// The proposal's file.
    private let trade: String
    /// The draft a read answers.
    private let session: String
    /// Every call throws this instead, when set.
    private var failure: (any Error)?

    public init(
        session: String = "session",
        preview: String = "trade-preview",
        trade: String = "trade-declined",
        failure: (any Error)? = nil
    ) {
        self.session = session
        self.preview = preview
        self.trade = trade
        self.failure = failure
    }

    public func fail(with error: (any Error)?) {
        failure = error
    }

    private var picksMade: Int {
        calls.count {
            if case .pick = $0 {
                true
            } else {
                false
            }
        }
    }

    private func answer<T>(_ call: Call, _ read: () throws -> T) throws -> T {
        calls.append(call)
        if let failure {
            throw failure
        }
        return try read()
    }

    public func nflDraftOrder() async throws -> NFLDraftOrder {
        try answer(.order) { try NFLDraftFixture.order() }
    }

    public func createNFLDraft(_ start: NFLDraftStart) async throws -> NFLDraftSession {
        try answer(.create(start)) { try NFLDraftFixture.session("session-create") }
    }

    public func nflDrafts() async throws -> [NFLDraftSession] {
        try answer(.list) { try NFLDraftFixture.sessions() }
    }

    public func nflDraft(id: String) async throws -> NFLDraftSession {
        try answer(.read(id)) { try NFLDraftFixture.session(session) }
    }

    /// The member's run forward: one pick before any is made, else the next recorded run to his turn.
    public func advanceNFLDraft(id _: String, toMember: Bool) async throws -> NFLDraftStep {
        let made = picksMade
        let file = toMember ? Self.advances[min(made, Self.advances.count - 1)] : "advance-next"
        return try answer(.advance(toMember: toMember)) { try NFLDraftFixture.step(file) }
    }

    public func pickNFLDraft(id _: String, prospect: String) async throws -> NFLDraftStep {
        let file = Self.picks[min(picksMade, Self.picks.count - 1)]
        return try answer(.pick(prospect)) { try NFLDraftFixture.step(file) }
    }

    public func previewNFLDraftTrade(id _: String, offer: NFLDraftOffer) async throws -> NFLDraftTradePreview {
        try answer(.preview(offer)) { try NFLDraftFixture.preview(preview) }
    }

    public func proposeNFLDraftTrade(id _: String, offer: NFLDraftOffer) async throws -> NFLDraftTradeAnswer {
        try answer(.propose(offer)) { try NFLDraftFixture.trade(trade) }
    }

    public func answerNFLDraftOffer(id _: String, offer: String, accept: Bool) async throws -> NFLDraftSession {
        try answer(.answer(offer: offer, accept: accept)) {
            try NFLDraftFixture.offerAnswered(accept ? "offer-accepted" : "offer-declined")
        }
    }

    public func nflDraftGrades(id _: String) async throws -> NFLDraftGrades {
        try answer(.grades) { try NFLDraftFixture.grades() }
    }

    public func nflDraftTeam(id _: String, team: String) async throws -> NFLDraftTeamSheet {
        try answer(.team(team)) { try NFLDraftFixture.team(team) }
    }
}
