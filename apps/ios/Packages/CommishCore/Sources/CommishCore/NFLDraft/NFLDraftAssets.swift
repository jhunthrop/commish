import CommishAPI
import Foundation

/// The players a draft names, by id, and the overall number of each pick this draft: from the session's
/// picks (each carries its prospect's name and position), the board, and any team sheet read since
/// (veterans by their player id, drafted prospects as `prospect:<id>`).
public struct NFLDraftNames: Sendable, Equatable {
    public struct Player: Sendable, Equatable {
        public let name: String
        public let position: String
    }

    public let players: [String: Player]
    /// This draft's picks by round and the team they started with, numbered from Session.order.
    public let overall: [String: Int]

    public init(players: [String: Player] = [:], overall: [String: Int] = [:]) {
        self.players = players
        self.overall = overall
    }

    public init(session: NFLDraftSession) {
        let board = session.board.map {
            ($0.prospectId, Player(name: $0.name, position: NFLDraftAssets.position($0.position)))
        }
        let picked = session.picks.map {
            ($0.prospectId, Player(name: $0.name, position: NFLDraftAssets.position($0.position)))
        }
        let slots = session.order.map { (Self.slot(round: $0.round, team: $0.originalTeam), $0.overall) }
        self.init(
            players: Dictionary(board + picked) { _, new in new },
            overall: Dictionary(slots) { first, _ in first }
        )
    }

    /// These names with a team sheet's roster added.
    public func adding(_ sheet: NFLDraftTeamSheet) -> NFLDraftNames {
        let roster = sheet.roster.map {
            (
                NFLDraftAssets.prospectID(of: $0.playerId),
                Player(name: $0.name, position: NFLDraftAssets.position($0.position))
            )
        }
        return NFLDraftNames(players: players.merging(roster) { _, new in new }, overall: overall)
    }

    /// A player's name, his id where nothing read named him.
    public func name(_ id: String) -> String {
        players[NFLDraftAssets.prospectID(of: id)]?.name ?? id
    }

    public func position(_ id: String) -> String? {
        players[NFLDraftAssets.prospectID(of: id)]?.position
    }

    /// An asset as a row reads it: "2027 1st, CHI, No. 6" for a pick this draft, "2028 1st, KC" for a
    /// later one, the player's name for a player.
    public func label(_ asset: NFLDraftAsset, draftYear: Int) -> String {
        if let player = asset.playerId {
            return name(player)
        }
        let round = asset.round ?? 0
        let team = asset.originalTeam ?? ""
        let comp = (asset.compSeq ?? 0) > 0
        let number = asset.overall ?? (asset.season == draftYear && !comp ? overall[Self.slot(
            round: round,
            team: team
        )] : nil)
        return NFLDraftWords.pickLabel(season: asset.season ?? 0, round: round, team: team, comp: comp, overall: number)
    }

    static func slot(round: Int, team: String) -> String {
        "\(round):\(team)"
    }
}

/// An asset's identity and the assets a team can trade (contracts §3: picks this draft and the next two,
/// and players, a drafted prospect as `prospect:<id>`).
public enum NFLDraftAssets {
    static let prospectPrefix = "prospect:"

    /// One string per asset, the same for the same pick or player wherever it is read.
    public static func key(_ asset: NFLDraftAsset) -> String {
        if let player = asset.playerId {
            return "player:\(player)"
        }
        return "pick:\(asset.season ?? 0):\(asset.round ?? 0):\(asset.originalTeam ?? ""):\(asset.compSeq ?? 0)"
    }

    /// The prospect id inside a drafted prospect's player id.
    public static func prospectID(of player: String) -> String {
        player.hasPrefix(prospectPrefix) ? String(player.dropFirst(prospectPrefix.count)) : player
    }

    /// A roster player as an asset to trade.
    public static func player(_ player: NFLDraftRosterPlayer) -> NFLDraftAsset {
        NFLDraftAsset(kind: .init(value1: .player), playerId: player.playerId)
    }

    /// The picks a team still has to make in this draft, by Session.order (each pick's holder after
    /// trades): the order's picks past those made.
    public static func picksLeft(by team: String, in session: NFLDraftSession) -> Int {
        session.order.count { $0.ownerTeam == team && $0.overall > session.picks.count }
    }

    /// A position's code as the API wrote it.
    public static func position(_ position: Components.Schemas.NFLDraftPosition) -> String {
        position.value1?.rawValue ?? position.value2 ?? ""
    }
}
