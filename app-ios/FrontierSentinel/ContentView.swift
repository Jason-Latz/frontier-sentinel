import SwiftUI

struct ContentView: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var queue: UploadQueue
    @EnvironmentObject var recorder: Recorder
    @EnvironmentObject var speaker: Speaker
    @EnvironmentObject var onDevice: OnDeviceEngine
    @EnvironmentObject var recordSync: RecordSync
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.dynamicTypeSize) private var typeSize
    @AppStorage(SettingsKey.simulateOffline) private var simulateOffline = false
    @State private var showSettings = false
    @State private var editing: RecordFieldKey?

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: Theme.spacing) {
                        connectivity.id("top")
                        if !queue.pending.isEmpty {
                            StatusBanner(symbol: "tray.and.arrow.up.fill",
                                         title: queue.pending.count == 1 ? "1 report queued" : "\(queue.pending.count) reports queued",
                                         detail: "Saved on this phone. Sends by itself when signal returns.")
                                .accessibilityIdentifier("queueBanner")
                        }
                        if otherRecordsWaiting > 0 {
                            StatusBanner(symbol: "clock.fill",
                                         title: otherRecordsWaiting == 1 ? "1 earlier record queued" : "\(otherRecordsWaiting) earlier records queued",
                                         detail: "Goes to the district dashboard when signal returns.")
                                .accessibilityIdentifier("recordSyncBanner")
                        }
                        if let err = model.errorMessage {
                            Label(err, systemImage: "exclamationmark.circle.fill")
                                .font(.body)
                                .foregroundStyle(.primary)
                                .symbolRenderingMode(.multicolor)
                                .sentinelCard(padding: 16)
                                .accessibilityIdentifier("errorMessage")
                        }
                        ForEach(model.turns) { turn in
                            TurnView(turn: turn).id(turn.id.uuidString)
                        }
                        if let t = model.liveTranscript {
                            TurnView(turn: Turn(speaker: .worker, text: t)).id("live")
                        }
                        if let a = model.liveAnswer, !a.isEmpty {
                            TurnView(turn: Turn(speaker: .assistant, text: a))
                        }
                        if (model.isThinkingOnDevice && (model.liveAnswer ?? "").isEmpty) || model.isSending {
                            ThinkingCard(text: thinkingText)
                                .id("thinking")
                                .accessibilityIdentifier(model.isSending ? "sendingIndicator" : "onDeviceThinking")
                        }
                        if !model.followUps.isEmpty {
                            FollowUpSection()
                                .disabled(!isRecording && model.consultInProgress)
                                .id("followups")
                        }
                        if let record = model.record {
                            ReviewCard(record: record,
                                       status: model.delivery[record.recordId] ?? .review,
                                       online: online,
                                       edited: model.editedFields,
                                       onEdit: { editing = $0 },
                                       onSend: { model.sendRecord() })
                                .id("record")
                        }
                        Color.clear.frame(height: 4)
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 4)
                    .animation(.spring(duration: 0.35), value: model.turns.count)
                    .animation(.spring(duration: 0.35), value: online)
                }
                .scrollIndicators(.hidden)
                .onChange(of: model.scrollAnchor) { _, anchor in
                    guard let anchor else { return }
                    withAnimation(.easeOut(duration: 0.35)) { proxy.scrollTo(anchor, anchor: .top) }
                    model.scrollAnchor = nil
                }
                .onChange(of: model.isSending || model.isThinkingOnDevice) { _, busy in
                    if busy { withAnimation(.easeOut(duration: 0.3)) { proxy.scrollTo("thinking", anchor: .bottom) } }
                }
            }
            .background(Theme.background.ignoresSafeArea())
            .overlay {
                if showIntro {
                    VStack(spacing: 24) {
                        Spacer(minLength: 0)
                        talkBar
                        Spacer(minLength: 0)
                        if !model.pastCases.isEmpty && !isRecording { pastPatients }
                    }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(Theme.background.ignoresSafeArea())
                }
            }
            .safeAreaInset(edge: .bottom) { if !showIntro { talkBar } }
            .navigationTitle("Sentinel")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                if !showIntro {
                    ToolbarItem(placement: .topBarLeading) {
                        Button { model.newCase() } label: { Image(systemName: "house") }
                            .disabled(isRecording || model.consultInProgress)
                            .accessibilityLabel("Home")
                            .accessibilityIdentifier("homeButton")
                    }
                }
                if !online {
                    ToolbarItem(placement: .topBarTrailing) {
                        Label("No signal", systemImage: "airplane")
                            .labelStyle(ConnectivityLabelStyle(iconOnly: typeSize >= .xxLarge))
                            .font(.footnote.weight(.semibold))
                            .foregroundStyle(.secondary)
                            .accessibilityIdentifier("noSignalToolbar")
                    }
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
            .sheet(item: $editing) { key in
                EditFieldSheet(key: key, text: model.record.flatMap { key.value($0) } ?? "") { text in
                    model.update(key, to: text)
                }
            }
            // Signal coming back (real or simulated) sends everything queued, with no tap.
            .onChange(of: online) { _, isOnline in
                if isOnline { model.flush() }
            }
        }
        .tint(Theme.accent)
    }

    private var online: Bool { !simulateOffline && queue.networkAvailable }

    private var showIntro: Bool {
        model.turns.isEmpty && model.record == nil && model.liveTranscript == nil
            && !model.isSending && !model.isThinkingOnDevice
    }

    private var otherRecordsWaiting: Int {
        recordSync.pending.filter { $0.recordId != model.record?.recordId }.count
    }

    private var thinkingText: String {
        if model.isThinkingOnDevice {
            return model.liveTranscript == nil ? "Listening on this phone" : "Thinking on this phone"
        }
        return "Sentinel is thinking"
    }

    private var onPhone: Bool {
        model.lastAnswerOnDevice || model.answeredOnPhone || model.isThinkingOnDevice
    }

    @ViewBuilder private var connectivity: some View {
        if online {
            EmptyView()
        } else {
            HStack(alignment: .center, spacing: 14) {
                Image(systemName: "airplane")
                    .font(.title3.weight(.semibold))
                    .foregroundStyle(.white)
                    .frame(width: 40, height: 40)
                    .background(Color(uiColor: .systemGray), in: Circle())
                VStack(alignment: .leading, spacing: 2) {
                    Text("No signal").font(.headline)
                    Text(onDevice.state != .noModel ? "\(onDevice.displayName) answers on this phone. Records queue and send by themselves."
                                                    : "Answers on this phone. Records queue and send by themselves when signal returns.")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                Spacer(minLength: 0)
            }
            .sentinelCard(padding: 14)
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("networkStatus")
            .transition(.move(edge: .top).combined(with: .opacity))
        }
    }

    private var emptyState: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Describe the patient")
                .font(.title.bold())
            Text("Tap the button and say their age, symptoms, how long they have been sick, and any test results.")
                .font(.title3)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.top, 24)
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("introText")
    }

    private var pastPatients: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Past patients")
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(.secondary)
                .padding(.horizontal, 4)
            ScrollView {
                VStack(spacing: 8) {
                    ForEach(model.pastCases) { c in
                        Button { model.openPast(c) } label: {
                            HStack(alignment: .top, spacing: 12) {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(pastTitle(c)).font(.headline).foregroundStyle(.primary)
                                    Text(pastDetail(c)).font(.subheadline).foregroundStyle(.secondary).lineLimit(1)
                                }
                                Spacer(minLength: 0)
                                Text(c.date, style: .time).font(.footnote).foregroundStyle(.secondary)
                            }
                            .padding(12)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(Theme.accent.opacity(0.08), in: RoundedRectangle(cornerRadius: 12))
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
            .frame(maxHeight: 220)
        }
        .padding(.horizontal, 16)
        .padding(.bottom, 8)
        .accessibilityIdentifier("pastPatients")
    }

    private func pastTitle(_ c: PastCase) -> String {
        var parts: [String] = []
        if let a = c.record?.patient?.ageYears { parts.append(a < 1 ? "Infant" : "\(Int(a)) y") }
        if let v = c.record?.village?.name, !v.isEmpty { parts.append(v) }
        return parts.isEmpty ? "Patient" : parts.joined(separator: " · ")
    }

    private func pastDetail(_ c: PastCase) -> String {
        if let s = c.record?.symptoms, !s.isEmpty { return s.joined(separator: ", ") }
        return c.turns.first?.text ?? ""
    }

    private var answeringQuestion: String? {
        if case .followUp(let i) = model.recordingTarget ?? model.nextTarget, model.followUps.indices.contains(i) {
            return model.followUps[i].question
        }
        return nil
    }

    private var isRecording: Bool { model.recordingTarget != nil }

    private var talkSize: CGFloat {
        let isFirst = model.record == nil && model.turns.isEmpty
        if typeSize >= .xxLarge { return isFirst ? 96 : 72 }
        return isFirst ? 132 : 96
    }

    private var hint: String {
        if isRecording { return "Listening. Tap to stop." }
        if model.consultInProgress { return thinkingText }
        if speaker.isSpeaking { return "Speaking. Tap to interrupt." }
        if answeringQuestion != nil { return "Tap to answer" }
        return "Tap to talk"
    }

    private var talkBar: some View {
        VStack(spacing: 10) {
            if let q = answeringQuestion {
                Text(q)
                    .font(.headline)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .foregroundStyle(.primary)
                    .padding(.horizontal, 24)
                    .accessibilityIdentifier("nextQuestion")
                    .transition(.opacity)
            }
            if isRecording && !recorder.useBundledClip {
                VStack(spacing: 8) {
                    WaveformBars(levels: recorder.levels)
                        .frame(height: 36)
                    Text(recorder.liveText.isEmpty ? "Listening…" : recorder.liveText)
                        .font(.body)
                        .foregroundStyle(recorder.liveText.isEmpty ? .secondary : .primary)
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                        .frame(maxWidth: .infinity)
                        .accessibilityIdentifier("liveCaption")
                }
                .padding(.horizontal, 20)
                .transition(.opacity)
            }
            TapToTalkButton(isRecording: isRecording, level: recorder.level, size: talkSize,
                            question: answeringQuestion) {
                model.toggleTalk()
            }
            .disabled(!isRecording && model.consultInProgress)
            .opacity(!isRecording && model.consultInProgress ? 0.55 : 1)
            HStack(spacing: 6) {
                Text(hint)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                if let start = model.recordingStartedAt {
                    TimelineView(.periodic(from: start, by: 1)) { ctx in
                        Text(Duration.seconds(max(0, ctx.date.timeIntervalSince(start))).formatted(.time(pattern: .minuteSecond)))
                            .monospacedDigit()
                    }
                }
            }
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(isRecording ? Theme.alarm : .secondary)
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("talkHint")
            .padding(.horizontal, 16)
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 12)
        .padding(.bottom, 4)
        .background(showIntro ? AnyShapeStyle(Color.clear) : AnyShapeStyle(.bar))
        .animation(reduceMotion ? nil : .spring(duration: 0.3), value: model.record == nil)
        .animation(reduceMotion ? nil : .spring(duration: 0.25), value: answeringQuestion)
    }
}

private struct ConnectivityLabelStyle: LabelStyle {
    let iconOnly: Bool

    func makeBody(configuration: Configuration) -> some View {
        if iconOnly {
            configuration.icon.accessibilityLabel("No signal")
        } else {
            Label(configuration).labelStyle(.titleAndIcon)
        }
    }
}

struct StatusPill: View {
    let symbol: String
    let text: String
    var tint: Color = .secondary

    var body: some View {
        Label(text, systemImage: symbol)
            .font(.footnote.weight(.semibold))
            .foregroundStyle(tint)
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            .background(tint.opacity(0.12), in: Capsule())
            .fixedSize(horizontal: false, vertical: true)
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
                .foregroundStyle(Color(uiColor: .systemGray))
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

/// Shown the moment a recording stops, so the tap always gets an immediate response.
struct ThinkingCard: View {
    let text: String

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: "waveform")
                .font(.title3.weight(.semibold))
                .foregroundStyle(Theme.accent)
                .symbolEffect(.variableColor.iterative.dimInactiveLayers, options: .repeating)
            Text(text)
                .font(.body)
                .foregroundStyle(.secondary)
            Spacer(minLength: 0)
        }
        .sentinelCard(padding: 16)
        .accessibilityElement(children: .combine)
    }
}

/// The worker's words as a quiet quote; the assistant's reply as the answer card.
struct TurnView: View {
    let turn: Turn

    var body: some View {
        if turn.speaker == .worker {
            VStack(alignment: .leading, spacing: 6) {
                Label("You said", systemImage: "person.wave.2.fill")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(.secondary)
                Text(turn.text)
                    .font(.body)
                    .foregroundStyle(.primary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 4)
            .frame(maxWidth: .infinity, alignment: .leading)
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("transcriptTurn")
        } else {
            VStack(alignment: .leading, spacing: 10) {
                Label("Sentinel", systemImage: "cross.case.fill")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.accent)
                Text(turn.text)
                    .font(.title3)
                    .foregroundStyle(.primary)
                    .lineSpacing(2)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .sentinelCard()
            .accessibilityElement(children: .combine)
            .accessibilityIdentifier("answerText")
        }
    }
}

/// The one control: tap to start, tap again to stop and send. Teal when idle, Health pink-red while listening.
struct TapToTalkButton: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    var isRecording: Bool
    var level: Float
    var size: CGFloat
    var question: String?
    var action: () -> Void

    var body: some View {
        Button(action: action) {
            ZStack {
                Circle()
                    .fill((isRecording ? Theme.alarm : Theme.accent).opacity(isRecording ? 0.18 : 0))
                    .frame(width: pulseSize, height: pulseSize)
                    .animation(reduceMotion ? nil : .easeOut(duration: 0.1), value: level)
                Circle()
                    .fill(isRecording ? Theme.alarm : Theme.accent)
                    .frame(width: size, height: size)
                    .shadow(color: (isRecording ? Theme.alarm : Theme.accent).opacity(0.35), radius: isRecording ? 16 : 10, y: 4)
                Image(systemName: isRecording ? "stop.fill" : "mic.fill")
                    .font(.system(size: size * (isRecording ? 0.3 : 0.36), weight: .semibold))
                    .foregroundStyle(.white)
                    .contentTransition(.symbolEffect(.replace))
            }
            .frame(width: size + 28, height: size + 28)
            .contentShape(Circle())
        }
        .buttonStyle(TalkPressStyle())
        .sensoryFeedback(.impact(weight: .light), trigger: isRecording)
        .animation(reduceMotion ? nil : .spring(duration: 0.25), value: isRecording)
        .accessibilityLabel(actionLabel)
        .accessibilityIdentifier("tapToTalk")
    }

    private var pulseSize: CGFloat { size + 16 + (isRecording ? 8 + CGFloat(level) * 18 : 0) }

    private var actionLabel: String {
        if isRecording { return "Stop and send" }
        if let question { return "Answer: \(question)" }
        return "Tap to talk"
    }
}

/// Live mic waveform: one bar per recent loudness sample, newest on the right.
struct WaveformBars: View {
    var levels: [Float]
    private let count = 40

    var body: some View {
        HStack(alignment: .center, spacing: 3) {
            ForEach(0..<count, id: \.self) { i in
                let idx = levels.count - count + i
                let v = idx >= 0 ? CGFloat(levels[idx]) : 0
                Capsule()
                    .fill(Theme.alarm.opacity(0.85))
                    .frame(width: 3, height: max(3, v * 36))
            }
        }
        .animation(.linear(duration: 0.08), value: levels.count)
        .accessibilityHidden(true)
    }
}

private struct TalkPressStyle: ButtonStyle {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed && !reduceMotion ? 0.92 : 1)
            .animation(reduceMotion ? nil : .spring(duration: 0.15), value: configuration.isPressed)
    }
}

/// "MedGemma 2 E4B on device" with the measured decode speed of the last answer.
struct OnDeviceBadge: View {
    @EnvironmentObject var onDevice: OnDeviceEngine

    var body: some View {
        StatusPill(symbol: "cpu", text: "\(onDevice.displayName) on device\(detail)", tint: Theme.accent)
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
