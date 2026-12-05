import Combine
import Foundation
import SwiftUI

enum SettingsKey {
    static let mockMode = "mockMode"
    static let baseURL = "baseURL"
    static let simulateOffline = "simulateOffline"
    static let reporterId = "reporterId"
    static let village = "village"
    static let speakAnswers = "speakAnswers"
    static let onDeviceWhenOffline = "onDeviceWhenOffline"
    static let dashboardURL = "dashboardURL"
    static let dashboardKey = "dashboardKey"

    static func registerDefaults() {
        UserDefaults.standard.register(defaults: [
            mockMode: false,
            baseURL: "https://jason-latz--frontier-sentinel-assistant.us-east.modal.run",
            simulateOffline: false,
            reporterId: "chw-014",
            village: "Meliandou",
            speakAnswers: true,
            onDeviceWhenOffline: true,
            dashboardURL: "https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run",
            dashboardKey: "",
        ])
    }
}

enum RecordTarget: Equatable {
    case report
    case followUp(Int)
}

struct Turn: Identifiable, Hashable {
    enum Speaker { case worker, assistant }
    let id = UUID()
    var speaker: Speaker
    var text: String
}

/// Where the reviewed record is: waiting for the worker, on its way (Queued without signal, Sending with), or Sent.
enum Delivery: Equatable {
    case review, pending, sent
}

struct FollowUp: Identifiable, Hashable {
    enum State { case open, sending, queued, answered }
    let id = UUID()
    var question: String
    var answer: String?
    var state: State = .open
}

/// A finished case kept on the phone so the worker can reopen it from the home screen.
struct PastCase: Identifiable {
    let id = UUID()
    var turns: [Turn]
    var followUps: [FollowUp]
    var record: CaseRecord?
    var date = Date()
}

@MainActor
final class AppModel: ObservableObject {
    @Published var pastCases: [PastCase] = []
    @Published var turns: [Turn] = []
    @Published var followUps: [FollowUp] = []
    @Published var record: CaseRecord?
    @Published var recordingTarget: RecordTarget?
    @Published var isSending = false
    @Published var errorMessage: String?
    @Published var scrollAnchor: String?
    /// On-device path: the transcript and the answer as it streams, shown before the turn is final.
    @Published var liveTranscript: String?
    @Published var liveAnswer: String?
    @Published var isThinkingOnDevice = false
    @Published var lastAnswerOnDevice = false
    /// Mock mode without signal: the synthetic answer came from the phone (simulator stand-in for the on-device model).
    @Published var answeredOnPhone = false
    @Published var recordingStartedAt: Date?
    /// Review and delivery state of each record, keyed by `record_id`.
    @Published var delivery: [String: Delivery] = [:]
    @Published var editedFields: Set<String> = []

    let recorder = Recorder()
    let speaker = Speaker()
    let queue = UploadQueue()
    let onDevice = OnDeviceEngine()
    let recordSync = RecordSync()
    private var isFlushing = false
    private var mockPending: Set<String> = []
    private var cancellables = Set<AnyCancellable>()

    init() {
        SettingsKey.registerDefaults()
        let args = ProcessInfo.processInfo.arguments
        if args.contains("-resetState") {
            for k in [SettingsKey.mockMode, SettingsKey.baseURL, SettingsKey.simulateOffline,
                      SettingsKey.reporterId, SettingsKey.village, SettingsKey.speakAnswers,
                      SettingsKey.onDeviceWhenOffline] {
                UserDefaults.standard.removeObject(forKey: k)
            }
            queue.clearAll()
            recordSync.clearAll()
        }
        recorder.useBundledClip = args.contains("-useBundledClip")
        speaker.muted = args.contains("-muteSpeech")
        queue.onNetworkRestored = { [weak self] in self?.flush() }
        // A record leaves the record outbox once the server or dashboard has it: that is Sent.
        recordSync.$pending
            .sink { [weak self] recs in
                let ids = Set(recs.map(\.recordId))
                Task { @MainActor in self?.markDelivered(stillPending: ids) }
            }
            .store(in: &cancellables)
        // Anything left from a previous run without signal goes out as soon as the app is up.
        Task { @MainActor [weak self] in self?.flush() }
        if args.contains("-autoReport") { Task { await self.runAutoReport() } }
        if defaults.bool(forKey: SettingsKey.onDeviceWhenOffline), OnDeviceEngine.findModel() != nil {
            onDevice.prewarm()
            Task {
                if await OnDeviceSpeech.requestAuthorization() {
                    OnDeviceSpeech.prepareVocabulary(village: UserDefaults.standard.string(forKey: SettingsKey.village))
                }
            }
        }
    }

    var isOffline: Bool { defaults.bool(forKey: SettingsKey.simulateOffline) || !queue.networkAvailable }

    /// The on-device model is switched on and loaded (or still loading, in which case we wait for it).
    private var onDeviceAvailable: Bool {
        guard defaults.bool(forKey: SettingsKey.onDeviceWhenOffline) else { return false }
        return onDevice.state == .ready || onDevice.state == .loading
    }

    /// Use the phone's own model when there is no signal, and for follow-ups on a case it made
    /// (the server has never seen that case).
    private func shouldUseOnDevice(_ req: ConsultRequest) -> Bool {
        // Advice always comes from the phone (seconds, not a server round trip). The record and recording then
        // sync to the server in the background, where Whisper plus our tuned MedGemma 2 rebuild the record.
        return onDeviceAvailable
    }

    /// Measurement hook (`-autoReport -useBundledClip`): once the model is loaded, sends the bundled demo report
    /// through the normal hold-to-talk path, then answers the first follow-up. Inference is live as usual;
    /// this only stands in for the finger on the button so the phone can be measured over USB.
    private func runAutoReport() async {
        while onDevice.state == .noModel || onDevice.state == .loading {
            try? await Task.sleep(nanoseconds: 300_000_000)
        }
        try? await Task.sleep(nanoseconds: 1_000_000_000)
        beginHold(.report)
        try? await Task.sleep(nanoseconds: 1_500_000_000)
        endHold()
        while followUps.isEmpty { try? await Task.sleep(nanoseconds: 300_000_000) }
        try? await Task.sleep(nanoseconds: 2_000_000_000)
        beginHold(.followUp(0))
        try? await Task.sleep(nanoseconds: 1_500_000_000)
        endHold()
    }

    private var defaults: UserDefaults { .standard }
    var mockMode: Bool { defaults.bool(forKey: SettingsKey.mockMode) }

    private var client: ConsultClient {
        ConsultClient(config: ClientConfig(
            mockMode: defaults.bool(forKey: SettingsKey.mockMode),
            baseURL: defaults.string(forKey: SettingsKey.baseURL) ?? "",
            simulateOffline: defaults.bool(forKey: SettingsKey.simulateOffline)))
    }

    // MARK: Tap to talk

    /// What the big button answers next: the first open follow-up, otherwise a new report.
    var nextTarget: RecordTarget {
        followUps.firstIndex(where: { $0.state == .open }).map { .followUp($0) } ?? .report
    }

    var consultInProgress: Bool {
        isSending || isThinkingOnDevice || followUps.contains { $0.state == .sending }
    }

    /// Tap to start, tap again to stop and send.
    func toggleTalk(_ target: RecordTarget? = nil) {
        if recordingTarget != nil { endHold() } else { beginHold(target ?? nextTarget) }
    }

    func beginHold(_ target: RecordTarget) {
        guard recordingTarget == nil, !consultInProgress else { return }
        // No New case button: once a case's follow-ups are done, the next report starts a fresh case.
        if target == .report && record != nil { newCase() }
        speaker.stop()
        errorMessage = nil
        recorder.bundledClipName = target == .report ? "synthetic_field_report" : "synthetic_followup_answer"
        recordingTarget = target
        recordingStartedAt = Date()
        recorder.start()
    }

    func endHold() {
        guard let target = recordingTarget else { return }
        recordingTarget = nil
        recordingStartedAt = nil
        guard let clip = recorder.stop() else {
            if recorder.permissionDenied {
                errorMessage = "Microphone access is off. Turn it on in iOS Settings to record."
            } else {
                errorMessage = "Tap the button, speak, then tap again to send."
            }
            return
        }
        var req = ConsultRequest()
        req.audioFilename = queue.storeAudio(from: clip)
        try? FileManager.default.removeItem(at: clip)
        req.reporterId = defaults.string(forKey: SettingsKey.reporterId)
        req.villageName = defaults.string(forKey: SettingsKey.village)
        if case .followUp(let i) = target, followUps.indices.contains(i) {
            req.recordId = record?.recordId
            req.question = followUps[i].question
            followUps[i].state = .sending
        }
        Task { await send(req) }
    }

    /// Back to the home screen; the open case moves to Past patients.
    func newCase() {
        if !turns.isEmpty || record != nil {
            pastCases.insert(PastCase(turns: turns, followUps: followUps, record: record), at: 0)
        }
        speaker.stop()
        lastAnswerOnDevice = false
        answeredOnPhone = false
        editedFields = []
        turns = []; followUps = []; record = nil; errorMessage = nil
        scrollAnchor = "top"
    }

    func openPast(_ c: PastCase) {
        guard recordingTarget == nil, !consultInProgress else { return }
        newCase()
        pastCases.removeAll { $0.id == c.id }
        turns = c.turns; followUps = c.followUps; record = c.record
        scrollAnchor = "top"
    }

    // MARK: Network

    private func send(_ req: ConsultRequest) async {
        if shouldUseOnDevice(req) { await consultOnDevice(req); return }
        if mockMode && isOffline && !onDeviceAvailable { await consultMockOnPhone(req); return }
        isSending = true
        defer { isSending = false }
        do {
            let resp = try await client.send(req, audioURL: queue.audioURL(for: req))
            queue.remove(req)
            lastAnswerOnDevice = false
            apply(req, resp)
            // The server already forwarded this record to the dashboard: it is sent. Review stays optional
            // (an edit flips it back to Review so the corrected copy can be sent).
            if let r = resp.record, !mockMode, editedFields.isEmpty { delivery[r.recordId] = .sent }
        } catch let e as ConsultError where e.shouldQueue {
            if onDeviceAvailable {
                isSending = false
                await consultOnDevice(req)
                return
            }
            queue.enqueue(req)
            markQueued(req)
        } catch {
            queue.remove(req)
            if let q = req.question, let i = followUps.firstIndex(where: { $0.question == q }) {
                followUps[i].state = .open
            }
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    // MARK: On device

    private func consultOnDevice(_ req: ConsultRequest) async {
        isThinkingOnDevice = true
        liveTranscript = nil
        liveAnswer = nil
        defer { isThinkingOnDevice = false; liveTranscript = nil; liveAnswer = nil }
        while onDevice.state == .loading { try? await Task.sleep(nanoseconds: 200_000_000) }
        do {
            let resp = try await onDevice.consult(
                req, audioURL: queue.audioURL(for: req), current: record,
                onTranscript: { [weak self] t in self?.liveTranscript = t; self?.scrollAnchor = "live" },
                onPartial: { [weak self] t in self?.liveAnswer = t })
            lastAnswerOnDevice = true
            liveTranscript = nil
            liveAnswer = nil
            apply(req, resp)
            if let r = resp.record {
                // Keep the first report's recording so the server can re-hear it at sync.
                recordSync.enqueue(r, audioFrom: req.question == nil ? queue.audioURL(for: req) : nil)
                delivery[r.recordId] = .pending
            }
            queue.remove(req)
            if resp.record != nil { syncRecords() }
        } catch {
            // Never lose a report: keep the recording for the server path.
            queue.enqueue(req)
            markQueued(req)
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    /// Simulator stand-in for the on-device model (mock server on, no signal, no model file): the synthetic answer is
    /// made locally and the record waits as Queued, exactly as a phone with MedGemma 2 on board behaves.
    private func consultMockOnPhone(_ req: ConsultRequest) async {
        isThinkingOnDevice = true
        defer { isThinkingOnDevice = false }
        do {
            let resp = try await MockServer.shared.consult(req)
            queue.remove(req)
            answeredOnPhone = true
            apply(req, resp)
            if let r = resp.record {
                mockPending.insert(r.recordId)
                delivery[r.recordId] = .pending
            }
        } catch {
            queue.enqueue(req)
            markQueued(req)
        }
    }

    // MARK: Review and send

    /// Human in the loop: the worker confirms (and may have edited) the record, then sends it.
    /// Without signal it waits as Queued and goes out by itself when the network returns.
    func sendRecord() {
        guard let r = record else { return }
        delivery[r.recordId] = .pending
        if mockMode {
            mockPending.insert(r.recordId)
            deliverMockPending()
            return
        }
        recordSync.enqueue(r, edited: !editedFields.isEmpty)
        syncRecords()
    }

    func update(_ field: RecordFieldKey, to text: String) {
        guard var r = record else { return }
        field.set(text, on: &r)
        record = r
        editedFields.insert(field.rawValue)
        switch delivery[r.recordId] {
        case .pending:
            // Keep the queued copy current.
            if !mockMode { recordSync.enqueue(r, edited: true) }
        case .sent:
            delivery[r.recordId] = .review
        default:
            break
        }
    }

    private func markDelivered(stillPending: Set<String>) {
        for (id, state) in delivery where state == .pending && !mockPending.contains(id) && !stillPending.contains(id) {
            delivery[id] = .sent
        }
    }

    /// Mock mode never posts to the live dashboard; delivery is simulated with a short upload delay.
    private func deliverMockPending() {
        guard !isOffline, !mockPending.isEmpty else { return }
        let ids = mockPending
        Task { @MainActor in
            try? await Task.sleep(nanoseconds: 1_200_000_000)
            guard !isOffline else { return }
            for id in ids where mockPending.contains(id) {
                mockPending.remove(id)
                delivery[id] = .sent
            }
        }
    }

    /// Posts records made on the phone to the dashboard when there is signal.
    func syncRecords() {
        recordSync.flush(dashboardURL: defaults.string(forKey: SettingsKey.dashboardURL) ?? "",
                         consultURL: mockMode ? nil : defaults.string(forKey: SettingsKey.baseURL), offline: isOffline)
    }

    private func markQueued(_ req: ConsultRequest) {
        if let q = req.question, let i = followUps.firstIndex(where: { $0.question == q }) {
            followUps[i].state = .queued
        }
    }

    /// Sends everything in the outbox, oldest first. Stops at the first item that still cannot go out.
    func flush() {
        if mockMode { deliverMockPending() }
        syncRecords()
        guard !isFlushing, !queue.pending.isEmpty else { return }
        isFlushing = true
        Task {
            defer { isFlushing = false }
            isSending = true
            defer { isSending = false }
            for req in queue.pending {
                var r = req
                if r.question != nil, r.recordId == nil { r.recordId = record?.recordId }
                do {
                    let resp = try await client.send(r, audioURL: queue.audioURL(for: r))
                    queue.remove(req)
                    apply(r, resp)
                } catch let e as ConsultError where e.shouldQueue {
                    break
                } catch {
                    queue.remove(req)
                    errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
                }
            }
        }
    }

    private func apply(_ req: ConsultRequest, _ resp: ConsultResponse) {
        if let t = resp.transcript, !t.isEmpty { turns.append(Turn(speaker: .worker, text: t)) }
        let answerTurn = Turn(speaker: .assistant, text: resp.answerText)
        turns.append(answerTurn)
        if let r = resp.record {
            if r.recordId != record?.recordId { editedFields = [] }
            record = r
            if delivery[r.recordId] == .sent { delivery[r.recordId] = .review }
        }

        if let q = req.question, let i = followUps.firstIndex(where: { $0.question == q }) {
            followUps[i].answer = resp.transcript
            followUps[i].state = .answered
        } else if req.question == nil {
            followUps = (resp.followUpQuestions ?? []).map { FollowUp(question: $0) }
        }
        for q in resp.followUpQuestions ?? [] where req.question != nil && !followUps.contains(where: { $0.question == q }) {
            followUps.append(FollowUp(question: q))
        }

        let allAnswered = !followUps.isEmpty && followUps.allSatisfy { $0.state == .answered }
        scrollAnchor = allAnswered ? "record" : (req.question == nil ? answerTurn.id.uuidString : "followups")
        if defaults.bool(forKey: SettingsKey.speakAnswers) {
            speaker.speak(resp.answerText, audioURL: resp.answerAudioUrl)
        }
    }
}
