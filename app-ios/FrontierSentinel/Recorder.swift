import AVFoundation
import Foundation

/// Hold-to-talk recorder producing AAC m4a. In UI test / demo mode (`-useBundledClip`) it skips the
/// microphone and returns a bundled synthetic clip, because the simulator has no mic in automation.
@MainActor
final class Recorder: NSObject, ObservableObject {
    @Published private(set) var isRecording = false
    @Published private(set) var level: Float = 0
    @Published var permissionDenied = false

    var useBundledClip = false
    var bundledClipName = "synthetic_field_report"

    private var recorder: AVAudioRecorder?
    private var startedAt: Date?
    private var meterTimer: Timer?

    func start() {
        guard !isRecording else { return }
        startedAt = Date()
        isRecording = true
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
                }
            }
        } catch {
            isRecording = false
        }
    }

    /// Stops and returns the clip, or nil if the press was too short to be speech.
    func stop() -> URL? {
        guard isRecording else { return nil }
        isRecording = false
        level = 0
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
