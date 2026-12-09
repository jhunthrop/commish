import CommishAPI
import CommishCore
import CommishDesign
import SwiftUI

/// The NFL draft's setup (/nfl-draft at 390): the title and what the draft is, the teams the member
/// runs, the rounds, the computer's speed, the order's way in, the saved drafts, and the one verb pinned
/// at the foot. Starting answers the new draft, which the app opens full screen.
public struct NFLDraftSetupScreen: View {
    private let viewModel: NFLDraftSetupViewModel
    private let started: (NFLDraftSession) -> Void
    private let openOrder: () -> Void
    private let openSaved: (String) -> Void
    var live = true

    public init(
        viewModel: NFLDraftSetupViewModel, started: @escaping (NFLDraftSession) -> Void,
        openOrder: @escaping () -> Void, openSaved: @escaping (String) -> Void, live: Bool = true
    ) {
        self.viewModel = viewModel
        self.started = started
        self.openOrder = openOrder
        self.openSaved = openSaved
        self.live = live
    }

    public var body: some View {
        Scrolled(live: live) {
            VStack(alignment: .leading, spacing: Tokens.Space.s4) {
                PageTitle(text: NFLDraftWords.setupTitle, aside: NFLDraftWords.setupAside)
                if let order = viewModel.order {
                    orderLine(order)
                }
                ChipGroup(label: NFLDraftWords.teams, chips: viewModel.teamChips) { viewModel.choose(team: $0) }
                ChipGroup(label: NFLDraftWords.rounds, chips: viewModel.roundChips) { viewModel.choose(rounds: $0) }
                ChipGroup(label: NFLDraftWords.speed, chips: viewModel.speedChips) { viewModel.choose(speed: $0) }
                if !viewModel.savedRows.isEmpty {
                    saved
                }
            }
            .padding(.vertical, Tokens.Space.s4)
        } bar: {
            FootBar(
                note: viewModel.problem, verb: NFLDraftWords.start, enabled: !viewModel.busy, action: start
            ) { EmptyView() }
        }
    }

    /// The order's version and whether it is final, with the way to the whole order.
    private func orderLine(_ order: NFLDraftOrder) -> some View {
        HStack(alignment: .firstTextBaseline) {
            VStack(alignment: .leading, spacing: 0) {
                SmallHead(text: NFLDraftWords.orderTitle(order.draftYear))
                Sentence(text: order.final ? NFLDraftWords.final : NFLDraftWords.notFinal)
            }
            QuietButton(NFLDraftWords.order, action: openOrder)
        }
        .padding(.horizontal, Tokens.Space.s3)
    }

    private var saved: some View {
        VStack(alignment: .leading, spacing: Tokens.Space.s1) {
            SmallHead(text: NFLDraftWords.saved)
            ForEach(viewModel.savedRows, id: \.id) { row in
                HStack {
                    Sentence(text: row.line)
                    QuietButton(NFLDraftWords.open) { openSaved(row.id) }
                }
                Hairline()
            }
        }
        .padding(.horizontal, Tokens.Space.s3)
    }

    private func start() {
        Task {
            if let session = await viewModel.start() {
                started(session)
            }
        }
    }
}

/// The current order (/nfl-draft/order at 390): its title, version and status, each fallback's label,
/// and the order as a box score.
public struct NFLDraftOrderScreen: View {
    private let model: NFLDraftOrderModel

    public init(model: NFLDraftOrderModel) {
        self.model = model
    }

    static let columns = [
        BoxColumn(id: "pick", title: NFLDraftWords.pick, width: .fixed(40), numeric: true),
        BoxColumn(id: "round", title: NFLDraftWords.round, width: .fixed(28), numeric: true),
        BoxColumn(id: "team", title: NFLDraftWords.team, width: .fixed(48), numeric: false),
        BoxColumn(id: "from", title: NFLDraftWords.from, width: .fixed(48), numeric: false),
        BoxColumn(id: "note", title: NFLDraftWords.note, width: .flex, numeric: false),
    ]

    public var body: some View {
        VStack(alignment: .leading, spacing: Tokens.Space.s3) {
            PageTitle(text: model.title, aside: model.status)
            BasisText(model.version).padding(.horizontal, Tokens.Space.s3)
            if !model.fallbacks.isEmpty {
                VStack(alignment: .leading, spacing: Tokens.Space.s1) {
                    SmallHead(text: NFLDraftWords.fallbacks)
                    ForEach(model.fallbacks, id: \.self) { Sentence(text: $0) }
                }
                .padding(.horizontal, Tokens.Space.s3)
            }
            BoxTable(columns: Self.columns, rows: model.rows.map { row in
                BoxRow(id: String(row.overall), cells: [
                    BoxCell(String(row.overall), tone: .strong),
                    BoxCell(String(row.round), tone: .muted),
                    BoxCell(row.team, tone: .strong),
                    BoxCell(row.from ?? "", tone: .muted),
                    BoxCell(row.note ?? "", tone: .muted),
                ])
            })
        }
        .padding(.vertical, Tokens.Space.s4)
    }
}
