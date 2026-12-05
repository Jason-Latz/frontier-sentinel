import SwiftUI

struct ContentView: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var queue: UploadQueue
    @EnvironmentObject var recorder: Recorder
    @EnvironmentObject var speaker: Speaker
    @EnvironmentObject var onDevice: OnDeviceEngine
    @EnvironmentObject var recordSync: RecordSync
    @AppStorage(SettingsKey.mockMode) private var mockMode = true
    @AppStorage(SettingsKey.simulateOffline) private var simulateOffline = false
    @AppStorage(SettingsKey.baseURL) private var baseURL = ""
    @State private var showSettings = false

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        statusStrip.id("top")
                        if showOnDeviceBadge { OnDeviceBadge() }
                        if !recordSync.pending.isEmpty { RecordSyncBanner(count: recordSync.pending.count) }
                        if !queue.pending.isEmpty { QueueBanner(count: queue.pending.count) }
                        if let err = model.errorMessage {
                            Text(err)
                                .font(.title3)
                                .foregroundStyle(.white)
                                .padding()
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .background(Theme.cardRaised, in: RoundedRectangle(cornerRadius: 16))
                                .accessibilityIdentifier("errorMessage")
                        }
                        if model.turns.isEmpty && queue.pending.isEmpty { intro }
                        ForEach(model.turns) { turn in
                            TurnBubble(turn: turn).id(turn.id.uuidString)
                        }
                        if let t = model.liveTranscript {
                            TurnBubble(turn: Turn(speaker: .worker, text: t)).id("live")
                        }
                        if let a = model.liveAnswer, !a.isEmpty {
                            TurnBubble(turn: Turn(speaker: .assistant, text: a))
                        }
                        if model.isThinkingOnDevice && (model.liveAnswer ?? "").isEmpty {
                            HStack(spacing: 12) {
                                ProgressView().tint(.white)
                                Text(model.liveTranscript == nil ? "Listening on this phone..." : "MedGemma is thinking on this phone...")
                                    .font(.title3).foregroundStyle(Theme.secondaryText)
                            }
                            .accessibilityIdentifier("onDeviceThinking")
                        }
                        if model.isSending {
                            HStack(spacing: 12) {
                                ProgressView().tint(.white)
                                Text("Sending to assistant...").font(.title3).foregroundStyle(Theme.secondaryText)
                            }
                            .accessibilityIdentifier("sendingIndicator")
                        }
                        if !model.followUps.isEmpty {
                            FollowUpSection().id("followups")
                        }
                        if let record = model.record {
                            CaseRecordCard(record: record).id("record")
                        }
                        Color.clear.frame(height: 8)
                    }
                    .padding(.horizontal, 18)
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
            .navigationTitle("Frontier Sentinel")
            .toolbarBackground(Theme.background, for: .navigationBar)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button { model.newCase() } label: { Image(systemName: "square.and.pencil") }
                        .accessibilityIdentifier("newCaseButton")
                        .accessibilityLabel("New case")
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { showSettings = true } label: { Image(systemName: "gearshape.fill") }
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

    private var showOnDeviceBadge: Bool {
        model.lastAnswerOnDevice || model.isThinkingOnDevice
            || ((simulateOffline || !queue.networkAvailable) && onDevice.state != .noModel)
    }

    private var statusStrip: some View {
        HStack(spacing: 10) {
            Label(mockMode ? "Mock server" : (URL(string: baseURL)?.host ?? "Live server"),
                  systemImage: mockMode ? "shippingbox.fill" : "antenna.radiowaves.left.and.right")
            Spacer()
            let online = !simulateOffline && queue.networkAvailable
            Label(online ? "Online" : "Offline", systemImage: online ? "wifi" : "wifi.slash")
                .accessibilityIdentifier("networkStatus")
        }
        .font(.headline)
        .foregroundStyle(Theme.secondaryText)
        .lineLimit(1)
    }

    private var intro: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Talk, do not fill in forms.")
                .font(.largeTitle.bold())
                .foregroundStyle(.white)
            Text("Hold the button and describe the patient: age, symptoms, how long, any test results.")
                .font(.title3)
                .foregroundStyle(Theme.secondaryText)
        }
        .padding(.top, 24)
        .accessibilityIdentifier("introText")
    }

    private var talkBar: some View {
        VStack(spacing: 8) {
            HoldToTalkButton(
                isRecording: model.recordingTarget == .report,
                level: recorder.level,
                size: model.record == nil ? 108 : 76,
                identifier: "holdToTalk",
                onStart: { model.beginHold(.report) },
                onEnd: { model.endHold() })
            Text(model.recordingTarget == .report ? "Listening. Release to send." :
                    (speaker.isSpeaking ? "Speaking answer. Hold to interrupt." :
                        (model.record == nil ? "Hold to talk" : "Hold to add to this case")))
                .font(.title3.weight(.semibold))
                .foregroundStyle(Theme.secondaryText)
                .accessibilityIdentifier("talkHint")
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 8)
        .padding(.bottom, 4)
        .background(
            Theme.background
                .overlay(alignment: .top) { Rectangle().fill(Color.white.opacity(0.1)).frame(height: 1) }
                .ignoresSafeArea(edges: .bottom))
    }
}

struct QueueBanner: View {
    let count: Int
    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: "tray.and.arrow.up.fill").font(.title2)
            VStack(alignment: .leading, spacing: 2) {
                Text("\(count) waiting to send").font(.title3.bold())
                Text("Saved on this phone. Sends automatically when signal returns.")
                    .font(.body).foregroundStyle(Theme.secondaryText)
            }
            Spacer()
        }
        .foregroundStyle(.white)
        .padding()
        .background(Theme.cardRaised, in: RoundedRectangle(cornerRadius: 16))
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("queueBanner")
    }
}

struct TurnBubble: View {
    let turn: Turn
    var body: some View {
        let mine = turn.speaker == .worker
        VStack(alignment: .leading, spacing: 6) {
            Text(mine ? "YOU SAID" : "ASSISTANT")
                .font(.caption.weight(.heavy))
                .kerning(1.2)
                .foregroundStyle(mine ? Theme.secondaryText : Theme.accent)
            Text(turn.text)
                .font(mine ? .title3 : .title2.weight(.medium))
                .foregroundStyle(.white)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(mine ? Theme.card : Theme.cardRaised, in: RoundedRectangle(cornerRadius: 18))
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier(mine ? "transcriptTurn" : "answerText")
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
                .stroke(Color.white.opacity(isRecording ? 0.55 : 0), lineWidth: 6)
                .frame(width: size + 18 + CGFloat(level) * 26, height: size + 18 + CGFloat(level) * 26)
                .animation(.easeOut(duration: 0.1), value: level)
            Circle()
                .fill(isRecording ? Color.white : Theme.accent)
                .frame(width: size, height: size)
                .scaleEffect(pressed ? 0.94 : 1)
            Image(systemName: isRecording ? "waveform" : "mic.fill")
                .font(.system(size: size * 0.38, weight: .bold))
                .foregroundStyle(Theme.background)
                .symbolEffect(.variableColor.iterative, isActive: isRecording)
        }
        .frame(width: size + 46, height: size + 46)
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
        .accessibilityElement()
        .accessibilityLabel(label)
        .accessibilityAddTraits(.isButton)
        .accessibilityIdentifier(identifier)
    }
}


/// "On device: MedGemma 2 E4B" with the measured decode speed of the last answer.
struct OnDeviceBadge: View {
    @EnvironmentObject var onDevice: OnDeviceEngine

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "cpu.fill")
            Text("On device: \(OnDeviceEngine.displayName)").fontWeight(.bold)
            Spacer(minLength: 4)
            Text(detail).monospacedDigit()
        }
        .font(.subheadline)
        .foregroundStyle(.white)
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(Theme.cardRaised, in: Capsule())
        .overlay(Capsule().stroke(Theme.accent.opacity(0.6), lineWidth: 1))
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("onDeviceBadge")
    }

    private var detail: String {
        switch onDevice.state {
        case .noModel: return "no model"
        case .loading: return "loading..."
        case .failed: return "failed"
        case .ready:
            guard let s = onDevice.lastStats, s.decodeTokensPerSecond > 0 else { return "ready" }
            return String(format: "%.1f tok/s", s.decodeTokensPerSecond)
        }
    }
}

struct RecordSyncBanner: View {
    let count: Int
    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: "arrow.triangle.2.circlepath").font(.title2)
            VStack(alignment: .leading, spacing: 2) {
                Text(count == 1 ? "1 case record waiting to sync" : "\(count) case records waiting to sync").font(.title3.bold())
                Text("Made on this phone. Goes to the outbreak dashboard when signal returns.")
                    .font(.body).foregroundStyle(Theme.secondaryText)
            }
            Spacer()
        }
        .foregroundStyle(.white)
        .padding()
        .background(Theme.cardRaised, in: RoundedRectangle(cornerRadius: 16))
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("recordSyncBanner")
    }
}
