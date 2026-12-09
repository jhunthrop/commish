import CommishAPI
import CommishCore
import CommishDesign
import CommishSnapshotSupport
import Foundation
@testable import NFLDraft
import RunFixtures
import SwiftUI
import Testing

/// The NFL draft's mock, through the view models over the fixture draft (Chicago, 8 teams, 2 rounds),
/// both themes, iPhone 17 Pro and iPhone SE, at 1x: the setup with Chicago chosen and the saved drafts;
/// the order; the room at pick 1; Chicago on the clock at 6 with Dallas's offer and a player chosen;
/// the trade sheet with Kansas City over the cap; the sheet after a decline with its counter; the room
/// once the draft is done; and the grades. With SNAPSHOT_SHOTS set each is also written at its phone's
/// own scale for the persona panel.
@MainActor
struct NFLDraftSnapshotTests {
    static let folder = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        .appendingPathComponent("__Snapshots__")

    enum Scene: String, CaseIterable, Sendable {
        case setup
        case order
        case roomStart = "room-start"
        case onClock = "on-clock"
        case tradeOverCap = "trade-over-cap"
        case tradeCounter = "trade-counter"
        case done
        case grades
    }

    struct Case: Sendable {
        let scene: Scene
        let scheme: Scheme
        let device: SnapshotDevice
    }

    nonisolated static let cases: [Case] = Scene.allCases.flatMap { scene in
        [Scheme.light, .dark].flatMap { scheme in
            SnapshotDevice.screens.map { Case(scene: scene, scheme: scheme, device: $0) }
        }
    }

    /// The names a room holds once it has read the draft's first board.
    static func names() throws -> NFLDraftNames {
        try NFLDraftNames().merged(with: NFLDraftFixture.session(.create).board)
    }

    static func room(_ scene: Scene) async throws -> NFLDraftRoomViewModel {
        let room = try NFLDraftRoomViewModel(
            id: NFLDraftFixture.id, api: NFLDraftFixtureAPI(), session: NFLDraftFixture.session(.create)
        )
        if scene == .roomStart {
            return room
        }
        await room.advance()
        if scene == .done {
            room.choose("cfbd:9900005")
            await room.draftChosen()
            await room.advance()
        } else {
            room.choose("cfbd:9900005")
        }
        return room
    }

    static func roomView(_ scene: Scene) async throws -> AnyView {
        let room = try await room(scene)
        guard case let .room(model) = room.state else {
            throw SceneError.notLoaded(scene.rawValue)
        }
        return AnyView(VStack(spacing: 0) {
            NFLDraftRoomScreen(
                model: model, chosen: room.chosen, shown: NFLDraftRoomScreen.firstRows, enabled: true, actions: .none
            )
            NFLDraftRoomBar(
                verb: room.verb, problem: room.problem, busy: false, canTrade: !model.done, act: {}, openTrade: {}
            )
        })
    }

    static func tradeView(_ scene: Scene) async throws -> AnyView {
        let api = NFLDraftFixtureAPI(preview: scene == .tradeOverCap ? "over-cap" : "legal", trade: "declined")
        let trade = try NFLDraftTradeViewModel(
            session: NFLDraftFixture.session(.sessionOnClock), names: names(), from: NFLDraftFixture.member, api: api
        )
        await trade.choose(team: "KC")
        try await trade.toggle(give: #require(trade.mine.first?.id))
        try await trade.toggle(get: #require(trade.theirs.first?.id))
        try await trade.toggle(get: #require(trade.theirs.first { $0.label.hasPrefix("2028 1st") }?.id))
        if scene == .tradeCounter {
            _ = await trade.send()
        }
        return AnyView(NFLDraftTradeSheet(viewModel: trade, accepted: { _ in }, close: {}, live: false))
    }

    static func view(_ scene: Scene) async throws -> AnyView {
        switch scene {
        case .setup:
            let setup = NFLDraftSetupViewModel(api: NFLDraftFixtureAPI())
            await setup.load()
            setup.choose(team: NFLDraftFixture.member)
            return AnyView(NFLDraftSetupScreen(
                viewModel: setup, started: { _ in }, openOrder: {}, openSaved: { _ in }, live: false
            ))
        case .order:
            return try AnyView(NFLDraftOrderScreen(model: NFLDraftOrderModel(order: NFLDraftFixture.order())))
        case .roomStart, .onClock, .done:
            return try await roomView(scene)
        case .tradeOverCap, .tradeCounter:
            return try await tradeView(scene)
        case .grades:
            let names = try names()
            let grades = try NFLDraftFixture.grades().teams.map { NFLDraftGradeModel($0, names: names) }
            return AnyView(NFLDraftResultsScreen(grades: grades))
        }
    }

    @Test(arguments: 0 ..< cases.count)
    func draft(index: Int) async throws {
        let item = Self.cases[index]
        let name = "nfl-draft-\(item.scene.rawValue)-\(item.device.name)-\(item.scheme)"
        let view = try await Self.view(item.scene)
        Snapshot.shoot(view, named: name, device: item.device, scheme: item.scheme)
        let result = Snapshot.verify(view, named: name, device: item.device, scheme: item.scheme, in: Self.folder)
        #expect(result.matches, "\(result.message)")
    }

    @Test func everyReferenceIsSmallEnoughToKeep() {
        #expect(Snapshot.oversized(in: Self.folder).isEmpty, "\(Snapshot.oversized(in: Self.folder))")
    }

    @Test func theDoorIsDrawnOnlyWhileTheDraftIsOpen() async {
        let closed = NFLDraftGate(api: NFLDraftFixtureAPI(failure: APIError.status(501)))
        await closed.load()
        #expect(!closed.open)
        let open = NFLDraftGate(api: NFLDraftFixtureAPI())
        await open.load()
        #expect(open.open)
    }

    enum SceneError: Error {
        case notLoaded(String)
    }
}
