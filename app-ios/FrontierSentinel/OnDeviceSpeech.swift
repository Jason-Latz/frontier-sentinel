import Foundation
import Speech

/// Speech to text with no network: Apple's on-device recognizer (`requiresOnDeviceRecognition`),
/// run over the recorded m4a clip. Used only on the on-device path; the server path sends the audio itself.
enum OnDeviceSpeech {
    enum Failure: LocalizedError {
        case notAuthorized, unavailable, noSpeech(String)
        var errorDescription: String? {
            switch self {
            case .notAuthorized: return "Speech recognition is off. Turn it on in iOS Settings to answer without signal."
            case .unavailable: return "On-device speech recognition is not available for English on this phone."
            case .noSpeech(let why): return "Could not hear a report in that recording. \(why)"
            }
        }
    }

    static func requestAuthorization() async -> Bool {
        let status = SFSpeechRecognizer.authorizationStatus()
        if status == .authorized { return true }
        if status != .notDetermined { return false }
        return await withCheckedContinuation { cont in
            SFSpeechRecognizer.requestAuthorization { cont.resume(returning: $0 == .authorized) }
        }
    }

    static func transcribe(_ url: URL) async throws -> String {
        guard await requestAuthorization() else { throw Failure.notAuthorized }
        guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-US")),
              recognizer.supportsOnDeviceRecognition else { throw Failure.unavailable }
        let request = SFSpeechURLRecognitionRequest(url: url)
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = false
        request.addsPunctuation = true
        request.taskHint = .dictation
        request.contextualStrings = ["malaria", "RDT", "rapid test", "bleeding gums", "funeral", "Meliandou",
                                     "oral rehydration", "convulsions", "diarrhea", "vomiting"]
        return try await withCheckedThrowingContinuation { cont in
            var finished = false
            recognizer.recognitionTask(with: request) { result, error in
                guard !finished else { return }
                if let result, result.isFinal {
                    finished = true
                    let text = result.bestTranscription.formattedString
                    if text.isEmpty { cont.resume(throwing: Failure.noSpeech("Empty transcript.")) }
                    else { cont.resume(returning: text) }
                } else if let error {
                    finished = true
                    cont.resume(throwing: Failure.noSpeech(error.localizedDescription))
                }
            }
        }
    }
}
