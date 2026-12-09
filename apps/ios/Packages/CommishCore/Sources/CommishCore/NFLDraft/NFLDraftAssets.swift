import CommishAPI
import Foundation

/// The prospects a draft has shown, by id: a session's board lists only those left, so the room keeps
/// every board it read to name the players already taken.
public struct NFLDraftNames: Sendable, Equatable {
    public let prospects: [String: NFLDraftProspect]

    public init(_ prospects: [String: NFLDraftProspect] = [:]) {
        self.prospects = prospects
    }

    /// These names with a session's board added.
    public func merged(with board: [NFLDraftProspect]) -> NFLDraftNames {
        NFLDraftNames(prospects.merging(board.map { ($0.prospectId, $0) }) { _, new in new })
    }

    /// A prospect's name, his id where no board named him.
    public func name(_ id: String) -> String {
        prospects[id]?.name ?? id
    }

    public func position(_ id: String) -> String? {
        prospects[id].map { NFLDraftAssets.position($0.position) }
    }

    /// An asset as a row reads it: "2028 1st, KC" for a pick, the player's name for a drafted prospect.
    public func label(_ asset: NFLDraftAsset) -> String {
        if let player = asset.playerId {
            return name(NFLDraftAssets.prospectID(of: player))
        }
        return NFLDraftWords.pickLabel(
            season: asset.season ?? 0, round: asset.round ?? 0, team: asset.originalTeam ?? "",
            comp: (asset.compSeq ?? 0) > 0
        )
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

    public static func drafted(_ prospect: String) -> NFLDraftAsset {
        NFLDraftAsset(kind: .init(value1: .player), playerId: "\(prospectPrefix)\(prospect)")
    }

    /// What a team holds in the session: its picks, then the prospects it has drafted.
    public static func held(by team: String, in session: NFLDraftSession) -> [NFLDraftAsset] {
        let picks = session.teams.first { $0.team == team }?.picks ?? []
        let drafted = session.picks.filter { $0.team == team }.map { drafted($0.prospectId) }
        return picks + drafted
    }

    /// The picks a team still holds in this draft.
    public static func picksLeft(by team: String, in session: NFLDraftSession) -> Int {
        let picks = session.teams.first { $0.team == team }?.picks ?? []
        return picks.filter { $0.playerId == nil && $0.season == session.draftYear }.count
    }

    /// A position's code as the API wrote it.
    public static func position(_ position: Components.Schemas.NFLDraftPosition) -> String {
        position.value1?.rawValue ?? position.value2 ?? ""
    }
}
