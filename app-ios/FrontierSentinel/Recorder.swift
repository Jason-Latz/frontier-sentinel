import AVFoundation
import Foundation
import Speech

/// Hold-to-talk recorder producing AAC m4a. In UI test / demo mode (`-useBundledClip`) it skips the
/// microphone and returns a bundled synthetic clip, because the simulator has no mic in automation.
@MainActor
final class Recorder: NSObject, ObservableObject {
    @Published private(set) var isRecording = false
    @Published private(set) var level: Float = 0
    @Published var permissionDenied = false
    /// Recent loudness samples, newest last, for the live waveform.
    @Published private(set) var levels: [Float] = []
    /// What Apple's recognizer hears so far, shown while recording. Preview only: the saved m4a is what gets sent.
    @Published private(set) var liveText = ""

    var useBundledClip = false
    var bundledClipName = "synthetic_field_report"

    private var recorder: AVAudioRecorder?
    private var startedAt: Date?
    private var meterTimer: Timer?
    private var engine: AVAudioEngine?
    private var speechRequest: SFSpeechAudioBufferRecognitionRequest?
    private var speechTask: SFSpeechRecognitionTask?

    func start() {
        guard !isRecording else { return }
        startedAt = Date()
        isRecording = true
        levels = []
        liveText = ""
        if useBundledClip { return }
        AVAudioApplication.requestRecordPermission { granted in
            Task { @MainActor in
                guard self.isRecording else { return }
                if granted { self.beginMic() } else { self.permissionDenied = true; self.isRecording = false }
            }
        }
    }

    private func beginMic() {
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker])
        try? session.setActive(true)
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("report-\(UUID().uuidString).m4a")
        let settings: [String: Any] = [
            AVFormatIDKey: Int(kAudioFormatMPEG4AAC),
            AVSampleRateKey: 16_000,
            AVNumberOfChannelsKey: 1,
            AVEncoderAudioQualityKey: AVAudioQuality.high.rawValue,
        ]
        do {
            let r = try AVAudioRecorder(url: url, settings: settings)
            r.isMeteringEnabled = true
            r.record()
            recorder = r
            meterTimer = Timer.scheduledTimer(withTimeInterval: 0.08, repeats: true) { [weak self] _ in
                Task { @MainActor in
                    guard let self, let r = self.recorder else { return }
                    r.updateMeters()
                    self.level = max(0, min(1, (r.averagePower(forChannel: 0) + 50) / 50))
                    self.levels.append(self.level)
                    if self.levels.count > 40 { self.levels.removeFirst(self.levels.count - 40) }
                }
            }
            Task { @MainActor in
                if await OnDeviceSpeech.requestAuthorization(), self.isRecording { self.startLivePreview() }
            }
        } catch {
            isRecording = false
        }
    }

    /// Live captions from a second, read-only tap on the mic. Any failure just leaves the captions empty.
    private func startLivePreview() {
        guard engine == nil, let rec = SFSpeechRecognizer(locale: Locale(identifier: "en-US")), rec.isAvailable else { return }
        let req = SFSpeechAudioBufferRecognitionRequest()
        req.shouldReportPartialResults = true
        if rec.supportsOnDeviceRecognition { req.requiresOnDeviceRecognition = true }
        req.addsPunctuation = true
        req.contextualStrings = ["malaria", "rapid test", "bleeding gums", "funeral", "Meliandou", "vomiting", "convulsions"]
        let e = AVAudioEngine()
        let input = e.inputNode
        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else { return }
        input.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in req.append(buffer) }
        e.prepare()
        do { try e.start() } catch { input.removeTap(onBus: 0); return }
        engine = e
        speechRequest = req
        speechTask = rec.recognitionTask(with: req) { [weak self] result, _ in
            guard let text = result?.bestTranscription.formattedString else { return }
            Task { @MainActor in if self?.isRecording == true { self?.liveText = text } }
        }
    }

    private func stopLivePreview() {
        engine?.inputNode.removeTap(onBus: 0)
        engine?.stop()
        speechRequest?.endAudio()
        speechTask?.cancel()
        engine = nil; speechRequest = nil; speechTask = nil
    }

    /// Stops and returns the clip, or nil if the press was too short to be speech.
    func stop() -> URL? {
        guard isRecording else { return nil }
        isRecording = false
        level = 0
        levels = []
        liveText = ""
        stopLivePreview()
        meterTimer?.invalidate(); meterTimer = nil
        let duration = Date().timeIntervalSince(startedAt ?? Date())
        if useBundledClip {
            guard let src = Bundle.main.url(forResource: bundledClipName, withExtension: "m4a") else { return nil }
            let dst = FileManager.default.temporaryDirectory.appendingPathComponent("clip-\(UUID().uuidString).m4a")
            try? FileManager.default.copyItem(at: src, to: dst)
            return dst
        }
        guard let r = recorder else { return nil }
        r.stop()
        recorder = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        if duration < 0.4 { try? FileManager.default.removeItem(at: r.url); return nil }
        return r.url
    }
}
