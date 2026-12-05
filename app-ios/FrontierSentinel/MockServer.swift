import Foundation

/// Built-in stand-in for the Modal `POST /consult` endpoint. Returns contract-shaped responses built from
/// synthetic data so the whole flow works with no backend. It does not transcribe audio: the transcript is
/// a fixed synthetic field report (first turn) or a synthetic answer chosen by the follow-up question.
actor MockServer {
    static let shared = MockServer()

    private var records: [String: CaseRecord] = [:]

    static let followUps = [
        "Is anyone else sick at home?",
        "Any funerals in the last 3 weeks?",
        "Any sick or dead animals nearby?",
    ]

    func consult(_ req: ConsultRequest) async throws -> ConsultResponse {
        var delay: UInt64 = 900_000_000
        #if DEBUG
        if req.question == Self.followUps.first && ProcessInfo.processInfo.environment["SLOW_FIRST_FOLLOW_UP"] == "1" {
            delay = 7_000_000_000
        }
        #endif
        try await Task.sleep(nanoseconds: delay)
        if let rid = req.recordId, let question = req.question, var record = records[rid] {
            return answerFollowUp(question: question, record: &record)
        }
        return newCase(req)
    }

    private func newCase(_ req: ConsultRequest) -> ConsultResponse {
        let transcript = req.text ?? "Two year old girl, fever for three days, vomiting, bleeding gums. Malaria rapid test is negative. She cannot drink."
        let record = CaseRecord(
            recordId: UUID().uuidString.lowercased(),
            createdAt: ISO8601DateFormatter().string(from: Date()),
            reporterId: req.reporterId ?? "chw-014",
            village: Village(name: req.villageName ?? "Meliandou", osmId: "node/123", lat: 8.62, lon: -10.06),
            patient: Patient(ref: "pseudonym-" + String(UUID().uuidString.prefix(4)).lowercased(), ageYears: 2, sex: "F", householdRef: "hh-22"),
            symptoms: ["fever", "vomiting", "bleeding gums"],
            onsetDaysAgo: 3,
            dangerSigns: ["unable to drink"],
            rdtMalaria: "negative",
            events: [],
            animalDeathsNearby: nil,
            outcome: "referred",
            signals: ["out_of_protocol", "fever_rdt_negative_with_danger_sign"],
            transcript: transcript,
            audioUri: req.audioFilename.map { "local://" + $0 },
            modelId: "mock-medgemma-2-e4b-tuned"
        )
        records[record.recordId] = record
        let answer = "This does not fit the usual malaria or childhood illness patterns. Fever with bleeding gums, a negative malaria test, and not drinking are danger signs. Refer her to the health center now. Give small sips of oral rehydration solution on the way, and wear gloves when you touch her. I have three quick questions."
        return ConsultResponse(transcript: transcript, answerText: answer, answerAudioUrl: nil,
                               followUpQuestions: Self.followUps, record: record)
    }

    private func answerFollowUp(question: String, record: inout CaseRecord) -> ConsultResponse {
        let q = question.lowercased()
        var transcript: String
        var answer: String
        var signals = record.signals ?? []
        if q.contains("sick at home") || q.contains("anyone else") {
            transcript = "Yes, her older brother is five and he started with fever yesterday."
            answer = "Two sick children in one home with these signs is a household cluster. I flagged it for the district team. Refer the brother too, and keep the children apart from others."
            if !signals.contains("household_cluster") { signals.append("household_cluster") }
        } else if q.contains("funeral") {
            transcript = "Yes, her grandmother's funeral in Meliandou was last week. The family washed the body."
            answer = "Touching a body at a funeral is an important exposure. I added the funeral to the record so the district can trace who else attended."
            let date = Calendar.current.date(byAdding: .day, value: -7, to: Date()) ?? Date()
            let f = DateFormatter(); f.dateFormat = "yyyy-MM-dd"
            var events = record.events ?? []
            events.append(CaseEvent(type: "funeral", date: f.string(from: date), village: record.village?.name ?? "Meliandou"))
            record.events = events
        } else if q.contains("animal") {
            transcript = "No, the goats and chickens are fine."
            answer = "Thank you. No animal die-off noted."
            record.animalDeathsNearby = false
        } else {
            transcript = "Synthetic answer."
            answer = "Thank you, I added that to the record."
        }
        record.signals = signals
        record.transcript = [record.transcript, "Q: \(question) A: \(transcript)"].compactMap { $0 }.joined(separator: "\n")
        records[record.recordId] = record
        return ConsultResponse(transcript: transcript, answerText: answer, answerAudioUrl: nil,
                               followUpQuestions: [], record: record)
    }
}
