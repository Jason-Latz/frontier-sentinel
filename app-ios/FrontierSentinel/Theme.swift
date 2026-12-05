import SwiftUI

/// Apple Health light look: system grouped backgrounds, white cards, teal for normal, Health pink-red for alerts.
enum Theme {
    static let accent = Color(red: 0x30 / 255, green: 0xB0 / 255, blue: 0xC7 / 255)
    static let alarm = Color(red: 1.0, green: 0x2D / 255, blue: 0x55 / 255)
    static let background = Color(uiColor: .systemGroupedBackground)
    static let card = Color(uiColor: .secondarySystemGroupedBackground)
    static let fill = Color(uiColor: .tertiarySystemFill)
    static let secondaryText = Color.secondary

    static let cardRadius: CGFloat = 20
    static let spacing: CGFloat = 16
}

extension View {
    func sentinelCard(padding: CGFloat = 18) -> some View {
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
