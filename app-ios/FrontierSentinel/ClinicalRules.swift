import Foundation

/// Deterministic clinical rules for the on-device path: keyword extraction of record fields, contract 1
/// `signals`, and which WHO IDSR follow-up questions to ask. A Swift port of the assistant server's
/// `assistant/frontier_assistant/clinical.py` (branch devin/assistant) so both paths flag a case the same way.
/// No model calls here. Generic syndromic rules only: nothing names or models a specific pathogen.
enum ClinicalRules {
    // MARK: Follow-up questions (WHO IDSR / CEBS case-investigation categories)

    static let categories = ["household_illness", "funerals", "sick_dead_animals", "travel", "health_facility_visits"]

    static let questions: [String: String] = [
        "household_illness": "Is anyone else sick at home?",
        "funerals": "Any funerals in the last 3 weeks?",
        "sick_dead_animals": "Any sick or dead animals nearby?",
        "travel": "Any travel outside the village, or visitors from other areas, in the last 3 weeks?",
        "health_facility_visits": "Has the patient been to a clinic, hospital or traditional healer recently?",
    ]

    static let signalOrder = ["out_of_protocol", "fever_rdt_negative_with_danger_sign", "treatment_failure",
                              "household_cluster", "death", "animal_die_off"]

    // MARK: Patterns

    private static func rx(_ words: String...) -> NSRegularExpression {
        try! NSRegularExpression(pattern: "\\b(" + words.joined(separator: "|") + ")", options: [.caseInsensitive])
    }

    static let fever = rx("fever", "febrile", "hot body", "high temperature", "temperature", "pyrexia", "chills")
    static let bleeding = rx("bleed", "blood", "bloody", "hemorrhag", "haemorrhag", "oozing", "bruis", "petechia",
                             "vomiting blood", "hematemesis", "melena")
    static let diarrhea = rx("diarrh", "watery stool", "rice-water", "rice water", "loose stool", "frequent stool")
    static let wateryDiarrhea = rx("watery", "rice-water", "rice water", "profuse")
    static let rash = rx("rash", "spots", "blister", "vesic", "pustul", "lesion", "ulcer", "eschar", "papul")
    static let spreadingRash = rx("rash", "spots", "blister", "vesic", "pustul", "papul")
    static let vesicular = rx("blister", "vesic", "pustul", "fluid-filled", "fluid filled")
    static let resp = rx("cough", "breath", "breathing", "respirat", "pneumon", "chest indrawing", "spo2", "chest pain")
    static let severeResp = rx("short(ness)? of breath", "rapid breathing", "fast breathing", "difficulty breathing",
                               "spo2", "chest indrawing", "respiratory distress", "cannot breathe")
    static let jaundice = rx("jaundice", "yellow eyes", "yellow sclera", "yellow skin", "yellowing", "dark urine")
    static let meningeal = rx("stiff neck", "neck stiff", "neck rigidity", "photophobia", "bulging fontanel")
    static let paralysis = rx("paralys", "flaccid", "sudden weakness", "cannot move (his|her|the) (leg|arm)", "limp")
    static let neonatalSpasm = rx("unable to suck", "jaw stiff", "spasm", "lockjaw")
    static let death = rx("died", "dead", "death", "passed away", "deceased")
    static let treatmentFailure = rx("not improv", "no better", "no improvement", "worse after", "returns worse",
                                     "came back worse", "still sick after", "still has fever after", "did not respond",
                                     "not respond", "failed treatment", "treatment failure", "despite treatment",
                                     "after (taking|finishing|completing) (the )?(antimalarial|antibiotic|medicine|treatment)",
                                     "took (the )?(antibiotics?|antimalarials?|medicines?|tablets|treatment).{0,40}(now|still)")
    static let animalDeaths = rx("dead (animals?|chickens?|goats?|rats?|bats?|monkeys?|cattle|cows?|pigs?|birds?)",
                                 "(animals?|chickens?|goats?|rats?|livestock|cattle|cows?|pigs?|birds?|poultry) (are |were |have )?(dying|died|dead)",
                                 "die-off", "die off")
    static let animalContact = rx("poultry", "livestock", "herder", "hunter", "bushmeat", "forest", "butcher", "slaughter",
                                  "rodent", "bats?", "farmer", "cattle", "goats?")
    static let exposureDeath = rx("funeral", "burial", "washed the body", "corpse")

    /// IMCI general danger signs and other must-refer signs (WHO IMCI chart booklet, plain wording).
    static let dangerSigns: [(String, NSRegularExpression)] = [
        ("unable to drink", rx("unable to drink", "cannot drink", "can't drink", "not able to drink",
                               "not drinking", "unable to breastfeed", "cannot breastfeed", "unable to suck")),
        ("vomits everything", rx("vomits everything", "vomiting everything", "persistent vomiting")),
        ("convulsions", rx("convuls", "seizure", "fits")),
        ("lethargic or unconscious", rx("lethargic", "unconscious", "very sleepy", "not waking", "confus", "prostration",
                                        "cannot sit", "unable to sit")),
        ("chest indrawing", rx("chest indrawing")),
        ("stiff neck", meningeal),
        ("bleeding", bleeding),
        ("severe dehydration", rx("sunken eyes", "skin pinch goes back very slowly", "weak pulse")),
    ]

    static let symptomWords: [(String, NSRegularExpression)] = [
        ("fever", fever), ("vomiting", rx("vomit")), ("diarrhea", diarrhea), ("cough", rx("cough")),
        ("rash", rash), ("headache", rx("headache")), ("bleeding", bleeding), ("jaundice", jaundice),
        ("difficulty breathing", severeResp), ("weakness", rx("weak")),
        ("abdominal pain", rx("abdominal pain", "stomach pain", "belly pain")),
        ("stiff neck", meningeal), ("red eyes", rx("red eyes")),
    ]

    private static let negated = try! NSRegularExpression(
        pattern: "\\b(no|without|denies|negative for)\\s+(\\w+)(\\s+(and|or)\\s+\\w+)?", options: [.caseInsensitive])
    private static let stoolBlood = try! NSRegularExpression(
        pattern: "blood(y)?\\s+(and mucus\\s+)?(in\\s+)?(the\\s+)?(stools?|diarrh\\w*)|stools?\\s+with\\s+(visible\\s+)?blood"
            + "|bloody\\s+(stools?|diarrh\\w*)|blood and mucus", options: [.caseInsensitive])

    // MARK: Helpers

    static func has(_ re: NSRegularExpression, _ text: String) -> Bool {
        re.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) != nil
    }

    static func has(_ pattern: String, _ text: String) -> Bool {
        text.range(of: pattern, options: [.regularExpression, .caseInsensitive]) != nil
    }

    private static func replacing(_ re: NSRegularExpression, in text: String) -> String {
        re.stringByReplacingMatches(in: text, range: NSRange(text.startIndex..., in: text), withTemplate: " ")
    }

    static func stripNegations(_ text: String) -> String { replacing(negated, in: text) }

    static func clinicalText(_ r: CaseRecord) -> String {
        stripNegations(((r.symptoms ?? []) + (r.dangerSigns ?? []) + [r.transcript ?? ""]).joined(separator: " . "))
    }

    // MARK: Keyword extraction (the record fields; the model only writes the spoken answer)

    static func keywordSymptoms(_ text: String) -> [String] {
        let t = stripNegations(text)
        let noStool = replacing(stoolBlood, in: t)
        var out = symptomWords.filter { has($0.1, noStool) }.map { phrase($0.0, in: noStool) }
        if has(stoolBlood, t) { out.append("bloody diarrhea") }
        return out
    }

    /// Uses the reporter's own wording for bleeding when it is short and specific ("bleeding gums").
    private static func phrase(_ name: String, in text: String) -> String {
        guard name == "bleeding" else { return name }
        let specific = try! NSRegularExpression(
            pattern: "\\bbleeding (gums|nose|from the (nose|gums|mouth|eyes))", options: [.caseInsensitive])
        if let m = specific.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)),
           let r = Range(m.range, in: text) {
            return text[r].lowercased().replacingOccurrences(of: "from the ", with: "")
        }
        return name
    }

    static func keywordDangerSigns(_ text: String) -> [String] {
        let t = replacing(stoolBlood, in: stripNegations(text))
        return dangerSigns.filter { has($0.1, t) }.map(\.0)
    }

    static func keywordRDT(_ text: String) -> String? {
        let t = text.lowercased()
        guard has("\\b(rdt|rapid (diagnostic )?test|malaria test|test for malaria)", t) else { return nil }
        if has("negative|came back clear|no malaria", t) { return "negative" }
        if has("positive", t) { return "positive" }
        return nil
    }

    private static let numberWords = ["one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                                      "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "a": 1, "an": 1]

    private static func number(_ s: String) -> Double? {
        Double(s) ?? numberWords[s.lowercased()].map(Double.init)
    }

    private static func firstGroup(_ pattern: String, _ text: String, group: Int = 1) -> String? {
        guard let re = try? NSRegularExpression(pattern: pattern, options: [.caseInsensitive]),
              let m = re.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)),
              m.numberOfRanges > group, let r = Range(m.range(at: group), in: text) else { return nil }
        return String(text[r])
    }

    static let numberPattern = "(\\d+(?:\\.\\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|a|an)"

    static func age(_ text: String) -> Double? {
        if let n = firstGroup("\\b\(numberPattern)[- ]years?[- ]old", text) { return number(n) }
        if let n = firstGroup("\\b\(numberPattern)[- ]months?[- ]old", text), let m = number(n) {
            return (m / 12 * 10).rounded() / 10
        }
        if let n = firstGroup("\\baged? \(numberPattern)\\b", text) { return number(n) }
        return nil
    }

    static func sex(_ text: String) -> String? {
        if has("\\b(girl|woman|female|mother|daughter|she|her)\\b", text) { return "F" }
        if has("\\b(boy|man|male|father|son|he|his)\\b", text) { return "M" }
        return nil
    }

    static func onsetDays(_ text: String) -> Int? {
        if let n = firstGroup("\\b(?:for |since )?\(numberPattern) days?\\b", text), let d = number(n) { return Int(d) }
        if let n = firstGroup("\\b\(numberPattern) weeks?\\b", text), let w = number(n) { return Int(w * 7) }
        if has("\\b(since )?yesterday\\b", text) { return 1 }
        if has("\\btoday|this morning\\b", text) { return 0 }
        return nil
    }

    /// A funeral or recent death of someone other than the patient ("her grandmother died last week").
    static func funeralEvent(_ text: String, village: String?) -> CaseEvent? {
        let mentionsFuneral = has(exposureDeath, text)
        let relativeDied = has("\\b(grandmother|grandfather|mother|father|brother|sister|aunt|uncle|cousin|neighbou?r|wife|husband|child|relative|someone)\\b[^.]{0,30}\\b(died|passed away|is dead|death)", text)
        guard mentionsFuneral || relativeDied else { return nil }
        var daysAgo = 7
        if has("\\b(yesterday)\\b", text) { daysAgo = 1 }
        else if let n = firstGroup("\\b\(numberPattern) days? ago", text), let d = number(n) { daysAgo = Int(d) }
        else if let n = firstGroup("\\b\(numberPattern) weeks? ago", text), let w = number(n) { daysAgo = Int(w * 7) }
        else if has("\\blast week\\b", text) { daysAgo = 7 }
        let date = Calendar.current.date(byAdding: .day, value: -daysAgo, to: Date()) ?? Date()
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.dateFormat = "yyyy-MM-dd"
        return CaseEvent(type: "funeral", date: f.string(from: date), village: village)
    }

    /// The patient themself died (not a relative).
    static func patientDied(_ text: String) -> Bool {
        has("\\b(the (child|patient|baby|girl|boy|woman|man)|she|he) (has )?(died|passed away|is dead)", text)
    }

    static func yesAnswer(_ text: String) -> Bool? {
        let t = text.lowercased().trimmingCharacters(in: .whitespacesAndNewlines)
        if has("^(yes|yeah|yah|yep|true|correct)\\b", t) { return true }
        if has("^(no|nope|none|nobody|not)\\b", t) || has("\\b(no one|nobody|none)\\b", t) { return false }
        return nil
    }

    // MARK: Signals and follow-ups

    struct Context: Codable, Hashable {
        var othersSickAtHome: Bool?
        var patientDied: Bool?
        var treatmentFailure: Bool?
    }

    static func computeSignals(_ r: CaseRecord, context: Context = Context()) -> [String] {
        let text = clinicalText(r)
        let hasFever = has(fever, (r.symptoms ?? []).joined(separator: " ")) || has(fever, text)
        let rdtNegative = (r.rdtMalaria ?? "").lowercased() == "negative"
        let danger = !(r.dangerSigns ?? []).isEmpty
        var s = Set<String>()
        if hasFever && rdtNegative && danger { s.insert("fever_rdt_negative_with_danger_sign") }
        if has(treatmentFailure, text) || context.treatmentFailure == true { s.insert("treatment_failure") }
        if context.othersSickAtHome == true { s.insert("household_cluster") }
        if ["died", "dead", "death", "deceased"].contains((r.outcome ?? "").lowercased()) || context.patientDied == true {
            s.insert("death")
        }
        if r.animalDeathsNearby == true { s.insert("animal_die_off") }
        let symptomText = ((r.symptoms ?? []) + (r.dangerSigns ?? [])).joined(separator: " . ")
        if s.contains("fever_rdt_negative_with_danger_sign") || has(bleeding, symptomText)
            || (hasFever && has(jaundice, text)) || has(paralysis, symptomText) || s.contains("death") {
            s.insert("out_of_protocol")
        }
        return signalOrder.filter { s.contains($0) }
    }

    /// Which IDSR follow-up categories are relevant (rules from bench followups_scenarios.json).
    static func ruleCategories(_ r: CaseRecord, signals: [String]) -> [String] {
        let text = clinicalText(r)
        let hasFever = has(fever, (r.symptoms ?? []).joined(separator: " ")) || has(fever, text)
        let rdtNegative = (r.rdtMalaria ?? "").lowercased() == "negative"
        let danger = !(r.dangerSigns ?? []).isEmpty || !keywordDangerSigns(text).isEmpty
        let hasDiarrhea = has(diarrhea, text)
        let watery = hasDiarrhea && has(wateryDiarrhea, text)
        let bloodyDiarrhea = hasDiarrhea && has(stoolBlood, text)
        let died = signals.contains("death") || (has(death, text) && hasFever)
        let hasJaundice = has(jaundice, text)
        let nonStoolBleeding = has(bleeding, replacing(stoolBlood, in: text))
        let hemorrhagic = nonStoolBleeding && (hasFever || died)
        let rdtNegSevere = hasFever && rdtNegative && (danger || has("vomit", text)) && !hasJaundice
        let rashFever = hasFever && has(spreadingRash, text)
        let vesicularFever = hasFever && has(vesicular, text)
        let hasResp = has(resp, text)
        let severe = has(severeResp, text) && (hasFever || hasResp)
        let hasMeningeal = has(meningeal, text)
        let hasParalysis = has(paralysis, text)
        let neonatal = has(neonatalSpasm, text)
        let txFail = signals.contains("treatment_failure")
        let funeralExposure = has(exposureDeath, text)
        let animalExposure = has(animalContact, text) || has(animalDeaths, text)
        let infectious = hasFever || hasDiarrhea || hasResp || hasJaundice || hasMeningeal || hasParalysis
            || hemorrhagic || died || (has(rash, text) && hasFever)

        var cats = Set<String>()
        if infectious { cats.insert("household_illness") }
        if hemorrhagic || rdtNegSevere || died || txFail || funeralExposure { cats.insert("funerals") }
        if hemorrhagic || rdtNegSevere || hasJaundice || died || vesicularFever || (severe && animalExposure)
            || (hasFever && animalExposure && has(rash, text)) || has(animalDeaths, text) {
            cats.insert("sick_dead_animals")
        }
        if hemorrhagic || watery || bloodyDiarrhea || rashFever || hasMeningeal || severe || hasJaundice
            || rdtNegSevere || hasParalysis {
            cats.insert("travel")
        }
        if txFail || hemorrhagic || rdtNegSevere || died || (rashFever && hasResp) || severe || hasParalysis || neonatal {
            cats.insert("health_facility_visits")
        }
        return categories.filter { cats.contains($0) }
    }

    static func category(ofQuestion q: String) -> String? {
        let ql = q.lowercased()
        for (cat, text) in questions where ql.trimmingCharacters(in: .whitespaces) == text.lowercased() { return cat }
        if has("funeral|burial|deceased|dead body", ql) { return "funerals" }
        if has("animal|livestock|poultry|rodent|bat", ql) { return "sick_dead_animals" }
        if has("travel|visitor|outside the village|trip", ql) { return "travel" }
        if has("clinic|hospital|healer|health (centre|center|facility)", ql) { return "health_facility_visits" }
        if has("anyone else|at home|household|family|compound|sick", ql) { return "household_illness" }
        return nil
    }

    // MARK: Answer safety

    private static let pathogenNames = rx("ebola", "marburg", "lassa", "crimean", "congo hemorrhagic", "rift valley",
                                          "yellow fever virus", "anthrax", "plague", "mpox", "monkeypox", "smallpox",
                                          "nipah", "hantavirus", "h5n1", "avian influenza", "bird flu", "coronavirus",
                                          "sars", "mers", "virus", "viral hemorrhagic", "bioweapon", "pathogen")

    static let referSentence = "These are danger signs, so refer the patient to the nearest health facility now."

    /// Keeps at most `maxSentences` sentences, drops any that name a pathogen (scope guardrail),
    /// strips markdown, and makes sure a case with danger signs is told to refer.
    static func safeAnswer(_ raw: String, dangerSigns: [String], maxSentences: Int = 3) -> String {
        var text = raw.replacingOccurrences(of: "\u{2014}", with: ", ").replacingOccurrences(of: "\u{2013}", with: "-")
        text = text.replacingOccurrences(of: "[*#_`]+", with: "", options: .regularExpression)
        text = text.replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let sentences = text.components(separatedBy: CharacterSet(charactersIn: "\u{0}"))
            .flatMap { splitSentences($0) }
            .filter { !$0.isEmpty && !has(pathogenNames, $0) }
            .prefix(maxSentences)
        var out = sentences.joined(separator: " ")
        if out.isEmpty {
            out = dangerSigns.isEmpty
                ? "I could not fully process that report. If the patient cannot drink, vomits everything, has convulsions, is very sleepy, or is bleeding, refer to the health facility now."
                : referSentence + " Keep the patient drinking small sips if they can."
        } else if !dangerSigns.isEmpty && !has("\\b(refer|health (centre|center|facility)|hospital|clinic)", out) {
            out += " " + referSentence
        }
        return out
    }

    static func splitSentences(_ text: String) -> [String] {
        var out: [String] = []
        var current = ""
        for ch in text {
            current.append(ch)
            if ".!?".contains(ch) {
                out.append(current.trimmingCharacters(in: .whitespaces))
                current = ""
            }
        }
        let rest = current.trimmingCharacters(in: .whitespaces)
        if !rest.isEmpty { out.append(rest) }
        return out
    }
}
