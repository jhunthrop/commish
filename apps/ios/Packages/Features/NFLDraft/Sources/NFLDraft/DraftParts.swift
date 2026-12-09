import CommishCore
import CommishDesign
import SwiftUI

/// A labelled group of chips that wrap, every one in sight (the setup's teams, rounds and speed).
struct ChipGroup: View {
    let label: String
    let chips: [NFLDraftChip]
    let choose: (String) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: Tokens.Space.s2) {
            SmallHead(text: label)
            FlowRow(spacing: Tokens.Space.s2) {
                ForEach(chips) { chip in
                    ChoiceChip(chip.label, pressed: chip.pressed) { choose(chip.value) }
                }
            }
        }
        .padding(.horizontal, Tokens.Space.s3)
    }
}

/// A part's small head in the interface face, uppercase and quiet (the web's column heads).
struct SmallHead: View {
    @Environment(\.colorScheme) private var colorScheme
    let text: String

    var body: some View {
        Text(text)
            .font(Faces.font(.ui, size: Tokens.TypeScale.xs, weight: .semibold))
            .textCase(.uppercase)
            .tracking(Tokens.TypeScale.xs * 0.06)
            .foregroundStyle(Theme(colorScheme).color(Tokens.Color.ink3))
            .frame(maxWidth: .infinity, alignment: .leading)
            .accessibilityAddTraits(.isHeader)
    }
}

/// The screen's title in the number face, uppercase, as the mock's setup draws its own.
struct PageTitle: View {
    @Environment(\.colorScheme) private var colorScheme
    let text: String
    let aside: String?

    var body: some View {
        let theme = Theme(colorScheme)
        VStack(alignment: .leading, spacing: Tokens.Space.s1) {
            Text(text)
                .font(Faces.font(.num, size: Tokens.TypeScale.display, weight: .bold))
                .textCase(.uppercase)
                .foregroundStyle(theme.color(Tokens.Color.ink))
                .accessibilityAddTraits(.isHeader)
            if let aside {
                Text(aside)
                    .font(Faces.font(.ui, size: Tokens.TypeScale.sm))
                    .foregroundStyle(theme.color(Tokens.Color.ink2))
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, Tokens.Space.s3)
    }
}

/// A figure with its label under it: the room's cap room, a grade's parts.
struct Figure: View {
    @Environment(\.colorScheme) private var colorScheme
    let value: String
    let label: String
    var gain: Bool?

    var body: some View {
        let theme = Theme(colorScheme)
        VStack(alignment: .leading, spacing: 0) {
            Text(value)
                .font(Faces.font(.num, size: Tokens.TypeScale.xl, weight: .bold))
                .monospacedDigit()
                .foregroundStyle(theme.color(ink))
                .lineLimit(1)
                .fixedSize()
            Text(label)
                .font(Faces.font(.ui, size: Tokens.TypeScale.xs, weight: .medium))
                .foregroundStyle(theme.color(Tokens.Color.ink3))
                .lineLimit(1)
        }
        .accessibilityElement(children: .combine)
    }

    private var ink: ThemedColor {
        switch gain {
        case true?: Tokens.Color.gainInk
        case false?: Tokens.Color.lossInk
        case nil: Tokens.Color.ink
        }
    }
}

/// One plain sentence in the small face: a problem, a reason, a refusal.
struct Sentence: View {
    @Environment(\.colorScheme) private var colorScheme
    let text: String
    var loss = false

    var body: some View {
        Text(text)
            .font(Faces.font(.ui, size: Tokens.TypeScale.sm))
            .foregroundStyle(Theme(colorScheme).color(loss ? Tokens.Color.lossInk : Tokens.Color.ink2))
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// The verb pinned at a screen's foot, the bar's line above it, a sentence over it when one is due.
struct FootBar<Extra: View>: View {
    @Environment(\.colorScheme) private var colorScheme
    let note: String?
    let verb: String
    let enabled: Bool
    let action: () -> Void
    @ViewBuilder let extra: () -> Extra

    var body: some View {
        let theme = Theme(colorScheme)
        VStack(alignment: .leading, spacing: Tokens.Space.s2) {
            if let note {
                Sentence(text: note, loss: true)
            }
            HStack(spacing: Tokens.Space.s3) {
                extra()
                Verb(verb, enabled: enabled, action: action)
            }
        }
        .padding(.horizontal, Tokens.Space.s3)
        .padding(.vertical, Tokens.Space.s2)
        .frame(maxWidth: .infinity)
        .background(theme.color(Tokens.Color.bg))
        .overlay(alignment: .top) { Hairline() }
    }
}

/// A screen drawn live in a scroll with its bar pinned at the foot, or drawn still with the bar under it
/// (a snapshot cannot draw a scroll view's content).
struct Scrolled<Content: View, Bar: View>: View {
    @Environment(\.colorScheme) private var colorScheme
    let live: Bool
    @ViewBuilder let content: () -> Content
    @ViewBuilder let bar: () -> Bar

    var body: some View {
        Group {
            if live {
                ScrollView { content() }
                    .safeAreaInset(edge: .bottom, spacing: 0) { bar() }
            } else {
                VStack(spacing: 0) {
                    content()
                    bar()
                }
            }
        }
        .background(Theme(colorScheme).color(Tokens.Color.bg))
    }
}
