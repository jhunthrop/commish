import Foundation
import OpenAPIRuntime

public typealias NFLDraftOrder = Components.Schemas.NFLDraftOrder
public typealias NFLDraftSession = Components.Schemas.NFLDraftSession
public typealias NFLDraftStep = Components.Schemas.NFLDraftStep
public typealias NFLDraftOffer = Components.Schemas.NFLDraftOffer
public typealias NFLDraftAsset = Components.Schemas.NFLDraftAsset
public typealias NFLDraftReason = Components.Schemas.NFLDraftReason
public typealias NFLDraftTradePreview = Components.Schemas.NFLDraftTradePreview
public typealias NFLDraftTradeAnswer = Components.Schemas.NFLDraftTradeAnswer
public typealias NFLDraftGrades = Components.Schemas.NFLDraftGrades
public typealias NFLDraftProspect = Components.Schemas.NFLDraftProspect
public typealias NFLDraftTeamSheet = Components.Schemas.NFLDraftTeamSheet
public typealias NFLDraftRosterPlayer = Components.Schemas.NFLDraftRosterPlayer

/// What a draft is started for: the teams the member runs (nil for all 32), how many rounds, and
/// whether the computer's picks come at once or one at a time.
public struct NFLDraftStart: Sendable, Equatable {
    public enum Speed: String, Sendable, Equatable, CaseIterable {
        case instant
        case paced
    }

    public let teams: [String]?
    public let rounds: Int
    public let speed: Speed

    public init(teams: [String]?, rounds: Int, speed: Speed) {
        self.teams = teams
        self.rounds = rounds
        self.speed = speed
    }

    var body: Components.Schemas.NFLDraftSessionCreate {
        Components.Schemas.NFLDraftSessionCreate(
            teams: teams.map { .case1($0) } ?? .case2(.init(value1: .all)),
            rounds: rounds,
            speed: .init(value1: speed == .instant ? .instant : .paced)
        )
    }
}

/// The NFL mock draft's calls (contracts §3, api/internal/nfldraft): the order, a draft started, read,
/// run to the member's turn or one pick, a pick, a trade previewed and proposed, a computer's offer
/// answered, the saved drafts and the grades. Every write answers the draft as it stands after it.
/// The seam the view models' tests replace with a stub.
public protocol NFLDraftAPI: Sendable {
    /// GET /nfl-draft/order: the current pack's order. It answers only once the draft is open, so the
    /// app's door reads it as the flag.
    func nflDraftOrder() async throws -> NFLDraftOrder
    /// POST /nfl-draft/sessions.
    func createNFLDraft(_ start: NFLDraftStart) async throws -> NFLDraftSession
    /// GET /nfl-draft/sessions: the account's saved drafts, newest first (signed in only).
    func nflDrafts() async throws -> [NFLDraftSession]
    /// GET /nfl-draft/sessions/{id}.
    func nflDraft(id: String) async throws -> NFLDraftSession
    /// POST /nfl-draft/sessions/{id}/advance: to the member's next turn (`toMember`) or one pick.
    func advanceNFLDraft(id: String, toMember: Bool) async throws -> NFLDraftStep
    /// POST /nfl-draft/sessions/{id}/pick.
    func pickNFLDraft(id: String, prospect: String) async throws -> NFLDraftStep
    /// POST /nfl-draft/sessions/{id}/trades/preview: legality and the neutral balance, never a verdict.
    func previewNFLDraftTrade(id: String, offer: NFLDraftOffer) async throws -> NFLDraftTradePreview
    /// POST /nfl-draft/sessions/{id}/trades: the other team's answer, its reasons and any counter.
    func proposeNFLDraftTrade(id: String, offer: NFLDraftOffer) async throws -> NFLDraftTradeAnswer
    /// POST /nfl-draft/sessions/{id}/offers/{offer_id}: a computer's offer accepted or declined.
    func answerNFLDraftOffer(id: String, offer: String, accept: Bool) async throws -> NFLDraftSession
    /// GET /nfl-draft/sessions/{id}/grades: once the last member pick is made.
    func nflDraftGrades(id: String) async throws -> NFLDraftGrades
    /// GET /nfl-draft/sessions/{id}/teams/{team}: one team as the draft has it now, its cap by season,
    /// needs, picks and roster with each player's cap number by season. The trade sheet reads both sides.
    func nflDraftTeam(id: String, team: String) async throws -> NFLDraftTeamSheet
}

extension APIClient: NFLDraftAPI {
    public func nflDraftOrder() async throws -> NFLDraftOrder {
        switch try await Self.unwrapped({ try await client.nflDraftOrder() }) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data)
        case let .serviceUnavailable(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func createNFLDraft(_ start: NFLDraftStart) async throws -> NFLDraftSession {
        switch try await Self.unwrapped({ try await client.createNFLDraftSession(body: .json(start.body)) }) {
        case let .created(answer): return try Self.payload(answer.body.json.value2.data)
        case let .badRequest(answer): throw try Self.problem(answer.body.json)
        case let .unsupportedMediaType(answer): throw try Self.problem(answer.body.json)
        case let .tooManyRequests(answer): throw try Self.problem(answer.body.json)
        case let .serviceUnavailable(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func nflDrafts() async throws -> [NFLDraftSession] {
        switch try await Self.unwrapped({ try await client.listNFLDraftSessions() }) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data)
        case let .unauthorized(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func nflDraft(id: String) async throws -> NFLDraftSession {
        switch try await Self.unwrapped({ try await client.getNFLDraftSession(path: .init(id: id)) }) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data)
        case let .notFound(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func advanceNFLDraft(id: String, toMember: Bool) async throws -> NFLDraftStep {
        let body = Components.Schemas.NFLDraftAdvanceInput(until: .init(value1: toMember ? .member : .next))
        let call = { try await client.advanceNFLDraftSession(path: .init(id: id), body: .json(body)) }
        switch try await Self.unwrapped(call) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data)
        case let .badRequest(answer): throw try Self.problem(answer.body.json)
        case let .notFound(answer): throw try Self.problem(answer.body.json)
        case let .conflict(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func pickNFLDraft(id: String, prospect: String) async throws -> NFLDraftStep {
        let body = Components.Schemas.NFLDraftPickInput(prospectId: prospect)
        switch try await Self
            .unwrapped({ try await client.pickNFLDraftSession(path: .init(id: id), body: .json(body)) }) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data)
        case let .badRequest(answer): throw try Self.problem(answer.body.json)
        case let .notFound(answer): throw try Self.problem(answer.body.json)
        case let .conflict(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func previewNFLDraftTrade(id: String, offer: NFLDraftOffer) async throws -> NFLDraftTradePreview {
        switch try await Self
            .unwrapped({ try await client.previewNFLDraftTrade(path: .init(id: id), body: .json(offer)) }) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data)
        case let .badRequest(answer): throw try Self.problem(answer.body.json)
        case let .notFound(answer): throw try Self.problem(answer.body.json)
        case let .conflict(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func proposeNFLDraftTrade(id: String, offer: NFLDraftOffer) async throws -> NFLDraftTradeAnswer {
        switch try await Self
            .unwrapped({ try await client.proposeNFLDraftTrade(path: .init(id: id), body: .json(offer)) }) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data)
        case let .badRequest(answer): throw try Self.problem(answer.body.json)
        case let .notFound(answer): throw try Self.problem(answer.body.json)
        case let .conflict(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func answerNFLDraftOffer(id: String, offer: String, accept: Bool) async throws -> NFLDraftSession {
        let input = Operations.AnswerNFLDraftOffer.Input(
            path: .init(id: id, offerId: offer), body: .json(.init(accept: accept))
        )
        switch try await Self.unwrapped({ try await client.answerNFLDraftOffer(input) }) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data).session
        case let .badRequest(answer): throw try Self.problem(answer.body.json)
        case let .notFound(answer): throw try Self.problem(answer.body.json)
        case let .conflict(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func nflDraftGrades(id: String) async throws -> NFLDraftGrades {
        switch try await Self.unwrapped({ try await client.nflDraftGrades(path: .init(id: id)) }) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data)
        case let .notFound(answer): throw try Self.problem(answer.body.json)
        case let .conflict(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }

    public func nflDraftTeam(id: String, team: String) async throws -> NFLDraftTeamSheet {
        switch try await Self.unwrapped({ try await client.nflDraftTeamSheet(path: .init(id: id, team: team)) }) {
        case let .ok(answer): return try Self.payload(answer.body.json.value2.data)
        case let .notFound(answer): throw try Self.problem(answer.body.json)
        case let .undocumented(status, _): throw APIError.status(status)
        }
    }
}
