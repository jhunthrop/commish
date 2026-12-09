import CommishAPI
import Foundation
import Observation

/// The order page (/nfl-draft/order): each pick with its round, the team that holds it, the team it
/// came from when traded, and what set its place (a compensatory pick, a broken tie); the head says the
/// pack's version, whether the order is final and each piece running on a fallback.
public struct NFLDraftOrderModel: Sendable, Equatable {
    public struct Row: Sendable, Equatable, Identifiable {
        public let overall: Int
        public let round: Int
        public let team: String
        public let from: String?
        public let note: String?
        public var id: Int {
            overall
        }
    }

    public let title: String
    public let version: String
    public let status: String
    public let fallbacks: [String]
    public let rows: [Row]

    public init(order: NFLDraftOrder) {
        title = NFLDraftWords.orderTitle(order.draftYear)
        version = NFLDraftWords.version(order.version)
        status = order.final ? NFLDraftWords.final : NFLDraftWords.notFinal
        fallbacks = order.fallbacks.map(\.label)
        rows = order.picks.map { pick in
            Row(
                overall: pick.overall, round: pick.round, team: pick.ownerTeam,
                from: pick.originalTeam == pick.ownerTeam ? nil : pick.originalTeam,
                note: pick.comp ? NFLDraftWords.compPick : pick.tieBrokenBy.map(NFLDraftWords.tieBroken)
            )
        }
    }
}

/// The grades of each team the member ran (/nfl-draft/[id]/results): the letter and where it sits among
/// the computer's drafts, its parts (what the picks added, what the trades added, what it cost in cap),
/// each pick against its slot and the need it filled, and each trade in the team's count and a neutral one.
public struct NFLDraftGradeModel: Sendable, Equatable, Identifiable {
    public struct Part: Sendable, Equatable, Identifiable {
        public let label: String
        public let value: String
        public let gain: Bool?
        public var id: String {
            label
        }
    }

    public struct PickRow: Sendable, Equatable, Identifiable {
        public let overall: Int
        public let name: String
        public let position: String
        public let vsSlot: String
        public let gain: Bool
        public let need: String
        public let letter: String
        public var id: Int {
            overall
        }
    }

    public struct TradeRow: Sendable, Equatable, Identifiable {
        public let id: Int
        public let gave: [String]
        public let got: [String]
        public let own: String
        public let neutral: String
        public let letter: String
    }

    public let team: String
    public let letter: String
    public let percentile: String
    public let parts: [Part]
    public let picks: [PickRow]
    public let trades: [TradeRow]
    public var id: String {
        team
    }

    /// `names` from the draft as it ended: its picks name each prospect, its order numbers each pick.
    public init(_ grade: Components.Schemas.NFLDraftTeamGrade, names: NFLDraftNames, draftYear: Int) {
        team = grade.team
        letter = Self.letter(grade.letter)
        percentile = NFLDraftWords.percentile(grade.percentile, team: grade.team)
        parts = [
            Self.points(NFLDraftWords.picksPart, grade.parts.picks),
            Self.points(NFLDraftWords.tradesPart, grade.parts.trades),
            Self.points(NFLDraftWords.capPart, grade.parts.cap),
            Self.points(NFLDraftWords.rosterValue, grade.rosterValueChange),
            Part(
                label: NFLDraftWords.capChange, value: NFLDraftWords.signedMillions(grade.capChange),
                gain: grade.capChange == 0 ? nil : grade.capChange > 0
            ),
        ]
        picks = grade.picks.map { pick in
            PickRow(
                overall: pick.overall, name: names.name(pick.prospectId),
                position: names.position(pick.prospectId) ?? "",
                vsSlot: Formatting.signed(pick.valueVsSlot), gain: pick.valueVsSlot >= 0,
                need: NFLDraftWords.level(pick.needFit), letter: Self.letter(pick.letter)
            )
        }
        trades = grade.trades.enumerated().map { index, trade in
            TradeRow(
                id: index,
                gave: trade.offer.give.map { names.label($0, draftYear: draftYear) },
                got: trade.offer.get.map { names.label($0, draftYear: draftYear) },
                own: Formatting.signed(trade.frameGain), neutral: Formatting.signed(trade.neutralGain),
                letter: Self.letter(trade.letter)
            )
        }
    }

    static func points(_ label: String, _ value: Double) -> Part {
        Part(label: label, value: Formatting.signed(value), gain: value == 0 ? nil : value > 0)
    }

    static func letter(_ letter: Components.Schemas.NFLDraftLetter) -> String {
        letter.value1?.rawValue ?? letter.value2 ?? ""
    }
}

/// The grades read once the member's last pick is made.
@MainActor
@Observable
public final class NFLDraftResultsViewModel {
    public enum State: Sendable, Equatable {
        case loading
        case grades([NFLDraftGradeModel])
        case failed(String)
    }

    public private(set) var state = State.loading
    private let session: NFLDraftSession
    private let api: any NFLDraftAPI
    private let onSignedOut: @MainActor () -> Void

    /// `session` is the draft as it ended, which names each pick in the grades.
    public init(
        session: NFLDraftSession, api: any NFLDraftAPI, onSignedOut: @escaping @MainActor () -> Void = {}
    ) {
        self.session = session
        self.api = api
        self.onSignedOut = onSignedOut
    }

    public func load() async {
        do {
            let grades = try await api.nflDraftGrades(id: session.id)
            let names = NFLDraftNames(session: session)
            state = .grades(grades.teams.map { NFLDraftGradeModel($0, names: names, draftYear: session.draftYear) })
        } catch where APIError.signsOut(error) {
            onSignedOut()
        } catch APIError.envelope(code: "conflict", _) {
            state = .failed(NFLDraftWords.gradesNotYet)
        } catch {
            state = .failed(NFLDraftRoomViewModel.sentence(for: error))
        }
    }
}

/// The order page's read.
@MainActor
@Observable
public final class NFLDraftOrderViewModel {
    public enum State: Sendable, Equatable {
        case loading
        case order(NFLDraftOrderModel)
        case failed(String)
    }

    public private(set) var state = State.loading
    private let api: any NFLDraftAPI

    public init(api: any NFLDraftAPI) {
        self.api = api
    }

    public func load() async {
        do {
            state = try await .order(NFLDraftOrderModel(order: api.nflDraftOrder()))
        } catch {
            state = .failed(NFLDraftRoomViewModel.sentence(for: error))
        }
    }
}
