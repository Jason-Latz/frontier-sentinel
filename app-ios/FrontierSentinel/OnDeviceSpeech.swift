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

    // MARK: Custom vocabulary

    private static let lmIdentifier = "org.frontiersentinel.fieldreports"
    private static var lmConfig: SFSpeechLanguageModel.Configuration?
    private static var lmTask: Task<Void, Never>?

    /// Village names a field report will use, with how they are said (X-SAMPA). Apple's on-device model
    /// otherwise hears "Meliandou" as "million dollar".
    private static let places: [(String, [String])] = [
        ("Meliandou", ["m E l i A n d u", "m E l j A n d u"]),
        ("Gueckedou", ["g E k e d u"]),
        ("Kissidougou", ["k i s i d u g u"]),
    ]

    /// Builds a small custom language model (phrases a field report uses, plus village pronunciations) and
    /// compiles it on the phone. Runs once at launch in the background; transcription works without it.
    static func prepareVocabulary(village: String?) {
        guard lmTask == nil else { return }
        lmTask = Task.detached(priority: .utility) {
            do {
                let dir = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
                let assetURL = dir.appendingPathComponent("fieldreports.bin")
                let lmURL = dir.appendingPathComponent("fieldreports.lm")
                var names = places.map(\.0)
                if let village, !village.isEmpty, !names.contains(village) { names.append(village) }
                let data = SFCustomLanguageModelData(locale: Locale(identifier: "en-US"), identifier: lmIdentifier, version: "1") {
                    for name in names {
                        SFCustomLanguageModelData.PhraseCount(phrase: "I am a health worker in \(name)", count: 200)
                        SFCustomLanguageModelData.PhraseCount(phrase: "in \(name)", count: 200)
                        SFCustomLanguageModelData.PhraseCount(phrase: name, count: 200)
                    }
                    for (grapheme, phonemes) in places {
                        SFCustomLanguageModelData.CustomPronunciation(grapheme: grapheme, phonemes: phonemes)
                    }
                    for phrase in ["malaria test negative", "malaria rapid test", "bleeding gums", "fever 3 days",
                                   "her grandmother died last week", "oral rehydration solution"] {
                        SFCustomLanguageModelData.PhraseCount(phrase: phrase, count: 50)
                    }
                }
                try await data.export(to: assetURL)
                let config = SFSpeechLanguageModel.Configuration(languageModel: lmURL)
                try await SFSpeechLanguageModel.prepareCustomLanguageModel(for: assetURL, clientIdentifier: lmIdentifier,
                                                                           configuration: config)
                await MainActor.run { lmConfig = config }
                print("[OnDeviceSpeech] custom vocabulary ready")
            } catch {
                print("[OnDeviceSpeech] custom vocabulary failed: \(error)")
            }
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
        if let lmConfig = await MainActor.run(body: { lmConfig }) { request.customizedLanguageModel = lmConfig }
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
