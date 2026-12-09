import CommishAPI
import Foundation
import Observation

/// The NFL draft's door (the web's NFL_DRAFT flag, read where the app can read it): open once the API
/// answers the order, which it does only when the draft is open and a pack has loaded (501 until the
/// engine lands, 503 before a pack). Closed on any other answer, so nothing shows until then.
@MainActor
@Observable
public final class NFLDraftGate {
    public private(set) var open = false
    private let api: any NFLDraftAPI

    public init(api: any NFLDraftAPI) {
        self.api = api
    }

    public func load() async {
        open = await (try? api.nflDraftOrder()) != nil
    }
}

/// A chip on the setup: its words, the value it chooses, and whether it is chosen.
public struct NFLDraftChip: Sendable, Equatable, Identifiable {
    public let label: String
    public let value: String
    public let pressed: Bool
    public var id: String {
        value
    }

    public init(label: String, value: String, pressed: Bool) {
        self.label = label
        self.value = value
        self.pressed = pressed
    }
}

/// The setup (/nfl-draft): the teams the member runs (any number, or all 32), the rounds, whether the
/// computer's picks come at once or one at a time, and the one verb that starts the draft; under it the
/// account's saved drafts. The teams and rounds are the current order's.
@MainActor
@Observable
public final class NFLDraftSetupViewModel {
    public private(set) var order: NFLDraftOrder?
    public private(set) var saved: [NFLDraftSession] = []
    public private(set) var teams: Set<String> = []
    public private(set) var all = false
    public private(set) var rounds = 7
    public private(set) var speed = NFLDraftStart.Speed.instant
    public private(set) var busy = false
    public private(set) var problem: String?
    private let api: any NFLDraftAPI
    private let onSignedOut: @MainActor () -> Void

    public init(api: any NFLDraftAPI, onSignedOut: @escaping @MainActor () -> Void = {}) {
        self.api = api
        self.onSignedOut = onSignedOut
    }

    /// The order, then the saved drafts; a signed-out reader has none and sees none.
    public func load() async {
        do {
            let read = try await api.nflDraftOrder()
            order = read
            rounds = min(rounds, Self.rounds(in: read))
        } catch {
            problem = NFLDraftRoomViewModel.sentence(for: error)
        }
        saved = await (try? api.nflDrafts()) ?? []
    }

    static func rounds(in order: NFLDraftOrder) -> Int {
        order.picks.map(\.round).max() ?? 1
    }

    /// The order's teams by their codes, alphabetical, with All 32 last.
    public var teamChips: [NFLDraftChip] {
        let codes = Set(order?.picks.flatMap { [$0.originalTeam, $0.ownerTeam] } ?? []).sorted()
        return codes.map { NFLDraftChip(label: $0, value: $0, pressed: !all && teams.contains($0)) }
            + [NFLDraftChip(label: NFLDraftWords.allTeams, value: Self.allValue, pressed: all)]
    }

    public var roundChips: [NFLDraftChip] {
        (1 ... (order.map(Self.rounds) ?? 7)).map {
            NFLDraftChip(label: String($0), value: String($0), pressed: $0 == rounds)
        }
    }

    public var speedChips: [NFLDraftChip] {
        [(NFLDraftStart.Speed.instant, NFLDraftWords.instant), (.paced, NFLDraftWords.paced)].map {
            NFLDraftChip(label: $0.1, value: $0.0.rawValue, pressed: $0.0 == speed)
        }
    }

    static let allValue = "all"

    public func choose(team: String) {
        if team == Self.allValue {
            all.toggle()
            return
        }
        all = false
        teams = teams.symmetricDifference([team])
    }

    public func choose(rounds raw: String) {
        Int(raw).map { rounds = $0 }
    }

    public func choose(speed raw: String) {
        NFLDraftStart.Speed(rawValue: raw).map { speed = $0 }
    }

    public var canStart: Bool {
        (all || !teams.isEmpty) && !busy
    }

    /// The saved drafts as their rows read: the teams, the rounds, where each stands.
    public var savedRows: [(id: String, line: String)] {
        saved.map {
            ($0.id, NFLDraftWords.savedLine(
                teams: $0.memberTeams, rounds: $0.rounds, at: $0.done ? nil : $0.onClock?.value1.overall
            ))
        }
    }

    /// Starts the draft: the new session, nil when it did not start (the problem says why).
    public func start() async -> NFLDraftSession? {
        guard canStart else {
            problem = busy ? nil : NFLDraftWords.chooseATeam
            return nil
        }
        busy = true
        problem = nil
        defer { busy = false }
        do {
            return try await api.createNFLDraft(
                NFLDraftStart(teams: all ? nil : teams.sorted(), rounds: rounds, speed: speed)
            )
        } catch where APIError.signsOut(error) {
            onSignedOut()
        } catch {
            problem = NFLDraftRoomViewModel.sentence(for: error)
        }
        return nil
    }
}
