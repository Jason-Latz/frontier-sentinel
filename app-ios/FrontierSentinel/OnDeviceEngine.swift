import Foundation
import LiteRTLM

/// Answers a field report with MedGemma 2 E4B running on the phone (LiteRT-LM, GPU on device, CPU in the
/// Simulator), so the app still works with no signal. Returns the same contract 2 shape as `POST /consult`:
/// the model writes only the short spoken `answer_text`; the transcript comes from Apple's on-device
/// recognizer, and the contract 1 record, its `signals` and the follow-up questions come from the
/// deterministic `ClinicalRules`. Every answer is generated live: nothing is cached or canned.
@MainActor
final class OnDeviceEngine: ObservableObject {
    enum State: Equatable {
        case noModel
        case loading
        case ready
        case failed(String)
    }

    struct Stats: Equatable {
        var decodeTokensPerSecond: Double
        var decodeTokens: Int
        var timeToFirstTokenSeconds: Double
        var answerSeconds: Double
    }

    static let medGemmaModelId = "medgemma-2-e4b-it-litertlm-ondevice"

    /// Names whatever file is actually loaded, so a stand-in test model is never shown as MedGemma.
    var modelId: String {
        guard let path = modelPath else { return Self.medGemmaModelId }
        let stem = URL(fileURLWithPath: path).deletingPathExtension().lastPathComponent.lowercased()
        return stem.contains("medgemma-2-e4b") ? Self.medGemmaModelId : stem + "-litertlm-ondevice"
    }

    var displayName: String {
        guard let path = modelPath else { return "MedGemma 2 E4B" }
        let stem = URL(fileURLWithPath: path).deletingPathExtension().lastPathComponent
        return stem.lowercased().contains("medgemma-2-e4b") ? "MedGemma 2 E4B" : stem
    }

    @Published private(set) var state: State = .noModel
    @Published private(set) var lastStats: Stats?
    @Published private(set) var loadSeconds: Double?
    @Published private(set) var modelPath: String?

    private var engine: Engine?
    private var contexts: [String: ClinicalRules.Context] = [:]

    var isReady: Bool { state == .ready }

    /// Where the dev build looks for the model, first match wins. The file is never committed to git.
    /// 1. `-modelPath /abs/path.litertlm` launch argument (the Simulator can read ~/models on the Mac).
    /// 2. The app's Documents folder (copy it in with Finder file sharing or `xcrun devicectl`).
    /// 3. The app bundle.
    static func findModel() -> String? {
        let fm = FileManager.default
        if let p = UserDefaults.standard.string(forKey: "modelPath"), fm.fileExists(atPath: p) { return p }
        if let docs = fm.urls(for: .documentDirectory, in: .userDomainMask).first,
           let files = try? fm.contentsOfDirectory(atPath: docs.path),
           let name = files.sorted().first(where: { $0.hasSuffix(".litertlm") }) {
            return docs.appendingPathComponent(name).path
        }
        return Bundle.main.paths(forResourcesOfType: "litertlm", inDirectory: nil).first
    }

    /// Loads the model once at app start and runs one tiny generation so GPU kernels are compiled
    /// before the first real report. The warm-up output is discarded.
    func prewarm() {
        guard engine == nil, state != .loading else { return }
        modelPath = Self.findModel()
        guard let path = modelPath else { state = .noModel; return }
        state = .loading
        let started = Date()
        Task {
            do {
                let cache = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].path
                #if targetEnvironment(simulator)
                let backend = Backend.cpu()
                #else
                let backend = Backend.gpu
                #endif
                ExperimentalFlags.optIntoExperimentalAPIs()
                ExperimentalFlags.enableBenchmark = true
                let config = try EngineConfig(modelPath: path, backend: backend, maxNumTokens: 2048, cacheDir: cache)
                let e = Engine(engineConfig: config)
                try await e.initialize()
                self.engine = e
                _ = try await self.generate(system: Self.systemPrompt, user: "Reply with the single word: ready.",
                                            maxTokens: 4, onPartial: nil)
                self.lastStats = nil
                self.loadSeconds = Date().timeIntervalSince(started)
                print(String(format: "[OnDevice] model loaded and warmed in %.1f s (%@)", self.loadSeconds ?? 0, path))
                self.state = .ready
            } catch {
                self.engine = nil
                self.state = .failed(String(describing: error).prefix(200).description)
            }
        }
    }

    // MARK: Consult

    /// Contract 2 on the phone. `current` is the case on screen, used when this is a follow-up answer.
    func consult(_ req: ConsultRequest, audioURL: URL?, current: CaseRecord?,
                 onTranscript: @escaping (String) -> Void,
                 onPartial: @escaping (String) -> Void) async throws -> ConsultResponse {
        let started = Date()
        let transcript: String
        if let text = req.text, !text.isEmpty {
            transcript = text
        } else if let audioURL {
            transcript = try await OnDeviceSpeech.transcribe(audioURL)
        } else {
            throw OnDeviceSpeech.Failure.noSpeech("No audio.")
        }
        let heard = Date().timeIntervalSince(started)
        onTranscript(transcript)

        let resp: ConsultResponse
        if let question = req.question, var record = current {
            resp = try await followUp(question: question, answer: transcript, record: &record, onPartial: onPartial)
        } else {
            resp = try await newCase(req, transcript: transcript, onPartial: onPartial)
        }
        print(String(format: "[OnDevice] release to full answer %.2f s (speech to text %.2f s)", Date().timeIntervalSince(started), heard))
        print("[OnDevice] transcript: \(transcript)")
        print("[OnDevice] answer: \(resp.answerText)")
        print("[OnDevice] signals: \(resp.record?.signals ?? [])")
        return resp
    }

    private func newCase(_ req: ConsultRequest, transcript: String,
                         onPartial: @escaping (String) -> Void) async throws -> ConsultResponse {
        let villageName = req.villageName ?? "Meliandou"
        var record = CaseRecord(
            recordId: UUID().uuidString.lowercased(),
            createdAt: ISO8601DateFormatter().string(from: Date()),
            reporterId: req.reporterId,
            village: Village(name: villageName),
            patient: Patient(ref: "pseudonym-" + String(UUID().uuidString.prefix(4)).lowercased(),
                             ageYears: ClinicalRules.age(transcript), sex: ClinicalRules.sex(transcript),
                             householdRef: "hh-" + String(UUID().uuidString.prefix(4)).lowercased()),
            symptoms: ClinicalRules.keywordSymptoms(transcript),
            onsetDaysAgo: ClinicalRules.onsetDays(transcript),
            dangerSigns: ClinicalRules.keywordDangerSigns(transcript),
            rdtMalaria: ClinicalRules.keywordRDT(transcript),
            events: ClinicalRules.funeralEvent(transcript, village: villageName).map { [$0] } ?? [],
            animalDeathsNearby: ClinicalRules.has(ClinicalRules.animalDeaths, transcript) ? true : nil,
            outcome: nil,
            signals: [],
            transcript: transcript,
            audioUri: req.audioFilename.map { "local://" + $0 },
            modelId: modelId)
        var context = ClinicalRules.Context()
        if ClinicalRules.patientDied(transcript) { context.patientDied = true; record.outcome = "died" }
        let signals = ClinicalRules.computeSignals(record, context: context)
        record.signals = signals
        if record.outcome == nil {
            record.outcome = (record.dangerSigns ?? []).isEmpty && !signals.contains("out_of_protocol") ? "advised" : "referred"
        }
        contexts[record.recordId] = context

        // Ask only what the report has not already answered.
        var cats = ClinicalRules.ruleCategories(record, signals: signals)
        if !(record.events ?? []).isEmpty { cats.removeAll { $0 == "funerals" } }
        if record.animalDeathsNearby != nil { cats.removeAll { $0 == "sick_dead_animals" } }
        let questions = cats.prefix(3).compactMap { ClinicalRules.questions[$0] }

        var facts: [String] = []
        if let d = record.dangerSigns, !d.isEmpty { facts.append("Danger signs found: \(d.joined(separator: ", ")).") }
        if signals.contains("out_of_protocol") { facts.append("This does not fit the usual malaria or childhood illness pathways.") }
        let user = """
        Field report from a community health worker in \(villageName):
        "\(transcript)"
        \(facts.joined(separator: " "))
        Reply with exactly 3 short spoken sentences for the health worker. Sentence 1: what these signs mean, \
        and say plainly if they do not fit malaria or common childhood illness. Sentence 2: what to do now \
        (refer if there is any danger sign) and one thing to do on the way. Sentence 3: how to stay safe or \
        what to watch for.
        """
        let raw = try await generate(system: Self.systemPrompt, user: user, maxTokens: 110, onPartial: onPartial)
        var answer = ClinicalRules.safeAnswer(raw, dangerSigns: record.dangerSigns ?? [])
        if !questions.isEmpty {
            answer += questions.count == 1 ? " I have one quick question." : " I have \(questions.count) quick questions."
        }
        return ConsultResponse(transcript: transcript, answerText: answer, answerAudioUrl: nil,
                               followUpQuestions: questions, record: record)
    }

    private func followUp(question: String, answer: String, record: inout CaseRecord,
                          onPartial: @escaping (String) -> Void) async throws -> ConsultResponse {
        var context = contexts[record.recordId] ?? ClinicalRules.Context()
        let yes = ClinicalRules.yesAnswer(answer)
        let village = record.village?.name
        switch ClinicalRules.category(ofQuestion: question) {
        case "household_illness":
            context.othersSickAtHome = yes ?? (ClinicalRules.has(ClinicalRules.fever, answer) || ClinicalRules.has("\\bsick\\b", answer))
        case "funerals":
            if yes == true || ClinicalRules.has(ClinicalRules.exposureDeath, answer) {
                var events = record.events ?? []
                if !events.contains(where: { $0.type == "funeral" }),
                   let e = ClinicalRules.funeralEvent(answer + " funeral", village: village) {
                    events.append(e)
                }
                record.events = events
            }
        case "sick_dead_animals":
            if let yes { record.animalDeathsNearby = yes }
        case "travel":
            if yes == true {
                var events = record.events ?? []
                events.append(CaseEvent(type: "travel", date: nil, village: nil))
                record.events = events
            }
        default:
            break
        }
        if ClinicalRules.patientDied(answer) { context.patientDied = true; record.outcome = "died" }
        // Any answer that names another sick person at home makes a household cluster, whichever question it answered
        // (the talk button answers the first open question, which may not be the household one).
        let said = answer.lowercased()
        if context.othersSickAtHome != true, yes != false,
           ClinicalRules.has("\\b(mother|mom|mum|father|dad|brother|sister|sibling|son|daughter|child|children|kids?|baby|wife|husband|grandmother|grandfather|aunt|uncle|cousin|family|household|neighbou?r|someone else|others)\\b|at home", said),
           ClinicalRules.has("\\b(sick|ill|fever|feverish|vomiting|bleeding|diarrh?o?ea|coughing|same symptoms)\\b", said) {
            context.othersSickAtHome = true
        }
        contexts[record.recordId] = context
        record.signals = ClinicalRules.computeSignals(record, context: context)
        record.transcript = [record.transcript, "Q: \(question) A: \(answer)"].compactMap { $0 }.joined(separator: "\n")

        let user = """
        Case so far: \(record.transcript ?? "")
        Flags now on the case: \((record.signals ?? []).map(Signal.label).joined(separator: ", ")).
        You asked: "\(question)"
        The health worker answered: "\(answer)"
        Reply with 1 or 2 short spoken sentences: what this answer means for the case and what to do now.
        """
        let raw = try await generate(system: Self.systemPrompt, user: user, maxTokens: 70, onPartial: onPartial)
        let text = ClinicalRules.safeAnswer(raw, dangerSigns: [], maxSentences: 2)
        return ConsultResponse(transcript: answer, answerText: text, answerAudioUrl: nil,
                               followUpQuestions: [], record: record)
    }

    // MARK: Model

    static let systemPrompt = """
    You are a clinical decision support assistant for community health workers in sub-Saharan Africa. You run \
    offline on the health worker's phone. Follow WHO IMCI and WHO IDSR guidance.
    Rules:
    - Answer in short, plain sentences that will be spoken aloud. No lists, no markdown, no headings.
    - If any danger sign is present (unable to drink or breastfeed, vomits everything, convulsions, lethargic or \
    unconscious, chest indrawing, stiff neck, bleeding, severe dehydration), say to refer to the health facility now \
    and give one thing to do on the way.
    - If the picture does not fit common childhood illness or malaria patterns, say so plainly.
    - When there is bleeding or an unexplained death, remind the worker to use gloves and avoid body fluids.
    - Never name or guess a specific pathogen or disease of outbreak concern. Describe signs, not causes.
    - Do not invent facts that were not reported.
    """

    private func generate(system: String, user: String, maxTokens: Int,
                          onPartial: ((String) -> Void)?) async throws -> String {
        guard let engine else { throw OnDeviceError.notReady }
        let sampler = try SamplerConfig(topK: 1, topP: 1, temperature: 0)
        let conversation = try await engine.createConversation(with: ConversationConfig(
            systemMessage: Message(system, role: .system),
            samplerConfig: sampler,
            thinkingConfig: ThinkingConfig(enableThinking: false)))
        let started = Date()
        var firstTokenAt: Date?
        var text = ""
        for try await chunk in conversation.sendMessageStream(Message(user), maxOutputTokens: maxTokens) {
            for content in chunk.contents {
                if case .text(let t) = content {
                    if firstTokenAt == nil, !t.isEmpty { firstTokenAt = Date() }
                    text += t
                }
            }
            if let onPartial { onPartial(text) }
        }
        let total = Date().timeIntervalSince(started)
        if let info = try? conversation.getBenchmarkInfo() {
            lastStats = Stats(decodeTokensPerSecond: info.lastDecodeTokensPerSecond,
                              decodeTokens: info.lastDecodeTokenCount,
                              timeToFirstTokenSeconds: info.timeToFirstTokenInSecond,
                              answerSeconds: total)
        } else {
            lastStats = Stats(decodeTokensPerSecond: 0, decodeTokens: 0,
                              timeToFirstTokenSeconds: firstTokenAt.map { $0.timeIntervalSince(started) } ?? total,
                              answerSeconds: total)
        }
        if let s = lastStats {
            print(String(format: "[OnDevice] decode %.1f tok/s (%d tokens), first token %.2f s, answer %.2f s",
                         s.decodeTokensPerSecond, s.decodeTokens, s.timeToFirstTokenSeconds, s.answerSeconds))
        }
        return text
    }
}

enum OnDeviceError: LocalizedError {
    case notReady
    var errorDescription: String? { "The on-device model is not loaded. Check Settings, On-device model." }
}
