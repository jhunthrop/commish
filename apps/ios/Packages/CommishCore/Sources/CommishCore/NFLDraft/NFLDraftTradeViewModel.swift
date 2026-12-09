import CommishAPI
import Foundation
import Observation

/// One asset on a side of the trade sheet, chosen or not: a pick by its label, or a player by his name
/// with his position and age, his cap hit each season and the bonus a trade would leave as dead money.
public struct NFLDraftAssetChoice: Sendable, Equatable, Identifiable {
    public let id: String
    public let label: String
    /// A player's lines under his name, none for a pick.
    public let lines: [String]
    public let chosen: Bool
}

/// One side of the trade sheet as its team's sheet reads: the cap room this season, its picks and its
/// players, nil until the sheet is read.
public struct NFLDraftTradeSide: Sendable, Equatable {
    public let team: String
    public let capRoom: String
    public let picks: [NFLDraftAssetChoice]
    public let players: [NFLDraftAssetChoice]

    public var isEmpty: Bool {
        picks.isEmpty && players.isEmpty
    }
}

/// The trade sheet (design §10): the other team, then two columns, what the member gives and what he
/// gets, each its team's picks and its veterans and drafted players as GET /teams/{team} reads them, any
/// number of assets a side. Each change reads the offer's legality and its neutral balance (the preview,
/// never the other team's verdict, so its bar cannot be probed); the answer comes only on send, with its
/// reasons and any counter, which one tap sends as it stands.
@MainActor
@Observable
public final class NFLDraftTradeViewModel {
    /// The member team that trades.
    public let from: String
    public private(set) var withTeam: String?
    public private(set) var give: Set<String> = []
    public private(set) var get: Set<String> = []
    public private(set) var preview: NFLDraftTradePreview?
    public private(set) var answer: NFLDraftTradeAnswer?
    public private(set) var busy = false
    public private(set) var problem: String?
    private var sheets: [String: NFLDraftTeamSheet] = [:]
    private var session: NFLDraftSession
    private let api: any NFLDraftAPI
    private let onSignedOut: @MainActor () -> Void

    public init(
        session: NFLDraftSession, from: String, api: any NFLDraftAPI,
        onSignedOut: @escaping @MainActor () -> Void = {}
    ) {
        self.session = session
        self.from = from
        self.api = api
        self.onSignedOut = onSignedOut
    }

    /// The teams the member can trade with: every team he does not run.
    public var teams: [String] {
        session.teams.map(\.team).filter { !session.memberTeams.contains($0) }
    }

    /// The players and pick numbers the draft and the sheets read so far name.
    public var names: NFLDraftNames {
        sheets.values.reduce(NFLDraftNames(session: session)) { $0.adding($1) }
    }

    public var mine: NFLDraftTradeSide? {
        side(for: from, chosen: give)
    }

    public var theirs: NFLDraftTradeSide? {
        withTeam.flatMap { side(for: $0, chosen: get) }
    }

    /// The offer as it stands, nil until each side holds something.
    public var offer: NFLDraftOffer? {
        guard let withTeam, !give.isEmpty, !get.isEmpty else {
            return nil
        }
        return NFLDraftOffer(
            withTeam: withTeam, fromTeam: from,
            give: assets(of: from, keys: give), get: assets(of: withTeam, keys: get)
        )
    }

    /// The preview's line: legal with the balance, or each problem in the API's words.
    public var previewLines: [String] {
        guard offer != nil, let preview else {
            return offer == nil ? [NFLDraftWords.chooseBothSides] : []
        }
        let balance = NFLDraftWords.balance(preview.neutralBalance)
        return preview.legal ? [NFLDraftWords.legal, balance] : preview.problems.map(\.text) + [balance]
    }

    /// A legal offer not yet answered: the same offer gets the same answer, so it is sent once.
    public var canSend: Bool {
        offer != nil && preview?.legal == true && answer == nil && !busy
    }

    /// The counter's assets in words, each side.
    public var counter: (give: [String], get: [String])? {
        let names = names
        let year = session.draftYear
        return answer?.counter.map {
            (
                $0.value1.give.map { names.label($0, draftYear: year) },
                $0.value1.get.map { names.label($0, draftYear: year) }
            )
        }
    }

    /// The member's own team's sheet.
    public func load() async {
        await read(from)
    }

    public func choose(team: String) async {
        guard team != withTeam else {
            return
        }
        withTeam = team
        get = []
        await read(team)
        await refresh()
    }

    public func toggle(give key: String) async {
        give = give.symmetricDifference([key])
        await refresh()
    }

    public func toggle(get key: String) async {
        get = get.symmetricDifference([key])
        await refresh()
    }

    /// Sends the offer: the session it carries when accepted, nil otherwise (the answer says why).
    public func send() async -> NFLDraftSession? {
        guard let offer, canSend else {
            return nil
        }
        return await propose(offer)
    }

    /// Sends the other team's counter as it stands.
    public func takeCounter() async -> NFLDraftSession? {
        guard let counter = answer?.counter?.value1 else {
            return nil
        }
        return await propose(counter)
    }

    private func propose(_ offer: NFLDraftOffer) async -> NFLDraftSession? {
        busy = true
        problem = nil
        defer { busy = false }
        do {
            let answered = try await api.proposeNFLDraftTrade(id: session.id, offer: offer)
            answer = answered
            session = answered.session
            return answered.accepted ? answered.session : nil
        } catch {
            fail(error)
        }
        return nil
    }

    /// A team's sheet, read once a sheet is open.
    private func read(_ team: String) async {
        guard sheets[team] == nil else {
            return
        }
        do {
            sheets[team] = try await api.nflDraftTeam(id: session.id, team: team)
        } catch {
            fail(error)
        }
    }

    private func refresh() async {
        answer = nil
        preview = nil
        guard let offer else {
            return
        }
        do {
            let read = try await api.previewNFLDraftTrade(id: session.id, offer: offer)
            // A later change has its own read on the way: only the offer as it still stands is shown.
            if self.offer == offer {
                preview = read
            }
        } catch {
            fail(error)
        }
    }

    private func fail(_ error: any Error) {
        if APIError.signsOut(error) {
            onSignedOut()
        } else {
            problem = NFLDraftRoomViewModel.sentence(for: error)
        }
    }

    private func side(for team: String, chosen: Set<String>) -> NFLDraftTradeSide? {
        guard let sheet = sheets[team] else {
            return nil
        }
        let names = names
        let picks = sheet.picks.map { asset in
            let key = NFLDraftAssets.key(asset)
            return NFLDraftAssetChoice(
                id: key, label: names.label(asset, draftYear: session.draftYear), lines: [],
                chosen: chosen.contains(key)
            )
        }
        let players = sheet.roster.map { choice(for: $0, chosen: chosen) }
        let room = sheet.cap.first.map { NFLDraftWords.capRoom(season: $0.season, dollars: $0.space) } ?? ""
        return NFLDraftTradeSide(team: team, capRoom: room, picks: picks, players: players)
    }

    private func choice(for player: NFLDraftRosterPlayer, chosen: Set<String>) -> NFLDraftAssetChoice {
        let key = NFLDraftAssets.key(NFLDraftAssets.player(player))
        let hits = zip(session.seasons, player.capBySeason).map { (season: $0, dollars: $1) }
        let lines = [
            NFLDraftWords.playerLine(position: NFLDraftAssets.position(player.position), age: player.age),
            NFLDraftWords.capHits(hits),
        ] + (player.proratedBonusRemaining > 0 ? [NFLDraftWords.deadMoney(player.proratedBonusRemaining)] : [])
        return NFLDraftAssetChoice(id: key, label: player.name, lines: lines, chosen: chosen.contains(key))
    }

    private func assets(of team: String, keys: Set<String>) -> [NFLDraftAsset] {
        guard let sheet = sheets[team] else {
            return []
        }
        let held = sheet.picks + sheet.roster.map(NFLDraftAssets.player)
        return held.filter { keys.contains(NFLDraftAssets.key($0)) }
    }
}
