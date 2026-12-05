import SwiftUI

struct ContentView: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var queue: UploadQueue
    @EnvironmentObject var recorder: Recorder
    @EnvironmentObject var speaker: Speaker
    @EnvironmentObject var onDevice: OnDeviceEngine
    @EnvironmentObject var recordSync: RecordSync
    @AppStorage(SettingsKey.simulateOffline) private var simulateOffline = false
    @State private var showSettings = false

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: Theme.spacing) {
                        statusRow.id("top")
                        if !recordSync.pending.isEmpty {
                            StatusBanner(symbol: "arrow.triangle.2.circlepath",
                                         title: recordSync.pending.count == 1 ? "1 record waiting to sync"
                                                                               : "\(recordSync.pending.count) records waiting to sync",
                                         detail: "Goes to the outbreak dashboard when signal returns.")
                                .accessibilityIdentifier("recordSyncBanner")
                        }
                        if !queue.pending.isEmpty {
                            StatusBanner(symbol: "tray.and.arrow.up.fill",
                                         title: "\(queue.pending.count) waiting to send",
                                         detail: "Saved on this phone. Sends automatically when signal returns.")
                                .accessibilityIdentifier("queueBanner")
                        }
                        if let err = model.errorMessage {
                            Label(err, systemImage: "exclamationmark.circle.fill")
                                .font(.body)
                                .foregroundStyle(.primary)
                                .symbolRenderingMode(.multicolor)
                                .sentinelCard(padding: 16)
                                .accessibilityIdentifier("errorMessage")
                        }
                        if model.turns.isEmpty && queue.pending.isEmpty && model.liveTranscript == nil
                            && !model.isSending && !model.isThinkingOnDevice { emptyState }
                        ForEach(model.turns) { turn in
                            TurnView(turn: turn).id(turn.id.uuidString)
                        }
                        if let t = model.liveTranscript {
                            TurnView(turn: Turn(speaker: .worker, text: t)).id("live")
                        }
                        if let a = model.liveAnswer, !a.isEmpty {
                            TurnView(turn: Turn(speaker: .assistant, text: a))
                        }
                        if model.isThinkingOnDevice && (model.liveAnswer ?? "").isEmpty {
                            ProgressRow(text: model.liveTranscript == nil ? "Listening on this phone" : "Thinking on this phone")
                                .accessibilityIdentifier("onDeviceThinking")
                        }
                        if model.isSending {
                            ProgressRow(text: "Sending")
                                .accessibilityIdentifier("sendingIndicator")
                        }
                        if !model.followUps.isEmpty {
                            FollowUpSection().id("followups")
                        }
                        if let record = model.record {
                            CaseRecordCard(record: record).id("record")
                        }
                        Color.clear.frame(height: 4)
                    }
                    .padding(.horizontal, 20)
                    .padding(.top, 4)
                }
                .scrollIndicators(.hidden)
                .onChange(of: model.scrollAnchor) { _, anchor in
                    guard let anchor else { return }
                    withAnimation(.easeOut(duration: 0.35)) { proxy.scrollTo(anchor, anchor: .top) }
                    model.scrollAnchor = nil
                }
            }
            .background(Theme.background.ignoresSafeArea())
            .safeAreaInset(edge: .bottom) { talkBar }
            .navigationTitle("Sentinel")
            .navigationBarTitleDisplayMode(.inline)
            .toolbarBackground(Theme.background, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button { model.newCase() } label: { Image(systemName: "square.and.pencil") }
                        .accessibilityIdentifier("newCaseButton")
                        .accessibilityLabel("New case")
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { showSettings = true } label: { Image(systemName: "gearshape") }
                        .accessibilityIdentifier("settingsButton")
                        .accessibilityLabel("Settings")
                }
            }
            .sheet(isPresented: $showSettings, onDismiss: { model.flush() }) {
                SettingsView().environmentObject(model).environmentObject(queue)
                    .environmentObject(onDevice).environmentObject(recordSync)
            }
        }
        .tint(Theme.accent)
    }

    private var online: Bool { !simulateOffline && queue.networkAvailable }

    private var showOnDeviceBadge: Bool {
        model.lastAnswerOnDevice || model.isThinkingOnDevice || (!online && onDevice.state != .noModel)
    }

    private var statusRow: some View {
        HStack(spacing: 8) {
            StatusPill(symbol: online ? "wifi" : "wifi.slash", text: online ? "Online" : "Offline",
                       highlighted: false)
                .accessibilityIdentifier("networkStatus")
            if showOnDeviceBadge { OnDeviceBadge() }
            Spacer(minLength: 0)
        }
    }

    private var emptyState: some View {
        VStack(alignment: .leading, spacing: 12) {
            Image(systemName: "waveform")
                .font(.system(size: 40, weight: .semibold))
                .foregroundStyle(Theme.accent)
                .padding(.bottom, 4)
            Text("Describe the patient")
                .font(.title.bold())
            Text("Hold the button and say their age, symptoms, how long they have been sick, and any test results.")
                .font(.title3)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.top, 36)
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("introText")
    }

    private var hint: String {
        if model.recordingTarget == .report { return "Listening. Release to send." }
        if speaker.isSpeaking { return "Speaking. Hold to interrupt." }
        return model.record == nil ? "Hold to talk" : "Hold to add to this case"
    }

    private var talkBar: some View {
        VStack(spacing: 6) {
            HoldToTalkButton(
                isRecording: model.recordingTarget == .report,
                level: recorder.level,
                size: model.record == nil ? 96 : 76,
                identifier: "holdToTalk",
                onStart: { model.beginHold(.report) },
                onEnd: { model.endHold() })
            Text(hint)
                .font(.subheadline.weight(.medium))
                .foregroundStyle(.secondary)
                .accessibilityIdentifier("talkHint")
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 6)
        .padding(.bottom, 6)
        .background(Theme.card)
        .overlay(alignment: .top) { Divider() }
        .animation(.spring(duration: 0.3), value: model.record == nil)
    }
}

struct StatusPill: View {
    let symbol: String
    let text: String
    var highlighted: Bool

    var body: some View {
        Label(text, systemImage: symbol)
            .font(.footnote.weight(.semibold))
            .foregroundStyle(highlighted ? Theme.accent : .secondary)
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            .background(highlighted ? AnyShapeStyle(Theme.accent.opacity(0.12)) : AnyShapeStyle(Theme.fill),
                        in: Capsule())
            .lineLimit(1)
            .accessibilityElement(children: .combine)
    }
}

struct StatusBanner: View {
    let symbol: String
    let title: String
    let detail: String

    var body: some View {
        HStack(alignment: .top, spacing: 14) {
            Image(systemName: symbol)
                .font(.title3.weight(.semibold))
                .foregroundStyle(Theme.accent)
                .frame(width: 28)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.headline)
                Text(detail).font(.subheadline).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
        }
        .sentinelCard(padding: 16)
        .accessibilityElement(children: .combine)
    }
}

struct ProgressRow: View {
    let text: String
    var body: some View {
        HStack(spacing: 10) {
            ProgressView()
            Text(text).font(.body).foregroundStyle(.secondary)
        }
        .padding(.horizontal, 4)
    }
}

/// The worker's words as a quiet quote; the assistant's reply as the answer card.
struct TurnView: View {
    let turn: Turn

    var body: some View {
        if turn.speaker == .worker {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: "person.wave.2.fill")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .padding(.top, 2)
                Text(turn.text)
                    .font(.body)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 4)
            .frame(maxWidth: .infinity, alignment: .leading)
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("transcriptTurn")
        } else {
            VStack(alignment: .leading, spacing: 12) {
                Label("Sentinel", systemImage: "cross.case.fill")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.accent)
                Text(turn.text)
                    .font(.title3)
                    .foregroundStyle(.primary)
                    .lineSpacing(3)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .sentinelCard()
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("answerText")
        }
    }
}

struct HoldToTalkButton: View {
    var isRecording: Bool
    var level: Float
    var size: CGFloat
    var identifier: String
    var label = "Hold to talk"
    var onStart: () -> Void
    var onEnd: () -> Void
    @State private var pressed = false

    var body: some View {
        ZStack {
            Circle()
                .fill(Theme.accent.opacity(isRecording ? 0.18 : 0))
                .frame(width: pulseSize, height: pulseSize)
                .animation(.easeOut(duration: 0.1), value: level)
            Circle()
                .fill(Theme.accent)
                .frame(width: size, height: size)
                .shadow(color: Theme.accent.opacity(0.35), radius: isRecording ? 14 : 8, y: 4)
                .scaleEffect(pressed ? 0.94 : 1)
                .animation(.spring(duration: 0.2), value: pressed)
            Image(systemName: isRecording ? "waveform" : "mic.fill")
                .font(.system(size: size * 0.36, weight: .semibold))
                .foregroundStyle(.white)
                .symbolEffect(.variableColor.iterative, isActive: isRecording)
        }
        .frame(width: size + 24, height: size + 24)
        .contentShape(Circle())
        .gesture(
            DragGesture(minimumDistance: 0)
                .onChanged { _ in
                    if !pressed { pressed = true; onStart() }
                }
                .onEnded { _ in
                    pressed = false
                    onEnd()
                }
        )
        .sensoryFeedback(.impact(weight: .medium), trigger: pressed)
        .accessibilityElement()
        .accessibilityLabel(label)
        .accessibilityAddTraits(.isButton)
        .accessibilityIdentifier(identifier)
    }

    private var pulseSize: CGFloat { size + 10 + CGFloat(level) * 14 }
}

/// "MedGemma 2 E4B on device" with the measured decode speed of the last answer.
struct OnDeviceBadge: View {
    @EnvironmentObject var onDevice: OnDeviceEngine

    var body: some View {
        StatusPill(symbol: "cpu", text: "\(onDevice.displayName) on device\(detail)", highlighted: true)
            .accessibilityIdentifier("onDeviceBadge")
    }

    private var detail: String {
        switch onDevice.state {
        case .noModel: return ", no model"
        case .loading: return ", loading"
        case .failed: return ", failed"
        case .ready:
            guard let s = onDevice.lastStats, s.decodeTokensPerSecond > 0 else { return "" }
            return String(format: ", %.1f tok/s", s.decodeTokensPerSecond)
        }
    }
}
