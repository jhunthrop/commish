import CommishAPI
import CommishCore
import CommishDesign
import SwiftUI

/// The trade sheet (design §10 at 390): the team to trade with, then what the member gives and what he
/// gets, each side its team's cap room, its picks as chips and its players, each a chip over his position
/// and age, his cap hit by season and the bonus a trade leaves as dead money; under them the preview's read (legal, or
/// each problem, and the
/// neutral balance); after a send the other team's answer with its reasons and, on a decline, its
/// counter with the one tap that sends it. An accepted trade closes the sheet onto the room.
public struct NFLDraftTradeSheet: View {
    private let viewModel: NFLDraftTradeViewModel
    private let accepted: (NFLDraftSession) -> Void
    private let close: () -> Void
    var live = true

    public init(
        viewModel: NFLDraftTradeViewModel, accepted: @escaping (NFLDraftSession) -> Void,
        close: @escaping () -> Void, live: Bool = true
    ) {
        self.viewModel = viewModel
        self.accepted = accepted
        self.close = close
        self.live = live
    }

    public var body: some View {
        Scrolled(live: live) {
            VStack(alignment: .leading, spacing: Tokens.Space.s4) {
                HStack(alignment: .firstTextBaseline) {
                    PageTitle(text: NFLDraftWords.trade, aside: nil)
                    QuietButton(NFLDraftWords.close, action: close).padding(.trailing, Tokens.Space.s3)
                }
                ChipGroup(label: NFLDraftWords.tradeWith, chips: teamChips) { team in
                    Task { await viewModel.choose(team: team) }
                }
                column(NFLDraftWords.youGive, team: viewModel.from, side: viewModel.mine) { key in
                    Task { await viewModel.toggle(give: key) }
                }
                column(NFLDraftWords.youGet, team: viewModel.withTeam, side: viewModel.theirs) { key in
                    Task { await viewModel.toggle(get: key) }
                }
                read
            }
            .padding(.vertical, Tokens.Space.s4)
        } bar: {
            FootBar(note: viewModel.problem, verb: NFLDraftWords.send, enabled: viewModel.canSend, action: send) {
                EmptyView()
            }
        }
    }

    private var teamChips: [NFLDraftChip] {
        viewModel.teams.map { NFLDraftChip(label: $0, value: $0, pressed: $0 == viewModel.withTeam) }
    }

    private func column(
        _ head: String, team: String?, side: NFLDraftTradeSide?, toggle: @escaping (String) -> Void
    ) -> some View {
        VStack(alignment: .leading, spacing: Tokens.Space.s2) {
            SmallHead(text: team.map { "\(head), \($0)" } ?? head)
            if let side {
                Sentence(text: side.capRoom)
                if side.isEmpty {
                    Sentence(text: NFLDraftWords.nothingToTrade)
                }
                group(NFLDraftWords.picksHead, side.picks, toggle: toggle)
                group(NFLDraftWords.playersHead, side.players, toggle: toggle)
            }
        }
        .padding(.horizontal, Tokens.Space.s3)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// Picks or players: each a chip, a player's lines under his.
    @ViewBuilder
    private func group(
        _ head: String, _ choices: [NFLDraftAssetChoice], toggle: @escaping (String) -> Void
    ) -> some View {
        if !choices.isEmpty {
            SmallHead(text: head)
            ForEach(choices) { choice in
                VStack(alignment: .leading, spacing: 2) {
                    ChoiceChip(choice.label, pressed: choice.chosen) { toggle(choice.id) }
                    ForEach(choice.lines, id: \.self) { BasisText($0) }
                }
            }
        }
    }

    /// The preview's lines, then the answer once sent.
    private var read: some View {
        VStack(alignment: .leading, spacing: Tokens.Space.s2) {
            ForEach(viewModel.previewLines, id: \.self) { line in
                Sentence(text: line, loss: viewModel.preview?.legal == false && line != viewModel.previewLines.last)
            }
            BasisText(NFLDraftWords.previewBasis)
            if let answer = viewModel.answer {
                AnswerView(answer: answer, counter: viewModel.counter, enabled: !viewModel.busy, take: takeCounter)
            }
        }
        .padding(.horizontal, Tokens.Space.s3)
    }

    private func send() {
        Task {
            if let session = await viewModel.send() {
                accepted(session)
            }
        }
    }

    private func takeCounter() {
        Task {
            if let session = await viewModel.takeCounter() {
                accepted(session)
            }
        }
    }
}

/// The other team's answer: Accepted or Declined, its reasons in the API's words, and a counter's two
/// sides with the tap that sends it.
struct AnswerView: View {
    @Environment(\.colorScheme) private var colorScheme
    let answer: NFLDraftTradeAnswer
    let counter: (give: [String], get: [String])?
    let enabled: Bool
    let take: () -> Void

    var body: some View {
        let theme = Theme(colorScheme)
        VStack(alignment: .leading, spacing: Tokens.Space.s2) {
            Pill(
                answer.accepted ? NFLDraftWords.accepted : NFLDraftWords.declined,
                tone: answer.accepted ? .gain : .loss
            )
            ForEach(answer.reasons, id: \.text) { Sentence(text: $0.text) }
            if let counter {
                SmallHead(text: NFLDraftWords.theirCounter)
                HStack(alignment: .top, spacing: Tokens.Space.s3) {
                    side(NFLDraftWords.youGive, counter.give)
                    side(NFLDraftWords.youGet, counter.get)
                }
                Verb(NFLDraftWords.takeCounter, enabled: enabled, action: take)
            }
        }
        .padding(Tokens.Space.s3)
        .background(RoundedRectangle(cornerRadius: Tokens.Radius.md).fill(theme.color(Tokens.Color.surface)))
    }

    private func side(_ head: String, _ assets: [String]) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            SmallHead(text: head)
            ForEach(assets, id: \.self) { Sentence(text: $0) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
