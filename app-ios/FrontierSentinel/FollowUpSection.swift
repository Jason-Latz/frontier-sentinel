import SwiftUI

/// Follow-up questions as chips. Hold a chip to answer it by voice; answered chips show what was heard.
struct FollowUpSection: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var recorder: Recorder

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Follow up").sectionLabel().padding(.leading, 4)
            ForEach(Array(model.followUps.enumerated()), id: \.element.id) { i, f in
                FollowUpChip(
                    followUp: f,
                    index: i,
                    isRecording: model.recordingTarget == .followUp(i),
                    level: recorder.level,
                    onStart: { model.beginHold(.followUp(i)) },
                    onEnd: { model.endHold() })
            }
            if model.followUps.contains(where: { $0.state == .open }) {
                Text("Hold a question to answer it.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .padding(.leading, 4)
            }
        }
    }
}

struct FollowUpChip: View {
    let followUp: FollowUp
    let index: Int
    var isRecording: Bool
    var level: Float
    var onStart: () -> Void
    var onEnd: () -> Void
    @State private var pressed = false

    var body: some View {
        if followUp.state == .answered {
            VStack(alignment: .leading, spacing: 6) {
                Label(followUp.question, systemImage: "checkmark.circle.fill")
                    .font(.body.weight(.semibold))
                    .foregroundStyle(.primary)
                    .symbolRenderingMode(.hierarchical)
                if let a = followUp.answer, !a.isEmpty {
                    Text(a)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .padding(.leading, 30)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("followUpAnswer_\(index)")
        } else {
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
                        .fixedSize(horizontal: false, vertical: true)
                    if let status {
                        Text(status)
                            .font(.footnote)
                            .foregroundStyle(isRecording ? .white.opacity(0.85) : .secondary)
                    }
                }
                Spacer(minLength: 0)
                if followUp.state == .sending { ProgressView() }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(
                RoundedRectangle(cornerRadius: 18, style: .continuous)
                    .fill(isRecording ? AnyShapeStyle(Theme.accent) : AnyShapeStyle(Theme.accent.opacity(0.10))))
            .overlay(
                RoundedRectangle(cornerRadius: 18, style: .continuous)
                    .strokeBorder(Theme.accent.opacity(isRecording ? 0 : 0.25), lineWidth: 1))
            .scaleEffect(pressed ? 0.98 : 1 + CGFloat(isRecording ? level : 0) * 0.02)
            .animation(.spring(duration: 0.2), value: pressed)
            .contentShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { _ in if !pressed { pressed = true; onStart() } }
                    .onEnded { _ in pressed = false; onEnd() }
            )
            .disabled(followUp.state != .open)
            .sensoryFeedback(.impact(weight: .light), trigger: pressed)
            .accessibilityElement(children: .combine)
            .accessibilityLabel("Hold to answer: \(followUp.question)")
            .accessibilityAddTraits(.isButton)
            .accessibilityIdentifier("followUpMic_\(index)")
        }
    }

    private var symbol: String {
        switch followUp.state {
        case .queued: return "tray.and.arrow.up"
        default: return isRecording ? "waveform" : "mic.fill"
        }
    }

    private var status: String? {
        if isRecording { return "Listening. Release to send." }
        switch followUp.state {
        case .sending: return "Sending"
        case .queued: return "Saved, sends when signal returns"
        default: return nil
        }
    }
}
