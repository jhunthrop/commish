import CommishAPI
import CommishCore
import CommishDesign
import CommishSnapshotSupport
import Foundation
@testable import NFLDraft
import RunFixtures
import SwiftUI
import Testing

/// The NFL draft's mock, through the view models over the API's recorded draft (the member runs
/// Tennessee and Chicago, 8 teams, 2 rounds), both themes, iPhone 17 Pro and iPhone SE, at 1x: the
/// setup with Chicago chosen and the saved drafts; the order; the room at pick 1 with the Giants' offer;
/// Chicago on the clock at 6 with a player chosen; the trade sheet with Dallas, veterans on both sides
/// with their cap hits and dead money; the sheet after a decline with its counter; the room once the
/// draft is done; and the grades. With SNAPSHOT_SHOTS set each is also written at its phone's own scale
/// for the persona panel.
///
/// The references are CI's own (ios.yml's record_snapshots run). A scene with no reference yet is
/// skipped, never recorded here, so a clean checkout's `swift test` passes; `everySceneHasAReference`
/// is skipped with the scenes still waiting named. SNAPSHOT_RECORD=1 runs and records every scene.
@MainActor
struct NFLDraftSnapshotTests {
    nonisolated static let folder = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        .appendingPathComponent("__Snapshots__")
    nonisolated static let recording = ProcessInfo.processInfo.environment["SNAPSHOT_RECORD"] == "1"

    enum Scene: String, CaseIterable, Sendable {
        case setup
        case order
        case roomStart = "room-start"
        case onClock = "on-clock"
        case tradePlayers = "trade-players"
        case tradeCounter = "trade-counter"
        case done
        case grades
    }

    struct Case: Sendable, CustomTestStringConvertible {
        let scene: Scene
        let scheme: Scheme
        let device: SnapshotDevice

        var name: String {
            "nfl-draft-\(scene.rawValue)-\(device.name)-\(scheme)"
        }

        var hasReference: Bool {
            FileManager.default
                .fileExists(atPath: NFLDraftSnapshotTests.folder.appendingPathComponent("\(name).png").path)
        }

        var testDescription: String {
            name
        }
    }

    nonisolated static let cases: [Case] = Scene.allCases.flatMap { scene in
        [Scheme.light, .dark].flatMap { scheme in
            SnapshotDevice.screens.map { Case(scene: scene, scheme: scheme, device: $0) }
        }
    }

    /// The scenes compared: every one while recording, else those with a reference.
    nonisolated static let compared = recording ? cases : cases.filter(\.hasReference)
    nonisolated static let waiting = cases.filter { !$0.hasReference }.map(\.name)

    static func room(_ scene: Scene) async throws -> NFLDraftRoomViewModel {
        let api = NFLDraftFixtureAPI()
        let room = try NFLDraftRoomViewModel(
            id: NFLDraftFixture.id, api: api, session: NFLDraftFixture.session("session-create")
        )
        if scene == .roomStart {
            return room
        }
        room.choose("cfbd:9900001")
        await room.draftChosen()
        await room.advance()
        if scene == .done {
            let finished = try NFLDraftFixture.step("advance-7").session
            room.apply(finished)
        } else {
            room.choose("cfbd:9900006")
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
        let api = NFLDraftFixtureAPI(preview: "trade-preview", trade: "trade-declined")
        let trade = try NFLDraftTradeViewModel(
            session: NFLDraftFixture.session("session"), from: NFLDraftFixture.member, api: api
        )
        await trade.load()
        await trade.choose(team: "DAL")
        await trade.toggle(give: "player:00-0099018")
        await trade.toggle(get: "player:00-0099021")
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
        case .tradePlayers, .tradeCounter:
            return try await tradeView(scene)
        case .grades:
            let done = try NFLDraftFixture.step("advance-7").session
            let names = NFLDraftNames(session: done)
            let grades = try NFLDraftFixture.grades().teams.map {
                NFLDraftGradeModel($0, names: names, draftYear: done.draftYear)
            }
            return AnyView(NFLDraftResultsScreen(grades: grades))
        }
    }

    @Test(
        .enabled(if: !compared.isEmpty, "No reference yet: ios.yml's record_snapshots run creates them"),
        arguments: compared
    )
    func draft(item: Case) async throws {
        let view = try await Self.view(item.scene)
        Snapshot.shoot(view, named: item.name, device: item.device, scheme: item.scheme)
        let result = Snapshot.verify(view, named: item.name, device: item.device, scheme: item.scheme, in: Self.folder)
        #expect(result.matches, "\(result.message)")
    }

    /// Skipped, naming the scenes, while any waits for ios.yml's record run.
    @Test(.enabled(
        if: waiting.isEmpty,
        "\(waiting.count) of \(cases.count) references wait for ios.yml's record_snapshots run"
    ))
    func everySceneHasAReference() {
        #expect(Self.waiting.isEmpty, "\(Self.waiting)")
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

    /// Every scene draws from the recorded answers, references or not, so a missing reference never
    /// hides a scene that no longer builds.
    @Test func everySceneBuilds() async throws {
        for scene in Scene.allCases {
            _ = try await Self.view(scene)
        }
    }

    enum SceneError: Error {
        case notLoaded(String)
    }
}
