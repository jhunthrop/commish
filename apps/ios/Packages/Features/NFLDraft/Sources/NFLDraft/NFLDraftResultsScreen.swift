import CommishCore
import CommishDesign
import SwiftUI

/// The grades (/nfl-draft/[id]/results at 390), one block per team the member ran: the letter large and
/// where it sits among the computer's drafts, its parts as figures, each pick against its slot with the
/// need it filled, and each trade in the team's own count and a neutral one.
public struct NFLDraftResultsScreen: View {
    private let grades: [NFLDraftGradeModel]

    public init(grades: [NFLDraftGradeModel]) {
        self.grades = grades
    }

    public var body: some View {
        VStack(alignment: .leading, spacing: Tokens.Space.s5) {
            PageTitle(text: NFLDraftWords.grades, aside: nil)
            ForEach(grades) { TeamGradeView(grade: $0) }
            BasisText(NFLDraftWords.gradesBasis).padding(.horizontal, Tokens.Space.s3)
            BasisText(NFLDraftWords.basis).padding(.horizontal, Tokens.Space.s3)
        }
        .padding(.vertical, Tokens.Space.s4)
    }
}

struct TeamGradeView: View {
    @Environment(\.colorScheme) private var colorScheme
    let grade: NFLDraftGradeModel

    static let pickColumns = [
        BoxColumn(id: "pick", title: NFLDraftWords.pick, width: .fixed(36), numeric: true),
        BoxColumn(id: "player", title: NFLDraftWords.player, width: .flex, numeric: false),
        BoxColumn(id: "slot", title: NFLDraftWords.vsSlot, width: .fixed(56), numeric: true),
        BoxColumn(id: "need", title: NFLDraftWords.need, width: .fixed(56), numeric: false),
        BoxColumn(id: "grade", title: NFLDraftWords.grade, width: .fixed(44), numeric: true),
    ]

    static let tradeColumns = [
        BoxColumn(id: "gave", title: NFLDraftWords.youGive, width: .flex, numeric: false),
        BoxColumn(id: "got", title: NFLDraftWords.youGet, width: .flex, numeric: false),
        BoxColumn(id: "own", title: NFLDraftWords.ownCount, width: .fixed(48), numeric: true),
        BoxColumn(id: "neutral", title: NFLDraftWords.neutral, width: .fixed(56), numeric: true),
        BoxColumn(id: "grade", title: NFLDraftWords.grade, width: .fixed(44), numeric: true),
    ]

    var body: some View {
        let theme = Theme(colorScheme)
        VStack(alignment: .leading, spacing: Tokens.Space.s3) {
            HStack(alignment: .center, spacing: Tokens.Space.s3) {
                Text(grade.letter)
                    .font(Faces.font(.num, size: Tokens.TypeScale.xxl, weight: .bold))
                    .foregroundStyle(theme.color(Tokens.Color.accentText))
                VStack(alignment: .leading, spacing: 2) {
                    Text(grade.team)
                        .font(Faces.font(.num, size: Tokens.TypeScale.xl, weight: .bold))
                        .foregroundStyle(theme.color(Tokens.Color.ink))
                    Sentence(text: grade.percentile)
                }
            }
            .padding(.horizontal, Tokens.Space.s3)
            .accessibilityElement(children: .combine)
            FlowRow(spacing: Tokens.Space.s4) {
                ForEach(grade.parts) { Figure(value: $0.value, label: $0.label, gain: $0.gain) }
            }
            .padding(.horizontal, Tokens.Space.s3)
            BoxTable(columns: Self.pickColumns, rows: grade.picks.map { pick in
                BoxRow(id: String(pick.overall), cells: [
                    BoxCell(String(pick.overall), tone: .muted),
                    BoxCell(pick.name, tone: .strong, sub: pick.position),
                    BoxCell(pick.vsSlot, tone: pick.gain ? .gain : .loss),
                    BoxCell(pick.need),
                    BoxCell(pick.letter, tone: .strong),
                ])
            })
            if !grade.trades.isEmpty {
                VStack(alignment: .leading, spacing: Tokens.Space.s1) {
                    SmallHead(text: NFLDraftWords.tradesPart).padding(.horizontal, Tokens.Space.s3)
                    trades
                }
            }
        }
    }

    /// Each trade: a side's first piece with the rest under it, so a package reads whole.
    private var trades: some View {
        BoxTable(columns: Self.tradeColumns, rows: grade.trades.map { trade in
            BoxRow(id: String(trade.id), cells: [
                cell(trade.gave),
                cell(trade.got),
                BoxCell(trade.own, tone: .gain),
                BoxCell(trade.neutral, tone: .muted),
                BoxCell(trade.letter, tone: .strong),
            ])
        })
    }

    /// A side's first piece, the rest under it.
    private func cell(_ pieces: [String]) -> BoxCell {
        let rest = pieces.dropFirst()
        return BoxCell(pieces.first ?? "", sub: rest.isEmpty ? nil : rest.joined(separator: ", "))
    }
}
