import Foundation

// Contract 1 (docs/contracts.md): case record.
struct Village: Codable, Hashable {
    var name: String?
    var osmId: String?
    var lat: Double?
    var lon: Double?
}

struct Patient: Codable, Hashable {
    var ref: String?
    var ageYears: Double?
    var sex: String?
    var householdRef: String?
}

struct CaseEvent: Codable, Hashable {
    var type: String
    var date: String?
    var village: String?
}

struct CaseRecord: Codable, Hashable {
    var recordId: String
    var createdAt: String?
    var reporterId: String?
    var village: Village?
    var patient: Patient?
    var symptoms: [String]?
    var onsetDaysAgo: Int?
    var dangerSigns: [String]?
    var rdtMalaria: String?
    var events: [CaseEvent]?
    var animalDeathsNearby: Bool?
    var outcome: String?
    var signals: [String]?
    var transcript: String?
    var transcriptDraft: String?
    var audioUri: String?
    var modelId: String?
}

// Contract 2: POST /consult response.
struct ConsultResponse: Codable, Hashable {
    var transcript: String?
    var answerText: String
    var answerAudioUrl: String?
    var followUpQuestions: [String]?
    var record: CaseRecord?
}

/// A request waiting to be sent. Persisted to disk so it survives offline periods and relaunches.
struct ConsultRequest: Codable, Identifiable, Hashable {
    var id: UUID = UUID()
    var createdAt: Date = Date()
    var audioFilename: String?
    var text: String?
    /// Set when this is an answer to a follow-up question about an existing record.
    var recordId: String?
    var question: String?
    var reporterId: String?
    var villageName: String?
}

enum Signal {
    static let urgent: Set<String> = [
        "out_of_protocol", "fever_rdt_negative_with_danger_sign", "treatment_failure",
        "household_cluster", "death", "animal_die_off",
    ]

    static func label(_ s: String) -> String {
        switch s {
        case "out_of_protocol": return "Out of protocol"
        case "fever_rdt_negative_with_danger_sign": return "Fever, RDT negative, danger sign"
        case "treatment_failure": return "Treatment failure"
        case "household_cluster": return "Household cluster"
        case "death": return "Death"
        case "animal_die_off": return "Animal die-off"
        default: return s.replacingOccurrences(of: "_", with: " ").capitalized
        }
    }
}

enum JSON {
    static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()
    static let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.keyEncodingStrategy = .convertToSnakeCase
        e.outputFormatting = [.prettyPrinted, .sortedKeys]
        return e
    }()
}
