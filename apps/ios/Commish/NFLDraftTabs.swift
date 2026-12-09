import CommishAPI
import CommishCore
import NFLDraft
import SwiftUI

/// An NFL draft the app opens full screen: by its id, with the session the setup started when it has one,
/// so the room draws at once with its whole board.
struct OpenNFLDraft: Identifiable {
    let id: String
    var session: NFLDraftSession?
}

/// The pages the shell pushes by route that are not a tab's own: the reference pages, the NFL draft's
/// setup and its order.
extension RootTabs {
    @ViewBuilder
    func page(_ route: ShellRoute, league: FollowedLeague?) -> some View {
        switch route {
        case .nflDraft:
            NFLDraftSetupTab(environment: environment, expired: expired)
        case .nflDraftOrder:
            NFLDraftOrderTab(environment: environment)
        default:
            ReferenceScreen(route: route, environment: environment, league: league, expired: expired)
                .id(route)
        }
    }
}

/// The NFL draft's setup pushed on the tab in view: owns its view model; starting or opening a saved
/// draft opens the room full screen over it, The order opens the order in a sheet.
struct NFLDraftSetupTab: View {
    @State private var viewModel: NFLDraftSetupViewModel
    @State private var room: OpenNFLDraft?
    @State private var order = false
    private let environment: AppEnvironment
    private let expired: @MainActor () -> Void

    init(environment: AppEnvironment, expired: @escaping @MainActor () -> Void) {
        _viewModel = State(initialValue: NFLDraftSetupViewModel(api: environment.api, onSignedOut: expired))
        self.environment = environment
        self.expired = expired
    }

    var body: some View {
        NFLDraftSetupScreen(
            viewModel: viewModel,
            started: { room = OpenNFLDraft(id: $0.id, session: $0) },
            openOrder: { order = true },
            openSaved: { room = OpenNFLDraft(id: $0) }
        )
        .task { await viewModel.load() }
        .fullScreenCover(item: $room, onDismiss: reload, content: cover)
        .sheet(isPresented: $order) {
            NFLDraftOrderTab(environment: environment)
        }
    }

    private func cover(_ open: OpenNFLDraft) -> some View {
        NFLDraftCover(environment: environment, open: open, expired: expired, close: { room = nil })
            .id(open.id)
    }

    /// The saved drafts read again when the room closes, so the one just run is listed.
    private func reload() {
        Task { await viewModel.load() }
    }
}

/// The order, pushed or in a sheet.
struct NFLDraftOrderTab: View {
    @State private var viewModel: NFLDraftOrderViewModel

    init(environment: AppEnvironment) {
        _viewModel = State(initialValue: NFLDraftOrderViewModel(api: environment.api))
    }

    var body: some View {
        NFLDraftOrderView(viewModel: viewModel)
    }
}

/// The room full screen: owns its view model for the draft it shows.
struct NFLDraftCover: View {
    @State private var viewModel: NFLDraftRoomViewModel
    private let api: any NFLDraftAPI
    private let close: () -> Void
    private let expired: @MainActor () -> Void

    init(
        environment: AppEnvironment, open: OpenNFLDraft, expired: @escaping @MainActor () -> Void,
        close: @escaping () -> Void
    ) {
        _viewModel = State(initialValue: NFLDraftRoomViewModel(
            id: open.id, api: environment.api, session: open.session, onSignedOut: expired
        ))
        api = environment.api
        self.close = close
        self.expired = expired
    }

    var body: some View {
        NFLDraftRoomView(viewModel: viewModel, api: api, close: close, onSignedOut: expired)
    }
}
