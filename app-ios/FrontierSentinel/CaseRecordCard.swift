import SwiftUI

struct CaseRecordCard: View {
    let record: CaseRecord

    private var urgent: [String] { (record.signals ?? []).filter { Signal.urgent.contains($0) } }
    private var other: [String] { (record.signals ?? []).filter { !Signal.urgent.contains($0) } }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Text("CASE RECORD")
                    .font(.caption.weight(.heavy)).kerning(1.2)
                    .foregroundStyle(Theme.secondaryText)
                Spacer()
                Text(String(record.recordId.prefix(8)))
                    .font(.callout.monospaced())
                    .foregroundStyle(Theme.secondaryText)
            }

            if !urgent.isEmpty || !other.isEmpty {
                FlowChips(signals: urgent, alarm: true)
                if !other.isEmpty { FlowChips(signals: other, alarm: false) }
            }

            if let p = record.patient {
                Text(patientLine(p))
                    .font(.title.bold())
                    .foregroundStyle(.white)
            }
            VStack(alignment: .leading, spacing: 10) {
                row("Village", record.village?.name)
                row("Symptoms", record.symptoms?.joined(separator: ", "))
                row("Onset", record.onsetDaysAgo.map { "\($0) days ago" })
                row("Danger signs", record.dangerSigns?.isEmpty == false ? record.dangerSigns!.joined(separator: ", ") : "None reported",
                    alarm: record.dangerSigns?.isEmpty == false)
                row("Malaria RDT", record.rdtMalaria)
                row("Events", eventsText)
                row("Animal deaths", record.animalDeathsNearby.map { $0 ? "Yes" : "No" } ?? "Not asked yet")
                row("Outcome", record.outcome?.capitalized)
                row("Reporter", record.reporterId)
                row("Model", record.modelId)
            }
            if let json = try? String(data: JSON.encoder.encode(record), encoding: .utf8) {
                ShareLink(item: json, subject: Text("Case record"), message: Text("Frontier Sentinel case record")) {
                    Label("Share record JSON", systemImage: "square.and.arrow.up")
                        .font(.headline)
                }
                .padding(.top, 2)
            }
        }
        .padding(18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.card, in: RoundedRectangle(cornerRadius: 20))
        .overlay(
            RoundedRectangle(cornerRadius: 20)
                .strokeBorder(urgent.isEmpty ? AnyShapeStyle(Color.white.opacity(0.12)) : AnyShapeStyle(Theme.alarm), lineWidth: urgent.isEmpty ? 1 : 3)
        )
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("caseRecordCard")
    }

    private var eventsText: String {
        let e = record.events ?? []
        if e.isEmpty { return "None reported" }
        return e.map { [$0.type.capitalized, $0.date, $0.village].compactMap { $0 }.joined(separator: ", ") }.joined(separator: "\n")
    }

    private func patientLine(_ p: Patient) -> String {
        var parts: [String] = []
        if let a = p.ageYears { parts.append(a == a.rounded() ? "\(Int(a)) y" : String(format: "%.1f y", a)) }
        if let s = p.sex { parts.append(s) }
        if let r = p.ref { parts.append(r) }
        return parts.joined(separator: " · ")
    }

    @ViewBuilder
    private func row(_ label: String, _ value: String?, alarm: Bool = false) -> some View {
        if let value, !value.isEmpty {
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                Text(label)
                    .font(.body.weight(.semibold))
                    .foregroundStyle(Theme.secondaryText)
                    .frame(width: 122, alignment: .leading)
                Text(value)
                    .font(.title3)
                    .foregroundStyle(alarm ? AnyShapeStyle(Theme.amber) : AnyShapeStyle(Color.white))
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

struct FlowChips: View {
    let signals: [String]
    let alarm: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(signals, id: \.self) { s in
                Label(Signal.label(s), systemImage: alarm ? "exclamationmark.triangle.fill" : "info.circle")
                    .font(.headline.weight(.heavy))
                    .foregroundStyle(alarm ? Color.black : Color.white)
                    .padding(.horizontal, 12).padding(.vertical, 8)
                    .background(alarm ? AnyShapeStyle(Theme.alarm) : AnyShapeStyle(Theme.cardRaised), in: Capsule())
                    .accessibilityIdentifier("signal_\(s)")
            }
        }
    }
}
