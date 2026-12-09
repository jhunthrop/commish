import CommishAPI
import Foundation
import Observation

/// One asset on a side of the trade sheet, chosen or not.
public struct NFLDraftAssetChoice: Sendable, Equatable, Identifiable {
    public let id: String
    public let label: String
    public let chosen: Bool
}

/// The trade sheet (design §10): the other team, then two columns, what the member gives and what he
/// gets, any number of assets a side. Each change reads the offer's legality and its neutral balance
/// (the preview, never the other team's verdict, so its bar cannot be probed); the answer comes only
/// on send, with its reasons and any counter, which one tap sends as it stands.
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
    private var session: NFLDraftSession
    private let names: NFLDraftNames
    private let api: any NFLDraftAPI
    private let onSignedOut: @MainActor () -> Void

    public init(
        session: NFLDraftSession, names: NFLDraftNames, from: String, api: any NFLDraftAPI,
        onSignedOut: @escaping @MainActor () -> Void = {}
    ) {
        self.session = session
        self.names = names
        self.from = from
        self.api = api
        self.onSignedOut = onSignedOut
    }

    /// The teams the member can trade with: every team he does not run.
    public var teams: [String] {
        session.teams.map(\.team).filter { !session.memberTeams.contains($0) }
    }

    public var mine: [NFLDraftAssetChoice] {
        choices(for: from, chosen: give)
    }

    public var theirs: [NFLDraftAssetChoice] {
        withTeam.map { choices(for: $0, chosen: get) } ?? []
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
        answer?.counter.map { ($0.value1.give.map(names.label), $0.value1.get.map(names.label)) }
    }

    public func choose(team: String) async {
        guard team != withTeam else {
            return
        }
        withTeam = team
        get = []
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
        } catch where APIError.signsOut(error) {
            onSignedOut()
        } catch {
            problem = NFLDraftRoomViewModel.sentence(for: error)
        }
        return nil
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
        } catch where APIError.signsOut(error) {
            onSignedOut()
        } catch {
            problem = NFLDraftRoomViewModel.sentence(for: error)
        }
    }

    private func choices(for team: String, chosen: Set<String>) -> [NFLDraftAssetChoice] {
        NFLDraftAssets.held(by: team, in: session).map { asset in
            let key = NFLDraftAssets.key(asset)
            return NFLDraftAssetChoice(id: key, label: names.label(asset), chosen: chosen.contains(key))
        }
    }

    private func assets(of team: String, keys: Set<String>) -> [NFLDraftAsset] {
        NFLDraftAssets.held(by: team, in: session).filter { keys.contains(NFLDraftAssets.key($0)) }
    }
}
