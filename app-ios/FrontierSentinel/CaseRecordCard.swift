import SwiftUI

/// The structured case record built from the conversation. Red is used only for urgent signals and danger signs.
struct CaseRecordCard: View {
    let record: CaseRecord

    private var urgent: [String] { (record.signals ?? []).filter { Signal.urgent.contains($0) } }
    private var other: [String] { (record.signals ?? []).filter { !Signal.urgent.contains($0) } }

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            HStack(alignment: .firstTextBaseline) {
                Label("Case record", systemImage: "doc.text.fill")
                    .font(.headline)
                    .foregroundStyle(Theme.accent)
                Spacer()
                Text(String(record.recordId.prefix(8)))
                    .font(.footnote.monospaced())
                    .foregroundStyle(.secondary)
            }

            if let p = record.patient {
                Text(patientLine(p))
                    .font(.title2.bold())
            }

            if !urgent.isEmpty || !other.isEmpty {
                VStack(alignment: .leading, spacing: 8) {
                    ForEach(urgent, id: \.self) { SignalChip(signal: $0, urgent: true) }
                    ForEach(other, id: \.self) { SignalChip(signal: $0, urgent: false) }
                }
            }

            VStack(spacing: 0) {
                let rows = fields
                ForEach(Array(rows.enumerated()), id: \.offset) { i, f in
                    FieldRow(field: f)
                    if i < rows.count - 1 { Divider().padding(.leading, 40) }
                }
            }

            if let json = try? String(data: JSON.encoder.encode(record), encoding: .utf8) {
                ShareLink(item: json, subject: Text("Case record"), message: Text("Sentinel case record")) {
                    Label("Share record", systemImage: "square.and.arrow.up")
                        .font(.body.weight(.semibold))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 12)
                        .background(Theme.accent.opacity(0.10), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                }
            }
        }
        .sentinelCard()
        .overlay(
            RoundedRectangle(cornerRadius: Theme.cardRadius, style: .continuous)
                .strokeBorder(Theme.alarm.opacity(urgent.isEmpty ? 0 : 0.6), lineWidth: 1.5)
        )
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("caseRecordCard")
    }

    private var fields: [RecordField] {
        let danger = record.dangerSigns ?? []
        let candidates: [RecordField?] = [
            RecordField(symbol: "mappin.and.ellipse", label: "Village", value: record.village?.name),
            RecordField(symbol: "thermometer.medium", label: "Symptoms", value: record.symptoms?.joined(separator: ", ")),
            RecordField(symbol: "calendar", label: "Onset", value: record.onsetDaysAgo.map { $0 == 1 ? "1 day ago" : "\($0) days ago" }),
            RecordField(symbol: "exclamationmark.triangle", label: "Danger signs",
                        value: danger.isEmpty ? "None reported" : danger.joined(separator: ", "), alarm: !danger.isEmpty),
            RecordField(symbol: "testtube.2", label: "Malaria RDT", value: record.rdtMalaria?.capitalized),
            RecordField(symbol: "person.3", label: "Events", value: eventsText),
            RecordField(symbol: "pawprint", label: "Animal deaths",
                        value: record.animalDeathsNearby.map { $0 ? "Yes" : "No" } ?? "Not asked yet",
                        alarm: record.animalDeathsNearby == true),
            RecordField(symbol: "heart.text.square", label: "Outcome", value: record.outcome?.capitalized),
            RecordField(symbol: "person.text.rectangle", label: "Reporter", value: record.reporterId),
            RecordField(symbol: "cpu", label: "Model", value: record.modelId),
        ]
        return candidates.compactMap { f in
            guard let f, let v = f.value, !v.isEmpty else { return nil }
            return f
        }
    }

    private var eventsText: String {
        let e = record.events ?? []
        if e.isEmpty { return "None reported" }
        return e.map { [$0.type.capitalized, $0.date, $0.village].compactMap { $0 }.joined(separator: ", ") }.joined(separator: "\n")
    }

    private func patientLine(_ p: Patient) -> String {
        var parts: [String] = []
        if let a = p.ageYears { parts.append(a == a.rounded() ? "\(Int(a)) years" : String(format: "%.1f years", a)) }
        if let s = p.sex { parts.append(s) }
        if let r = p.ref { parts.append(r) }
        return parts.joined(separator: " · ")
    }
}

struct RecordField {
    var symbol: String
    var label: String
    var value: String?
    var alarm = false
}

struct FieldRow: View {
    let field: RecordField

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            Image(systemName: field.symbol)
                .font(.body)
                .foregroundStyle(field.alarm ? Theme.alarm : .secondary)
                .frame(width: 28)
            VStack(alignment: .leading, spacing: 2) {
                Text(field.label)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Text(field.value ?? "")
                    .font(.body)
                    .foregroundStyle(field.alarm ? Theme.alarm : .primary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
        }
        .padding(.vertical, 10)
        .accessibilityElement(children: .combine)
    }
}

struct SignalChip: View {
    let signal: String
    let urgent: Bool

    var body: some View {
        Label(Signal.label(signal), systemImage: urgent ? "exclamationmark.triangle.fill" : "info.circle")
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(urgent ? .white : .primary)
            .padding(.horizontal, 12)
            .padding(.vertical, 7)
            .background(urgent ? AnyShapeStyle(Theme.alarm) : AnyShapeStyle(Theme.fill), in: Capsule())
            .accessibilityIdentifier("signal_\(signal)")
    }
}
