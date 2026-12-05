import SwiftUI

struct FollowUpSection: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var recorder: Recorder

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("FOLLOW-UP QUESTIONS")
                .font(.caption.weight(.heavy)).kerning(1.2)
                .foregroundStyle(Theme.secondaryText)
            ForEach(Array(model.followUps.enumerated()), id: \.element.id) { i, f in
                HStack(alignment: .center, spacing: 12) {
                    VStack(alignment: .leading, spacing: 6) {
                        Text(f.question)
                            .font(.title3.weight(.semibold))
                            .foregroundStyle(.white)
                            .fixedSize(horizontal: false, vertical: true)
                        switch f.state {
                        case .answered:
                            Label(f.answer ?? "Answered", systemImage: "checkmark.circle.fill")
                                .font(.body)
                                .foregroundStyle(Theme.secondaryText)
                                .accessibilityIdentifier("followUpAnswer_\(i)")
                        case .sending:
                            Text("Sending...").font(.body).foregroundStyle(Theme.secondaryText)
                        case .queued:
                            Label("Saved, sends when signal returns", systemImage: "tray.and.arrow.up")
                                .font(.body).foregroundStyle(Theme.secondaryText)
                        case .open:
                            Text(model.recordingTarget == .followUp(i) ? "Listening. Release to send." : "Hold the mic to answer")
                                .font(.body).foregroundStyle(Theme.secondaryText)
                        }
                    }
                    Spacer(minLength: 0)
                    if f.state != .answered {
                        HoldToTalkButton(
                            isRecording: model.recordingTarget == .followUp(i),
                            level: recorder.level,
                            size: 56,
                            identifier: "followUpMic_\(i)",
                            label: "Hold to answer: \(f.question)",
                            onStart: { model.beginHold(.followUp(i)) },
                            onEnd: { model.endHold() })
                    }
                }
                .padding(14)
                .background(Theme.card, in: RoundedRectangle(cornerRadius: 16))
            }
        }
    }
}
