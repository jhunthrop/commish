import CommishAPI
import Foundation

/// The room as drawn (contracts §3 Session, design §10): the pick on the clock, the team the member is
/// looking at with its needs and cap room, the computer's offers, the picks so far and the board with
/// that team's need at each player's position. Built from a session and the names the room has read.
public struct NFLDraftRoomModel: Sendable, Equatable {
    public struct Need: Sendable, Equatable, Identifiable {
        public let position: String
        public let text: String
        public let level: Components.Schemas.NFLDraftNeedLevel
        public var high: Bool {
            level.value1 == .high
        }

        public var id: String {
            position
        }
    }

    public struct Prospect: Sendable, Equatable, Identifiable {
        public let id: String
        public let rank: Int
        public let name: String
        public let position: String
        public let school: String
        /// The shown team's need at his position, nil where it has none listed.
        public let need: String?
        public let high: Bool
    }

    public struct Pick: Sendable, Equatable, Identifiable {
        public let overall: Int
        public let team: String
        public let name: String
        public let position: String
        public let traded: Bool
        public let mine: Bool
        public var id: Int {
            overall
        }
    }

    public struct Offer: Sendable, Equatable, Identifiable {
        public let id: String
        public let head: String
        public let theyGive: [String]
        public let theyGet: [String]
        public let reasons: [String]
    }

    public let headline: String
    public let memberTurn: Bool
    public let done: Bool
    /// The team the member is looking at: the member team on the clock, else his first.
    public let team: String
    public let capRoom: String
    public let needs: [Need]
    public let offers: [Offer]
    /// The latest picks first.
    public let picks: [Pick]
    public let board: [Prospect]
    /// Whether the member's teams hold a pick still to make in this draft.
    public let memberPicksLeft: Bool

    /// The picks so far the room shows at most.
    public static let recentPicks = 8

    public init(session: NFLDraftSession, names: NFLDraftNames) {
        let clock = session.onClock?.value1
        let team = clock.flatMap { $0.isMember ? $0.team : nil } ?? session.memberTeams.first ?? ""
        let row = session.teams.first { $0.team == team }
        headline = Self.headline(clock, done: session.done)
        memberTurn = clock?.isMember == true
        done = session.done
        self.team = team
        capRoom = row.map { NFLDraftWords.millions($0.capSpace) } ?? ""
        let needs = (row?.needs ?? []).map { need in
            let position = NFLDraftAssets.position(need.position)
            return Need(
                position: position, text: NFLDraftWords.need(position: position, level: need.level), level: need.level
            )
        }
        self.needs = needs
        offers = session.pendingOffers.map { Self.offer($0, names: names) }
        picks = Self.picks(session, names: names)
        board = session.board.map { prospect in
            let position = NFLDraftAssets.position(prospect.position)
            let need = needs.first { $0.position == position }
            return Prospect(
                id: prospect.prospectId, rank: prospect.boardRank, name: prospect.name, position: position,
                school: prospect.school, need: need.map { NFLDraftWords.level($0.level) }, high: need?.high == true
            )
        }
        memberPicksLeft = session.memberTeams.contains { NFLDraftAssets.picksLeft(by: $0, in: session) > 0 }
    }

    static func headline(_ clock: Components.Schemas.NFLDraftOnClock?, done: Bool) -> String {
        guard let clock, !done else {
            return NFLDraftWords.draftDone
        }
        return clock.isMember
            ? NFLDraftWords.yourPick(overall: clock.overall, team: clock.team)
            : NFLDraftWords.onClock(overall: clock.overall, team: clock.team)
    }

    static func offer(_ pending: Components.Schemas.NFLDraftPendingOffer, names: NFLDraftNames) -> Offer {
        Offer(
            id: pending.offerId,
            head: NFLDraftWords.offerFrom(pending.offer.fromTeam),
            theyGive: pending.offer.give.map(names.label),
            theyGet: pending.offer.get.map(names.label),
            reasons: pending.reasons.map(\.text)
        )
    }

    static func picks(_ session: NFLDraftSession, names: NFLDraftNames) -> [Pick] {
        session.picks.suffix(recentPicks).reversed().map { pick in
            Pick(
                overall: pick.overall, team: pick.team, name: names.name(pick.prospectId),
                position: names.position(pick.prospectId) ?? "", traded: pick.via.value1 == .trade,
                mine: session.memberTeams.contains(pick.team)
            )
        }
    }
}
