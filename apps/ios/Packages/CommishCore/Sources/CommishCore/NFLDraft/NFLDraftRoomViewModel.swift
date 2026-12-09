import CommishAPI
import Foundation
import Observation

/// The room's one verb at the foot, by where the draft stands.
public enum NFLDraftRoomVerb: Sendable, Equatable {
    /// Computer teams on the clock before the member's next pick.
    case runToYourPick
    /// The member has no pick left: the computer finishes the draft.
    case runToTheEnd
    /// The member on the clock with no player chosen yet: the verb waits, its reason beside it.
    case chooseFirst
    /// The member on the clock with a player chosen.
    case draft(name: String)
    case grades

    public var title: String {
        switch self {
        case .runToYourPick: NFLDraftWords.runToYourPick
        case .runToTheEnd: NFLDraftWords.runToTheEnd
        case .chooseFirst: NFLDraftWords.draftAPlayer
        case let .draft(name): NFLDraftWords.draft(name)
        case .grades: NFLDraftWords.seeGrades
        }
    }

    public var enabled: Bool {
        self != .chooseFirst
    }
}

/// The NFL draft room (/nfl-draft/[id]): reads the draft, runs the computer to the member's pick or one
/// pick, drafts the chosen player, answers a computer's offer and takes a trade's answer. Every write
/// answers the draft as it stands, and the room is rebuilt from it.
@MainActor
@Observable
public final class NFLDraftRoomViewModel {
    public enum State: Sendable, Equatable {
        case loading
        case room(NFLDraftRoomModel)
        case failed(String)
    }

    public let id: String
    public private(set) var session: NFLDraftSession?
    public private(set) var chosen: String?
    public private(set) var busy = false
    /// A write that did not go: the API's sentence, or the app's for no connection.
    public private(set) var problem: String?
    private var failure: String?
    private let api: any NFLDraftAPI
    private let onSignedOut: @MainActor () -> Void

    /// `session` is the draft as the setup started it, so the room draws at once with its whole board.
    public init(
        id: String, api: any NFLDraftAPI, session: NFLDraftSession? = nil,
        onSignedOut: @escaping @MainActor () -> Void = {}
    ) {
        self.id = id
        self.api = api
        self.session = session
        self.onSignedOut = onSignedOut
    }

    /// The players and pick numbers the draft as it stands names.
    public var names: NFLDraftNames {
        session.map(NFLDraftNames.init(session:)) ?? NFLDraftNames()
    }

    public var state: State {
        if let session {
            return .room(NFLDraftRoomModel(session: session))
        }
        return failure.map(State.failed) ?? .loading
    }

    public var verb: NFLDraftRoomVerb {
        guard case let .room(model) = state else {
            return .chooseFirst
        }
        if model.done {
            return .grades
        }
        if model.memberTurn {
            return chosen.map { .draft(name: names.name($0)) } ?? .chooseFirst
        }
        return model.memberPicksLeft ? .runToYourPick : .runToTheEnd
    }

    public func load() async {
        guard session == nil else {
            return
        }
        await write { try await self.api.nflDraft(id: self.id) }
    }

    /// A player on the board chosen, or let go by a second tap.
    public func choose(_ prospect: String) {
        chosen = chosen == prospect ? nil : prospect
    }

    /// The computer's picks to the member's next turn, or one pick.
    public func advance(toMember: Bool = true) async {
        await write { try await self.api.advanceNFLDraft(id: self.id, toMember: toMember).session }
    }

    /// The chosen player drafted for the team on the clock.
    public func draftChosen() async {
        guard let prospect = chosen else {
            return
        }
        await write { try await self.api.pickNFLDraft(id: self.id, prospect: prospect).session }
    }

    /// A computer team's offer accepted or declined.
    public func answer(offer: String, accept: Bool) async {
        await write { try await self.api.answerNFLDraftOffer(id: self.id, offer: offer, accept: accept) }
    }

    /// The draft a trade's answer carried.
    public func apply(_ session: NFLDraftSession) {
        show(session)
    }

    private func write(_ call: @escaping @MainActor () async throws -> NFLDraftSession) async {
        guard !busy else {
            return
        }
        busy = true
        problem = nil
        defer { busy = false }
        do {
            try await show(call())
        } catch where APIError.signsOut(error) {
            onSignedOut()
        } catch {
            let sentence = Self.sentence(for: error)
            if session == nil {
                failure = sentence
            } else {
                problem = sentence
            }
        }
    }

    private func show(_ next: NFLDraftSession) {
        if let chosen, !next.board.contains(where: { $0.prospectId == chosen }) {
            self.chosen = nil
        }
        session = next
    }

    /// The API's own sentence where it sent one, else the app's.
    nonisolated static func sentence(for error: any Error) -> String {
        switch error {
        case let APIError.envelope(_, message) where !message.isEmpty: message
        case APIError.status(501): NFLDraftWords.notOpen
        default: NFLDraftWords.unreachable
        }
    }
}
