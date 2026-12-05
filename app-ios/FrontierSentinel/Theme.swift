import SwiftUI

enum Theme {
    static let background = Color(red: 0.035, green: 0.04, blue: 0.055)
    static let card = Color(red: 0.10, green: 0.11, blue: 0.13)
    static let cardRaised = Color(red: 0.15, green: 0.16, blue: 0.19)
    static let secondaryText = Color(white: 0.68)
    static let accent = Color(red: 0.55, green: 0.78, blue: 1.0)

    // The single alarm color, amber to red, used only for urgent signals.
    static let amber = Color(red: 1.0, green: 0.70, blue: 0.0)
    static let red = Color(red: 0.94, green: 0.22, blue: 0.16)
    static let alarm = LinearGradient(colors: [amber, red], startPoint: .leading, endPoint: .trailing)
}
