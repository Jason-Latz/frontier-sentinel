import Combine
import Foundation

/// Disk-backed outbox of case records made on the phone (on-device path). When there is signal:
/// - if the record has no manual edits, has its first report's recording and a server is set, it goes to `POST {base}/consult` with
///   `record` (JSON) and `audio`. The server re-hears the audio (Whisper draft, then our trained MedGemma 2
///   fixer), rebuilds the record from the corrected transcript and forwards it to the dashboard itself.
/// - otherwise, or if that pass fails, the phone's own record goes to `POST {dashboardURL}/records` (contract 4),
///   so a record is never lost.
/// Keyed by `record_id`, so a follow-up answer replaces the queued copy and the dashboard upserts the same case.
@MainActor
final class RecordSync: ObservableObject {
    @Published private(set) var pending: [CaseRecord] = []
    @Published private(set) var lastSentAt: Date?
    @Published private(set) var lastError: String?
    /// The server-corrected copy of the last record that went through the accuracy pass.
    @Published private(set) var lastCorrected: CaseRecord?

    private struct ReviewedRecord: Codable {
        let record: CaseRecord
    }

    private let directory: URL
    private let session: URLSession
    private var isFlushing = false
    private var manuallyEdited: Set<String> = []

    init(directory: URL? = nil, session: URLSession = .shared) {
        self.session = session
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        self.directory = directory ?? base.appendingPathComponent("RecordOutbox", isDirectory: true)
        try? FileManager.default.createDirectory(at: self.directory, withIntermediateDirectories: true)
        let files = (try? FileManager.default.contentsOfDirectory(at: self.directory, includingPropertiesForKeys: nil)) ?? []
        pending = files.filter { $0.pathExtension == "json" }
            .compactMap { file in
                guard let data = try? Data(contentsOf: file) else { return nil }
                if let reviewed = try? JSON.decoder.decode(ReviewedRecord.self, from: data) {
                    manuallyEdited.insert(reviewed.record.recordId)
                    return reviewed.record
                }
                return try? JSON.decoder.decode(CaseRecord.self, from: data)
            }
            .sorted { ($0.createdAt ?? "") < ($1.createdAt ?? "") }
    }

    /// Queues a record. `audioFrom` is the first report's recording; it is copied once and kept with the record.
    func enqueue(_ record: CaseRecord, audioFrom audio: URL? = nil, edited: Bool = false) {
        if edited { manuallyEdited.insert(record.recordId) }
        if let i = pending.firstIndex(where: { $0.recordId == record.recordId }) { pending[i] = record }
        else { pending.append(record) }
        let data = manuallyEdited.contains(record.recordId)
            ? try? JSON.encoder.encode(ReviewedRecord(record: record))
            : try? JSON.encoder.encode(record)
        try? data?.write(to: url(record.recordId), options: .atomic)
        let kept = audioURL(record.recordId)
        if let audio, !FileManager.default.fileExists(atPath: kept.path) {
            try? FileManager.default.copyItem(at: audio, to: kept)
        }
    }

    func clearAll() {
        for r in pending {
            try? FileManager.default.removeItem(at: url(r.recordId))
            try? FileManager.default.removeItem(at: audioURL(r.recordId))
        }
        manuallyEdited.removeAll()
        pending = []
    }

    /// Sends every queued record, oldest first. Stops at the first network failure and keeps the rest.
    func flush(dashboardURL: String, consultURL: String?, offline: Bool) {
        guard !offline, !isFlushing, !pending.isEmpty else { return }
        let dashboard = Self.endpoint(dashboardURL, "records")
        let consult = consultURL.flatMap { Self.endpoint($0, "consult") }
        guard dashboard != nil || consult != nil else {
            lastError = "Set the dashboard URL in Settings to sync records."
            return
        }
        isFlushing = true
        Task {
            var sentAll = true
            for queued in pending {
                guard let record = pending.first(where: { $0.recordId == queued.recordId }) else { continue }
                var delivered = false
                var networkDown = false
                let audio = audioURL(record.recordId)
                let edited = manuallyEdited.contains(record.recordId)
                if !edited, let consult, FileManager.default.fileExists(atPath: audio.path) {
                    switch await correct(record, audio: audio, at: consult) {
                    case .corrected(let fixed): delivered = true; lastCorrected = fixed
                    case .networkDown: networkDown = true
                    case .failed: break
                    }
                }
                if !delivered && !networkDown, let dashboard {
                    switch await post(record, to: dashboard) {
                    case .corrected: delivered = true
                    case .networkDown: networkDown = true
                    case .failed: break
                    }
                }
                guard delivered else { sentAll = false; break }
                // A follow-up may have replaced this record while it was in flight: keep the newer copy.
                if pending.contains(record), edited == manuallyEdited.contains(record.recordId) {
                    manuallyEdited.remove(record.recordId)
                    pending.removeAll { $0 == record }
                    try? FileManager.default.removeItem(at: url(record.recordId))
                    try? FileManager.default.removeItem(at: audio)
                }
                lastSentAt = Date()
                lastError = nil
            }
            isFlushing = false
            // Records updated while this pass was in flight go out now.
            if sentAll && !pending.isEmpty { flush(dashboardURL: dashboardURL, consultURL: consultURL, offline: false) }
        }
    }

    private enum Outcome { case corrected(CaseRecord?), networkDown, failed }

    /// Record-accuracy pass: multipart `POST /consult` with `record` and `audio`. The server forwards the result.
    private func correct(_ record: CaseRecord, audio: URL, at endpoint: URL) async -> Outcome {
        guard let recordJSON = try? JSON.encoder.encode(record), let audioData = try? Data(contentsOf: audio) else {
            return .failed
        }
        let boundary = "fs-" + UUID().uuidString
        var body = Data()
        body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"record\"\r\n\r\n".data(using: .utf8)!)
        body.append(recordJSON)
        body.append("\r\n--\(boundary)\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"\(audio.lastPathComponent)\"\r\nContent-Type: audio/mp4\r\n\r\n".data(using: .utf8)!)
        body.append(audioData)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        var request = URLRequest(url: endpoint, timeoutInterval: 240)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        do {
            let (data, response) = try await session.upload(for: request, from: body)
            guard let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode),
                  let resp = try? JSON.decoder.decode(ConsultResponse.self, from: data), let fixed = resp.record else {
                lastError = "Accuracy pass unavailable; sending the phone's record instead."
                return .failed
            }
            return .corrected(fixed)
        } catch {
            lastError = error.localizedDescription
            return Self.isNetworkDown(error) ? .networkDown : .failed
        }
    }

    private func post(_ record: CaseRecord, to endpoint: URL) async -> Outcome {
        var request = URLRequest(url: endpoint, timeoutInterval: 15)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if let key = UserDefaults.standard.string(forKey: SettingsKey.dashboardKey), !key.isEmpty {
            request.setValue(key, forHTTPHeaderField: "X-API-Key")
        }
        request.httpBody = try? JSON.encoder.encode(record)
        do {
            let (data, response) = try await session.data(for: request)
            guard let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode) else {
                let code = (response as? HTTPURLResponse)?.statusCode ?? 0
                lastError = "Dashboard said \(code): \(String(data: data, encoding: .utf8)?.prefix(100) ?? "")"
                return .failed
            }
            return .corrected(nil)
        } catch {
            lastError = error.localizedDescription
            return .networkDown
        }
    }

    private static func endpoint(_ raw: String, _ path: String) -> URL? {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard var base = URL(string: trimmed), base.scheme != nil else { return nil }
        if base.lastPathComponent != path { base.appendPathComponent(path) }
        return base
    }

    private static func isNetworkDown(_ error: Error) -> Bool {
        guard let e = error as? URLError else { return false }
        // A timeout keeps the record queued: the server may still finish and forward its corrected copy, and a
        // fallback post of the phone's copy could race it and overwrite the correction.
        return [.notConnectedToInternet, .networkConnectionLost, .cannotConnectToHost, .cannotFindHost,
                .dnsLookupFailed, .dataNotAllowed, .internationalRoamingOff, .timedOut].contains(e.code)
    }

    private func url(_ id: String) -> URL { directory.appendingPathComponent(id + ".json") }
    private func audioURL(_ id: String) -> URL { directory.appendingPathComponent(id + ".m4a") }
}
