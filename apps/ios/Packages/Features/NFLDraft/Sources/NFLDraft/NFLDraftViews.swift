import CommishAPI
import CommishCore
import CommishDesign
import SwiftUI

/// The room live, full screen: its top line with Close, the room in a scroll, and the bar with the one
/// verb (run to your pick, draft the chosen player, run to the end, see the grades) and Trade. Trade
/// opens the sheet over it; the grades replace the room once asked for.
public struct NFLDraftRoomView: View {
    @Environment(\.colorScheme) private var colorScheme
    private let viewModel: NFLDraftRoomViewModel
    private let api: any NFLDraftAPI
    private let close: () -> Void
    private let onSignedOut: @MainActor () -> Void
    @State private var shown = NFLDraftRoomScreen.firstRows
    @State private var trade: NFLDraftTradeViewModel?
    @State private var results: NFLDraftResultsViewModel?

    public init(
        viewModel: NFLDraftRoomViewModel, api: any NFLDraftAPI, close: @escaping () -> Void,
        onSignedOut: @escaping @MainActor () -> Void
    ) {
        self.viewModel = viewModel
        self.api = api
        self.close = close
        self.onSignedOut = onSignedOut
    }

    public var body: some View {
        let theme = Theme(colorScheme)
        VStack(spacing: 0) {
            HStack {
                QuietButton(NFLDraftWords.close, action: close)
                Spacer()
            }
            .padding(.horizontal, Tokens.Space.s3)
            .overlay(alignment: .bottom) { Hairline() }
            content
        }
        .background(theme.color(Tokens.Color.bg))
        .task { await viewModel.load() }
        .sheet(item: Binding(get: { trade.map(TradeBox.init) }, set: { trade = $0?.viewModel })) { box in
            NFLDraftTradeSheet(
                viewModel: box.viewModel,
                accepted: { session in
                    viewModel.apply(session)
                    trade = nil
                },
                close: { trade = nil }
            )
            .task { await box.viewModel.load() }
        }
    }

    @ViewBuilder
    private var content: some View {
        if let results {
            NFLDraftResultsView(viewModel: results)
        } else {
            switch viewModel.state {
            case .loading:
                ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
            case let .failed(sentence):
                BasisText(sentence).padding(Tokens.Space.s5).frame(maxHeight: .infinity, alignment: .top)
            case let .room(model):
                Scrolled(live: true) {
                    NFLDraftRoomScreen(
                        model: model, chosen: viewModel.chosen, shown: shown, enabled: !viewModel.busy,
                        actions: NFLDraftRoomActions(
                            choose: { viewModel.choose($0) },
                            answer: { offer, accept in Task { await viewModel.answer(offer: offer, accept: accept) } },
                            more: { shown += NFLDraftRoomScreen.moreRows }
                        )
                    )
                } bar: {
                    NFLDraftRoomBar(
                        verb: viewModel.verb, problem: viewModel.problem, busy: viewModel.busy,
                        canTrade: !model.done, act: act, openTrade: { openTrade(team: model.team) }
                    )
                }
            }
        }
    }

    private func act() {
        switch viewModel.verb {
        case .runToYourPick, .runToTheEnd: Task { await viewModel.advance() }
        case .draft: Task { await viewModel.draftChosen() }
        case .grades: results = viewModel.session.map {
                NFLDraftResultsViewModel(session: $0, api: api, onSignedOut: onSignedOut)
            }
        case .chooseFirst: break
        }
    }

    private func openTrade(team: String) {
        guard let session = viewModel.session else {
            return
        }
        trade = NFLDraftTradeViewModel(
            session: session, from: team, api: api, onSignedOut: onSignedOut
        )
    }
}

/// The sheet's item: a trade sheet is shown while its view model is held.
private struct TradeBox: Identifiable {
    let viewModel: NFLDraftTradeViewModel
    var id: ObjectIdentifier {
        ObjectIdentifier(viewModel)
    }
}

/// The room's bar: the problem when a write did not go, the reason the verb waits, Trade and the verb.
public struct NFLDraftRoomBar: View {
    let verb: NFLDraftRoomVerb
    let problem: String?
    let busy: Bool
    let canTrade: Bool
    let act: () -> Void
    let openTrade: () -> Void

    public init(
        verb: NFLDraftRoomVerb, problem: String?, busy: Bool, canTrade: Bool,
        act: @escaping () -> Void, openTrade: @escaping () -> Void
    ) {
        self.verb = verb
        self.problem = problem
        self.busy = busy
        self.canTrade = canTrade
        self.act = act
        self.openTrade = openTrade
    }

    public var body: some View {
        FootBar(
            note: problem ?? (verb == .chooseFirst ? NFLDraftWords.tapToDraft : nil),
            verb: verb.title, enabled: verb.enabled && !busy, action: act
        ) {
            if canTrade {
                QuietButton(NFLDraftWords.trade, action: openTrade).disabled(busy)
            }
        }
    }
}

/// The grades live: read once, then drawn in a scroll.
public struct NFLDraftResultsView: View {
    private let viewModel: NFLDraftResultsViewModel

    public init(viewModel: NFLDraftResultsViewModel) {
        self.viewModel = viewModel
    }

    public var body: some View {
        Group {
            switch viewModel.state {
            case .loading:
                ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
            case let .grades(grades):
                ScrollView { NFLDraftResultsScreen(grades: grades) }
            case let .failed(sentence):
                BasisText(sentence).padding(Tokens.Space.s5).frame(maxHeight: .infinity, alignment: .top)
            }
        }
        .task { await viewModel.load() }
    }
}

/// The order live: read once, then drawn in a scroll.
public struct NFLDraftOrderView: View {
    private let viewModel: NFLDraftOrderViewModel

    public init(viewModel: NFLDraftOrderViewModel) {
        self.viewModel = viewModel
    }

    public var body: some View {
        Group {
            switch viewModel.state {
            case .loading:
                ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
            case let .order(model):
                ScrollView { NFLDraftOrderScreen(model: model) }
            case let .failed(sentence):
                BasisText(sentence).padding(Tokens.Space.s5).frame(maxHeight: .infinity, alignment: .top)
            }
        }
        .task { await viewModel.load() }
    }
}

/// The door on the mock's setup while the draft is open: its name and one line. The app wraps it in the
/// link that pushes the draft's setup.
public struct NFLDraftDoor: View {
    @Environment(\.colorScheme) private var colorScheme

    public init() {}

    public var body: some View {
        let theme = Theme(colorScheme)
        VStack(alignment: .leading, spacing: 2) {
            Text(NFLDraftWords.door)
                .font(Faces.font(.ui, size: Tokens.TypeScale.md, weight: .bold))
                .foregroundStyle(theme.color(Tokens.Color.accentText))
            Text(NFLDraftWords.doorAside)
                .font(Faces.font(.ui, size: Tokens.TypeScale.sm))
                .foregroundStyle(theme.color(Tokens.Color.ink2))
                .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(Tokens.Space.s3)
        .background(RoundedRectangle(cornerRadius: Tokens.Radius.md).fill(theme.color(Tokens.Color.surface)))
        .contentShape(Rectangle())
        .padding(.horizontal, Tokens.Space.s3)
    }
}
