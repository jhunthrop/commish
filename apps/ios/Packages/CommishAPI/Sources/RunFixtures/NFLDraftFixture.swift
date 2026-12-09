import CommishAPI
import Foundation

/// The NFL mock draft's answers, every one the API's envelope: a draft for Chicago over
/// shared/fixtures/nfl-draft/pack-small.json (8 teams, 2 rounds), shaped as contracts §3.
/// Interim: they sit in this package's Fixtures/nfl-draft until Lane 313 stage B records the API's own
/// under shared/fixtures/nfl-draft/api, when `folder` moves there and these files go.
public enum NFLDraftFixture {
    public enum Answer: String, CaseIterable, Sendable {
        /// POST /nfl-draft/sessions: the draft at pick 1, Tennessee on the clock.
        case create
        /// Run to the member's turn: five computer picks and Dallas's offer to move up.
        case advanceMember = "advance-member"
        /// GET /nfl-draft/sessions/{id} at pick 6, Chicago on the clock with Dallas's offer pending.
        case sessionOnClock = "session-on-clock"
        /// The member takes Cole Easterly at 6.
        case pick
        /// Run to the end: the draft done.
        case advanceDone = "advance-done"
        case sessionDone = "session-done"
    }

    /// The draft's id in every answer but the saved list's first.
    public static let id = "8f3c2a10-5b7e-4c1d-9a2f-0d6e4b8c7a21"
    /// The team the member runs.
    public static let member = "CHI"
    /// Dallas's offer to move up to 6.
    public static let offerID = "offer-dal-6"

    static let folder = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        .appendingPathComponent("../../Fixtures/nfl-draft").standardized

    public static func data(_ file: String) throws -> Data {
        try Data(contentsOf: folder.appendingPathComponent("\(file).json"))
    }

    public static func session(_ answer: Answer) throws -> NFLDraftSession {
        switch answer {
        case .advanceMember, .pick, .advanceDone: try step(answer).session
        default: try APIDecoding.envelopeData(NFLDraftSession.self, from: data(answer.rawValue))
        }
    }

    public static func step(_ answer: Answer) throws -> NFLDraftStep {
        try APIDecoding.envelopeData(NFLDraftStep.self, from: data(answer.rawValue))
    }

    public static func order() throws -> NFLDraftOrder {
        try APIDecoding.envelopeData(NFLDraftOrder.self, from: data("order"))
    }

    public static func sessions() throws -> [NFLDraftSession] {
        try APIDecoding.envelopeData([NFLDraftSession].self, from: data("sessions"))
    }

    /// The offer declined: the draft at 6 with nothing pending.
    public static func offerDeclined() throws -> NFLDraftSession {
        try APIDecoding.envelopeData(Components.Schemas.NFLDraftSessionResult.self, from: data("offer-declined"))
            .session
    }

    /// `legal` or `over-cap` (Kansas City over the 2027 cap).
    public static func preview(_ name: String) throws -> NFLDraftTradePreview {
        try APIDecoding.envelopeData(NFLDraftTradePreview.self, from: data("preview-\(name)"))
    }

    /// `accepted`, or `declined` with its reasons and a counter.
    public static func trade(_ name: String) throws -> NFLDraftTradeAnswer {
        try APIDecoding.envelopeData(NFLDraftTradeAnswer.self, from: data("trade-\(name)"))
    }

    public static func grades() throws -> NFLDraftGrades {
        try APIDecoding.envelopeData(NFLDraftGrades.self, from: data("grades"))
    }
}

/// The NFL draft's calls answered from the fixture draft, for every package's tests: the draft runs to
/// Chicago's pick at 6, the pick, and to the end; a preview and a proposal answer the named files. Each
/// call is kept in order, so a test can say what the screen sent.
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
    }

    public private(set) var calls: [Call] = []
    /// The preview's file, `legal` or `over-cap`.
    private let preview: String
    /// The proposal's file, `accepted` or `declined`.
    private let trade: String
    /// Every call throws this instead, when set.
    private var failure: (any Error)?

    public init(preview: String = "legal", trade: String = "declined", failure: (any Error)? = nil) {
        self.preview = preview
        self.trade = trade
        self.failure = failure
    }

    public func fail(with error: (any Error)?) {
        failure = error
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
        try answer(.create(start)) { try NFLDraftFixture.session(.create) }
    }

    public func nflDrafts() async throws -> [NFLDraftSession] {
        try answer(.list) { try NFLDraftFixture.sessions() }
    }

    public func nflDraft(id: String) async throws -> NFLDraftSession {
        try answer(.read(id)) { try NFLDraftFixture.session(.sessionOnClock) }
    }

    /// To the member's turn the first time (pick 6), to the end after his pick.
    public func advanceNFLDraft(id _: String, toMember: Bool) async throws -> NFLDraftStep {
        let picked = calls.contains {
            if case .pick = $0 {
                true
            } else {
                false
            }
        }
        return try answer(.advance(toMember: toMember)) {
            try NFLDraftFixture.step(picked ? .advanceDone : .advanceMember)
        }
    }

    public func pickNFLDraft(id _: String, prospect: String) async throws -> NFLDraftStep {
        try answer(.pick(prospect)) { try NFLDraftFixture.step(.pick) }
    }

    public func previewNFLDraftTrade(id _: String, offer: NFLDraftOffer) async throws -> NFLDraftTradePreview {
        try answer(.preview(offer)) { try NFLDraftFixture.preview(preview) }
    }

    public func proposeNFLDraftTrade(id _: String, offer: NFLDraftOffer) async throws -> NFLDraftTradeAnswer {
        try answer(.propose(offer)) { try NFLDraftFixture.trade(trade) }
    }

    public func answerNFLDraftOffer(id _: String, offer: String, accept: Bool) async throws -> NFLDraftSession {
        try answer(.answer(offer: offer, accept: accept)) { try NFLDraftFixture.offerDeclined() }
    }

    public func nflDraftGrades(id _: String) async throws -> NFLDraftGrades {
        try answer(.grades) { try NFLDraftFixture.grades() }
    }
}
