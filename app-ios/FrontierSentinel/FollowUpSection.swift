import SwiftUI

/// Follow-up questions. The big button answers the highlighted one; tapping a question answers that one instead.
struct FollowUpSection: View {
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Follow-up questions").sectionLabel()
                    .fixedSize(horizontal: false, vertical: true)
                Spacer()
                Text("\(answered) of \(model.followUps.count)")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: true, vertical: false)
            }
            .padding(.horizontal, 4)
            ForEach(Array(model.followUps.enumerated()), id: \.element.id) { i, f in
                FollowUpChip(
                    followUp: f,
                    index: i,
                    isNext: model.recordingTarget == nil && model.nextTarget == .followUp(i),
                    isRecording: model.recordingTarget == .followUp(i),
                    onTap: { model.toggleTalk(.followUp(i)) })
            }
        }
    }

    private var answered: Int { model.followUps.filter { $0.state == .answered }.count }
}

struct FollowUpChip: View {
    let followUp: FollowUp
    let index: Int
    var isNext: Bool
    var isRecording: Bool
    var onTap: () -> Void

    var body: some View {
        if followUp.state == .answered {
            VStack(alignment: .leading, spacing: 4) {
                Label(followUp.question, systemImage: "checkmark.circle.fill")
                    .font(.body.weight(.semibold))
                    .foregroundStyle(.primary)
                    .labelStyle(TintedIconLabel(tint: Theme.accent))
                if let a = followUp.answer, !a.isEmpty {
                    Text(a)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .padding(.leading, 32)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.card, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("followUpAnswer_\(index)")
        } else {
            Button(action: onTap) {
                HStack(spacing: 12) {
                    Image(systemName: symbol)
                        .font(.body.weight(.semibold))
                        .foregroundStyle(isRecording ? .white : Theme.accent)
                        .symbolEffect(.variableColor.iterative, isActive: isRecording)
                        .frame(width: 22)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(followUp.question)
                            .font(.body.weight(.semibold))
                            .foregroundStyle(isRecording ? .white : .primary)
                            .multilineTextAlignment(.leading)
                            .fixedSize(horizontal: false, vertical: true)
                        if let status {
                            Text(status)
                                .font(.footnote)
                                .foregroundStyle(isRecording ? .white.opacity(0.9) : .secondary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                    Spacer(minLength: 0)
                    if followUp.state == .sending { ProgressView() }
                }
                .padding(.horizontal, 16)
                .frame(minHeight: 44)
                .padding(.vertical, 12)
                .background(
                    RoundedRectangle(cornerRadius: 16, style: .continuous)
                        .fill(isRecording ? AnyShapeStyle(Theme.alarm) : AnyShapeStyle(Theme.card)))
                .overlay(
                    RoundedRectangle(cornerRadius: 16, style: .continuous)
                        .strokeBorder(Theme.accent.opacity(isNext ? 0.9 : 0), lineWidth: 2))
                .contentShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
            }
            .buttonStyle(PressScaleStyle())
            .disabled(followUp.state != .open)
            .accessibilityLabel(isRecording ? "Stop and send" : "Answer: \(followUp.question)")
            .accessibilityValue(status ?? "")
            .accessibilityIdentifier("followUpMic_\(index)")
        }
    }

    private var symbol: String {
        switch followUp.state {
        case .queued: return "clock"
        default: return isRecording ? "waveform" : "mic.fill"
        }
    }

    private var status: String? {
        if isRecording { return "Listening. Tap to stop." }
        switch followUp.state {
        case .sending: return "Sending"
        case .queued: return "Queued. Sends when signal returns."
        default: return isNext ? "Next. Tap the big button to answer." : nil
        }
    }
}

private struct TintedIconLabel: LabelStyle {
    let tint: Color
    func makeBody(configuration: Configuration) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            configuration.icon.foregroundStyle(tint)
            configuration.title
        }
    }
}
