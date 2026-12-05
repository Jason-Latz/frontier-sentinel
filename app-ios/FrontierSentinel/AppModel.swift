import Foundation
import SwiftUI

enum SettingsKey {
    static let mockMode = "mockMode"
    static let baseURL = "baseURL"
    static let simulateOffline = "simulateOffline"
    static let reporterId = "reporterId"
    static let village = "village"
    static let speakAnswers = "speakAnswers"

    static func registerDefaults() {
        UserDefaults.standard.register(defaults: [
            mockMode: true,
            baseURL: "https://your-workspace--frontier-sentinel.modal.run",
            simulateOffline: false,
            reporterId: "chw-014",
            village: "Meliandou",
            speakAnswers: true,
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

struct FollowUp: Identifiable, Hashable {
    enum State { case open, sending, queued, answered }
    let id = UUID()
    var question: String
    var answer: String?
    var state: State = .open
}

@MainActor
final class AppModel: ObservableObject {
    @Published var turns: [Turn] = []
    @Published var followUps: [FollowUp] = []
    @Published var record: CaseRecord?
    @Published var recordingTarget: RecordTarget?
    @Published var isSending = false
    @Published var errorMessage: String?
    @Published var scrollAnchor: String?

    let recorder = Recorder()
    let speaker = Speaker()
    let queue = UploadQueue()
    private var isFlushing = false

    init() {
        SettingsKey.registerDefaults()
        let args = ProcessInfo.processInfo.arguments
        if args.contains("-resetState") {
            for k in [SettingsKey.mockMode, SettingsKey.baseURL, SettingsKey.simulateOffline,
                      SettingsKey.reporterId, SettingsKey.village, SettingsKey.speakAnswers] {
                UserDefaults.standard.removeObject(forKey: k)
            }
            queue.clearAll()
        }
        recorder.useBundledClip = args.contains("-useBundledClip")
        speaker.muted = args.contains("-muteSpeech")
        queue.onNetworkRestored = { [weak self] in self?.flush() }
    }

    private var defaults: UserDefaults { .standard }
    var mockMode: Bool { defaults.bool(forKey: SettingsKey.mockMode) }

    private var client: ConsultClient {
        ConsultClient(config: ClientConfig(
            mockMode: defaults.bool(forKey: SettingsKey.mockMode),
            baseURL: defaults.string(forKey: SettingsKey.baseURL) ?? "",
            simulateOffline: defaults.bool(forKey: SettingsKey.simulateOffline)))
    }

    // MARK: Hold to talk

    func beginHold(_ target: RecordTarget) {
        guard recordingTarget == nil else { return }
        speaker.stop()
        errorMessage = nil
        recorder.bundledClipName = target == .report ? "synthetic_field_report" : "synthetic_followup_answer"
        recordingTarget = target
        recorder.start()
    }

    func endHold() {
        guard let target = recordingTarget else { return }
        recordingTarget = nil
        guard let clip = recorder.stop() else {
            if recorder.permissionDenied {
                errorMessage = "Microphone access is off. Turn it on in iOS Settings to record."
            } else {
                errorMessage = "Hold the button while you speak."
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

    func newCase() {
        speaker.stop()
        turns = []; followUps = []; record = nil; errorMessage = nil
        scrollAnchor = "top"
    }

    // MARK: Network

    private func send(_ req: ConsultRequest) async {
        isSending = true
        defer { isSending = false }
        do {
            let resp = try await client.send(req, audioURL: queue.audioURL(for: req))
            queue.remove(req)
            apply(req, resp)
        } catch let e as ConsultError where e.shouldQueue {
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

    private func markQueued(_ req: ConsultRequest) {
        if let q = req.question, let i = followUps.firstIndex(where: { $0.question == q }) {
            followUps[i].state = .queued
        }
    }

    /// Sends everything in the outbox, oldest first. Stops at the first item that still cannot go out.
    func flush() {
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
        if let r = resp.record { record = r }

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
