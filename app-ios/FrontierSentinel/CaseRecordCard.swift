import SwiftUI

/// One editable field of the case record (contract 1), with how it reads and how an edit is written back.
enum RecordFieldKey: String, CaseIterable, Identifiable {
    case patient, age, sex, village, symptoms, onset, dangerSigns, rdt, events, animalDeaths, outcome

    var id: String { rawValue }

    var label: String {
        switch self {
        case .patient: return "Patient"
        case .age: return "Age"
        case .sex: return "Sex"
        case .village: return "Village"
        case .symptoms: return "Symptoms"
        case .onset: return "Onset"
        case .dangerSigns: return "Danger signs"
        case .rdt: return "Malaria RDT"
        case .events: return "Events"
        case .animalDeaths: return "Animal deaths nearby"
        case .outcome: return "Outcome"
        }
    }

    var symbol: String {
        switch self {
        case .patient: return "person.fill"
        case .age: return "birthday.cake"
        case .sex: return "figure.stand"
        case .village: return "mappin.and.ellipse"
        case .symptoms: return "thermometer.medium"
        case .onset: return "calendar"
        case .dangerSigns: return "exclamationmark.triangle.fill"
        case .rdt: return "testtube.2"
        case .events: return "person.3.fill"
        case .animalDeaths: return "pawprint.fill"
        case .outcome: return "cross.case.fill"
        }
    }

    /// Shown under the text field when editing.
    var hint: String {
        switch self {
        case .patient: return "Pseudonym only. Never a real name."
        case .age: return "Age in years, for example 2 or 0.5."
        case .sex: return "F or M."
        case .symptoms, .dangerSigns: return "Separate with commas."
        case .onset: return "Days since the first symptom."
        case .rdt: return "positive, negative or not done."
        case .events: return "Type, date and village, one event per line."
        case .animalDeaths: return "Yes or No."
        case .village: return "Village name."
        case .outcome: return "For example referred, treated at home, recovered or died."
        }
    }

    var keyboard: UIKeyboardType {
        switch self {
        case .age: return .decimalPad
        case .onset: return .numberPad
        default: return .default
        }
    }

    func value(_ r: CaseRecord) -> String? {
        switch self {
        case .patient: return r.patient?.ref
        case .age:
            guard let a = r.patient?.ageYears else { return nil }
            return a == a.rounded() ? "\(Int(a))" : String(format: "%.1f", a)
        case .sex: return r.patient?.sex
        case .village: return r.village?.name
        case .symptoms: return Self.list(r.symptoms)
        case .onset: return r.onsetDaysAgo.map { String($0) }
        case .dangerSigns: return Self.list(r.dangerSigns)
        case .rdt: return r.rdtMalaria
        case .events: return Self.events(r, forEditing: true)
        case .animalDeaths: return r.animalDeathsNearby.map { $0 ? "Yes" : "No" }
        case .outcome: return r.outcome
        }
    }

    /// How the field reads on the card.
    func display(_ r: CaseRecord) -> String? {
        let text = self == .events ? Self.events(r, forEditing: false) : value(r)
        guard let v = text, !v.isEmpty else { return nil }
        switch self {
        case .age: return v == "1" ? "1 year" : "\(v) years"
        case .onset: return v == "1" ? "1 day ago" : "\(v) days ago"
        case .rdt, .outcome, .events: return v.prefix(1).uppercased() + v.dropFirst()
        default: return v
        }
    }

    func set(_ raw: String, on r: inout CaseRecord) {
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        let empty = text.isEmpty
        var p = r.patient ?? Patient()
        switch self {
        case .patient: p.ref = empty ? nil : text; r.patient = p
        case .age: p.ageYears = Double(text.replacingOccurrences(of: ",", with: ".")); r.patient = p
        case .sex: p.sex = empty ? nil : text.uppercased(); r.patient = p
        case .village:
            var v = r.village ?? Village()
            v.name = empty ? nil : text
            r.village = v
        case .symptoms: r.symptoms = Self.split(text)
        case .onset: r.onsetDaysAgo = Int(text)
        case .dangerSigns: r.dangerSigns = Self.split(text)
        case .rdt: r.rdtMalaria = empty ? nil : text.lowercased()
        case .events:
            r.events = text.split(separator: "\n").compactMap { line in
                let parts = line.split(separator: ",", omittingEmptySubsequences: false).map { part -> String? in
                    let value = part.trimmingCharacters(in: .whitespaces)
                    return value.isEmpty ? nil : value
                }
                guard let type = parts.first ?? nil else { return nil }
                return CaseEvent(type: type.lowercased(), date: parts.count > 1 ? parts[1] : nil,
                                 village: parts.count > 2 ? parts[2] : nil)
            }
        case .animalDeaths:
            let t = text.lowercased()
            r.animalDeathsNearby = empty ? nil : (t.hasPrefix("y") || t == "true")
        case .outcome: r.outcome = empty ? nil : text.lowercased()
        }
    }

    private static func events(_ record: CaseRecord, forEditing: Bool) -> String? {
        guard let events = record.events, !events.isEmpty else { return nil }
        return events.map { event in
            let date = event.date ?? (forEditing && event.village != nil ? "" : nil)
            return [event.type, date, event.village].compactMap { $0 }.joined(separator: ", ")
        }.joined(separator: "\n")
    }

    private static func list(_ items: [String]?) -> String? {
        guard let items, !items.isEmpty else { return nil }
        return items.joined(separator: ", ")
    }

    private static func split(_ text: String) -> [String] {
        text.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
    }
}

/// The Review card: the structured record exactly as it will be sent. Tap a field to fix it, then Send.
struct ReviewCard: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    let record: CaseRecord
    let status: Delivery
    let online: Bool
    let edited: Set<String>
    var onEdit: (RecordFieldKey) -> Void
    var onSend: () -> Void

    private var urgent: [String] { (record.signals ?? []).filter { Signal.urgent.contains($0) } }
    private var other: [String] { (record.signals ?? []).filter { !Signal.urgent.contains($0) } }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .center) {
                Text("Review")
                    .font(.title2.bold())
                Spacer()
                DeliveryPill(status: status, online: online)
            }
            Text(subtitle)
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityIdentifier("reviewSubtitle")

            if !urgent.isEmpty || !other.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    Text("Signals").sectionLabel()
                    FlowChips(urgent: urgent, other: other)
                }
            }

            VStack(spacing: 0) {
                let keys = RecordFieldKey.allCases
                ForEach(Array(keys.enumerated()), id: \.element) { i, key in
                    Button { onEdit(key) } label: {
                        FieldRow(key: key, value: key.display(record),
                                 alarm: isAlarm(key), edited: edited.contains(key.rawValue))
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("field_\(key.rawValue)")
                    if i < keys.count - 1 { Divider().padding(.leading, 44) }
                }
            }

            Button(action: onSend) {
                Label(sendTitle, systemImage: sendSymbol)
                    .font(.headline)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 15)
                    .foregroundStyle(status == .review ? .white : Theme.accent)
                    .background(status == .review ? AnyShapeStyle(Theme.accent) : AnyShapeStyle(Theme.accent.opacity(0.12)),
                                in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                    .contentTransition(.symbolEffect(.replace))
                    .animation(reduceMotion ? nil : .spring(duration: 0.34), value: sendTitle)
            }
            .buttonStyle(PressScaleStyle())
            .disabled(status != .review)
            .accessibilityIdentifier("sendRecordButton")

            Text(footer)
                .font(.caption)
                .foregroundStyle(.tertiary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .sentinelCard()
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("reviewCard")
        .sensoryFeedback(.impact(weight: .light), trigger: status) { _, newValue in
            newValue == .sent
        }
    }

    private func isAlarm(_ key: RecordFieldKey) -> Bool {
        switch key {
        case .dangerSigns: return !(record.dangerSigns ?? []).isEmpty
        case .animalDeaths: return record.animalDeathsNearby == true
        default: return false
        }
    }

    private var subtitle: String {
        switch status {
        case .review: return "This is exactly what goes to the district. Tap a field to fix it, then Send."
        case .pending: return online ? "Uploading to the district dashboard." : "Saved on this phone. Sends by itself when signal returns."
        case .sent: return "Sent to the district dashboard."
        }
    }

    private var sendTitle: String {
        switch status {
        case .review: return "Send"
        case .pending: return online ? "Sending" : "Queued"
        case .sent: return "Sent"
        }
    }

    private var sendSymbol: String {
        switch status {
        case .review: return "paperplane.fill"
        case .pending: return online ? "arrow.up.circle" : "clock"
        case .sent: return "checkmark.circle.fill"
        }
    }

    private var footer: String {
        [record.reporterId, String(record.recordId.prefix(8)), record.modelId].compactMap { $0 }.joined(separator: "  ·  ")
    }
}

struct DeliveryPill: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    let status: Delivery
    let online: Bool

    var body: some View {
        Label(text, systemImage: symbol)
            .font(.subheadline.weight(.semibold))
            .fixedSize(horizontal: false, vertical: true)
            .foregroundStyle(color)
            .padding(.horizontal, 12)
            .padding(.vertical, 6)
            .background(color.opacity(0.14), in: Capsule())
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("status_\(text.lowercased())")
            .contentTransition(.symbolEffect(.replace))
            .animation(reduceMotion ? nil : .spring(duration: 0.34), value: text)
    }

    private var text: String {
        switch status {
        case .review: return "Review"
        case .pending: return online ? "Sending" : "Queued"
        case .sent: return "Sent"
        }
    }

    private var symbol: String {
        switch status {
        case .review: return "pencil"
        case .pending: return online ? "arrow.up.circle.fill" : "clock.fill"
        case .sent: return "checkmark.circle.fill"
        }
    }

    private var color: Color {
        switch status {
        case .review: return .secondary
        case .pending: return online ? Theme.accent : Color(uiColor: .systemGray)
        case .sent: return Theme.accent
        }
    }
}

struct FieldRow: View {
    let key: RecordFieldKey
    let value: String?
    var alarm = false
    var edited = false

    var body: some View {
        HStack(alignment: .center, spacing: 12) {
            Image(systemName: key.symbol)
                .font(.body)
                .foregroundStyle(alarm ? Theme.alarm : Theme.accent)
                .frame(width: 30)
            VStack(alignment: .leading, spacing: 2) {
                if edited {
                    ViewThatFits(in: .horizontal) {
                        HStack(spacing: 6) {
                            fieldName
                            editedMark
                        }
                        .fixedSize(horizontal: true, vertical: false)
                        VStack(alignment: .leading, spacing: 2) {
                            fieldName
                            editedMark
                        }
                    }
                } else {
                    fieldName
                }
                Text(value ?? "Not recorded")
                    .font(.body)
                    .foregroundStyle(value == nil ? AnyShapeStyle(.tertiary) : alarm ? AnyShapeStyle(Theme.alarm) : AnyShapeStyle(.primary))
                    .fixedSize(horizontal: false, vertical: true)
                    .multilineTextAlignment(.leading)
            }
            Spacer(minLength: 0)
            Image(systemName: "chevron.right")
                .font(.footnote.weight(.semibold))
                .foregroundStyle(.tertiary)
        }
        .padding(.vertical, 10)
        .frame(minHeight: 44)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }

    private var fieldName: some View {
        Text(key.label)
            .font(.footnote)
            .foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }

    private var editedMark: some View {
        Text("Edited")
            .font(.caption2.weight(.semibold))
            .foregroundStyle(Theme.accent)
            .accessibilityIdentifier("editedMark_\(key.rawValue)")
    }
}

struct FlowChips: View {
    let urgent: [String]
    let other: [String]

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(urgent, id: \.self) { SignalChip(signal: $0, urgent: true) }
            ForEach(other, id: \.self) { SignalChip(signal: $0, urgent: false) }
        }
    }
}

struct SignalChip: View {
    let signal: String
    let urgent: Bool

    var body: some View {
        Label(Signal.label(signal), systemImage: urgent ? "exclamationmark.triangle.fill" : "info.circle.fill")
            .font(.subheadline.weight(.semibold))
            .fixedSize(horizontal: false, vertical: true)
            .foregroundStyle(urgent ? Theme.alarm : .secondary)
            .padding(.horizontal, 12)
            .padding(.vertical, 7)
            .background((urgent ? Theme.alarm : Color.gray).opacity(0.12), in: Capsule())
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("signal_\(signal)")
    }
}

/// Edit one record field. Opens focused, with the current value ready to change.
struct EditFieldSheet: View {
    let key: RecordFieldKey
    @State var text: String
    var onSave: (String) -> Void
    @Environment(\.dismiss) private var dismiss
    @Environment(\.dynamicTypeSize) private var typeSize
    @FocusState private var focused: Bool

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField(key.label, text: $text, axis: key.keyboard == .default ? .vertical : .horizontal)
                        .keyboardType(key.keyboard)
                        .focused($focused)
                        .frame(minHeight: 44)
                        .accessibilityIdentifier("editFieldText")
                } footer: {
                    Text(key.hint)
                }
            }
            .scrollDismissesKeyboard(.interactively)
            .navigationTitle(key.label)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }.accessibilityIdentifier("editCancel")
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { onSave(text); dismiss() }
                        .fontWeight(.semibold)
                        .accessibilityIdentifier("editSave")
                }
            }
            .onAppear { focused = true }
        }
        .presentationDetents(typeSize >= .xxLarge ? [.large] : [.medium, .large])
        .tint(Theme.accent)
    }
}

struct PressScaleStyle: ButtonStyle {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed && !reduceMotion ? 0.97 : 1)
            .animation(reduceMotion ? nil : .spring(duration: 0.15), value: configuration.isPressed)
    }
}
