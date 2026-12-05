import AVFoundation
import Foundation

/// Speaks answers. Plays `answer_audio_url` when the server provides one, otherwise AVSpeechSynthesizer.
@MainActor
final class Speaker: NSObject, ObservableObject, AVSpeechSynthesizerDelegate, AVAudioPlayerDelegate {
    @Published private(set) var isSpeaking = false
    var muted = false

    private let synth = AVSpeechSynthesizer()
    private var player: AVAudioPlayer?

    override init() {
        super.init()
        synth.delegate = self
    }

    func speak(_ text: String, audioURL: String?) {
        stop()
        guard !muted else { return }
        try? AVAudioSession.sharedInstance().setCategory(.playAndRecord, mode: .spokenAudio, options: [.defaultToSpeaker, .duckOthers])
        try? AVAudioSession.sharedInstance().setActive(true)
        isSpeaking = true
        if let s = audioURL, !s.isEmpty, let url = URL(string: s), url.scheme?.hasPrefix("http") == true {
            Task {
                do {
                    var req = URLRequest(url: url); req.timeoutInterval = 8
                    let (data, _) = try await URLSession.shared.data(for: req)
                    let p = try AVAudioPlayer(data: data)
                    p.delegate = self
                    self.player = p
                    p.play()
                } catch {
                    self.synthesize(text)
                }
            }
        } else {
            synthesize(text)
        }
    }

    private func synthesize(_ text: String) {
        let u = AVSpeechUtterance(string: text)
        u.voice = AVSpeechSynthesisVoice(language: "en-GB") ?? AVSpeechSynthesisVoice(language: "en-US")
        u.rate = 0.5
        synth.speak(u)
    }

    func stop() {
        synth.stopSpeaking(at: .immediate)
        player?.stop(); player = nil
        isSpeaking = false
    }

    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didFinish u: AVSpeechUtterance) {
        Task { @MainActor in self.isSpeaking = false }
    }
    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didCancel u: AVSpeechUtterance) {
        Task { @MainActor in self.isSpeaking = false }
    }
    nonisolated func audioPlayerDidFinishPlaying(_ p: AVAudioPlayer, successfully flag: Bool) {
        Task { @MainActor in self.isSpeaking = false }
    }
}
