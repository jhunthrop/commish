import CommishCore
import CommishDesign
import SwiftUI

/// What the room's parts do: choose a player, answer a computer's offer, show more of the board.
public struct NFLDraftRoomActions {
    let choose: (String) -> Void
    let answer: (String, Bool) -> Void
    let more: () -> Void

    public init(
        choose: @escaping (String) -> Void, answer: @escaping (String, Bool) -> Void, more: @escaping () -> Void
    ) {
        self.choose = choose
        self.answer = answer
        self.more = more
    }

    public static var none: NFLDraftRoomActions {
        NFLDraftRoomActions(choose: { _ in }, answer: { _, _ in }, more: {})
    }
}

/// The room (/nfl-draft/[id] at 390): the pick on the clock and the team in view with its cap room and
/// needs; the computer's offers, each with Accept and Decline; the picks so far, latest first; and the
/// board, best rank first, each player with his position and the team's need there, the chosen one
/// washed. The verb and Trade sit in the bar under it.
public struct NFLDraftRoomScreen: View {
    @Environment(\.colorScheme) private var colorScheme
    private let model: NFLDraftRoomModel
    private let chosen: String?
    private let shown: Int
    private let enabled: Bool
    private let actions: NFLDraftRoomActions

    public init(
        model: NFLDraftRoomModel, chosen: String?, shown: Int, enabled: Bool, actions: NFLDraftRoomActions
    ) {
        self.model = model
        self.chosen = chosen
        self.shown = shown
        self.enabled = enabled
        self.actions = actions
    }

    /// The board's first rows, and how many more each Show more adds.
    public static let firstRows = 20
    public static let moreRows = 30

    public var body: some View {
        VStack(alignment: .leading, spacing: Tokens.Space.s4) {
            head
            ForEach(model.offers) { offer in
                OfferCard(offer: offer, enabled: enabled, answer: actions.answer)
            }
            if !model.picks.isEmpty {
                picks
            }
            if !model.done {
                board
            }
            BasisText(NFLDraftWords.basis).padding(.horizontal, Tokens.Space.s3)
        }
        .padding(.vertical, Tokens.Space.s3)
    }

    private var head: some View {
        let theme = Theme(colorScheme)
        return VStack(alignment: .leading, spacing: Tokens.Space.s2) {
            Text(model.headline)
                .font(Faces.font(.num, size: Tokens.TypeScale.xl, weight: .bold))
                .textCase(.uppercase)
                .foregroundStyle(theme.color(model.memberTurn ? Tokens.Color.accentText : Tokens.Color.ink))
                .accessibilityAddTraits(.isHeader)
            HStack(alignment: .top, spacing: Tokens.Space.s4) {
                Figure(value: model.team, label: NFLDraftWords.team)
                Figure(value: model.capRoom, label: NFLDraftWords.capRoom)
                VStack(alignment: .leading, spacing: Tokens.Space.s1) {
                    SmallHead(text: NFLDraftWords.needs)
                    FlowRow(spacing: Tokens.Space.s1) {
                        ForEach(model.needs) { need in
                            Pill(need.text, tone: need.high ? .accent : .quiet)
                        }
                    }
                }
            }
        }
        .padding(.horizontal, Tokens.Space.s3)
    }

    static let pickColumns = [
        BoxColumn(id: "pick", title: NFLDraftWords.pick, width: .fixed(36), numeric: true),
        BoxColumn(id: "team", title: NFLDraftWords.team, width: .fixed(44), numeric: false),
        BoxColumn(id: "player", title: NFLDraftWords.player, width: .flex, numeric: false),
        BoxColumn(id: "position", title: NFLDraftWords.position, width: .fixed(48), numeric: false),
    ]

    private var picks: some View {
        VStack(alignment: .leading, spacing: Tokens.Space.s1) {
            SmallHead(text: NFLDraftWords.picksSoFar).padding(.horizontal, Tokens.Space.s3)
            BoxTable(columns: Self.pickColumns, rows: model.picks.map { pick in
                BoxRow(id: String(pick.overall), cells: [
                    BoxCell(String(pick.overall), tone: .muted),
                    BoxCell(pick.team, tone: .strong, sub: pick.traded ? NFLDraftWords.trade : nil),
                    BoxCell(pick.name),
                    BoxCell(pick.position, tone: .muted),
                ], mine: pick.mine)
            })
        }
    }

    private var board: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack {
                SmallHead(text: NFLDraftWords.rank)
                    .frame(width: 40, alignment: .leading)
                SmallHead(text: NFLDraftWords.player)
                SmallHead(text: NFLDraftWords.need).frame(width: 64, alignment: .trailing)
            }
            .padding(.horizontal, Tokens.Space.s3)
            .padding(.bottom, Tokens.Space.s1)
            ForEach(model.board.prefix(shown)) { prospect in
                Hairline()
                ProspectRow(
                    prospect: prospect, chosen: prospect.id == chosen, enabled: enabled && model.memberTurn
                ) { actions.choose(prospect.id) }
            }
            if model.board.count > shown {
                Hairline()
                QuietButton(NFLDraftWords.showMore, action: actions.more).padding(.horizontal, Tokens.Space.s3)
            }
        }
    }
}

/// A player on the board: his rank, name and school, his position, and the team's need there; a tap
/// chooses him while the member is on the clock.
struct ProspectRow: View {
    @Environment(\.colorScheme) private var colorScheme
    let prospect: NFLDraftRoomModel.Prospect
    let chosen: Bool
    let enabled: Bool
    let choose: () -> Void

    var body: some View {
        let theme = Theme(colorScheme)
        Button(action: choose) {
            HStack(spacing: Tokens.Space.s2) {
                Text(String(prospect.rank))
                    .font(Faces.font(.num, size: Tokens.TypeScale.lg, weight: .bold))
                    .monospacedDigit()
                    .foregroundStyle(theme.color(Tokens.Color.ink3))
                    .frame(width: 40, alignment: .leading)
                VStack(alignment: .leading, spacing: 0) {
                    Text(prospect.name)
                        .font(Faces.font(.ui, size: Tokens.TypeScale.md, weight: .semibold))
                        .foregroundStyle(theme.color(Tokens.Color.ink))
                        .lineLimit(1)
                    Text(prospect.school)
                        .font(Faces.font(.ui, size: Tokens.TypeScale.xs))
                        .foregroundStyle(theme.color(Tokens.Color.ink3))
                        .lineLimit(1)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                PositionPill(prospect.position, minWidth: 44)
                // The need's column keeps its width on a row with none, so every position lines up.
                ZStack(alignment: .trailing) {
                    Color.clear
                    if let need = prospect.need {
                        Pill(need, tone: prospect.high ? .accent : .quiet)
                    }
                }
                .frame(width: 64, height: 20)
            }
            .padding(.horizontal, Tokens.Space.s3)
            .padding(.vertical, Tokens.Space.s2)
            .background(chosen ? theme.color(Tokens.Color.accentWash) : .clear)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
        .accessibilityAddTraits(chosen ? [.isButton, .isSelected] : .isButton)
    }
}

/// A computer team's offer to the member: who offers, what they give and get, their reasons in the
/// API's words, and the two answers.
struct OfferCard: View {
    @Environment(\.colorScheme) private var colorScheme
    let offer: NFLDraftRoomModel.Offer
    let enabled: Bool
    let answer: (String, Bool) -> Void

    var body: some View {
        let theme = Theme(colorScheme)
        VStack(alignment: .leading, spacing: Tokens.Space.s2) {
            SmallHead(text: NFLDraftWords.offers)
            Text(offer.head)
                .font(Faces.font(.ui, size: Tokens.TypeScale.md, weight: .bold))
                .foregroundStyle(theme.color(Tokens.Color.ink))
            HStack(alignment: .top, spacing: Tokens.Space.s3) {
                side(NFLDraftWords.theyGive, offer.theyGive)
                side(NFLDraftWords.theyGet, offer.theyGet)
            }
            ForEach(offer.reasons, id: \.self) { Sentence(text: $0) }
            HStack(spacing: Tokens.Space.s3) {
                QuietButton(NFLDraftWords.decline) { answer(offer.id, false) }.disabled(!enabled)
                Spacer()
                QuietButton(NFLDraftWords.accept) { answer(offer.id, true) }.disabled(!enabled)
            }
        }
        .padding(Tokens.Space.s3)
        .background(RoundedRectangle(cornerRadius: Tokens.Radius.md).fill(theme.color(Tokens.Color.surface)))
        .overlay(RoundedRectangle(cornerRadius: Tokens.Radius.md).strokeBorder(theme.color(Tokens.Color.line)))
        .padding(.horizontal, Tokens.Space.s3)
    }

    private func side(_ head: String, _ assets: [String]) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            SmallHead(text: head)
            ForEach(assets, id: \.self) { Sentence(text: $0) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
