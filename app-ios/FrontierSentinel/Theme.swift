import SwiftUI

/// Native iOS look: system backgrounds and text colors, one accent, and red reserved for urgent signals.
enum Theme {
    static let accent = Color(red: 0.0, green: 0.48, blue: 0.56)
    static let background = Color(uiColor: .systemGroupedBackground)
    static let card = Color(uiColor: .secondarySystemGroupedBackground)
    static let fill = Color(uiColor: .tertiarySystemFill)
    static let secondaryText = Color.secondary
    static let alarm = Color(red: 0.75, green: 0.15, blue: 0.19)

    static let cardRadius: CGFloat = 22
    static let spacing: CGFloat = 20
}

extension View {
    func sentinelCard(padding: CGFloat = 20) -> some View {
        self
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.card, in: RoundedRectangle(cornerRadius: Theme.cardRadius, style: .continuous))
    }

    func sectionLabel() -> some View {
        self
            .font(.footnote.weight(.semibold))
            .foregroundStyle(.secondary)
            .textCase(.uppercase)
    }
}
